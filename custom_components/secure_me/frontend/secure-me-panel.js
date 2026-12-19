/**
 * Secure Me - Configuration Panel
 * VERSION: 2.5.0
 *
 * Custom panel for Home Assistant using vanilla Custom Elements.
 * Uses HA CSS custom properties for theme compatibility.
 * Communicates with backend via WebSocket API.
 */


import { ICONS, icon } from "./secure-me-panel-shared.js";
import { FloorplanMixin } from "./secure-me-panel-floorplan.js";
import { panelStyles } from "./secure-me-panel-styles.js";
import { DOMAIN, VERSION, TABS, MODULE_DEFS, MODULE_LIST_SPECS, toBool, toInt, toFloat, datasetKey, esc } from "./secure-me-panel-constants.js";
import { SensorsMixin } from "./secure-me-panel-sensors.js";
import { ZonesMixin } from "./secure-me-panel-zones.js";
import { UsersMixin } from "./secure-me-panel-users.js";
import { ModulesMixin } from "./secure-me-panel-modules.js";
import { LightsMixin } from "./secure-me-panel-lights.js";
import { NotificationsMixin } from "./secure-me-panel-notifications.js";
import { TTSMixin } from "./secure-me-panel-tts.js";
import { AutomationsMixin } from "./secure-me-panel-automations.js";
import { TestingMixin } from "./secure-me-panel-testing.js";

// ===
// MAIN PANEL ELEMENT
// ===


class SecureMePanelCore extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._activeTab = "sensors";
    this._alarmState = "disarmed";
    this._alarmCountdown = 0;
    this._data = {
      sensors: [],
      zones: {},
      users: {},
      modules: {},
      notifications: {},
      automations: {},
      scheduledTests: {},
      autoActions: null,
      fakePresenceV2: null,
      // v1.5.0 floorplan state -- updated by _loadFloorplan() once Floorplan tab is opened
      floorplan: { image_url: null, width: 0, height: 0, rooms: {}, openings: [] },
    };
    this._expandedModule = null;
    this._showDialog = null;  // 'camera', 'lock', etc.
    this._tempConfig = null;  // Temporary config during editing
    this._availableEntities = {};  // Cache of entities by domain
    this._autoSection = "notifications";
    this._renderTimeout = null;
    this._testRunning = false;
    this._testDescExpanded = false;
    this._schedTemp   = null;    // temp config for scheduled test editing
    this._schedSaving    = false;   // prevents double-submit
    this._ttsTestRunning = false;  // prevents duplicate TTS test calls
    this._speakerProfiles = [];    // v1.4.3: speaker profiles
    this._cameraSaving   = false;  // prevents duplicate camera saves
    this._lockSaving     = false;
    this._sirenSaving    = false;
    this._lightsSaving   = false;
    this._zoneSaving     = false;
    this._userSaving     = false;
    this._notifSaving    = false;
    this._ttsSaving      = false;
    this._batteryOkExpanded = false;  // Collapsible: batteries >50%
    this._testHistoryExpanded = false; // Collapsible: test history older entries
    this._envExpanded = false;           // Collapsible: environmental sensors (default collapsed)
    this._hiddenSensorsExpanded = false; // Collapsible: auto-hidden sensors
    this._availablePersons = null;       // Cached person entities for user dialog
    this._sensorStatusExpanded = false; // Collapsible: sensor status hidden entries
    this._sensorsInactiveExpanded = false; // Collapsible: inactive sensors
	this._healthUpdateUnsubscribe = null;
    this._lastHealthUpdate = null;
    // v1.5.0 floorplan state machine
    this._floorplanLoaded = false;
    this._floorplanEditMode = false;
    this._floorplanDrawTool = "rect";
    this._floorplanSelectedRoom = null;
    this._floorplanSelectedOpening = null;
    this._floorplanDrawing = null;
    this._fpSaveDebounce = null;
    this._floorplanUploading = false;
    this._wsConnected = true;  // tracks WS connection health for banner
    // v2.2.0 floorplan live-view toggle — persists in sessionStorage per session
    this._fpLiveViewEnabled = this._restoreFpLiveViewToggle();
    // Tab render caches — invalidated on data save
    this._sensorsRenderCache   = null;
    this._sensorsRenderKey     = null;
    this._zonesRenderCache     = null;
    this._zonesRenderKey       = null;
    this._automationsRenderCache = null;
    this._automationsRenderKey   = null;



  }


  // PERF: In-place patch of alarm state pills — avoids full re-render on every state change.
  // Mirrors the _updateWattDisplay / _updateBarsInPlace pattern from pc-user-statistics-panel.
  _updateStatusPills() {
    const root = this.shadowRoot;
    if (!root) return;
    const pill = root.getElementById("shell-status-pill");
    const textEl = root.getElementById("shell-status-text");
    if (!pill) return;
    const state = this._alarmState || "disarmed";
    const cd = this._alarmCountdown;  // F-7: was _armingCountdown, which is never set
    let cls = "disarmed", label = this._t("ui_arm_state_disarmed");
    if      (state === "armed_away")       { cls = "armed";    label = this._t("ui_arm_state_armed_away"); }
    else if (state === "armed_home")       { cls = "armed";    label = this._t("ui_arm_state_armed_home"); }
    else if (state === "armed_night")      { cls = "armed";    label = this._t("ui_arm_state_armed_night"); }
    else if (state === "armed_vacation")   { cls = "armed";    label = this._t("ui_arm_state_armed_vacation"); }
    else if (state === "armed_home_alone") { cls = "armed";    label = this._t("ui_arm_state_armed_home_alone"); }
    else if (state === "arming")         { cls = "arming";   label = cd > 0 ? this._t("ui_arming_countdown", { seconds: cd }) : this._t("ui_arm_state_arming"); }
    else if (state === "pending")        { cls = "pending";  label = cd > 0 ? this._t("ui_entry_countdown", { seconds: cd }) : this._t("ui_arm_state_pending"); }
    else if (state === "triggered") {
      cls = "triggered";
      const tb = this._alarmTriggeredBy;
      if (tb) {
        const tbName = this._hass?.states?.[tb]?.attributes?.friendly_name || tb.split('.').pop().replace(/_/g,' ');
        label = tbName.length > 22 ? tbName.slice(0,20) + '...' : tbName;
      } else {
        label = this._t("ui_arm_state_triggered");
      }
    }
    pill.className = "sm-header-pill " + cls;
    if (textEl) textEl.textContent = label;

    // Open sensors badge — shown when disarmed and sensors are open
    const badgeEl = this.shadowRoot?.getElementById("shell-open-badge");
    if (badgeEl) {
      const openCount = (this._alarmOpenSensors || []).length;
      if (state === "disarmed" && openCount > 0) {
        badgeEl.textContent = openCount + " open";
        badgeEl.style.display = "inline-flex";
      } else {
        badgeEl.style.display = "none";
      }
    }
  }
  set hass(hass) {
    this._hass = hass;
    if (!this._initialized) {
      this._initialized = true;
      this._loadData();
    }

    // Track alarm state directly from hass.states — fires immediately on state change
    // without waiting for the 5s health event interval.
    // NOTE: HA's AlarmControlPanelState enum has no 'armed_home_alone' entry —
    // the entity state is 'armed_custom_bypass' when Home Alone is active.
    // The true Secure Me mode is always in the 'secure_me_mode' attribute.
    const alarmEntity = Object.values(hass.states || {}).find(
      s => s.entity_id.startsWith('alarm_control_panel.')
    );
    if (alarmEntity) {
      // Resolve the true Secure Me state.
      // Priority 1: secure_me_mode attribute (set by alarm_control_panel.py — always the coordinator truth)
      // Priority 2: standard HA states (disarmed, arming, pending, triggered, armed_away/home/night/vacation)
      // Ignored:    armed_custom_bypass — HA's internal mapping for armed_home_alone; must never
      //             overwrite a valid state that was already set from the WS endpoint.
      const smMode = alarmEntity.attributes?.secure_me_mode;
      const haState = alarmEntity.state;
      const resolvedMode = smMode
        ? smMode
        : (haState === "armed_custom_bypass" ? this._alarmState : haState);
      if (resolvedMode !== this._alarmState) {
        this._alarmState = resolvedMode;
        this._alarmCountdown = parseInt(alarmEntity.attributes?.countdown || 0);
        this._alarmTriggeredBy = alarmEntity.attributes?.triggered_by || null;
        this._alarmOpenSensors = alarmEntity.attributes?.open_sensors || [];
        this._updateStatusPills();
        // Also queue a render so countdown/armed_by etc. refresh.
        // Skip naar flyout er aaben -- render river inspector-DOM ned.
        if (!this._fpFlyoutActive()) this._queueRender();
      }
    }

    // v2.2.0: Live floorplan refresh in all armed modes (away, home, night, vacation, home_alone).
    // Only re-render when (a) the Floorplan tab is open, (b) any armed mode is active,
    // (c) live-view toggle is enabled, and (d) at least one marker's sensor state actually
    // changed since last check. Without this gate every HA state update would trigger a full re-render.
    if (
      this._activeTab === "floorplan"
      && ["armed_away", "armed_home", "armed_night", "armed_vacation", "armed_home_alone"].includes(this._alarmState)
      && this._fpLiveViewEnabled !== false  // Toggle defaults to true when armed
      && this._floorplanLoaded
      && this._data.floorplan?.image_url
      && !this._fpFlyoutActive()
    ) {
      // Collect all sensor entity_ids from rooms AND openings
      const allRoomSensors = [];
      for (const room of Object.values(this._data.floorplan?.rooms || {})) {
        (room.sensors || []).forEach(eid => allRoomSensors.push(eid));
      }
      for (const op of (this._data.floorplan?.openings || [])) {
        if (op.entity_id) allRoomSensors.push(op.entity_id);
      }
      if (allRoomSensors.length > 0) {
        const prev = this._lastMarkerStates || {};
        const next = {};
        let changed = false;
        for (const eid of allRoomSensors) {
          const st = hass.states?.[eid];
          const v = st ? st.state : null;
          next[eid] = v;
          if (prev[eid] !== v) changed = true;
        }
        this._lastMarkerStates = next;
        if (changed) {
          // Targeted DOM patch instead of a full re-render -- see
          // _fpUpdateLiveState() for why this matters for smoothness.
          // Fall back to a full render if the canvas isn't mounted yet
          // (e.g. the very first update right after entering the tab).
          if (!this._fpUpdateLiveState()) this._queueRender();
        }
      }
    }
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (narrow) this.setAttribute("narrow", "");
    else this.removeAttribute("narrow");
  }

  set panel(panel) { this._panel = panel; }
  set route(route) { this._route = route; }

  disconnectedCallback() {
    // Guard: only call if it's actually a function (subscription may still be pending)
    if (typeof this._healthUpdateUnsubscribe === 'function') {
      this._healthUpdateUnsubscribe();
      this._healthUpdateUnsubscribe = null;
    } else {
      this._healthUpdateUnsubscribe = null;
    }
    this._healthSubscribePending = false;
    
    if (this._renderTimeout) {
      clearTimeout(this._renderTimeout);
      this._renderTimeout = null;
    }
  }

