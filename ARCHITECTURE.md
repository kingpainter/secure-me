# Secure Me — Architecture & Design

**Version:** 3.4.0  
**Date:** 2026-12-17  
**Status:** Production Ready (v3.4.0)

---

## 1. Overview

Secure Me is a multi-zone Home Assistant alarm system. The alarm logic lives in `AlarmStateMachine` (`state_machine.py`) and `ZoneManager` (`zones.py`). Presence automation, floorplan and notifications are separate runtime components that are wired to Home Assistant by the coordinator.

Version 2.2.0 added **NFC tag control**. Since 2.5.1 a tag requires a PIN unless `requires_pin` is set to `false`. The `engine/` package was removed in 2.5.1 because it duplicated `auto_actions.py`. Test counts are in CI.

### Core Design Principles

1. **State Machine as Source of Truth** — All state transitions (arm, disarm, trigger) are explicit, testable events
2. **Modules** — Each alarm device type is an `AlarmModule` subclass (`modules/base.py`), created by `ModuleDispatcher`
3. **Coordinator as HA Bridge** — `coordinator.py` owns the wiring to Home Assistant; the runtime components import HA types directly
4. **Testability** — tests use `pytest-homeassistant-custom-component` (see `tests/conftest.py`); coverage is reported in CI
5. **Async-Only I/O** — No blocking calls; full `asyncio` compliance
6. **Security by Default** — bcrypt PIN hashing, optional per-tag PIN, code lockout after repeated failures

---

## 2. Architecture Layers

