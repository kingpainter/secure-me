# Secure Me — Professional Home Alarm Manager

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
[![HA Version](https://img.shields.io/badge/Home%20Assistant-2026.2%2B-blue)](https://www.home-assistant.io/)
[![Version](https://img.shields.io/badge/version-3.6.1-green)](https://github.com/kingpainter/secure-me/releases)
[![License](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-400%2B-brightgreen)](tests/)
[![Python](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/)

A comprehensive alarm system integration for Home Assistant with multi-zone support, 6 smart modules, NFC tag authentication, an interactive floorplan, advanced automation engine, and a modern configuration panel.

**Version 3.6.1** is the current release. Version 3.0.0 has breaking changes: `secure_me.trigger` requires a code, the `force` option is removed, and Home Alone and smoke behaviour changed. See CHANGELOG. NFC tags can authenticate without a PIN per tag, but require a PIN by default. **Version 2.0+** features a complete engine-based architecture with pure state machines for offline testing, strict type hints, and 80%+ test coverage.

---

## Features

**Core Alarm System**
- Five arming modes: Away, Home, Night, Vacation, Home Alone
- Configurable exit delay (arming countdown) and entry delay (entry countdown)
- Auto-reset after trigger time — no permanent alarm state
- bcrypt PIN hashing — user codes never stored in plaintext
- State tracking: who armed, who disarmed, what triggered, when
- State restore on HA restart — alarm stays armed, zone monitoring resumes immediately

**NFC Tag Authentication (v2.1.0+)**
- Register NFC tags (iPhone, AirTag, etc.) per user for PIN-less authentication
- Secure Home Assistant `tag_scanned` event integration
- Full audit trail: NFC tag linked to user identity
- Localized NFC management UI (English, Dansk)
- Perfect for quick arm/disarm without entering codes

**Zone Management**
- Multiple zone types: Entry, Instant, Interior, Perimeter
- Each zone can contain multiple binary sensors
- Per-sensor overrides: individual entry delay, auto-bypass per arm mode, arm-on-close
- Allow Open flag: permanently bypass a sensor at all arm times (e.g. always-open window)
- Sensor groups (anti-masking): require N sensors to activate within a time window
- Sensor debouncing — prevents false alarms from flapping sensors
- Unavailable or missing sensors count as open while monitoring, so the alarm triggers, and the admin is notified

**6 Smart Modules** with Health Scoring
| Module | Function | Retry Logic |
|--------|----------|-------------|
| Camera | POE port control, recording mode management | Exponential backoff: 2s→4s→8s |
| Lock | Smart lock automation with retry logic | Exponential backoff: 2s→4s→8s |
| Lights | Auto control, emergency flash patterns, steady white mode | Exponential backoff: 2s→4s→8s |
| Climate | Multi-zone heating/cooling management | Exponential backoff: 2s→4s→8s |
| Siren | Alarm sounds with multiple patterns | Exponential backoff: 2s→4s→8s |
| TTS | Voice notifications — supports cloud_say, google_say, piper, custom services, Alexa via script | Exponential backoff: 2s→4s→8s |

**Floorplan (v1.5.0+)**
- Upload a PNG floor plan (up to 4 MB)
- Draw rooms as rectangles or polygons directly on the map
- Assign sensors to rooms — lights up when sensor activates in Home Alone mode
- Mark doors and windows by dragging a line; assign door/window sensors for live indication
- Full undo support (Ctrl+Z, up to 20 steps)
- Keyboard shortcuts: Esc, Delete, R/P/O to switch tools
- Touch support for tablets
- Configuration survives HACS updates: PNG backed up in HA storage, auto-restored on startup
- Sensor pin markers show live state with visual feedback (red pulse = active, green = inactive)

**Auto Actions (v2)**
- Presence-based automation: watches tracked person entities
- When everyone tracked leaves: three independent action timers with individual delays — lock, arm alarm, activate cameras
- Configurable per action with delay slider (defaults: lock 2 min, alarm 5 min, cameras immediately)
- Arrival confirmation delay prevents GPS flicker from resetting timers
- Selective Fake Presence v2: block alarm, locks, or cameras independently, re-checked both when the countdown starts and again right before each action fires
- Stale tracker timeout (30 min default, configurable): if GPS tracker goes `unknown`/`unavailable`, fail-safe kicks in
- Initial-presence check on startup: if house already empty at boot, start timers immediately
- Recheck-on-disarm option: if users still away after disarm, restart the automation cycle
- A single summary notification sent once all scheduled actions have settled
- Runtime logic lives in `auto_actions.py` (the separate `engine/` copy was removed in 2.5.1)

**Notification Engine (v2.0+)**
- User preference management: quiet hours, notification channels
- Event routing rules for selective notifications
- Per-user notification channels (mobile, webhook, etc.)

**Monitoring**
- System health score with per-module status
- Battery auto-discovery across all HA devices
- Low/critical battery warnings
- Enhanced diagnostics download

**Testing** (41 test files; test count and coverage are verified by CI)
- Three test levels: Quick (~30s), Standard (~60s), Full (~90s)
- Scheduled tests with configurable day, time, and type
- Test result history (last 10 runs)
- Per-module async test execution
- 2-column test dashboard: Last Run | History and Sensor Status | Battery Overview

**Configuration Panel**
- Modern sidebar UI (Alarmo-inspired)
- Mobile-responsive with bottom navigation
- Real-time WebSocket updates — no page reloads
- Toast notifications, in-panel confirm dialogs
- Environmental sensors always-on section with forced notifications
- Sensor hide/exclude for irrelevant device trackers and auto-hidden entries
- User to person tracker binding for presence automation
- NFC tag management (register, list, delete per user)
- Per-arm-mode auto-bypass per sensor: choose which modes a sensor bypasses in
- Mobile push actions: arm/disarm/force-arm from Companion app notification buttons
- Live arming/pending countdown in sidebar status pill
- Searchable sensor dropdowns throughout

---

## Architecture (v2.0+)

Secure Me uses a **layered engine architecture** for testability and maintainability:

1. **Home Assistant Core** — Event bus, service registry, entity management
2. **Coordinator** — Orchestration layer bridging HA to the rest of the integration
3. **Auto Actions** — `AutoActionsManager` in `auto_actions.py` runs presence-based actions at runtime. Offline tests use fakes in `tests/`; the old `engine/` package was removed in 2.5.1
4. **Infrastructure** — StateMachine, ZoneManager, Store v2, `ModuleDispatcher` (in `module_dispatch.py`)

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed documentation and [test files](tests/) for offline engine testing patterns.

---

## Requirements

- Home Assistant 2026.2 or newer (CI tests against HA Core 2026.2.3; older versions are not tested)
- Python 3.13 or newer
- bcrypt ≥4.0.0 (auto-installed)

---

## Installation

### Via HACS (Recommended)

1. Open HACS in Home Assistant
2. Go to Integrations → Custom repositories
3. Add `https://github.com/kingpainter/secure-me` as type Integration
4. Search for **Secure Me** and install
5. Restart Home Assistant

### Manual

1. Download the latest release from [GitHub Releases](https://github.com/kingpainter/secure-me/releases)
2. Copy the `custom_components/secure_me/` folder to your HA config directory
3. Restart Home Assistant

### Setup

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Secure Me**
3. Enter your alarm code and configure exit/entry delays
4. Open the **Secure Me** panel from the sidebar
5. Configure zones, modules, and sensors
6. (Optional) Register NFC tags in the Users tab

---

## Configuration

### Initial Setup (Config Flow)

| Field | Description | Default |
|-------|-------------|---------|
| Alarm Code | PIN used to arm/disarm | Required |
| Exit Delay | Countdown after arming (seconds) | 30 |
| Entry Delay | Countdown after breach (seconds) | 30 |
| Trigger Time | How long alarm stays triggered (seconds) | 300 |

### Zone Types

| Type | Behavior |
|------|----------|
| Entry | Triggers entry delay countdown |
| Instant | Triggers alarm immediately, no delay |
| Interior | Triggers alarm immediately when armed away |
| Perimeter | Triggers alarm immediately in all armed modes |

### Per-Sensor Options

| Option | Description |
|--------|-------------|
| Entry Delay Override | Override the zone's entry delay for this sensor |
| Auto-Bypass Modes | Choose which arm modes bypass this sensor if open at arm time |
| Allow Open | Permanently bypass this sensor in all arm modes (e.g. always-open window) |
| Arm on Close | Automatically arm when this sensor closes (e.g. front door) |

### Module Configuration

All modules are configured via the **Modules tab** in the panel. Each module can be enabled/disabled independently. Configuration changes take effect immediately — no HA restart required.

### Auto Actions Configuration

Configure in the **Special Features** tab:

| Option | Description | Default |
|--------|-------------|---------|
| Lock Delay | Minutes before auto-locking after everyone leaves | 2 |
| Alarm Delay | Minutes before auto-arming in away mode | 5 |
| Camera Delay | Minutes before activating cameras | 0 (immediately) |
| Stale Tracker Timeout | GPS tracker unavailability threshold (minutes) | 30 |
| Arrival Confirmation | Minutes to wait for confirmed arrival | 2 |
| Recheck on Disarm | Re-start automation if users still away after disarm | Off |

---

## Floorplan Setup

1. Go to the **Floorplan** tab in the Secure Me panel
2. Click **Edit** and upload a PNG floor plan image
3. Use the **Rectangle** or **Polygon** tool to draw rooms
4. Click a room to name it and assign sensors
5. Use the **Door/Window** tool to mark openings — drag a line across a wall
6. Click an opening to assign a door or window sensor
7. In **Home Alone** mode the floorplan goes live: rooms glow when their sensors activate

**Keyboard shortcuts (edit mode):**
- `R` — rectangle tool
- `P` — polygon tool
- `O` — door/window tool
- `Delete` — delete selected room or opening
- `Ctrl+Z` — undo last action
- `Esc` — cancel drawing / deselect / exit edit mode

---

## Services

| Service | Description |
|---------|-------------|
| `secure_me.arm_away` | Arm in away mode (all zones active) |
| `secure_me.arm_home` | Arm in home mode (perimeter only) |
| `secure_me.arm_night` | Arm in night mode (perimeter + entry) |
| `secure_me.arm_vacation` | Arm in vacation mode (extended trigger) |
| `secure_me.arm_home_alone` | Arm in Home Alone mode (cameras live, sensor glow) |
| `secure_me.disarm` | Disarm the alarm |
| `secure_me.trigger` | Manually trigger alarm |
| `secure_me.run_test` | Run a system test (quick/standard/full) |
| `secure_me.enable_module` | Enable a specific module |
| `secure_me.disable_module` | Disable a specific module |

All arm services accept optional `code` (string), `skip_delay` (boolean), and `force` (boolean — bypass open sensor check) parameters.

> **Full API contract:** See [API.md](API.md) for the complete alarm entity
> attribute contract, which arm/disarm modes go through standard
> `alarm_control_panel.*` services vs. `secure_me.*` services vs. websocket,
> NFC tag endpoints, and the one deliberate non-standard exception (Home Alone mode).

---

## Entities

| Entity | Type | Description |
|--------|------|-------------|
| `alarm_control_panel.secure_me` | Alarm Control Panel | Main alarm entity |
| `binary_sensor.secure_me_anyone_home` | Binary Sensor | True when any tracked person is home |
| `sensor.secure_me_lowest_battery` | Sensor | Lowest battery level across all devices |
| `sensor.secure_me_battery_count` | Sensor | Total number of tracked battery devices |
| `binary_sensor.secure_me_camera_health` | Binary Sensor | Camera module health |
| `binary_sensor.secure_me_lock_health` | Binary Sensor | Lock module health |
| `binary_sensor.secure_me_lights_health` | Binary Sensor | Lights module health |
| `binary_sensor.secure_me_climate_health` | Binary Sensor | Climate module health |
| `binary_sensor.secure_me_siren_health` | Binary Sensor | Siren module health |
| `binary_sensor.secure_me_tts_health` | Binary Sensor | TTS module health |

---

## Events

| Event | Data | Description |
|-------|------|-------------|
| `secure_me_armed` | `mode`, `armed_by`, `armed_by_id` | Fired when alarm is armed |
| `secure_me_disarmed` | `disarmed_by`, `disarmed_by_id` | Fired when alarm is disarmed |
| `secure_me_triggered` | `triggered_by` | Fired when alarm triggers |
| `secure_me_arm_failed` | `command`, `open_sensors`, `bypassed_sensors` | Fired when arming fails due to open sensors |
| `secure_me_module_error` | `module`, `action`, `error` | Fired when a module fails |
| `secure_me_tag_scanned` | `tag_id`, `tag_name`, `action`, `success`, `error`, `alarm_state`, `pin_required`, `pin_verified` | Fired when a registered NFC tag is scanned. Secure Me handles the tag itself; no automation is needed |
| `secure_me_code_locked` | `lockout_seconds` | Code entry locked after repeated wrong codes (5 failures in 10 min, locked for 10 min) |

See [API.md](API.md) for the full list of events and their data.

---

## Automation Examples

### Auto-arm when everyone leaves

```yaml
automation:
  alias: "Secure Me - Auto arm away"
  triggers:
    - trigger: state
      entity_id: binary_sensor.secure_me_anyone_home
      to: "off"
  conditions:
    - condition: state
      entity_id: alarm_control_panel.secure_me
      state: "disarmed"
  actions:
    - action: secure_me.arm_away
      data:
        skip_delay: false
```

### Auto-disarm on arrival

```yaml
automation:
  alias: "Secure Me - Auto disarm on arrival"
  triggers:
    - trigger: state
      entity_id: person.your_name
      to: "home"
  conditions:
    - condition: state
      entity_id: alarm_control_panel.secure_me
      state:
        - "armed_away"
        - "armed_vacation"
  actions:
    - action: secure_me.disarm
      data:
        # Keep the real code out of YAML: store it in secrets.yaml
        code: !secret secure_me_disarm_code
```

### Night mode at bedtime

```yaml
automation:
  alias: "Secure Me - Night mode"
  triggers:
    - trigger: time
      at: "23:00:00"
  condition:
    - condition: state
      entity_id: alarm_control_panel.secure_me
      state: "disarmed"
  action:
    - service: secure_me.arm_night
      data:
        skip_delay: true
```

### Force arm even with open sensors

```yaml
automation:
  alias: "Secure Me - Force arm away"
  action:
    - service: secure_me.arm_away
      data:
        force: true
```

### Notify on trigger

```yaml
automation:
  alias: "Secure Me - Trigger notification"
  triggers:
    - trigger: state
      entity_id: alarm_control_panel.secure_me
      to: "triggered"
  action:
    - service: notify.mobile_app
      data:
        title: "ALARM TRIGGERED"
        message: "Secure Me alarm has been triggered. Check your home."
```

---

## Troubleshooting

### Enable Debug Logging

Add to `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.secure_me: debug
```

View logs at: **Settings → System → Logs** (filter: `secure_me`)

### Download Diagnostics

Go to **Settings → Devices & Services → Secure Me → Download Diagnostics**

### System Health

Go to **Developer Tools → Info → System Health** to see Secure Me health metrics.

### Common Issues

**Panel shows blank / not loading**
Clear browser cache and force-reload: Chrome/Edge `Ctrl+Shift+R`, Firefox `Ctrl+F5`. After any update, a full browser reload is required for the new JS to take effect.

**Floorplan lost after HACS update**
From v1.5.0 the floor plan image is backed up in HA storage and restored automatically on the next startup. Room and sensor assignments always survive HACS updates. If the image is not restored, re-upload it — your rooms and sensor assignments will still be there.

From v1.5.3 the image itself moved from `custom_components/secure_me/floorplan/` to `config/www/secure_me_floorplan/` so it can no longer be deleted by a HACS update at all. Because the URL changed, anyone upgrading from v1.5.2 or earlier needed to re-upload the floorplan image **one final time** after updating to v1.5.3. Since the next release the image is kept in `config/secure_me_private/` and is no longer public under `/local/`. It is copied there automatically; the old copy in `config/www/` can be deleted by hand once the floorplan looks right.

**Alarm arms but doesn't trigger**
Check that sensors are enabled in the Sensors tab and zones are configured in the Zones tab. Verify the zone's arm modes include the mode you are using. Run a Full test from the Testing tab.

**Sensor blocks arming (open at arm time)**
Either enable auto-bypass for the relevant arm mode on that sensor, or enable **Allow Open** to permanently bypass it. Both options are in the Sensors tab.

**Module shows error health badge**
Check that the module's entities are available in HA. An entity marked `unavailable` will show as an error in Secure Me.

**Exit/entry delay countdown not showing**
The countdown updates every second. If it jumps (e.g. 30 → 25), this is by design — full entity refresh happens every 5 seconds for performance.

**NFC tag not registering**
1. Ensure you have Home Assistant Companion app configured on your iOS device
2. Go to the Secure Me Users tab, NFC section
3. Hold your device near the NFC tag for 30 seconds
4. A notification should appear confirming registration
5. Check HA logs for any `tag_scanned` event errors
6. If a tag with a PIN is accepted without asking for one, check the tag's `requires_pin` flag in the Users tab. The field is declared in the websocket schema since 2.3.0. Since 2.5.1 a tag without the field needs a PIN (fail-closed); a PIN-less tag must have `requires_pin` set to `false` explicitly

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for full version history.

Key versions:
- **v3.6.1** (2026-12-20): Error messages and Home Alone defaults follow Home Assistant's language.
- **v3.6.0** (2026-12-19): Low-battery digest time can be set in the Notifications tab.
- **v3.5.0** (2026-12-19): Repeats and escalation use the user's smoke message; Home Alone buttons follow HA language; smoother delay sliders.
- **v3.4.0** (2026-12-19): Standard notification texts follow Home Assistant's language (Danish or English).
- **v3.3.0** (2026-12-19): Sensor suggestions show a reason; unconfigured trackers are hidden until enabled.
- **v3.2.1** (2026-12-18): Special tab grouped, tooltips on auto-actions and Fake Presence.
- **v3.2.0** (2026-12-18): Smoke alert acknowledge button, repeat TTS and escalation after 3 minutes, low-battery digest skips away users.
- **v3.1.9** (2026-12-18): Notification log, per-notification repeat cooldown, area in smoke and water messages, daily low-battery digest, TTS fallback when push fails, admin reports for failing notify services.
- **v3.1.8** (2026-12-18): Smoke and water leak alerts name the zone and time. One user's failing notification no longer stops the others.
- **v3.1.7** (2026-12-18): A repeat smoke or water leak alert from the same sensor within 120 seconds does not send push or TTS again. The siren is unchanged.
- **v3.1.6** (2026-12-18): Configuration panel split into ES modules (F-A2). No intended behaviour change.
- **v3.1.5** (2026-12-17): Background tasks from presence events are tracked and cancelled on stop. The siren logs a failed stop of its ringtone on shutdown. A failed panel test run shows an error message.
- **v3.1.4** (2026-12-17): Floorplan retries after a failed load. Toggles roll back when a save fails. Volume 0 is kept. The last notification speaker cannot be unticked. Lock search text survives re-render. The five arm modes share one internal path, with no change in behaviour.
- **v3.1.3** (2026-12-17): NFC tags are removed with their user, and tags of deleted users are ignored. An admin profile can only be deleted by a linked admin. Panel values are escaped in HTML. The minimum-code message says digits.
- **v3.1.2** (2026-12-17): Pending changes are saved at shutdown. Version numbers are consistent in all files.
- **v3.1.0** (2026-12-14): Shared admin alerts for errors and warnings (at most 2 pushes per day, lock failures always pushed). Unavailable sensors trigger the alarm. See CHANGELOG.
- **v3.0.0** (2026-12-14): Breaking changes: `secure_me.trigger` requires a code, `force` removed, Home Alone and smoke behaviour changed. See CHANGELOG.
- **v2.5.2** (2026-12-13): The floorplan image is no longer public under `/local/`. It is kept in `config/secure_me_private/` and served only to admins. See CHANGELOG.
- **v2.5.1** (2026-12-13): Security audit fixes (admin and code checks, NFC PIN default), frontend and backend stability fixes, cleanup of unused code. See CHANGELOG for the full list; versions 2.3.1, 2.4.0 and 2.5.0 have no separate entries
- **v2.3.0**: Admin required for skip_delay and read-only websocket commands
- **v2.2.0** (2026-10-24): Per-tag PIN enforced in the backend, code lockout after repeated wrong codes, NFC endpoints documented
- **v2.1.0** (2026-10-03): NFC tag integration (registration, `tag_scanned` handling)
- **v2.0.1** (2026-09-30): Ruff linting compliance, Python 3.13 compatibility
- **v2.0.0** (2026-09-21): Engine architecture, PEP 563 type hints, 28 new unit tests

---

## License

MIT License — see [LICENSE](LICENSE) for details.

**Developer:** KingPainter
**Version:** 3.6.1
**Repository:** [github.com/kingpainter/secure-me](https://github.com/kingpainter/secure-me)
**Python:** 3.13+
**Tests:** 41 test files (CI is authoritative for count and coverage)

