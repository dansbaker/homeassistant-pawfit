# Pawfit for Home Assistant

A community integration for Pawfit pet trackers: locations, battery and charging, signal, daily activity, and Find, Light and Alarm controls. This integration is unofficial and is not supported by Pawfit.

Thanks to **[@fullstackfool](https://github.com/fullstackfool/homeassistant-pawfit)** for contributing rate-limited polling, a shared HTTP session, request counting, an outage grace period, Locate and stale-position information through their fork. Their original commits are preserved in this repository. Community fixes and contributions are welcome.

## Use a separate Pawfit account

**Do not use your main Pawfit account.** Pawfit sessions can displace the mobile app's login. Create another account, share your pets with it, sign into that account in the Pawfit app to accept the invitations, then return the app to your main account. Use the separate account's credentials in Home Assistant.

## Install

Home Assistant **2026.9 or newer** is required. Automated tests currently cover 2026.9.4 and 2026.10.4; see [development](#development) for the exact environments.

Pawfit is included in the [HACS and Marketplace catalog](https://github.com/hacs/default/pull/13714), so you can search for it directly without adding a custom repository. Catalog updates may take some time to reach your installation.

### Marketplace (Home Assistant 2026.11+)

Open **Settings → Marketplace**, search for **Pawfit**, and download the integration. Restart Home Assistant if requested, then add **Pawfit Pet Tracker** under **Settings → Devices & services → Add integration**. Existing users keep their configured account and entities when updating.

### HACS (Home Assistant 2026.9–2026.10)

Open HACS, search for **Pawfit**, download the integration and restart Home Assistant. Then add **Pawfit Pet Tracker** under **Settings → Devices & services → Add integration**.

### Fallback: custom repository

If Pawfit does not appear in search yet, refresh the catalog and try again. You can also add `https://github.com/dansbaker/homeassistant-pawfit` as a custom repository with category **Integration** in HACS or Marketplace, then download it. Marketplace may prompt you to connect GitHub when adding a custom repository.

### Manual installation

For manual installation, copy `custom_components/pawfit` from this repository into your Home Assistant configuration's `custom_components` directory. Alternatively, extract the release's `pawfit.zip` **into `custom_components/pawfit/`**. Restart Home Assistant and add the integration.

If credentials expire, use Home Assistant's reauthentication prompt. Connection failures and unexpected API responses are reported separately from rejected credentials. Only one Pawfit account can be configured.

## Entities and controls

Each tracker provides:

- A GPS device tracker with accuracy, last-seen time, position age, `stale` and `data_cached` attributes.
- Battery percentage, charging status, signal strength and last-seen sensors.
- Daily steps, calories and active time (hours).
- Find, Light and Alarm toggle buttons, active-state binary sensors and remaining-time sensors.

Modes have a ten-minute timer reported by Pawfit. Press the corresponding button again to stop a mode early. Local state changes only after the API acknowledges the command; this acknowledges delivery to Pawfit, not physical operation of the tracker. Timers update with the polling cycle rather than every second.

The account also provides a **Locate** button, a **Locating** binary sensor and an API request counter. Entity IDs depend on Home Assistant's naming and existing registry; existing tracker and mode unique IDs are preserved on upgrade.

### Locate

Locate temporarily enables Find for each tracker and waits for a **new** position relative to its starting position. It stops the Find modes it started when a new fix arrives, or after three minutes. Trackers already in Find mode remain under your control. A manual Find press during Locate takes ownership of that tracker's mode.

Positions are still checked at most once a minute. A successful Locate means Pawfit returned a newer position; it does not independently verify GPS accuracy or the pet's physical location.

The Locating sensor exposes `waiting_for`, `last_result` and `cleanup_pending`. Failed starts and failed stop acknowledgements are reported. Failed stops receive at most three automatic attempts; if cleanup remains pending, inspect the Pawfit app or use the Find toggle to switch it off before starting Locate again. Unloading the integration attempts to stop only Find modes owned by Locate.

### Polling, outages and stale positions

- Location, battery, signal and mode timers use **one account request per minute**, with a hard minimum spacing of 55 seconds. Extra refresh requests do not bypass this limit.
- Activity uses **one request per tracker every 15 minutes**, and refreshes after midnight in Home Assistant's timezone.
- Button presses add command requests; activating a mode does not start rapid polling.
- During a transient outage, recent readings remain available for up to **15 minutes**, marked `data_cached: true`. Missing trackers in partial responses expire independently. Authentication failures request reauthentication immediately.
- Cached readings are last-known data. Inspect **Last Time Seen**, `position_age_minutes` and `stale`; an available map marker does not mean a tracker is online. Positions older than 15 minutes have a question-mark icon.
- Failed activity requests retain the last valid same-day totals rather than replacing them with zero. A new day's totals remain unknown until fetched successfully.

With two trackers, the scheduled requests total about **1,632 per day**, excluding login, retries and commands. The diagnostic counter includes every HTTP request, including retries and commands; its count starts at integration setup and resets at local midnight.

## Troubleshooting and contributions

Report problems in [GitHub issues](https://github.com/dansbaker/homeassistant-pawfit/issues). Include your Home Assistant version, integration version, tracker model, expected behaviour, last-seen time and whether data is marked stale/cached. For Locate, include `last_result` and `cleanup_pending`. Remove account details, tokens, tracker identifiers and precise coordinates from anything you share. Do not post passwords or raw authenticated API URLs.

### Shareable authentication diagnostics

If the app accepts your login but Home Assistant reports rejected credentials, enable debug logging on **Settings → Devices & services → Pawfit → Enable debug logging**. Retry setup or reauthentication once, then disable debug logging to download the log. Repeated retries or app logins may interfere with diagnosis; a temporary vendor-side restriction is possible but is not confirmed by a generic authentication error.

Share only lines containing **`Pawfit diagnostic:`**, together with your Home Assistant/integration versions and whether this is a separate invited account. These lines record only fixed request stages/outcomes, HTTP status, a bounded numeric Pawfit `messageId`, response data type, and booleans indicating whether session fields were present. They omit passwords, email addresses, account/pet/tracker IDs, session tokens, signatures, URLs, raw bodies, free-text vendor messages and location data. Other lines in a downloaded Home Assistant log may still contain private information; inspect them before sharing.

Examples (synthetic):

```text
Pawfit diagnostic: stage=login outcome=accepted http_status=200 success=True message_id=unavailable data_type=object user_id_present=True session_id_present=True
Pawfit diagnostic: stage=shared_trackers outcome=http_error http_status=403 success=unavailable message_id=unavailable data_type=null user_id_present=False session_id_present=False
```

`login` identifies the sign-in request; `shared_trackers` identifies the subsequent shared-pet request. `session_refresh` means a request returned 401/403 and the existing one-time reauthentication path was triggered. A numeric vendor error code helps correlate reports, but does not by itself prove a bad password or a temporary lockout. Login starts, successful logins and session reuse are recorded at info level; failures appear at warning level. Other successful request diagnostics require debug logging. Fixed `context` labels distinguish setup validation, reauthentication validation and entry setup. `login_attempt` counts attempts within that client only (it resets for a new client); `login_reason` distinguishes explicit validation, a missing session and an HTTP-triggered session refresh. These contain no account or session identifiers. Capture logging before submitting credentials so the initial successful login, if any, is included.

The integration uses a reverse-engineered cloud API, which may change. Hardware behaviour still needs testing on different tracker models. Please use the Pawfit app for time-critical tracking.

See [0.5.0 release notes](docs/releases/0.5.0.md) and the [review record](docs/community-review.md) for the imported work, fixes and remaining limitations.

## Development

Use Python 3.14 and an isolated environment:

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements_test.txt
python -m pytest --cov=custom_components.pawfit --cov-branch --cov-report=term-missing --cov-fail-under=95
ruff check custom_components tests
ruff format --check custom_components tests
```

`requirements_test.txt` pins the HA 2026.9.4 test harness. `requirements_test_2026_10.txt` pins the HA 2026.10.4 harness; run it in a separate environment. CI runs both and enforces **95% combined statement/branch coverage**. Tests use synthetic API responses and fake time; they never log into a real account or command real trackers.

Coverage includes polling limits, outage/recovery, partial responses, reauthentication, malformed responses, command failures, Locate ownership and cleanup, setup/unload and registry stability. These tests do not prove physical tracker behaviour or compatibility with untested Home Assistant versions.

## License

[Apache 2.0](LICENSE)

### Authentication diagnostics (v0.5.3+)

If setup fails, enable debug logging under **Settings → Devices & services → Pawfit → Enable debug logging** before submitting credentials. Complete setup or **Reconfigure** once. Do not restart or reload between enabling logging and reproducing the failure. Then disable debug logging to download the log.

Share every line containing `Pawfit diagnostic:` from that attempt, including `started`, `accepted`/`rejected`, and `session_handoff` lines. Include your Home Assistant and integration versions, whether this was initial setup, reconfiguration, reload or startup, and whether you use email/password or social sign-in.

The temporary `client` label connects validation and setup without identifying your account. Handoff outcomes are `stored`, `reused`, `absent` or `mismatch`; absent is expected after a restart/reload. These lines exclude credentials, session tokens, account/tracker identifiers and locations. Review the downloaded log and share only the diagnostic lines: other log content may contain private information. Social sign-in is not currently supported.