// === F2 FIX: Health Event Subscription (v0.5.0: await Promise to get unsubscribe fn) ===

  async _subscribeToHealthUpdates() {
    if (!this._hass || !this._hass.connection) {
      console.warn('[Secure Me] Cannot subscribe to health updates: no connection');
      return;
    }

    // Guard against race condition: async subscribe called multiple times
    // before the first await returns
    if (this._healthUpdateUnsubscribe || this._healthSubscribePending) {
      return;
    }
    this._healthSubscribePending = true;

    // subscribeEvents() returns a Promise<unsubscribe_fn>.
    // Must be awaited — storing the raw Promise causes "not a function" on disconnectedCallback.
    try {
      this._healthUpdateUnsubscribe = await this._hass.connection.subscribeEvents(
        (event) => {
          if (event.data && event.data.modules) {
            this._healthStatus = event.data.modules;
            this._healthScore = event.data.health_score || 100;
            this._lastHealthUpdate = event.data.timestamp;

            // PERF: Only queue a full re-render if Testing tab is active or
            // health status actually changed. Status pill is patched in-place separately.
            if (this._activeTab === 'testing' || this._shouldUpdateDisplay(event.data)) {
              this._queueRender();
            }

            // PERF: Update alarm state pill in-place without full re-render
            if (event.data.alarm_state && event.data.alarm_state !== this._alarmState) {
              this._alarmState = event.data.alarm_state;
              if (event.data.countdown != null) this._alarmCountdown = event.data.countdown;
              if (event.data.triggered_by != null) this._alarmTriggeredBy = event.data.triggered_by;
              if (event.data.open_sensors != null) this._alarmOpenSensors = event.data.open_sensors;
              this._updateStatusPills();
            }
          }
        },
        'secure_me_health_updated'
      );
      this._healthSubscribePending = false;
      console.log('[Secure Me] Subscribed to health updates');
    } catch (err) {
      console.warn('[Secure Me] Health subscription failed:', err);
      this._healthUpdateUnsubscribe = null;
      this._healthSubscribePending = false;
    }
  }

  _shouldUpdateDisplay(newHealthData) {
    if (!this._lastHealthUpdate) {
      return true;
    }
    
    const oldHealth = this._healthStatus || {};
    const newHealth = newHealthData.modules || {};
    
    for (const moduleId in newHealth) {
      const oldStatus = oldHealth[moduleId]?.status;
      const newStatus = newHealth[moduleId]?.status;
      
      if (oldStatus !== newStatus) {
        console.log(`[Secure Me F2] Module ${moduleId} status changed: ${oldStatus} -> ${newStatus}`);
        return true;
      }
    }
    
    const oldScore = this._healthScore || 100;
    const newScore = newHealthData.health_score || 100;
    
    if (Math.abs(oldScore - newScore) >= 5) {
      console.log(`[Secure Me F2] Health score changed significantly: ${oldScore} -> ${newScore}`);
      return true;
    }
    
    return false;
  }

  // === Web Socket Helpers ===

  // === Web Socket Helpers ===
  async _promptForPIN(message = this._t("ui_enter_pin")) {
    return new Promise((resolve) => {
      const pin = prompt(message, "");
      resolve(pin || null);
    });
  }

  _isRemoteConnection() {
    // Detect if the current connection is remote (via HA Cloud/Nabu Casa)
    // Returns true if connecting through cloud, false if local connection
    if (!this._hass) return false;
    
    // hass.connection.url contains the connection URL
    const url = this._hass.connection?.url || "";
    
    // Remote connections typically go through:
    // - wss://xxx.nabu.casa/api/websocket (Nabu Casa cloud)
    // - Other remote HA cloud URLs
    // Local connections are typically: ws://localhost:8123/api/websocket or similar
    
    // F-6: a LAN address is local. Unknown or cloud addresses fail closed (PIN required).
    if (!url) return true;
    let host = "";
    try { host = new URL(url).hostname; } catch (_) { return true; }
    if (host.endsWith("nabu.casa") || url.includes("cloud")) return true;
    if (host === "localhost" || host === "127.0.0.1" || host === "[::1]" || host.endsWith(".local")) return false;
    if (/^10\./.test(host) || /^192\.168\./.test(host) || /^172\.(1[6-9]|2\d|3[01])\./.test(host)) return false;
    return true;
  }

  async _callWS(type, data = {}) {
    if (!this._hass) return null;
    try {
      // Check if this is a remote arm/disarm request that needs PIN
    const armDisarmTypes = ['arm_away', 'arm_home', 'arm_night', 'arm_vacation', 'arm_home_alone', 'disarm'];
    if (armDisarmTypes.includes(type) && this._isRemoteConnection() && !data.pin) {
      const pin = await this._promptForPIN("PIN required for remote arm/disarm. Enter PIN:");
      if (!pin) {
        throw new Error("PIN required for remote arm/disarm");
      }
      data.pin = pin;
    }
    const result = await this._hass.callWS({ type: `${DOMAIN}/${type}`, ...data });
      // Connection succeeded — hide banner if it was visible
      if (!this._wsConnected) {
        this._wsConnected = true;
        const banner = this.shadowRoot?.getElementById("shell-ws-banner");
        if (banner) banner.style.display = "none";
      }
      return result;
    } catch (err) {
      // Handle invalid PIN errors specifically
      if (err?.code === "invalid_pin") {
        const errorMsg = err?.message || "Invalid PIN for remote arm/disarm";
        this._toast(errorMsg, "error");
        console.warn(`[Secure Me] PIN verification failed for ${type}:`, err);
        return null;
      }
      
      console.error(`Secure Me WS error (${type}):`, err);
      // Show reconnecting banner for connection-level errors (not app errors)
      const isConnErr = err?.code === "connection_lost" || err?.message?.includes("Connection");
      if (isConnErr && this._wsConnected) {
        this._wsConnected = false;
        const banner = this.shadowRoot?.getElementById("shell-ws-banner");
        if (banner) banner.style.display = "flex";
        // Auto-retry data load after 3s when connection is lost
        setTimeout(() => {
          if (!this._wsConnected) this._loadData();
        }, 3000);
      }
      return null;
    }
  }

  async _loadData() {
    // Invalidate all tab render caches on data reload
    this._sensorsRenderCache = null;
    this._zonesRenderCache   = null;
    this._automationsRenderCache = null;
    // Subscribe to health updates once — called from _loadData which only runs once
    this._subscribeToHealthUpdates();
    // PERF: Split into two phases.
    // Phase 1 — fast: 7 essential calls needed to render any tab immediately.
    // Phase 2 — lazy: health + test results are only needed on the Testing tab.
    const [sensors, zones, users, modules, notifications, automations, state, fakePresence, speakerProfiles, nfcTags, uiTexts] =
      await Promise.all([
        this._callWS("get_sensors"),
        this._callWS("get_zones"),
        this._callWS("get_users"),
        this._callWS("get_modules"),
        this._callWS("get_notifications"),
        this._callWS("get_automations"),
        this._callWS("get_alarm_state"),
        this._callWS("get_fake_presence"),
        this._callWS("get_speaker_profiles"),
        this._callWS("get_nfc_tags"),
        this._callWS("get_ui_texts"),
      ]);

    if (uiTexts) this._ui = uiTexts.texts || {};
    this._refreshShellTexts();

    if (sensors) this._data.sensors = sensors.sensors || [];
    if (zones) this._data.zones = zones.zones || {};
    if (users) this._data.users = users.users || {};
    if (modules) this._data.modules = modules.modules || {};
    if (notifications) {
      this._data.notifications = notifications.notifications || {};
      this._data.digestTime = notifications.low_battery_digest_time || "09:00";
    }
    if (automations) this._data.automations = automations.automations || {};
    if (state) {
      this._alarmState       = state.state       || "disarmed";
      this._alarmCountdown   = state.countdown   || 0;
      this._alarmTriggeredBy = state.triggered_by || null;
      this._alarmOpenSensors = state.open_sensors || [];
    }
    if (fakePresence) {
      this._data.fakePresence = fakePresence.active || false;
      this._data.homeAloneCameras = fakePresence.home_alone_cameras || [];
    }
    if (speakerProfiles) this._speakerProfiles = speakerProfiles.profiles || [];
    if (nfcTags) this._data.nfc_tags = nfcTags.nfc_tags || {};

    // Render immediately with essential data — no waiting for heavy tabs
    this._queueRender();

    // Phase 2 — lazy: fetch health + test results in background
    this._loadTestingData();
  }



  // === Event ===
  _setTab(tab) {
    this._activeTab = tab;
    // Lazy-load testing data on first visit if not yet fetched
    if (tab === "testing" && !this._data.health && !this._testingDataLoading) {
      this._testingDataLoading = true;
      this._loadTestingData().finally(() => { this._testingDataLoading = false; });
    }
    // v1.5.0: lazy-load floorplan on first visit
    if (tab === "floorplan" && !this._floorplanLoaded && !this._floorplanLoading) {
      this._floorplanLoading = true;
      this._loadFloorplan().finally(() => { this._floorplanLoading = false; });
    }
    // v1.5.0: lazy-load Special Features data on first visit
    if (tab === "special" && this._data.autoActions === null && !this._specialDataLoading) {
      this._specialDataLoading = true;
      this._loadSpecialData().finally(() => { this._specialDataLoading = false; });
    }
    this._render();
  }







  // === Shell Architecture (v0.9.0) ===
  // _buildShell() is called ONCE from connectedCallback.
  // It writes the static chrome (style, sidebar, nav, main placeholder) to shadowRoot.
  // _render() then patches ONLY main-content.innerHTML — no CSS reparse, no full DOM teardown.

  connectedCallback() {
    if (!this._shellBuilt) {
      this._buildShell();
      this._shellBuilt = true;
    }
  }

  _buildShell() {
    this.shadowRoot.innerHTML = `
      <style>${panelStyles}</style>

      <!-- TOP BAR — never scrolls -->
      <div class="panel-topbar">
        <div class="sm-header">
          <div class="sm-header-icon">${icon("shield")}</div>
          <div class="sm-header-text">
            <div class="sm-header-title">Secure Me</div>
            <div class="sm-header-sub">v${VERSION} by KingPainter</div>
          </div>
          <div class="sm-header-pill disarmed" id="shell-status-pill">
            <span class="pill-dot"></span>
            <span id="shell-status-text">${this._t("ui_arm_state_disarmed")}</span>
          </div>
          <div id="shell-open-badge" style="display:none;align-items:center;
               padding:4px 10px;border-radius:16px;font-size:11px;font-weight:600;
               background:var(--sm-warning-dim);color:var(--sm-warning);
               border:1px solid rgba(245,158,11,0.25);white-space:nowrap"></div>
        </div>
        <div class="sm-tabs" id="shell-nav-tabs">
          ${TABS.map(t => `
            <button class="sm-tab ${this._activeTab === t.key ? "active" : ""}"
                    data-tab="${t.key}">
              <span class="nav-icon">${icon(t.icon)}</span>
              <span class="tab-label">${this._t(t.label)}</span>
              ${t.badge ? `<span style="font-size:9px;padding:1px 5px;border-radius:4px;background:rgba(255,255,255,0.08);color:var(--sm-text-tertiary)">${t.badge}</span>` : ""}
            </button>
          `).join("")}
        </div>
      </div>

      <!-- WS RECONNECT BANNER — shown when connection is lost -->
      <div id="shell-ws-banner" style="display:none" class="sm-ws-banner">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
          <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
        </svg>
        Reconnecting to Home Assistant...
      </div>

      <!-- MAIN CONTENT — patched by _render() -->
      <div class="panel-scroll" id="shell-main"></div>

      <!-- DIALOG MOUNT POINT — managed by _render() -->
      <div id="shell-dialog-mount"></div>

      <!-- TOAST CONTAINER -->
      <div class="sm-toast-container" id="shell-toast"></div>
    `;

    this._attachShellListeners();
  }

  // Attach nav/drawer listeners once on the shell — these never need re-binding.
  _attachShellListeners() {
    const root = this.shadowRoot;
    // Topbar tab navigation
    root.querySelectorAll(".sm-tab[data-tab]").forEach(btn => {
      btn.addEventListener("click", () => this._setTab(btn.dataset.tab));
    });
  }

  // Update nav active state without full re-render
  _updateNavActive() {
    this.shadowRoot.querySelectorAll(".sm-tab[data-tab]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.tab === this._activeTab);
    });
  }

  // === Debounced render — coalesces rapid back-to-back updates into one paint ===
  // Uses a 50ms timeout so multiple state changes (e.g. hass update + health event)
  // only trigger a single _render() call instead of causing visual flicker.
  _queueRender() {
    if (this._renderTimeout) clearTimeout(this._renderTimeout);
    this._renderTimeout = setTimeout(() => {
      this._renderTimeout = null;
      this._render();
    }, 50);
  }

  _fpFlyoutActive() {
    return !!(this._fpActiveFlyout && this._fpActiveFlyout.style.display === "block");
  }

  // === Toast notifications (v1.4.3) ===
  // Show ephemeral status messages in the bottom-right toast container.
  // Types: 'success', 'error', 'warning', 'info'. Default: 'info'.
  // The shell (tab bar) is built once in _buildShell(), which can run before the UI
  // texts arrive. Re-apply the tab labels here once they are loaded.
  _refreshShellTexts() {
    this.shadowRoot?.querySelectorAll(".sm-tab").forEach((btn) => {
      const tab = TABS.find((t) => t.key === btn.dataset.tab);
      const label = btn.querySelector(".tab-label");
      if (tab && label) label.textContent = this._t(tab.label);
    });
  }

  // UI text in the active language (from get_ui_texts). Falls back to the key.
  _t(key, vars = {}) {
    let text = this._ui?.[key] ?? key;
    for (const [name, value] of Object.entries(vars)) text = text.replaceAll(`{${name}}`, String(value));
    return text;
  }

  _toast(message, type = "info") {
    const root = this.shadowRoot;
    if (!root) return;
    const container = root.getElementById("shell-toast");
    if (!container) return;

    const el = document.createElement("div");
    el.className = `sm-toast ${type}`;
    el.textContent = message;
    container.appendChild(el);

    // Auto-dismiss after 4 seconds with fade-out animation
    setTimeout(() => {
      el.classList.add("fading");
      setTimeout(() => el.remove(), 250);
    }, 4000);
  }

  // === Confirm dialog (v1.4.3) ===
  // Returns Promise<boolean>. Renders a styled overlay with OK/Cancel
  // buttons; resolves true on OK, false on Cancel or backdrop click.
  // Replaces window.confirm() which is blocking and unstyled.
  _confirm(message, title = this._t("ui_confirm")) {
    return new Promise((resolve) => {
      const root = this.shadowRoot;
      if (!root) { resolve(false); return; }

      const overlay = document.createElement("div");
      overlay.style.cssText =
        "position:fixed;inset:0;background:rgba(0,0,0,0.6);" +
        "z-index:25000;display:flex;align-items:center;justify-content:center;" +
        "animation:fadeIn 0.15s ease;";
      overlay.dataset.confirm = "1";

      const dialog = document.createElement("div");
      dialog.style.cssText =
        "background:var(--sm-card-bg, #1f1f23);border:1px solid var(--sm-border, #333);" +
        "border-radius:12px;padding:24px;max-width:420px;width:90%;" +
        "box-shadow:0 10px 40px rgba(0,0,0,0.5);";

      const titleEl = document.createElement("div");
      titleEl.style.cssText =
        "font-size:16px;font-weight:600;color:var(--sm-text);margin-bottom:8px;";
      titleEl.textContent = title;

      const msgEl = document.createElement("div");
      msgEl.style.cssText =
        "font-size:14px;color:var(--sm-text-dim, #aaa);margin-bottom:20px;line-height:1.5;";
      msgEl.textContent = message;

      const btnRow = document.createElement("div");
      btnRow.style.cssText = "display:flex;gap:8px;justify-content:flex-end;";

      const cancelBtn = document.createElement("button");
      cancelBtn.className = "sm-btn ghost";
      cancelBtn.textContent = this._t("ui_cancel");
      cancelBtn.style.cssText = "padding:8px 16px;";

      const okBtn = document.createElement("button");
      okBtn.className = "sm-btn primary";
      okBtn.textContent = "OK";
      okBtn.style.cssText = "padding:8px 16px;";

      // F-9: every exit path (button, overlay click, Escape) removes the key listener
      const cleanup = (result) => {
        document.removeEventListener("keydown", onKey);
        overlay.remove();
        resolve(result);
      };

      cancelBtn.addEventListener("click", () => cleanup(false));
      okBtn.addEventListener("click", () => cleanup(true));
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) cleanup(false);
      });
      // ESC = cancel. Enter is not bound here: focus starts on Annuller, so
      // Enter only activates the focused button (F-9).
      const onKey = (e) => {
        if (e.key === "Escape") cleanup(false);
      };
      document.addEventListener("keydown", onKey);

      btnRow.append(cancelBtn, okBtn);
      dialog.append(titleEl, msgEl, btnRow);
      overlay.appendChild(dialog);
      root.appendChild(overlay);
      cancelBtn.focus();
    });
  }

  // === Floorplan live-view toggle (v2.2.0) ===
  // Manages the show/hide toggle for live-view in all armed modes.
  // State persists in sessionStorage per session (cleared on page refresh).
  _restoreFpLiveViewToggle() {
    try {
      const stored = sessionStorage.getItem("secure_me_fp_live_view_enabled");
      return stored !== null ? stored === "true" : true; // Default to true if not set
    } catch (e) {
      return true; // Default to true if sessionStorage unavailable
    }
  }

  _saveFpLiveViewToggle(enabled) {
    try {
      sessionStorage.setItem("secure_me_fp_live_view_enabled", enabled ? "true" : "false");
    } catch (e) {
      // Silently fail if sessionStorage unavailable
    }
  }

  _toggleFpLiveView() {
    this._fpLiveViewEnabled = !this._fpLiveViewEnabled;
    this._saveFpLiveViewToggle(this._fpLiveViewEnabled);
    this._queueRender();
  }

  // === Render — patches main-content only ===
  _render() {
    // Guard: shell must exist before we can patch it
    if (!this._shellBuilt) {
      this._buildShell();
      this._shellBuilt = true;
    }

    const mainContent = this.shadowRoot.getElementById("shell-main");
    if (!mainContent) return;

    // Save scroll position
    const scrollTop = mainContent.scrollTop;

    // Patch tab content.
    // Skip rebuild hvis sensor-flyout er aaben -- det ville rive inspector ned.
    if (this._fpFlyoutActive()) return;
    mainContent.innerHTML = this._renderTab();

    // Update nav active classes (no DOM teardown)
    this._updateNavActive();

    // Update status pills in-place
    this._updateStatusPills();

    // Manage dialog: inject or remove from mount point.
    // IMPORTANT: Never rebuild an open dialog — it loses focus and causes blinking.
    // Only update the dialog mount if:
    //   1. A dialog needs to be shown that isn't currently shown, OR
    //   2. The dialog should be closed (no _showDialog)
    const dialogMount = this.shadowRoot.getElementById("shell-dialog-mount");
    if (dialogMount) {
      const currentlyShown = dialogMount.dataset.currentDialog || '';
      const wantDialog = this._showDialog || '';

      // Only rebuild if the dialog type changes or is being closed
      if (currentlyShown !== wantDialog) {
        const dialogHtml = MODULE_LIST_SPECS[wantDialog] ? this._renderModuleListDialog(wantDialog)
          : wantDialog === 'lights'  ? this._renderLightsDialog()
          : wantDialog === 'tts'          ? this._renderTTSDialog()
          : wantDialog === 'notification'  ? this._renderNotificationDialog()
          : wantDialog === 'notif-log'     ? this._renderNotificationLogDialog()
          : wantDialog === 'user'         ? this._renderUserDialog()
          : wantDialog === 'sched-test'   ? this._renderSchedDialog()
          : wantDialog === 'zone'         ? this._renderZoneDialog()
          : '';
        dialogMount.innerHTML = dialogHtml;
        dialogMount.dataset.currentDialog = wantDialog;
        // Attach dialog-specific listeners once, right after building the dialog.
        // These must NOT be in _attachTabListeners() to avoid accumulation.
        if (wantDialog) this._attachDialogListeners();
      }
    }

    this._bindEscapeOnce();
    this._attachTabListeners();

    // Restore scroll position
    requestAnimationFrame(() => {
      const m = this.shadowRoot.getElementById("shell-main");
      if (m && scrollTop > 0) m.scrollTop = scrollTop;
    });
  }

  _renderTab() {
    // Show skeleton cards on first load before data arrives
    if (!this._data.sensors || !this._data.zones) {
      return `
        <div style="padding:0 0 16px">
          <div class="section-header"><h3 class="section-title">${this._t("ui_loading")}</h3></div>
          ${[1,2,3].map(() => `
            <div class="sm-card" style="margin-bottom:10px;height:72px" class="sm-skeleton">
              <div class="sm-skeleton" style="height:72px;border-radius:8px"></div>
            </div>
          `).join("")}
        </div>
      `;
    }
    switch (this._activeTab) {
      case "sensors": return this._renderSensors();
      case "zones": return this._renderZones();
      case "users": return this._renderUsers();
      case "modules": return this._renderModules();
      case "floorplan": return this._renderFloorplan();
      case "automations": return this._renderAutomations();
      case "testing": return this._renderTesting();
      case "special": return this._renderSpecialFeatures();
      default: return "";
    }
  }

  // ===
  // TAB: SENSORS
  // ===

  // ===
  // TAB: ZONES
  // ===






  // ===
  // TAB: USERS
  // ===






  // === NFC TAGS ===




  // ===
  // TAB: MODULES
  // ===

  // ===
