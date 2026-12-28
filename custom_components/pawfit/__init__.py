"""The Pawfit integration."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .pawfit_api import PawfitApiClient
from .device_tracker import PawfitDataUpdateCoordinator
from .const import DOMAIN
from .exceptions import PawfitAuthenticationError, PawfitError


_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Pawfit from a config entry."""
    # Consume the flow's authenticated client exactly once. Tokens remain in
    # memory only; ordinary restarts/reloads create a fresh client and log in.
    pending = hass.data.pop(f"{DOMAIN}_pending_client", None)
    handoff_reason = "absent" if pending is None else "mismatch"
    if (
        pending is not None
        and pending[0] == {k: entry.data[k] for k in ("username", "password")}
        and pending[1] == str(entry.data.get("userId"))
    ):
        handoff_reason = "reused"
        client = pending[2]
        client.set_auth_context("entry_setup")
        client.log_session_reused()
    else:
        client = PawfitApiClient(
            entry.data["username"],
            entry.data["password"],
            async_get_clientsession(hass),
            now_fn=dt_util.now,
            auth_context="entry_setup",
        )

    _LOGGER.info(
        "Pawfit diagnostic: stage=session_handoff outcome=%s client=%s version=0.5.3",
        handoff_reason,
        client.diagnostic_id,
    )

    # Get trackers and create coordinator
    try:
        trackers = await client.async_get_trackers()
    except PawfitAuthenticationError:
        raise ConfigEntryAuthFailed("Pawfit credentials were rejected") from None
    except PawfitError:
        raise ConfigEntryNotReady("Pawfit account data is unavailable") from None
    if not trackers:
        raise ConfigEntryNotReady("No shared trackers were returned by Pawfit")
    coordinator = PawfitDataUpdateCoordinator(hass, client, trackers)

    # Start the coordinator to begin polling
    await coordinator.async_config_entry_first_refresh()

    # Store coordinator in hass.data for platforms to use
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    # Forward the config entry setup to multiple platforms
    try:
        await hass.config_entries.async_forward_entry_setups(
            entry, ["device_tracker", "binary_sensor", "sensor", "button"]
        )
    except Exception:
        await coordinator.async_shutdown()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, ["device_tracker", "binary_sensor", "sensor", "button"]
    )
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()
    return unload_ok


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the Pawfit integration (empty for UI-only)."""
    return True