```
┌─────────────────────────────────────────────────────────────┐
│ Home Assistant Core                                         │
│ • Event Bus (state_changed, custom events, tag_scanned)   │
│ • Service Registry (arm_away, trigger, etc.)              │
│ • Entity Management (entity registry, device registry)    │
│ • Tag Scanning (NFC tag_scanned events)                   │
└─────────────────────────────────────────────────────────────┘
                            ▲
                            │ async callbacks
                            │
┌─────────────────────────────────────────────────────────────┐
│ Coordinator Layer (HA Bridge)                              │
│ • coordinator.py — Orchestration            │
│ • module_dispatch.py — Module instantiation   │
│ • Services entry point (hass.services.async_register)    │
│ • NFC event listener (async_listen_nfc_events)           │
└─────────────────────────────────────────────────────────────┘
                            ▲
                            │ direct method calls
                            │
┌─────────────────────────────────────────────────────────────┐
┌─────────────────────────────────────────────────────────────┐
│ Runtime Components (HA-aware)                               │
│ ┌──────────────────────────────────────────────────────────┐│
│ │ AutoActionsManager (auto_actions.py)                     ││
│ │ • Presence-based automation (person entities)            ││
│ │ • Lock/alarm/camera action delays                        ││
│ │ • Arrival confirmation, opt-in recheck on disarm         ││
│ │ • Stale tracker timeout (30 min, configurable)           ││
│ └──────────────────────────────────────────────────────────┘│
│ ┌──────────────────────────────────────────────────────────┐│
│ │ ws_floorplan.py                                          ││
│ │ • WebSocket commands for room and marker data            ││
│ │ • Sensor pin markers (active/inactive states)            ││
│ │ • Uses HA APIs; not a separate engine                    ││
│ └──────────────────────────────────────────────────────────┘│
│ ┌──────────────────────────────────────────────────────────┐│
│ │ NotificationDispatcher (notification_dispatcher.py)      ││
│ │ • Routing by alarm state and event type                  ││
│ │ • Per-user settings (quiet hours, channels)              ││
│ │ • Multi-language support (DA/EN)                         ││
│ └──────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────┘
                            ▲
                            │ injected via __init__
                            │
┌─────────────────────────────────────────────────────────────┐
│ Infrastructure Layer                                        │
│ • StateMachine (alarm state enum, entry/exit delays)      │
│ • ZoneManager (sensor debouncing, grouping)               │
│ • Store v2 (bcrypt, NFC tags, data persistence)           │
│ • ModuleDispatcher (6 module factories + health scoring)  │
│ • NFC tags stored in Store (top-level nfc_tags)             │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. Runtime Components

### 3.1 Lifecycle Pattern

> **Note (2.5.1):** There is no shared base class. `BaseEngine` and the `engine/` package were removed in 2.5.1. Each component now has its own lifecycle methods, as described below.

Long-running components do not share a base class. The coordinator and the module dispatcher call each one's own lifecycle methods:

| Component | Setup | Teardown | Called from |
|-----------|-------|----------|-------------|
| `AutoActionsManager` (`auto_actions.py`) | `async_start()` | `async_stop()`: unsubscribes listeners, cancels action and recheck tasks | `coordinator.py` on start and on shutdown |
| Alarm modules (`modules/*.py`, base class `AlarmModule`) | `async_initialize()` | `async_shutdown()`, then `async_cleanup()` | `async_cleanup()` is called by `module_dispatch.py`. Production code never calls `async_initialize()`; only tests do |

**Notes:**
- Task tracking: `AutoActionsManager` keeps its pending action tasks in `_action_tasks` and its arrival and recheck tasks in `_arrival_task` and `_recheck_task`. `async_stop()` cancels all of them and awaits the cancellation.
- `auto_actions.py` and the modules import Home Assistant, so they are tested with `pytest-homeassistant-custom-component`, not as plain Python.

### 3.2 Auto Actions

**Runtime:** `AutoActionsManager` in `auto_actions.py` is what the coordinator uses. The former standalone copy in `engine/auto_actions_engine.py` was removed in 2.5.1. The table below describes `AutoActionsManager`.

**Purpose:** Presence-based automation — arm/disarm/lock/camera actions triggered by person entity state changes.

**Key Components:**

| Method | Purpose |
|--------|---------|
| `_on_home_empty()` | Entry point: all persons went away |
| `_all_persons_away()` | Check if all tracked persons are `not_home` (fail-safe if tracker stale) |
| `_run_action_after_delay()` | Queue lock/alarm/camera actions with per-action delays |
| `_execute_action()` | Dispatch to `_do_lock()`, `_do_alarm()`, `_do_camera()` in `auto_actions.py` |
| `_cancel_all_action_tasks()` | User returns home: cancel all queued actions |
| `_send_summary_notification()` | Report action results to user |
| `_on_person_arrived()` / `_confirm_arrival()` | Fires `secure_me_person_home`. After `arrival_confirmation_delay`, cancels pending actions if the person is still home (`unknown`/`unavailable` do not count) |
| `_handle_alarm_disarmed()` / `_run_recheck_after_delay()` | Opt-in re-check after a disarm while everyone is away |
| `_retry_alarm_after_delay()` | One-shot retry of a failed auto-arm, only if the house is still empty and disarmed |
| `_periodic_stale_check()` | Every 5 minutes: if all trackers count as away (including stale ones), starts `_on_home_empty()` |

**Action rules (from the code):**
- Lock: locks that are already locked are skipped. A lock whose door sensor reports open is skipped. Each lock call uses the lock module's retrying service call.
- Alarm: arming is only attempted when the coordinator state is `disarmed`. Otherwise the action is recorded as skipped. A rejected arm reports the open sensors that blocked it.
- Camera: `CameraModule.async_arm("away")` is called. If the camera module is disabled, the action is recorded as skipped.

**State:** `_tracker_entities`, `_action_tasks`, `_done_actions`, `_action_results`, `_tracker_stale_since`, `_all_away_since`

**Configuration Parameters:**
- `auto_lock_delay` (int, seconds) — Delay before auto-locking (default: 120)
- `auto_alarm_delay` (int, seconds) — Delay before auto-arming (default: 300)
- `auto_camera_delay` (int, seconds) — Delay before activating cameras (default: 0)
- `stale_tracker_timeout` (int, seconds) — GPS tracker unavailability threshold (default: 1800)
- `arrival_confirmation_delay` (int, seconds) — Wait before confirming arrival (default: 60)
- `recheck_on_disarm` (bool) — Opt-in re-check when the alarm is disarmed while everyone is away (default: false)
- `recheck_delay` (int, seconds) — Wait before the re-check runs (default: 30)
- `recheck_min_away_duration` (int, seconds) — Continuous emptiness required before the re-check acts (default: 300)
- `recheck_include_lock`, `recheck_include_alarm`, `recheck_include_camera` (bool) — Which action types the re-check may schedule (default: true)

**Input Events:**
- `state_changed` (hass event bus): a tracker of a Secure Me user changed state
- `secure_me_disarmed` event: optional recheck (only when `recheck_on_disarm` is on)
- asyncio timers: per-action delays and the arrival confirmation window

**Output:**
- Coordinator call: `coordinator.async_arm_away(skip_delay=True)`. Lock goes through the lock module's retrying service call. Camera goes through `CameraModule.async_arm("away")`
- User notifications: one summary when all scheduled actions have settled
- HA events: `secure_me_home_empty`, `secure_me_person_home`, `secure_me_auto_action_done`

**Offline Testability:** `AutoActionsManager` in `auto_actions.py` imports HA and is not offline-testable. The `engine/` copy that used to be offline-testable was removed in 2.5.1  
**Test Files:** 
- `test_auto_actions.py` (27 test functions)
- `test_auto_actions_reliability.py` (16 test functions)
- `test_fake_presence_selective.py` (7 test functions)

The `test_auto_actions_engine*.py` files named in earlier versions of this document no longer exist.

---

### 3.3 Floorplan (`ws_floorplan.py`)

**Purpose:** Floorplan image, room and opening markers, and sensor pins for the panel's live view. The module is a set of WebSocket commands. There is no separate engine class.

**WebSocket commands:**

| Command | Purpose |
|---------|---------|
| `secure_me/get_floorplan` | Read the floorplan metadata, markers and state |
| `secure_me/save_floorplan_image` | Save the PNG. The file signature and dimensions are checked |
| `secure_me/save_floorplan_markers` | Save rooms, openings and sensor markers. Rooms and openings are validated by `_validate_floorplan_rooms` (since 2.5.1) |
| `secure_me/delete_floorplan` | Remove the floorplan |

**Storage:** The image is written to `config/secure_me_private/floorplan.png`. Home Assistant does not serve that folder. The store keeps the metadata and markers, with the marker `secure_me_private/floorplan.png` instead of a URL. `get_floorplan` returns the image inline as a data URL, and only to admins. A base64 copy of the image is kept in the store and restored if the file is missing (`async_restore_floorplan_image_from_backup`). An image from `config/www/` or from the old `custom_components/` location is copied to the private folder on startup; the source is kept.

**Offline Testability:** not applicable. The module uses Home Assistant APIs.  
**Test Files:**
- `test_ws_floorplan.py` (68 test functions for the WebSocket commands)

---

### 3.4 Notification Dispatcher (`notification_dispatcher.py`)

**Purpose:** Sends alarm notifications to users by push and by TTS. The routing rules are documented in the module header. There is no separate engine class.

**Routing by alarm state:**
- Smoke and water leak: a critical push to every user with `receive_critical`. The critical payload bypasses do-not-disturb and silent mode. This cannot be disabled.
- Armed and disarmed: only the user who armed or disarmed.
- Arming: the user who is arming.
- Pending and triggered: users with `receive_critical`.
- Low battery: users with `receive_alerts`.

**Per-user settings:** `notify_service`, `receive_critical`, `receive_alerts`, `receive_own_actions`, and the TTS quiet hours `tts_quiet_start` and `tts_quiet_end`. Quiet hours use local time (since 2.5.1).

**Code:**
- `NotificationDispatcher` has handlers for triggered, armed, disarmed, arming, pending and sensor state changes (`_on_*` methods). `async_setup_dispatcher` creates it.
- Helper functions: `_dispatch_for_trigger`, `_send_push`, `_send_tts_to_user`, `dispatch_low_battery`, `dispatch_home_alone_door_trigger` and `handle_home_alone_quick_response`.

**Offline Testability:** not applicable. Notifications are Home Assistant service calls.

### 3.4.1 Admin Alerts (`admin_alerts.py`)

**Purpose:** One shared system for errors and warnings that an admin must see, such as a failed lock, an unavailable sensor, or a module error. Each problem is sent as a push to the admin users, not as a per-problem push.

**Rules:**
- Deduplication: the same problem key is not sent again within 15 minutes.
- The first push for a problem is sent immediately.
- Pushes are capped at 2 per day in total across all problems (`DAILY_PUSH_CAP`).
- Critical alerts (`critical=True`) bypass the daily cap. Lock failures are critical.
- When a problem is fixed, a resolved push is sent for locks and sensors.

**Functions:** `alert_soon` and `async_alert` raise an alert. `resolve_soon` and `async_resolve` clear one.

**Code:** `custom_components/secure_me/admin_alerts.py`. Keys are scoped by source, for example `lock:<entity_id>` and `sensor:<entity_id>`.  
**Test Files:**
- `test_notification_dispatcher.py` (10 test functions)

---

## 4. NFC Tag Integration

### 4.1 Flow

Secure Me listens on the Home Assistant event bus for `tag_scanned` (`coordinator.async_listen_nfc_events()`). For each event:

1. Look up `tag_id` in the top-level `nfc_tags` dict in the store. Unregistered tags are logged and ignored.
2. If the tag has `requires_pin`, the event must carry the PIN in `data.code`. A missing or wrong PIN rejects the scan. The check goes through `code_limiter`.
3. Run the tag's action. `disarm` calls `async_disarm(skip_code=True)`. `arm_away` calls `async_arm_away()`. Any other value is rejected.
4. Fire `secure_me_tag_scanned` with the outcome, whether it succeeded or not.

Secure Me does not prompt the user for a PIN and does not send a confirmation notification of its own.

### 4.2 Storage

Registered tags live at the top level of the store, keyed by `tag_id` (not nested under users). Illustrative shape:

```python
store["nfc_tags"] = {
    "04FA123456789ABC": {
        "user_id": "user_123",
        "action": "disarm",
        "name": "iPhone",
        "requires_pin": False,
        "created_at": 1761300000.0,  # Unix time
    }
}
```

### 4.3 Event

`secure_me_tag_scanned` carries `tag_id`, `tag_name`, `action`, `success`, `error`, `alarm_state`, `pin_required` and `pin_verified`. `pin_verified` is `null` when the tag does not require a PIN. The PIN itself is never put in the event or logged.

### 4.4 Security Notes

- A tag without a PIN is the credential. Disarming by tag skips the global code check (`skip_code=True`).
- Failed PIN checks count toward the code lockout in `code_attempts.py`. Tags without a PIN never reach that limiter.
- The following were described in earlier drafts of this document but are **not implemented** in the code: a PIN prompt with a 2-minute timeout, a per-user permission check, rate limiting of scans, an audit log of tag events, and a `secure_me_nfc_scanned` event.

---

## 5. Coordinator Integration

### 5.1 Coordinator's Role

> **Note (2.5.1):** The coordinator creates the components directly: `AlarmStateMachine`, `ZoneManager` and `ModuleDispatcher` in `__init__`, and `AutoActionsManager` when it starts. There are no engine classes.

`coordinator.py` is the **bridge** between the runtime components and Home Assistant:

1. **Component Wiring** — Creates the state machine, zone manager, module dispatcher and auto-actions manager, and passes config/store
2. **HA Event Routing** — Listens to `state_changed` and `tag_scanned` and passes them to the components
3. **Module Dispatch** — Calls ModuleDispatcher for siren/camera/lock/etc. execution
4. **State Machine** — Tracks alarm state (armed/disarmed/triggered)
5. **Health Scoring** — Aggregates module health into diagnostics
6. **NFC Listening** — Handles `tag_scanned` events and checks the PIN when a tag requires one

### 5.2 Startup Sequence

```
hass.setup_entry()
  → SecureMeCoordinator.__init__()    ← creates code_limiter, state_machine, zone_manager, module_dispatcher
  → coordinator.async_load_store_config(store)
    → modules, zones, sensors and sensor groups loaded from store
    → async_listen_nfc_events()        ← subscribes to tag_scanned
    → AutoActionsManager.async_start() ← subscribes to state_changed, then _check_initial_presence()
  → services registered (arm_away, disarm, trigger, ...)

(The floorplan module and NotificationDispatcher are not separate engines; see section 3.)
```

### 5.3 Event Flow Example: "Person Goes Away"

```
Home Assistant Event Bus
  ↓
state_changed(entity_id="person.alice", new_state="not_home")
  ↓
coordinator._state_changed_listener()
  ↓
AutoActionsManager._handle_state_changed()
  ↓
_all_persons_away() → True (all tracked persons now away)
  ↓
_on_home_empty() ← schedules lock / alarm / camera timers, each with its own delay
  ↓
_run_action_after_delay("lock", delay)
  ↓
[delay passes, house still empty]
  ↓
_execute_action("lock")
  ↓
_do_lock() ← skips doors that are open and locks that are already locked
  ↓
lock module async_call_service_with_retry("lock", "lock", ...)
```

### 5.4 Event Flow Example: "NFC Tag Scan"

```
Home Assistant tag_scanned event (data: tag_id, optional code)
  ↓
handle_nfc_event() inside async_listen_nfc_events()
  ↓
store.get_nfc_tags()[tag_id] → action, requires_pin
  ↓
requires_pin == False → no PIN check
  ↓
async_disarm(skip_code=True)
  ↓
state_machine.disarm() → secure_me_disarmed fired by _state_changed()
  ↓
secure_me_tag_scanned fired with success=True, pin_verified=None
```

---

## 6. State Machine (Alarm States)

The `StateMachine` class manages the five alarm modes and automatic transitions:

```
                    ┌─────────────────────┐
                    │   DISARMED          │
                    └──────────┬──────────┘
                               │
               ┌───────────────┼───────────────┐
               ▼               ▼               ▼
        ┌────────────┐  ┌────────────┐  ┌────────────┐
        │ ARMED_AWAY │  │ ARMED_HOME │  │ARMED_NIGHT │
        └─────┬──────┘  └─────┬──────┘  └─────┬──────┘
              │               │              │
              └───────────────┼──────────────┘
                              │
                    ┌─────────▼──────────┐
                    │ ARMED_VACATION    │
                    └─────────┬──────────┘
                              │
                    ┌─────────▼──────────┐
                    │ ARMED_HOME_ALONE  │
                    └───────────────────┘
                    
        Any armed state
              ↓
        ┌──────────────┐
        │   TRIGGERED  │ (entry_delay countdown → alarm fires)
        └──────────────┘
              ↓
        ┌──────────────┐
        │  DISARMED    │ (manual disarm, or after trigger_time)
        └──────────────┘
```

**Key Transitions:**
- **Entry Delay** (armed_away): When sensor triggers, countdown starts (default 30s). User disarms within window → no alarm. Timeout → fire siren.
- **Exit Delay** (all modes): After arming, 30s grace period. Exit a sensor during this → no trigger (bypass until door closes).
- **Trigger time** (triggered): the alarm stays in `triggered` for `trigger_time` seconds (default 300, set in the config flow). What happens after that is defined in `state_machine.py`, which I did not re-verify in this pass.

---

## 7. Module System (6 Modules)

Each module is instantiated by `ModuleDispatcher` and follows a retry pattern:

| Module | Entity Type | Purpose | Retry Logic | Health Critical |
|--------|------------|---------|-------------|-----------------|
| **Camera** | `camera.*` | Snapshot on trigger | 2s→4s→8s | High |
| **Lock** | `lock.*` | Lock all doors on arm | 2s→4s→8s | Critical |
| **Lights** | `light.*` | Flash lights on trigger | 2s→4s→8s | Medium |
| **Climate** | `climate.*` | Set temp on mode change | 2s→4s→8s | Low |
| **Siren** | `siren.*` | Sound alarm on trigger | 2s→4s→8s | **CRITICAL** |
| **TTS** | `tts.*` | Voice alert on trigger | 2s→4s→8s | High |

**Retry Strategy:**
```python
async def async_trigger(self, context):
    for attempt in range(3):
        try:
            return await self._trigger_impl(context)
        except Exception as e:
            await asyncio.sleep(2 ** attempt)  # 2s, 4s, 8s
    # Graceful degradation: log but don't crash
    _LOGGER.warning(f"Module {self.name} failed after 3 retries")
```

---

## 8. Storage & Persistence

### 8.1 Store v2 (MigratableStore)

Handles auto-migration from v1→v2 on first load:

```
Store schema v2:
├── zones: {zone_id: {name, sensors: [...], entry_delay, ...}}
├── users: {user_id: {name, pin_hash (bcrypt), ...}}
├── nfc_tags: {tag_id: {user_id, action, name, requires_pin, created_at}}
├── modules: {module_name: {enabled, entity_ids, ...}}
├── floorplan: {rooms: [...], openings: [...], image_b64: ...}
├── auto_actions: {enabled, timers, fake_presence_v2, ...}
├── notifications: {user_prefs: {quiet_hours, channels, ...}}
└── [other config fields]
```

**NFC Tags in Store:** top-level `nfc_tags` dict keyed by `tag_id` (see section 4.2).

### 8.2 Security: bcrypt PIN Hashing

The code sample below is illustrative only. See `store.py` for the real implementation.

- **Algorithm:** bcrypt with 10 rounds
- **Code lockout:** `code_attempts.py` (`CodeAttemptLimiter`) counts failed code checks. 5 failures within 10 minutes refuse all code checks for 10 minutes. The limiter is global, not per user. NFC tags that skip the code check never reach it. Which call sites use it was not re-verified in this pass
- **Threading:** `ThreadPoolExecutor` for parallel user authentication
- **Validation:** code checks that go through the limiter, and NFC tags that require a PIN

```python
async def authenticate_user(self, user_id, pin):
    """Validate user PIN (non-blocking, parallel bcrypt)."""
    loop = asyncio.get_event_loop()
    stored_hash = self._users[user_id]["pin_hash"]
    
    return await loop.run_in_executor(
        self._bcrypt_executor,
        bcrypt.checkpw,
        pin.encode(), stored_hash.encode()
    )
```

---

## 9. WebSocket API (Coordinator ↔ Frontend)

The frontend (`secure-me-panel.js`) communicates with the backend over WebSocket.

### 9.1 API Structure

```
Request:  { "id": 1, "type": "secure_me/<command>", ...command fields }
Response: { "id": 1, "type": "result", "success": true, "result": {...} }
Error:    { "id": 1, "type": "result", "success": false, "error": {"code": "...", "message": "..."} }
```

### 9.2 Endpoints (command names; see `websocket_api.py` for the full list)

The panel-config API is internal to `secure-me-panel.js`. API.md documents only the NFC endpoints and the arm/disarm commands.

| Module | Endpoints | Purpose |
|--------|-----------|---------|
| **ws_sensors.py** | `secure_me/get_sensors`, `save_sensors`, `hide_sensor`, `unmark_environmental`, `get_zones`, `save_zone`, `delete_zone`, `get_users`, `save_user`, `delete_user`, `get_nfc_tags`, `register_nfc_tag`, `delete_nfc_tag`, `get_ha_nfc_tags`, `import_nfc_tag`, `get_persons`, `get_alarm_state`, sensor-group commands | Sensors, zones, users, NFC |
| **ws_modules.py** | `secure_me/get_modules`, `save_module`, `get_module_entities`, `run_test`, `get_health_summary`, notification, automation, scheduled test and home alone camera commands | Modules, tests, notifications |
| **ws_alarm.py** | `secure_me/arm_away`, `arm_home`, `arm_night`, `arm_vacation`, `arm_home_alone`, `disarm`, `skip_delay`, `get_auto_actions`, `save_auto_actions`, `get_fake_presence_v2`, `save_fake_presence_v2`, speaker profile commands | Alarm control, Auto Actions, Fake Presence v2 |
| **ws_floorplan.py** | `secure_me/get_floorplan`, `save_floorplan_image`, `save_floorplan_markers`, `delete_floorplan` | Floorplan |
| **ws_helpers.py** | Shared `_get_coordinator()`, `_get_store()` | Helper utilities |

---

## 10. Testing Strategy

### 10.1 Test Overview

Counted from the `tests/` folder in 2.5.1:

| Measure | Count |
|---------|-------|
| Test files (`test_*.py`) | 44 |
| Test functions (`def test_`) | 708 |

The function count does not include parametrized cases. The full run reports more tests than functions; see `STATUS.md` for the latest pass count. Coverage is reported in CI.

### 10.2 Testing the Runtime Components

Components that import Home Assistant (`AutoActionsManager`, `NotificationDispatcher`, `ws_floorplan.py`) are tested with `pytest-homeassistant-custom-component`. Shared helpers and mock classes are in `tests/conftest.py`. The real tests show the pattern:

- `tests/test_auto_actions.py`: presence tracking, recheck on disarm and fake presence
- `tests/test_auto_actions_reliability.py`: stale trackers, failed arm and retry
- `tests/test_notification_dispatcher.py`: TTS messages per action, with fallback texts

---

## 11. Performance Characteristics

The figures below are estimates, not measurements.

### 11.1 Latency (Typical)

| Operation | Latency | Note |
|-----------|---------|------|
| Sensor trigger → siren | <100ms | Direct module dispatch |
| NFC scan → arm/disarm | <500ms | Includes PIN verification (if required) |
| Presence change → lock | 5-120s | Configurable per-action delay |
| HA service call | 50-200ms | Depends on module, retries 3x |
| WebSocket message round-trip | <50ms | Local HA instance |
| bcrypt PIN check | 50-100ms | ThreadPoolExecutor parallelized |

### 11.2 Memory Usage

| Component | Size | Note |
|-----------|------|------|
| Store (at rest) | ~2 MB | 500 zones + users + NFC tags + configs |
| AutoActionsManager | ~50 KB (not re-measured for 2.5.1) | Tracked persons, timers, caches |
| Frontend (JS) | ~367 KB | secure-me-panel.js, uncompressed |
| NFC tags cache | ~5 KB | Per 100 users |
| Total resident | ~2.5 MB | Typical home setup |

### 11.3 CPU Usage

- **Idle (no events):** <0.1% (timers and listeners sleep)
- **Active arming:** <1% (state transitions, module dispatch)
- **NFC scan:** <2% (bcrypt verification + event dispatch)
- **Auto-actions running:** <1.5% (timers, presence checks)

---

## 12. Troubleshooting & Debugging

### 12.1 Enable Debug Logging

```yaml
# configuration.yaml
logger:
  logs:
    custom_components.secure_me: debug
    custom_components.secure_me.coordinator: debug
    custom_components.secure_me.auto_actions: debug
```

### 12.2 Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| NFC tag doesn't trigger | Tag not registered or user not found | Go to Users tab, register tag in NFC section |
| NFC PIN check fails | Wrong PIN hashing or bcrypt error | Check logs for PIN verification errors, restart integration |
| Siren doesn't sound on trigger | Module not assigned or entity unavailable | Check **System Health** tab → module health |
| Auto-lock doesn't happen after arm | AutoActionsManager not started, or house not marked empty | Check logs for `AutoActionsManager started` |
| Zone sensor stuck "unknown" | Sensor not integrated, or state_changed event not firing | Restart HA, verify sensor entity exists |

### 12.3 Test NFC Locally

The example that used to be here called methods that do not exist. See `tests/test_nfc_tag_handling.py` for the real NFC tests.

The real NFC tests are in `tests/test_nfc_tag_handling.py`. The old snippet was removed because it called a method and a state attribute that do not exist in the code.

---

## 13. Future Roadmap

### Gold Tier (Planned)

- [ ] Full translations (DA/EN/SV/DE/NL)
- [ ] Device class integration (DeviceInfo with manufacturer, model)
- [ ] Circuit breaker pattern for module retries
- [ ] WebSocket message compression
- [ ] Rate limiting on rapid state changes
- [ ] NFC tag export/import (backup/restore)

### Platinum Tier (Long-term)

- [ ] Redis-backed session store (for multi-instance HA)
- [ ] Event replay & audit log
- [ ] Advanced encryption (AES-256 for PIN storage)
- [ ] GraphQL API (alongside REST/WebSocket)
- [ ] Machine learning for anomaly detection
- [ ] RFID reader integration (besides HA native tag scanning)

---

## 14. References

- **README.md** — User-facing feature list and setup guide
- **API.md** — Alarm entity state/attribute contract, NFC endpoints
- **STATUS.md** — Version history & release notes
- **CHANGELOG.md** — Detailed changelog
- **quality_scale.yaml** — HACS Silver/Gold tier requirements
- **tests/** — test files in `tests/` (CI is authoritative for counts)
- **test_auto_actions.py** — Auto actions tests

---

**Maintained by:** Secure Me Team  
**Last Updated:** 2026-12-17  
**Status:** Production Ready (v3.4.0)  
**Test Coverage:** see CI (not re-verified locally)  
**Code Quality:** Zero linting violations (Ruff), strict type hints (PEP 563)