// ============================================================
// FLOORPLAN PATCH — erstat alt mellem linje 2102 og ~2665
// ============================================================

  // TAB: FLOORPLAN (v1.6.0 — room-based SVG editor)
  // ===
  // Three display modes:
  //   1. Empty      — no image -> show upload prompt
  //   2. View mode  — image uploaded, rooms drawn -> PNG only visible
  //   3. Edit mode  — draw rooms, assign sensors, rename
  //   4. Live mode  — Home Alone active -> rooms glow on sensor activity
  //
  // Room data shape (stored via save_floorplan_markers for backwards compat):
  //   rooms: {
  //     "room_1": {
  //       name: "Køkken",
  //       color: "#7c3aed",          // accent color for this room
  //       points: [[x_pct,y_pct],...], // polygon vertices, % of canvas
  //       sensors: ["binary_sensor.koekken_motion_occupancy"],
  //     }
  //   }

  async _loadFloorplan() {
    const fp = await this._callWS("get_floorplan");
    if (fp) {
      this._data.floorplan = {
        image_url: fp.image_url || null,
        width:     fp.width  || 0,
        height:    fp.height || 0,
        rooms:     fp.rooms  || fp.markers || {},  // backwards compat
        openings:  fp.openings || [],
        markers:   fp.markers || {},  // sensor pin positions for live-view
      };
    }
    // F-22: mark loaded only on success, so a failed load is retried on the next visit.
    if (fp) this._floorplanLoaded = true;
    this._render();
  }


  // ===
  // TAB: AUTOMATIONS & NOTIFICATIONS
  // ===

  // ===
  // ===
  // TAB: SPECIAL FEATURES
  // ===

  // ===
  // PLACEHOLDER TAB
  // ===
  // ===
  // TAB: TESTING
  // ===
















  // ===
  // ===
  // === Entity Loading ===

  // Load ALL entities for manual search fallback

  // F-1: one place for the double-submit guard. The flag is always cleared in
  // `finally`, so an error can no longer leave a save button locked.
  async _withSaving(flag, fn) {
    if (this[flag]) return;
    this[flag] = true;
    try {
      await fn();
    } finally {
      this[flag] = false;
    }
  }
  // Escape closes the topmost open dialog by clicking its own cancel/close
  // button, so each dialog keeps its own close logic. Bound once per element.
  // Skipped while a confirm dialog is open (it handles Escape itself).
  _bindEscapeOnce() {
    if (this._escBound) return;
    this._escBound = true;
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (this.shadowRoot?.querySelector("[data-confirm]")) return;
      const overlays = this.shadowRoot?.querySelectorAll(".config-dialog-overlay");
      const top = overlays && overlays[overlays.length - 1];
      if (!top) return;
      const closeBtn = top.querySelector("[data-action*='cancel'], [data-action*='close']");
      if (closeBtn) {
        closeBtn.click();
      } else {
        top.remove();
        this._showDialog = null;
      }
    });
  }
  _cancelDialog() {
    this._showDialog = null;
    this._tempConfig = null;
    this._schedTemp = null;
    this._render();
  }

  // === Generic list-module configuration (camera, lock, siren) ===










  // Binds every listener for the four list dialogs. Called once per dialog build.





  // === Lights Config Dialog ===







  // === TTS Config Dialog ===
  // ─── Notification Dialog ──────────────────────────────────────────────────









  // v1.4.3: Speaker profile methods







  // Custom message CRUD








  _attachDialogListeners() {
    this.shadowRoot?.querySelector('#sched-mode')?.addEventListener('change', (e) => this._onSchedModeChange(e.target.value));
    // Called ONCE per dialog build — never from _attachTabListeners.
    // Prevents listener accumulation on dialog elements.
    const dlg = this.shadowRoot.getElementById('shell-dialog-mount');
    if (!dlg) return;
    const root = dlg;  // moved handlers below were written against `root`

    const on = (sel, evt, fn) => dlg.querySelectorAll(sel).forEach(el => el.addEventListener(evt, fn));

    // Cancel / close
    on("[data-action='cancel-dialog'], [data-action='close-dialog'], [data-action='close-sched-dialog']",
      "click", () => this._cancelDialog());

    // Camera, lock and siren dialogs (F-8, F-38: one generic wiring)
    this._wireModuleListDialog(dlg);

    // Lights dialog (F-8: bound here, not in _attachTabListeners)
    on("[data-action='save-lights-config']", "click", () => this._saveLightsConfig());
    on("[data-action='quick-test-lights']", "click", () => this._quickTestLights());
    on("[data-action='remove-light']", "click", (e) => this._removeLightEntity(e.currentTarget.dataset.entity));
    on("[data-action='remove-steady-light']", "click", (e) => {
      const entity = e.currentTarget.dataset.entity;
      this._tempConfig.steady_entities = (this._tempConfig.steady_entities || []).filter(x => x !== entity);
      this._rebuildDialog();
    });
    on("select[data-lights-field]", "change", (e) =>
      this._updateLightsField(e.currentTarget.dataset.lightsField, e.currentTarget.value));
    on("input[type='number'][data-lights-field]", "change", (e) =>
      this._updateLightsField(e.currentTarget.dataset.lightsField, e.currentTarget.value));
    on("input[type='checkbox'][data-lights-field]", "change", (e) => {
      this._updateLightsField(e.currentTarget.dataset.lightsField, e.currentTarget.checked);
      this._render();
    });

    // TTS dialog
    on("[data-action='save-tts-config']",  "click", () => this._saveTTSConfig());
    on("[data-action='add-tts-message']",  "click", () => this._addTTSCustomMessage());
    on("select[data-tts-field], input[data-tts-field]", "change", (e) => {
      this._updateTTSField(e.currentTarget.dataset.ttsField, e.currentTarget.value);
    });
    const ttsCustomInput = dlg.querySelector('#tts-service-custom');
    if (ttsCustomInput) {
      ttsCustomInput.addEventListener("change", () => this._updateTTSCustomService(ttsCustomInput.value));
      ttsCustomInput.addEventListener("blur",   () => this._updateTTSCustomService(ttsCustomInput.value));
    }
    on("input[data-tts-msg-field], select[data-tts-msg-field]", "change", (e) => {
      this._updateTTSCustomMessage(e.currentTarget.dataset.ttsMsgId, e.currentTarget.dataset.ttsMsgField, e.currentTarget.value);
    });
    on("input[data-tts-msg-field]", "input", (e) => {
      this._updateTTSCustomMessage(e.currentTarget.dataset.ttsMsgId, e.currentTarget.dataset.ttsMsgField, e.currentTarget.value);
    });
    on("[data-tts-msg-remove]", "click", (e) => this._removeTTSCustomMessage(e.currentTarget.dataset.ttsMsgRemove));
    on("[data-tts-msg-toggle]", "click", (e) => {
      const id = e.currentTarget.dataset.ttsMsgToggle;
      const msg = this._tempConfig?.custom_messages?.find(m => m.id === id);
      if (msg) { msg.enabled = !msg.enabled; this._rebuildDialog(); }
    });
    on("[data-tts-test-msg]", "click", (e) => {
      const id = e.currentTarget.dataset.ttsTestMsg;
      const msg = this._tempConfig?.custom_messages?.find(m => m.id === id);
      if (msg) this._testTTSMessage(msg.message || '');
    });
    // v1.4.3: Speaker profile listeners
    const spAddSelect = dlg.querySelector('#sp-add-select');
    if (spAddSelect) {
      spAddSelect.addEventListener('change', (e) => {
        if (e.target.value) { this._addSpeakerProfile(e.target.value); e.target.value = ''; }
      });
    }
    on("[data-sp-remove]", "click", (e) => this._removeSpeakerProfile(e.currentTarget.dataset.spRemove));
    on("input[data-sp-field], select[data-sp-field]", "change", (e) => {
      this._updateSpeakerProfile(e.currentTarget.dataset.spEid, e.currentTarget.dataset.spField, e.currentTarget.value);
    });
    on("input[data-sp-field][type='range']", "input", (e) => {
      this._updateSpeakerProfile(e.currentTarget.dataset.spEid, e.currentTarget.dataset.spField, e.currentTarget.value);
    });
    on("input[data-sp-field][type='text']", "input", (e) => {
      this._updateSpeakerProfile(e.currentTarget.dataset.spEid, e.currentTarget.dataset.spField, e.currentTarget.value);
    });
    // Per-message speaker checkboxes
    on("input[data-msg-speaker-id]", "change", (e) => {
      this._updateCustomMessageSpeakers(
        e.currentTarget.dataset.msgSpeakerId,
        e.currentTarget.dataset.msgSpeakerEid,
        e.currentTarget.checked
      );
    });

    // Notification dialog
    on("[data-action='save-notification-dialog']", "click", () => this._saveNotificationDialog());

    const chPush = dlg.querySelector('#notif-ch-push');
    const chTTS  = dlg.querySelector('#notif-ch-tts');
    const svcGroup = dlg.querySelector('#notif-service-group');
    if (chPush) {
      chPush.addEventListener('change', () => {
        const channels = [];
        if (chPush.checked) channels.push('push');
        if (chTTS && chTTS.checked) channels.push('tts');
        if (this._tempConfig) this._tempConfig.channels = channels;
        if (svcGroup) svcGroup.style.display = chPush.checked ? '' : 'none';
      });
    }
    if (chTTS) {
      chTTS.addEventListener('change', () => {
        const channels = [];
        if (chPush && chPush.checked) channels.push('push');
        if (chTTS.checked) channels.push('tts');
        if (this._tempConfig) this._tempConfig.channels = channels;
        const spSection = dlg.querySelector('#notif-tts-speakers');
        if (spSection) spSection.style.display = chTTS.checked ? '' : 'none';
      });
    }
    dlg.querySelectorAll('.notif-tts-sp').forEach(cb => {
      cb.addEventListener('change', () => {
        const allCbs = [...dlg.querySelectorAll('.notif-tts-sp')];
        const checked = allCbs.filter(c => c.checked).map(c => c.dataset.spEid);
        // F-26: an empty list means "all speakers" to the backend, so the last
        // speaker cannot be unticked. Tick it back and say why.
        if (checked.length === 0) {
          cb.checked = true;
          this._toast(this._t("ui_pick_speaker"), "error");
          return;
        }
        if (this._tempConfig) {
          this._tempConfig.tts_speakers = checked.length === allCbs.length ? [] : checked;
        }
      });
    });
    ['notif-name','notif-trigger','notif-service','notif-message','notif-cooldown_seconds'].forEach(id => {
      const el = dlg.querySelector('#' + id);
      if (!el) return;
      const field = id.replace('notif-', '');
      el.addEventListener('input',  () => { if (this._tempConfig) this._tempConfig[field] = el.value; });
      el.addEventListener('change', () => { if (this._tempConfig) this._tempConfig[field] = el.value; });
    });

    // Scheduled test dialog
    on("[data-action='save-sched-test']", "click", () => this._saveSchedTest());

    // User dialog
    on("[data-action='save-user']", "click", () => this._saveUser());

    // Zone dialog
    on("[data-action='save-zone']", "click", () => this._saveZone());

    // Lights dialog: multi-select picker
    dlg.querySelectorAll('[data-lp-search]').forEach(inp => {
      const pickerId = inp.dataset.lpSearch;
      const list = dlg.querySelector(`[data-lp-list="${pickerId}"]`);
      if (!list) return;
      inp.addEventListener('input', () => {
        const q = inp.value.toLowerCase();
        list.querySelectorAll('[data-lp-row]').forEach(row => {
          row.style.display = row.textContent.toLowerCase().includes(q) ? '' : 'none';
        });
      });
    });
    dlg.querySelectorAll('[data-lp-add]').forEach(btn => {
      const pickerId = btn.dataset.lpAdd;
      const list = dlg.querySelector(`[data-lp-list="${pickerId}"]`);
      if (!list) return;
      btn.addEventListener('click', () => {
        const checked = [...list.querySelectorAll('[data-lp-cb]:checked')].map(cb => cb.dataset.entity);
        if (!checked.length) return;
        if (pickerId === 'flash') {
          checked.forEach(eid => { if (!this._tempConfig.entities.includes(eid)) this._tempConfig.entities.push(eid); });
        } else {
          checked.forEach(eid => {
            if (!(this._tempConfig.steady_entities || []).includes(eid))
              this._tempConfig.steady_entities = [...(this._tempConfig.steady_entities || []), eid];
          });
        }
        this._rebuildDialog();
      });
    });
  }

  // v1.5.4: Shared live-filter wiring for a domain-entity <select> next to a
  // search <input>. Previously duplicated near-identically between Lock and
  // Lock and siren module row editors (~15 lines each, drifted apart only in their
  // dataset attribute names and domain key) -- extracted here so a future fix
  // to the filter behaviour only needs to happen once.
  //
  // opts: {
  //   searchAttr: CSS attribute selector fragment, e.g. "data-lock-search"
  //   searchProp: matching dataset property name, e.g. "lockSearch"
  //   idAttr:     CSS attribute selector fragment for the row id on the
  //               target <select>, e.g. "data-lock-id"
  //   domain:     key into this._availableEntities, e.g. "lock"
  // }
  _wireEntitySearchFilter(root, opts) {
    root.querySelectorAll(`input[${opts.searchAttr}]`).forEach(inp => {
      inp.addEventListener("input", () => {
        const rowId = inp.dataset[opts.searchProp];
        this._entitySearch = this._entitySearch || {};
        this._entitySearch[`${opts.searchProp}:${rowId}`] = inp.value;
        const search = inp.value.toLowerCase();
        const allEntities = this._allEntities || [];
        const domainEntities = this._availableEntities[opts.domain] || [];
        const sel = root.querySelector(`select[${opts.idAttr}='${rowId}'][data-field='entity_id']`);
        if (!sel) return;
        const filtered = search.length > 1
          ? allEntities.filter(e => e.name.toLowerCase().includes(search) || e.entity_id.toLowerCase().includes(search)).slice(0, 25)
          : domainEntities;
        const currentVal = sel.value;
        sel.innerHTML = `<option value="">${this._t("ui_select_entity")}</option>` +
          filtered.map(e => `<option value="${e.entity_id}" ${e.entity_id === currentVal ? 'selected' : ''}>${esc(e.name)} (${e.entity_id})</option>`).join('') +
          (!filtered.find(e => e.entity_id === currentVal) && currentVal ? `<option value="${esc(currentVal)}" selected>${esc(currentVal)}</option>` : '');
      });
    });
  }

  _attachTabListeners() {
    
    // v1.5.0: Floorplan tab listeners (canvas, upload, drag, picker)
    if (this._activeTab === "floorplan") {
      this._attachFloorplanListeners();
    }

    // Module expansion handlers
    this.shadowRoot.querySelectorAll("[data-module-expand]").forEach(header => {
      header.addEventListener("click", (e) => {
        const moduleKey = header.dataset.moduleExpand;
        const mod = this._data.modules[moduleKey] || {};
        if (!mod.enabled) return;
        // Call the proper init function for each module
        const openers = {
          camera:  () => this._openModuleListConfig("camera"),
          lock:    () => this._openModuleListConfig("lock"),
          lights:  () => this._openLightsConfig(),
          siren:   () => this._openModuleListConfig("siren"),
          tts:     () => this._openTTSConfig(),
        };
        if (openers[moduleKey]) openers[moduleKey]();
      });
    });
    
    const root = this.shadowRoot;

    // Sensor checkboxes
    root.querySelectorAll("[data-sensor]").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        this._toggleSensor(btn.dataset.sensor);
      });
    });

    // Zone toggles
    root.querySelectorAll("[data-zone-toggle]").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = btn.dataset.zoneToggle;
        const zone = this._data.zones[id];
        if (zone) {
          zone.enabled = !zone.enabled;
          // F-23: roll back the optimistic toggle when the save failed.
          this._callWS("save_zone", { zone_id: id, config: zone }).then(ok => {
            if (ok === null) { zone.enabled = !zone.enabled; this._render(); }
          });
          this._render();
        }
      });
    });

    // Module toggles & expand
    root.querySelectorAll("[data-module-toggle]").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        this._toggleModule(btn.dataset.moduleToggle);
      });
    });
    root.querySelectorAll("[data-module-expand]").forEach(el => {
      el.addEventListener("click", () => {
        const key = el.dataset.moduleExpand;
        // Fix F3/F4: Allow opening config even if module is disabled
        this._expandModule(key);
      });
    });

    // Notification/automation toggles
    root.querySelectorAll("[data-edit-notif]").forEach(btn => {
      btn.addEventListener("click", () => this._openNotificationDialog(btn.dataset.editNotif));
    });

    root.querySelectorAll("[data-delete-notif]").forEach(btn => {
      btn.addEventListener("click", () => this._deleteNotification(btn.dataset.deleteNotif));
    });

    // Test buttons
    root.querySelectorAll("[data-test-notif]").forEach(btn => {
      btn.addEventListener("click", () => this._testNotification(btn.dataset.testNotif));
    });
    root.querySelectorAll("[data-test-auto]").forEach(btn => {
      btn.addEventListener("click", () => this._testAutomation(btn.dataset.testAuto));
    });

    // Run test buttons (testing tab)
    root.querySelectorAll("[data-run-test]").forEach(btn => {
      btn.addEventListener("click", () => this._runTest(btn.dataset.runTest));
    });

    // Scheduled test listeners
    root.querySelectorAll("[data-action='add-sched-test']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._schedTemp = {
          name: '', test_type: 'quick', enabled: true, notify_on_fail: true,
          schedule: { mode: 'weekly', weekday: 6, hour: 8, minute: 0 },
        };
        this._showDialog = 'sched-test';
        this._render();
      });
    });

    root.querySelectorAll("[data-edit-sched]").forEach(btn => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.editSched;
        const existing = this._data.scheduledTests[id] || {};
        this._schedTemp = { ...existing, _id: id };
        this._showDialog = 'sched-test';
        this._render();
      });
    });

    root.querySelectorAll("[data-delete-sched]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.deleteSched;
        const name = this._data.scheduledTests[id]?.name || this._t("ui_this_schedule");
        if (!await this._confirm(this._t("ui_remove_named", { name }), this._t("ui_delete_schedule"))) return;
        await this._callWS('delete_scheduled_test', { test_id: id });
        await this._loadTestingData();
        this._render();
        this._toast(this._t("ui_schedule_removed"), 'success');
      });
    });

    root.querySelectorAll("[data-run-sched]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.runSched;
        const name = this._data.scheduledTests[id]?.name || 'test';
        this._toast(this._t("ui_running_named", { name }), 'info');
        const result = await this._callWS('run_scheduled_test_now', { test_id: id });
        await this._loadTestingData();
        this._render();
        const overall = result?.result?.overall || 'unknown';
        this._toast(this._t("ui_finished_named", { name, result: overall.toUpperCase() }), overall === 'pass' ? 'success' : 'error');
      });
    });



    root.querySelectorAll("[data-action='toggle-test-desc']").forEach(el => {
      el.addEventListener("click", () => {
        this._testDescExpanded = !this._testDescExpanded;
        this._render();
      });
    });

    // Collapsible sections
    root.querySelectorAll("[data-action='toggle-sensor-status-hidden']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._sensorStatusExpanded = !this._sensorStatusExpanded;
        this._render();
      });
    });

    root.querySelectorAll("[data-action='toggle-test-history']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._testHistoryExpanded = !this._testHistoryExpanded;
        this._render();
      });
    });

    root.querySelectorAll("[data-action='toggle-battery-ok']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._batteryOkExpanded = !this._batteryOkExpanded;
        this._render();
      });
    });
    root.querySelectorAll("[data-action='toggle-sensors-inactive']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._sensorsInactiveExpanded = !this._sensorsInactiveExpanded;
        this._render();
      });
    });

    // Allow Open toggle
    root.querySelectorAll("[data-allow-open]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const eid = btn.dataset.allowOpen;
        const s = this._data.sensors.find(s => s.entity_id === eid);
        if (!s) return;
        s.allow_open = !s.allow_open;
        // Gem alle aktiverede sensorer med allow_open state
        const bulk = {};
        for (const sensor of this._data.sensors) {
          if (sensor.enabled) {
            bulk[sensor.entity_id] = {
              enabled: true,
              sensor_type: sensor.sensor_type,
              entry_delay: sensor.entry_delay !== undefined ? sensor.entry_delay : null,
              auto_bypass: !!sensor.auto_bypass,
              auto_bypass_modes: Array.isArray(sensor.auto_bypass_modes) ? sensor.auto_bypass_modes : [],
              arm_on_close: !!sensor.arm_on_close,
              allow_open: !!sensor.allow_open,
            };
          }
        }
        await this._callWS("save_sensors", { sensors: bulk });
        this._render();
      });
    });

    // Environmental sensors section toggle
    root.querySelectorAll("[data-action='toggle-env-sensors']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._envExpanded = !this._envExpanded;
        this._render();
      });
    });

    // Hidden sensors section toggle
    root.querySelectorAll("[data-action='toggle-hidden-sensors']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._hiddenSensorsExpanded = !this._hiddenSensorsExpanded;
        this._render();
      });
    });

    // Hide sensor (mark as excluded)
    root.querySelectorAll("[data-hide-sensor]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const entityId = btn.dataset.hideSensor;
        if (!await this._confirm(
          this._t("ui_hide_sensor_text"),
          this._t("ui_hide_sensor_title")
        )) return;
        await this._callWS('hide_sensor', { entity_id: entityId, hidden: true });
        this._toast(this._t("ui_sensor_hidden"), 'success');
        await this._loadData();
      });
    });

    // Unmark environmental sensor (remove mis-classification)
    root.querySelectorAll("[data-unmark-env]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const entityId = btn.dataset.unmarkEnv;
        if (!await this._confirm(
          this._t("ui_remove_env_text"),
          this._t("ui_remove_env_title")
        )) return;
        await this._callWS('unmark_environmental', { entity_id: entityId });
        this._toast(this._t("ui_env_removed"), 'success');
        await this._loadData();
      });
    });


    // Special Features: Auto Actions toggle buttons
    root.querySelectorAll("[data-aa-toggle]").forEach(btn => {
      btn.addEventListener("click", () => {
        const field = btn.dataset.aaToggle;
        if (!this._data.autoActions) this._data.autoActions = {};
        this._data.autoActions[field] = !this._data.autoActions[field];
        this._render();
      });
    });

    // Special Features: Auto Actions range sliders (live update label)
    root.querySelectorAll("[data-aa-range]").forEach(inp => {
      inp.addEventListener("input", () => {
        const field = inp.dataset.aaRange;
        if (!this._data.autoActions) this._data.autoActions = {};
        const value = parseInt(inp.value);
        this._data.autoActions[field] = value;
        // Update only the value text: a full re-render would replace the slider mid-drag.
        const shown = root.querySelector(`[data-aa-value="${field}"]`);
        if (shown) shown.textContent = value >= 60 ? `${Math.round(value / 60)} min` : `${value}s`;
      });
    });

    // Special Features: Save Auto Actions
    root.querySelectorAll("[data-action='save-auto-actions']").forEach(btn => {
      btn.addEventListener("click", async () => {
        const result = await this._callWS('save_auto_actions', { config: this._data.autoActions || {} });
        if (result && result.success) {
          this._toast(this._t("ui_auto_actions_saved"), 'success');
        } else {
          this._toast(this._t("ui_could_not_save"), 'error');
        }
      });
    });

    // Notifications: time of the daily low-battery digest
    root.querySelectorAll("[data-action='save-digest-time']").forEach(btn => {
      btn.addEventListener("click", async () => {
        const input = root.querySelector("#digest-time");
        const value = input ? input.value : "";
        const result = await this._callWS("save_low_battery_digest_time", { time: value });
        if (result && result.success) {
          this._data.digestTime = value;
          this._toast(this._t("ui_digest_time_saved"), "success");
          this._render();
        } else {
          this._toast(this._t("ui_could_not_save_time"), "error");
        }
      });
    });

    // Special Features: Fake Presence v2 toggle buttons
    root.querySelectorAll("[data-fp-toggle]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const field = btn.dataset.fpToggle;
        if (!this._data.fakePresenceV2) this._data.fakePresenceV2 = {};
        const next = !this._data.fakePresenceV2[field];
        this._data.fakePresenceV2[field] = next;
        // Toggle the clicked element directly so the CSS slide animation
        // plays. A full _render() destroys/recreates this button via
        // innerHTML, which would skip the transition entirely, so the
        // reconciling render is deferred until the animation has time to run.
        btn.classList.toggle('on', next);
        if (field === 'active') {
          const [result] = await Promise.all([
            this._callWS('save_fake_presence_v2', { config: this._data.fakePresenceV2 }),
            new Promise(r => setTimeout(r, 220)),
          ]);
          if (result && result.success) {
            // Keep legacy fakePresence bool in sync for Sensors tab badge
            this._data.fakePresence = this._data.fakePresenceV2.active || false;
          } else {
            this._toast(this._t("ui_could_not_update_fp"), 'error');
            // Revert
            this._data.fakePresenceV2[field] = !next;
          }
          this._render();
        } else {
          setTimeout(() => this._render(), 220);
        }
      });
    });

    // Special Features: Save Fake Presence v2
    root.querySelectorAll("[data-action='save-fake-presence-v2']").forEach(btn => {
      btn.addEventListener("click", async () => {
        const result = await this._callWS('save_fake_presence_v2', { config: this._data.fakePresenceV2 || {} });
        if (result && result.success) {
          this._data.fakePresence = (this._data.fakePresenceV2 || {}).active || false;
          this._toast(this._t("ui_fp_saved"), 'success');
        } else {
          this._toast(this._t("ui_could_not_save"), 'error');
        }
      });
    });

    // Zone actions
    root.querySelectorAll("[data-action='add-zone']").forEach(btn => {
      btn.addEventListener("click", () => {
        this._tempConfig = { type: 'entry', arm_modes: ['away'], sensors: [], home_alone_sensor_config: {} };
        this._showDialog = 'zone';
        // Pre-load cameras and media_players for Home Alone config dropdowns
        if (!this._availableEntities.camera) this._loadEntitiesByDomain('camera');
        if (!this._availableEntities.media_player) this._loadEntitiesByDomain('media_player');
        this._render();
      });
    });
    root.querySelectorAll("[data-edit-zone]").forEach(btn => {
      btn.addEventListener("click", () => this._editZone(btn.dataset.editZone));
    });
    root.querySelectorAll("[data-delete-zone]").forEach(btn => {
      btn.addEventListener("click", () => this._deleteZone(btn.dataset.deleteZone));
    });

    // User actions
    root.querySelectorAll("[data-action='add-user']").forEach(btn => {
      btn.addEventListener("click", async () => {
        this._tempConfig = {
          admin: false,
          notification_settings: {
            notify_service: '',
            receive_critical: true,
            receive_alerts: true,
            receive_own_actions: true,
            tts_quiet_start: null,
            tts_quiet_end: null,
          }
        };
        this._showDialog = 'user';
        if (!this._availablePersons) {
          try {
            const result = await this._callWS('get_persons');
            this._availablePersons = result?.persons || [];
          } catch(e) { this._availablePersons = []; }
        }
        await this._loadHaUsers();
        await this._loadNotifyServices();
        this._render();
      });
    });
    root.querySelectorAll("[data-edit-user]").forEach(btn => {
      btn.addEventListener("click", async () => {
        const userId = btn.dataset.editUser;
        const existing = this._data.users[userId] || {};
        this._tempConfig = {
          _userId: userId,
          name: existing.name || '',
          admin: existing.admin || false,
          person_entity: existing.person_entity || null,
          ha_user_id: existing.ha_user_id || null,
          notification_settings: {
            notify_service:      existing.notify_service      ?? '',
            receive_critical:    existing.receive_critical    !== false,
            receive_alerts:      existing.receive_alerts      !== false,
            receive_own_actions: existing.receive_own_actions !== false,
            tts_quiet_start:     existing.tts_quiet_start     ?? '',
            tts_quiet_end:       existing.tts_quiet_end       ?? '',
          },
          nfc_tags: {},  // Will be loaded from store
        };
        this._showDialog = 'user';
        if (!this._availablePersons) {
          try {
            const result = await this._callWS('get_persons');
            this._availablePersons = result?.persons || [];
          } catch(e) { this._availablePersons = []; }
        }
        await this._loadHaUsers();
        await this._loadNotifyServices();
        this._render();
      });
    });
    root.querySelectorAll("[data-delete-user]").forEach(btn => {
      btn.addEventListener("click", () => this._deleteUser(btn.dataset.deleteUser));
    });

    // NFC tag registration
    const btnRegisterNFC = root.querySelector("#btn-register-nfc-tag");
    if (btnRegisterNFC) {
      btnRegisterNFC.addEventListener("click", () => {
        this._showNFCRegisterDialog(this._tempConfig._userId);
      });
    }


    // Import NFC tags from Home Assistant
    const btnImportNFC = root.querySelector("[data-action='import-nfc']");
    if (btnImportNFC) {
      btnImportNFC.addEventListener("click", () => {
        this._importNFCTags();
      });
    }
    // Populate NFC tags list for current user
    const nfcList = root.querySelector("#nfc-tags-list");
    if (nfcList && this._data.nfc_tags) {
      const userId = this._tempConfig._userId;
      const userTags = userId ? Object.entries(this._data.nfc_tags).filter(([_, cfg]) => cfg.user_id === userId) : [];
      
      if (userTags.length === 0) {
        nfcList.innerHTML = `<div style="color:var(--sm-text-tertiary);font-size:12px;padding:8px">${this._t("ui_no_nfc_tags")}</div>`;
      } else {
        nfcList.innerHTML = userTags.map(([tagId, cfg]) => `
          <div class="nfc-tag" style="padding:10px;display:flex;justify-content:space-between;align-items:center">
            <div>
              <div style="font-weight:500;color:var(--sm-text)">${esc(cfg.name || tagId)}</div>
              <div style="font-size:11px;color:var(--sm-text-tertiary);font-family:'DM Mono';margin-top:4px">${esc(tagId)}</div>
              <div style="font-size:11px;color:var(--sm-accent);margin-top:2px">${cfg.action === 'disarm' ? 'Disarm' : 'Arm Away'}</div>
            </div>
            <button class="sm-btn small danger" data-delete-nfc-tag="${esc(tagId)}" style="padding:6px 10px;font-size:12px">${this._t("ui_delete")}</button>
          </div>
        `).join('');
        
        // Add delete handlers
        nfcList.querySelectorAll("[data-delete-nfc-tag]").forEach(btn => {
          btn.addEventListener("click", () => {
            this._deleteNFCTag(userId, btn.dataset.deleteNfcTag);
          });
        });
      }
    }

    root.querySelectorAll("[data-action='add-notification']").forEach(btn => {
      btn.addEventListener("click", () => this._openNotificationDialog());
    });
    root.querySelectorAll("[data-action='open-notif-log']").forEach(btn => {
      btn.addEventListener("click", () => this._openNotificationLog());
    });
    // Open buttons for the list dialogs (camera, lock, siren)
    for (const [key, spec] of Object.entries(MODULE_LIST_SPECS)) {
      root.querySelectorAll(`[data-action='${spec.openAction}']`).forEach((b) =>
        b.addEventListener("click", () => this._openModuleListConfig(key)));
    }

    // === Lights Module Handlers ===
    root.querySelectorAll("[data-action='open-lights-config']").forEach(b => b.addEventListener("click", () => this._openLightsConfig()));

    // === TTS Module Handlers (tab-level only — dialog listeners in _attachDialogListeners) ===
    root.querySelectorAll("[data-action='open-tts-config']").forEach(b => b.addEventListener("click", () => this._openTTSConfig()));

    // Segment control
    root.querySelectorAll("[data-auto-section]").forEach(btn => {
      btn.addEventListener("click", () => this._setAutoSection(btn.dataset.autoSection));
    });
  }
}

// === Compose mixins onto the core class ===
// Pilot (2026-08-29): FloorplanMixin is the first slice extracted from the
// monolithic class as an ES module -- see secure-me-panel-floorplan.js.
class SecureMePanel extends TestingMixin(AutomationsMixin(TTSMixin(NotificationsMixin(LightsMixin(ModulesMixin(UsersMixin(ZonesMixin(SensorsMixin(FloorplanMixin(SecureMePanelCore)))))))))) {}

// === Register Custom Element ===
// Guard prevents "name already used" error when HA re-executes JS on panel re-entry
if (!customElements.get("secure-me-panel")) {
  customElements.define("secure-me-panel", SecureMePanel);
}