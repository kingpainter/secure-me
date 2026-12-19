/**
 * Secure Me panel - automations tab, special features and arm history (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const AutomationsMixin = (base) => class extends base {
  async _loadSpecialData() {
    const [autoActions, fakePresenceV2] = await Promise.all([
      this._callWS("get_auto_actions"),
      this._callWS("get_fake_presence_v2"),
    ]);
    if (autoActions) this._data.autoActions = autoActions.config || {};
    if (fakePresenceV2) this._data.fakePresenceV2 = fakePresenceV2.config || {};
    if (this._activeTab === "special") this._queueRender();
  }

  async _testNotification(notifId) {
    const result = await this._callWS("test_notification", { notification_id: notifId });
    if (result && result.success) {
      this._toast(this._t("ui_test_notification_sent"), "success");
    } else {
      this._toast(this._t("ui_could_not_send", { error: result?.error || this._t("ui_unknown_error") }), "error");
    }
  }

  async _testAutomation(autoId) {
    const result = await this._callWS("test_automation", { automation_id: autoId });
    if (result && result.success) {
      this._toast(this._t("ui_test_automation_done"), "success");
    } else {
      this._toast(this._t("ui_could_not_run", { error: result?.error || this._t("ui_unknown_error") }), "error");
    }
  }

  _setAutoSection(section) { this._autoSection = section; this._render(); }

  _renderAutomations() {
    const aCacheKey = JSON.stringify({
      n: this._data.notifications, dt: this._data.digestTime, a: this._data.automations, sec: this._autoSection
    });
    if (this._automationsRenderKey === aCacheKey && this._automationsRenderCache) return this._automationsRenderCache;
    const section = this._autoSection;
    const notifications = this._data.notifications || {};
    const automations = this._data.automations || {};

    const digestTime = this._data.digestTime || "09:00";
    const digestRow = `
      <div class="sm-card" title="${this._t("ui_digest_hint")}"
           style="padding:12px 14px;display:flex;align-items:center;gap:10px;margin-bottom:12px">
        <div style="flex:1;font-size:13px">${this._t("ui_digest_label")}</div>
        <input type="time" id="digest-time" value="${digestTime}" style="font-size:13px">
        <button class="sm-btn primary sm" data-action="save-digest-time">${this._t("ui_save")}</button>
      </div>
    `;
    const __ahtml = `
      <div class="segment-control">
        <button class="segment-btn ${section === "notifications" ? "active" : ""}"
                data-auto-section="notifications">${this._t("ui_tab_notifications")}</button>
        <button class="segment-btn ${section === "automations" ? "active" : ""}"
                data-auto-section="automations">${this._t("ui_automations")}</button>
      </div>

      ${section === "notifications" ? `
        ${digestRow}
        ` + (() => {
          const SYSTEM_TRIGGERS = ['armed','disarmed','triggered','arming','pending','low_battery','smoke','water_leak'];
          const systemNotifs = Object.entries(notifications).filter(([,n]) => SYSTEM_TRIGGERS.includes(n.trigger));
          const customNotifs = Object.entries(notifications).filter(([,n]) => !SYSTEM_TRIGGERS.includes(n.trigger));

          const notifCardInner = (id, n, buttons) => `
            <div class="sm-card" style="padding:12px 14px;display:flex;align-items:center;gap:8px">
              <div style="flex:1;min-width:0">
                <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.name || this._t("ui_notification"))}</div>
                <div style="display:flex;gap:4px;margin-top:3px;flex-wrap:wrap">
                  ${(n.channels||['push']).includes('push') ? '<span class="badge" style="background:var(--sm-blue-dim);color:var(--sm-blue);font-size:10px;padding:1px 5px">Push</span>' : ''}
                  ${(n.channels||[]).includes('tts') ? '<span class="badge" style="background:var(--sm-purple-dim);color:var(--sm-purple);font-size:10px;padding:1px 5px">TTS</span>' : ''}
                  <span class="badge entry" style="font-size:10px;padding:1px 5px">${n.trigger || ''}</span>
                </div>
              </div>
              <div style="display:flex;gap:3px;flex-shrink:0">${buttons}</div>
            </div>`;

          const systemNotifCard = ([id, n]) => notifCardInner(id, n,
            `<button class="sm-btn default sm" data-test-notif="${id}" title="Test" style="padding:3px 7px">${icon('play')}</button>`);

          const customNotifCard = ([id, n]) => notifCardInner(id, n,
            `<button class="sm-btn default sm" data-test-notif="${id}" title="Test" style="padding:3px 7px">${icon('play')}</button>
             <button class="sm-btn ghost sm" data-edit-notif="${id}" title="${this._t("ui_edit")}" style="padding:3px 7px">${icon('edit')}</button>
             <button class="sm-btn ghost sm" data-delete-notif="${id}" title="${this._t("ui_delete")}" style="padding:3px 7px">${icon('trash')}</button>`);

          return `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <div>
              <h3 class="section-title" style="margin:0">${this._t("ui_system_notifications")}</h3>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">${this._t("ui_system_notifications_hint")}</div>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:16px">
            ${systemNotifs.map(systemNotifCard).join('') || `<div style="grid-column:1/-1;text-align:center;color:var(--sm-text-tertiary);font-size:12px;padding:12px">${this._t("ui_no_system_notifications")}</div>`}
          </div>

          <div style="border-top:1px solid var(--sm-border);margin:16px 0 12px"></div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <div>
              <h3 class="section-title" style="margin:0">${this._t("ui_custom_notifications")}</h3>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">${this._t("ui_custom_notifications_hint")}</div>
            </div>
            <div style="display:flex;gap:8px">
              <button class="sm-btn sm" data-action="open-notif-log">Log</button>
              <button class="sm-btn primary sm" data-action="add-notification">${icon('plus')} ${this._t("ui_add")}</button>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px">
            ${customNotifs.map(customNotifCard).join('') || `<div style="grid-column:1/-1;text-align:center;color:var(--sm-text-tertiary);font-size:12px;padding:12px">${this._t("ui_no_custom_notifications")}</div>`}
          </div>`;
        })() + `
      ` : `
        <div class="section-header">
          <h3 class="section-title">${this._t("ui_automations")}</h3>
        </div>
        ${Object.entries(automations).map(([id, a]) => `
          <div class="sm-card" style="padding:16px;opacity:${a.enabled ? 1 : 0.5}">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <div>
                <div style="font-size:14px;font-weight:600">${esc(a.name || this._t("ui_automation"))}</div>
                <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:4px">
                  ${this._t("ui_trigger")} <span class="badge entry">${a.trigger || "?"}</span>
                </div>
              </div>
              <button class="sm-toggle ${a.enabled ? "on" : ""}"
                      data-auto-toggle="${id}">
                <div class="dot"></div>
              </button>
            </div>
            <div class="notif-actions">
              <button class="sm-btn default sm" data-test-auto="${id}">
                ${icon("play")} Test
              </button>
              <button class="sm-btn ghost sm" data-delete-auto="${id}">
                ${icon("trash")}
              </button>
            </div>
          </div>
        `).join("") || `<div class="sm-card" style="text-align:center;color:var(--sm-text-secondary)">${this._t("ui_no_automations")}</div>`}

      `}
    `;
    this._automationsRenderKey   = aCacheKey;
    this._automationsRenderCache = __ahtml;
    return __ahtml;
  }

  _renderSpecialFeatures() {
    if (this._data.autoActions === null) {
      return `<div style="padding:40px;text-align:center;color:var(--sm-text-secondary);font-size:13px">${this._t("ui_loading")}</div>`;
    }

    const aa = this._data.autoActions || {};
    const fp = this._data.fakePresenceV2 || {};

    const fpActive       = fp.active        || false;
    const fpBlockAlarm   = fp.block_alarm   !== undefined ? fp.block_alarm   : true;
    const fpBlockLocks   = fp.block_locks   !== undefined ? fp.block_locks   : false;
    const fpBlockCameras = fp.block_cameras !== undefined ? fp.block_cameras : false;

    const aaLockEnabled   = aa.auto_lock_enabled   !== undefined ? aa.auto_lock_enabled   : true;
    const aaLockDelay     = aa.auto_lock_delay      !== undefined ? aa.auto_lock_delay      : 120;
    const aaAlarmEnabled  = aa.auto_alarm_enabled  !== undefined ? aa.auto_alarm_enabled  : true;
    const aaAlarmDelay    = aa.auto_alarm_delay     !== undefined ? aa.auto_alarm_delay     : 300;
    const aaCamEnabled    = aa.auto_camera_enabled !== undefined ? aa.auto_camera_enabled : true;
    const aaCamDelay      = aa.auto_camera_delay   !== undefined ? aa.auto_camera_delay   : 0;
    const aaArrivalDelay  = aa.arrival_confirmation_delay !== undefined ? aa.arrival_confirmation_delay : 60;
    const aaNotifyAll     = aa.notify_all_users || false;
    const aaRecheckOnDisarm = aa.recheck_on_disarm || false;
    const aaRecheckDelay   = aa.recheck_delay !== undefined ? aa.recheck_delay : 30;
    const aaRecheckMinAway = aa.recheck_min_away_duration !== undefined ? aa.recheck_min_away_duration : 300;
    const aaRecheckIncLock   = aa.recheck_include_lock   !== undefined ? aa.recheck_include_lock   : true;
    const aaRecheckIncAlarm  = aa.recheck_include_alarm  !== undefined ? aa.recheck_include_alarm  : true;
    const aaRecheckIncCamera = aa.recheck_include_camera !== undefined ? aa.recheck_include_camera : true;
    const aaStaleTimeout = aa.stale_tracker_timeout !== undefined ? aa.stale_tracker_timeout : 1800;

    const delayLabel = (s) => s >= 60 ? `${Math.round(s/60)} min` : `${s}s`;
    const groupLabel = (text) => `
      <div style="font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;color:var(--sm-text-tertiary);margin:4px 2px 8px">${text}</div>`;
    const tip = (text) => `title="${esc(text)}"`;

    return `
      <div class="section-header">
        <h2>${this._t("ui_special_features")}</h2>
        <p>${this._t("ui_special_features_hint")}</p>
      </div>

      <!-- AUTO ACTIONS -->
      <div class="sm-card" style="padding:20px;margin-bottom:16px">
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px" ${tip(this._t("ui_auto_actions_tip"))}>
          <div style="width:38px;height:38px;border-radius:10px;background:var(--sm-accent-dim);
                      display:flex;align-items:center;justify-content:center;flex-shrink:0">
            ${icon("shield")}
          </div>
          <div style="flex:1">
            <div style="font-size:15px;font-weight:600">${this._t("ui_auto_actions")}</div>
            <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:2px">
              ${this._t("ui_auto_actions_sub")}
            </div>
          </div>
        </div>

        ${groupLabel(this._t("ui_group_all_away"))}

        <!-- LOCKS -->
        <div ${tip(this._t("ui_lock_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaLockEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("lock")}
              <span style="font-size:13px;font-weight:600">${this._t("ui_lock_doors")}</span>
            </div>
            <button class="sm-toggle ${aaLockEnabled ? 'on' : ''}" data-aa-toggle="auto_lock_enabled" ${tip(this._t("ui_lock_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaLockEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip(this._t("ui_lock_delay_tip"))}>${this._t("ui_delay")} <span data-aa-value="auto_lock_delay">${delayLabel(aaLockDelay)}</span></label>
              <input type="range" min="0" max="900" step="30" value="${aaLockDelay}"
                     data-aa-range="auto_lock_delay" ${tip(this._t("ui_lock_delay_tip"))}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        <!-- ALARM -->
        <div ${tip(this._t("ui_arm_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaAlarmEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("shield")}
              <span style="font-size:13px;font-weight:600">${this._t("ui_arm_alarm_away")}</span>
            </div>
            <button class="sm-toggle ${aaAlarmEnabled ? 'on' : ''}" data-aa-toggle="auto_alarm_enabled" ${tip(this._t("ui_arm_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaAlarmEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip(this._t("ui_arm_delay_tip"))}>${this._t("ui_delay")} <span data-aa-value="auto_alarm_delay">${delayLabel(aaAlarmDelay)}</span></label>
              <input type="range" min="0" max="1800" step="30" value="${aaAlarmDelay}"
                     data-aa-range="auto_alarm_delay" ${tip(this._t("ui_arm_delay_tip"))}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        <!-- CAMERAS -->
        <div ${tip(this._t("ui_camera_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaCamEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("camera")}
              <span style="font-size:13px;font-weight:600">${this._t("ui_activate_cameras")}</span>
            </div>
            <button class="sm-toggle ${aaCamEnabled ? 'on' : ''}" data-aa-toggle="auto_camera_enabled" ${tip(this._t("ui_camera_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaCamEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip(this._t("ui_camera_delay_tip"))}>${this._t("ui_delay")} <span data-aa-value="auto_camera_delay">${delayLabel(aaCamDelay)}</span></label>
              <input type="range" min="0" max="300" step="10" value="${aaCamDelay}"
                     data-aa-range="auto_camera_delay" ${tip(this._t("ui_camera_delay_tip"))}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        ${groupLabel(this._t("ui_group_arrival"))}

        <!-- ARRIVAL CONFIRMATION -->
        <div ${tip(this._t("ui_arrival_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
            ${icon("user")}
            <span style="font-size:13px;font-weight:600">${this._t("ui_arrival_confirmation")}</span>
            <span data-aa-value="arrival_confirmation_delay" style="font-size:11px;color:var(--sm-text-tertiary);margin-left:auto">${delayLabel(aaArrivalDelay)}</span>
          </div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">
            ${this._t("ui_arrival_confirmation_hint")}
          </div>
          <input type="range" min="0" max="300" step="15" value="${aaArrivalDelay}"
                 data-aa-range="arrival_confirmation_delay" ${tip(this._t("ui_arrival_slider_tip"))}
                 style="width:100%;accent-color:var(--sm-accent)">
        </div>

        <!-- STALE TRACKER TIMEOUT -->
        <div ${tip(this._t("ui_stale_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
            ${icon("user")}
            <span style="font-size:13px;font-weight:600">${this._t("ui_stale_timeout")}</span>
            <span data-aa-value="stale_tracker_timeout" style="font-size:11px;color:var(--sm-text-tertiary);margin-left:auto">${delayLabel(aaStaleTimeout)}</span>
          </div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">
            ${this._t("ui_stale_hint")}
          </div>
          <input type="range" min="300" max="7200" step="300" value="${aaStaleTimeout}"
                 data-aa-range="stale_tracker_timeout" ${tip(this._t("ui_stale_slider_tip"))}
                 style="width:100%;accent-color:var(--sm-accent)">
        </div>

        ${groupLabel(this._t("ui_group_notify_control"))}

        <!-- NOTIFICATION TARGET -->
        <div ${tip(this._t("ui_notify_all_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between">
            <div>
              <div style="font-size:13px;font-weight:600">${this._t("ui_notify_all_users")}</div>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">
                ${this._t("ui_notify_all_users_hint")}
              </div>
            </div>
            <button class="sm-toggle ${aaNotifyAll ? 'on' : ''}" data-aa-toggle="notify_all_users" ${tip(this._t("ui_notify_all_short_tip"))}>
              <div class="dot"></div>
            </button>
          </div>
        </div>

        <!-- RECHECK ON REMOTE DISARM -->
        <div ${tip(this._t("ui_recheck_tip"))} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:16px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaRecheckOnDisarm ? '12px' : '0'}">
            <div>
              <div style="font-size:13px;font-weight:600">${this._t("ui_recheck_title")}</div>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">
                ${this._t("ui_recheck_hint")}
              </div>
            </div>
            <button class="sm-toggle ${aaRecheckOnDisarm ? 'on' : ''}" data-aa-toggle="recheck_on_disarm" ${tip(this._t("ui_recheck_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaRecheckOnDisarm ? `
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip(this._t("ui_recheck_delay_tip"))}>${this._t("ui_wait_after_disarm")} <span data-aa-value="recheck_delay">${delayLabel(aaRecheckDelay)}</span></label>
              <input type="range" min="0" max="300" step="15" value="${aaRecheckDelay}"
                     data-aa-range="recheck_delay" ${tip(this._t("ui_recheck_delay_tip"))}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip(this._t("ui_recheck_min_tip"))}>${this._t("ui_min_away_time")} <span data-aa-value="recheck_min_away_duration">${delayLabel(aaRecheckMinAway)}</span></label>
              <input type="range" min="0" max="1800" step="60" value="${aaRecheckMinAway}"
                     data-aa-range="recheck_min_away_duration" ${tip(this._t("ui_recheck_min_tip"))}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
            <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">${this._t("ui_includes")}</div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px" ${tip(this._t("ui_recheck_lock_tip"))}>
              <span style="font-size:12px">${this._t("ui_lock_short")}</span>
              <button class="sm-toggle ${aaRecheckIncLock ? 'on' : ''}" data-aa-toggle="recheck_include_lock" ${tip(this._t("ui_recheck_lock_tip"))}>
                <div class="dot"></div>
              </button>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px" ${tip(this._t("ui_recheck_alarm_tip"))}>
              <span style="font-size:12px">${this._t("ui_alarm")}</span>
              <button class="sm-toggle ${aaRecheckIncAlarm ? 'on' : ''}" data-aa-toggle="recheck_include_alarm" ${tip(this._t("ui_recheck_alarm_tip"))}>
                <div class="dot"></div>
              </button>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between" ${tip(this._t("ui_recheck_camera_tip"))}>
              <span style="font-size:12px">${this._t("ui_camera")}</span>
              <button class="sm-toggle ${aaRecheckIncCamera ? 'on' : ''}" data-aa-toggle="recheck_include_camera" ${tip(this._t("ui_recheck_camera_tip"))}>
                <div class="dot"></div>
              </button>
            </div>
          ` : ''}
        </div>

        <button class="sm-btn primary" data-action="save-auto-actions">${this._t("ui_save_auto_actions")}</button>
      </div>

      <!-- FAKE PRESENCE v2 -->
      <div class="sm-card" style="padding:20px;margin-bottom:16px;border-color:${fpActive ? 'var(--sm-warning)' : 'var(--sm-border)'}" ${tip(this._t("ui_fp_tip"))}>
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:${fpActive ? '16px' : '0'}">
          <div style="width:38px;height:38px;border-radius:10px;
                      background:${fpActive ? 'var(--sm-warning-dim)' : 'rgba(255,255,255,0.06)'};
                      display:flex;align-items:center;justify-content:center;flex-shrink:0">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none"
                 stroke="${fpActive ? 'var(--sm-warning)' : 'var(--sm-text-tertiary)'}"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>
              <path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>
            </svg>
          </div>
          <div style="flex:1">
            <div style="font-size:15px;font-weight:600;color:${fpActive ? 'var(--sm-warning)' : 'var(--sm-text)'}">
              Fake Presence
            </div>
            <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:2px">
              ${fpActive ? this._t("ui_fp_active") : this._t("ui_fp_inactive")}
            </div>
          </div>
          <button class="sm-toggle ${fpActive ? 'on' : ''}" data-fp-toggle="active" ${tip(this._t("ui_fp_toggle_tip"))}>
            <div class="dot"></div>
          </button>
        </div>

        ${fpActive ? `
          <div style="font-size:12px;color:var(--sm-text-secondary);margin-bottom:12px">
            ${this._t("ui_fp_choose")}
          </div>

          <!-- BLOCK ALARM -->
          <div ${tip(this._t("ui_fp_block_alarm_tip"))} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:8px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("shield")}
              <div>
                <div style="font-size:13px;font-weight:500">${this._t("ui_fp_block_alarm")}</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_fp_block_alarm_hint")}</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockAlarm ? 'on' : ''}" data-fp-toggle="block_alarm" ${tip(this._t("ui_fp_block_alarm_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>

          <!-- BLOCK LOCKS -->
          <div ${tip(this._t("ui_fp_block_locks_tip"))} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:8px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("lock")}
              <div>
                <div style="font-size:13px;font-weight:500">${this._t("ui_fp_block_locks")}</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_fp_block_locks_hint")}</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockLocks ? 'on' : ''}" data-fp-toggle="block_locks" ${tip(this._t("ui_fp_block_locks_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>

          <!-- BLOCK CAMERAS -->
          <div ${tip(this._t("ui_fp_block_cameras_tip"))} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:16px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("camera")}
              <div>
                <div style="font-size:13px;font-weight:500">${this._t("ui_fp_block_cameras")}</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_fp_block_cameras_hint")}</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockCameras ? 'on' : ''}" data-fp-toggle="block_cameras" ${tip(this._t("ui_fp_block_cameras_toggle_tip"))}>
              <div class="dot"></div>
            </button>
          </div>

          <div style="padding:10px 12px;border-radius:8px;background:var(--sm-warning-dim);
                      border:1px solid rgba(255,159,10,0.2);font-size:12px;color:var(--sm-warning);margin-bottom:16px">
            ${this._t("ui_fp_on_notice")}
          </div>

          <button class="sm-btn primary" data-action="save-fake-presence-v2">${this._t("ui_save_fake_presence")}</button>
        ` : ''}
      </div>
    `;
  }

  _renderArmHistory(events) {
    if (!events || events.length === 0) return "";
    const STATE_LABELS = {
      disarmed: this._t("ui_arm_state_disarmed"), armed_away: this._t("ui_arm_state_armed_away"), armed_home: this._t("ui_arm_state_armed_home"),
      armed_night: this._t("ui_arm_state_armed_night"), armed_vacation: this._t("ui_arm_state_armed_vacation"),
      armed_home_alone: this._t("ui_arm_state_armed_home_alone"), triggered: this._t("ui_arm_state_triggered"),
      arming: this._t("ui_arm_state_arming"), pending: this._t("ui_arm_state_pending"),
    };
    return `
      <div class="section-header" style="margin-top:16px">
        <h3 class="section-title">${this._t("ui_recent_events")}</h3>
      </div>
      <div class="sm-card" style="padding:0;overflow:hidden">
        ${events.map((ev, i) => {
          const ts = new Date((ev.ts || 0) * 1000);
          const timeStr = ts.toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})
            + " " + ts.toLocaleDateString([], {day:"2-digit",month:"2-digit"});
          const stateLabel = STATE_LABELS[ev.state] || ev.state;
          const stateColor = ev.state === "triggered" ? "var(--sm-danger)"
            : ev.state === "disarmed" ? "var(--sm-text-secondary)"
            : "var(--sm-accent)";
          return `<div style="display:flex;align-items:center;justify-content:space-between;
                      padding:10px 16px;${i > 0 ? "border-top:1px solid var(--sm-border)" : ""}">
            <div style="display:flex;align-items:center;gap:10px">
              <span style="width:8px;height:8px;border-radius:50%;flex-shrink:0;
                           background:${stateColor}"></span>
              <span style="font-size:13px;font-weight:600;color:${stateColor}">${stateLabel}</span>
              ${ev.by ? `<span style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_by")} ${ev.by}</span>` : ""}
            </div>
            <span style="font-size:11px;color:var(--sm-text-tertiary)">${timeStr}</span>
          </div>`;
        }).join("")}
      </div>
    `;
  }
};
