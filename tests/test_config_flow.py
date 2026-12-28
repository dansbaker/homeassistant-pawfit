"""Pawfit setup/recovery through HA's actual flow manager."""

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from custom_components.pawfit.exceptions import (
    PawfitAuthenticationError,
    PawfitConnectionError,
    PawfitInvalidResponseError,
)
from .conftest import DOMAIN, MockConfigEntry


@pytest.mark.parametrize(
    "error,expected",
    [
        (PawfitAuthenticationError("safe"), "invalid_auth"),
        (PawfitConnectionError("safe"), "cannot_connect"),
        (PawfitInvalidResponseError("safe"), "invalid_response"),
    ],
)
async def test_login_errors_are_distinct_and_retryable(hass, error, expected):
    with patch(
        "custom_components.pawfit.config_flow.PawfitConfigFlow._login",
        side_effect=error,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"username": "a", "password": "b"},
        )
    assert result["type"] == "form"
    assert result["errors"] == {"base": expected}
    with (
        patch(
            "custom_components.pawfit.config_flow.PawfitConfigFlow._login",
            return_value={"userId": "u1"},
        ),
        patch("custom_components.pawfit.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a", "password": "new"}
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert result["data"] == {"username": "a", "password": "new", "userId": "u1"}
    assert result["result"].unique_id == "u1"


async def test_duplicate_legacy_account_is_not_created(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={"username": "A", "password": "b"})
    entry.add_to_hass(hass)
    with patch(
        "custom_components.pawfit.config_flow.PawfitConfigFlow._login",
        return_value={"userId": "u1"},
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"username": "a", "password": "b"},
        )
    assert result["type"] == "abort"
    assert result["reason"] in ("already_configured", "single_instance_allowed")


async def test_reauth_preserves_entry_and_rejects_different_account(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, data={"username": "a", "password": "old", "userId": "u1"}
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["step_id"] == "reauth_confirm"
    with patch(
        "custom_components.pawfit.config_flow.PawfitConfigFlow._login",
        return_value={"userId": "other"},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a", "password": "wrong-account"}
        )
    assert result["errors"] == {"base": "wrong_account"}
    with (
        patch(
            "custom_components.pawfit.config_flow.PawfitConfigFlow._login",
            return_value={"userId": "u1"},
        ),
        patch.object(hass.config_entries, "async_reload", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a", "password": "new"}
        )
        await hass.async_block_till_done()
    assert result["type"] == "abort" and result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_auth_failure_at_setup_starts_reauth(hass, pawfit):
    pawfit.reject_login = True
    entry = MockConfigEntry(
        domain=DOMAIN, data={"username": "a", "password": "wrong", "userId": "u1"}
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert any(
        flow["context"]["source"] == config_entries.SOURCE_REAUTH
        for flow in hass.config_entries.flow.async_progress()
    )


async def test_user_form_and_real_login_do_not_store_session_token(hass, pawfit):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == "form"
    with patch("custom_components.pawfit.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a", "password": "b"}
        )
        await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert result["data"] == {"username": "a", "password": "b", "userId": "u1"}
    assert pawfit.count("login") == 1


async def test_legacy_duplicate_check_catches_renamed_account_id(hass, pawfit):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="old-id", data={"username": "A", "password": "b"}
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={"username": "a", "password": "b"},
    )
    assert result["type"] == "abort"
    assert result["reason"] in ("already_configured", "single_instance_allowed")


@pytest.mark.parametrize("reauth", [False, True])
async def test_validated_login_is_reused_through_real_setup(
    hass, pawfit, reauth, caplog
):
    """A vendor rejecting a second login must not break successful setup."""
    from homeassistant.config_entries import ConfigEntryState

    import logging

    caplog.set_level(logging.INFO, logger="custom_components.pawfit.pawfit_api")
    original = pawfit._respond

    def reject_repeat(endpoint, method, url):
        if endpoint == "login" and pawfit.login_number:
            pawfit.reject_login = True
        return original(endpoint, method, url)

    pawfit._respond = reject_repeat
    if reauth:
        entry = MockConfigEntry(
            domain=DOMAIN,
            unique_id="u1",
            data={"username": "a", "password": "old", "userId": "u1"},
        )
        entry.add_to_hass(hass)
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
            data=entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"username": "a", "password": "b"}
        )
        assert result["reason"] == "reauth_successful"
    else:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={"username": "a", "password": "b"},
        )
        entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    assert pawfit.count("login") == 1
    assert pawfit.count("listpetinvitee") == 1
    accepted = [
        r.message for r in caplog.records if "stage=login outcome=accepted" in r.message
    ]
    assert len(accepted) == 1
    context = "reauth_validation" if reauth else "setup_validation"
    assert f"context={context} login_attempt=1 login_reason=explicit" in accepted[0]
    assert any(
        "stage=login outcome=session_reused" in r.message
        and "context=entry_setup" in r.message
        for r in caplog.records
    )
    assert entry.data == {"username": "a", "password": "b", "userId": "u1"}
    stored = [
        r.message
        for r in caplog.records
        if "stage=session_handoff outcome=stored" in r.message
    ]
    reused = [
        r.message
        for r in caplog.records
        if "stage=session_handoff outcome=reused" in r.message
    ]
    assert len(stored) == len(reused) == 1
    assert stored[0].split("client=")[1] == reused[0].split("client=")[1]
    assert "version=0.5.3" in stored[0]
    assert f"{DOMAIN}_pending_client" not in hass.data
    # The handoff is single-use, not a persistent session cache.
    pawfit.reject_login = False
    pawfit._respond = original
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert pawfit.count("login") == 2
    absent = [
        r.message
        for r in caplog.records
        if "stage=session_handoff outcome=absent" in r.message
    ]
    assert absent
    assert absent[-1].split("client=")[1] != reused[0].split("client=")[1]
    assert entry.state == ConfigEntryState.LOADED
