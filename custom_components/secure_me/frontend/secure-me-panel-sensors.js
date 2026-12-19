/**
 * Secure Me panel - sensor tab, sensor status and battery overview (F-A2, phase 2)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const SensorsMixin = (base) => class extends base {
  async _toggleSensor(entityId) {
    const sensor = this._data.sensors.find(s => s.entity_id === entityId);
    if (!sensor) return;
    sensor.enabled = !sensor.enabled;

    // F-3: send only the toggled sensor. The backend merges per entity and
    // per field, so other sensors and their settings are left untouched.
    const bulk = { [entityId]: { enabled: !!sensor.enabled } };
    const ok = await this._callWS("save_sensors", { sensors: bulk });
    // F-23: roll back the optimistic toggle when the save failed (_callWS returns null).
    if (ok === null) sensor.enabled = !sensor.enabled;
    this._render();
  }

  _renderSensors() {
    // BUG FIX: cache key referenced `this._data.fakePresenceActive`, a field
    // that is never set anywhere (the real field is `this._data.fakePresence`,
    // only ever read into a local const below). Because that key component
    // was always `undefined`, toggling Fake Presence never changed the cache
    // key, so this tab kept serving the stale cached HTML and silently
    // reverted the toggle's visual state right after it was clicked.
    const sCacheKey = JSON.stringify({ s: this._data.sensors, fp: this._data.fakePresence, env: this._envExpanded, hidden: this._hiddenSensorsExpanded });
    if (this._sensorsRenderKey === sCacheKey && this._sensorsRenderCache) return this._sensorsRenderCache;
    const sensors = this._data.sensors || [];
    const envSensors    = sensors.filter(s => s.is_environmental && !s.env_unmarked);
    const normalSensors = sensors.filter(s => !s.is_environmental || s.env_unmarked);
    const enabled       = normalSensors.filter(s => s.enabled && !s.auto_hidden);
    const disabled      = normalSensors.filter(s => !s.enabled && !s.auto_hidden);
    const autoHidden    = normalSensors.filter(s => s.auto_hidden);
    const typeLabels    = { contact: this._t("ui_type_contact"), motion: this._t("ui_type_motion"), presence: this._t("ui_type_presence"), environmental: this._t("ui_type_environmental") };

    // v1.5.0: group by HA area/room (falls back to 'Andet' when unassigned).
    // Areas sorted alphabetically (da locale); 'Andet' is always pushed last
    // since it's a catch-all, not a real room. Sensors within each area are
    // sorted alphabetically by name.
    const groupByArea = (list) => {
      const groups = {};
      for (const s of list) {
        const area = s.area || "Andet";
        if (!groups[area]) groups[area] = [];
        groups[area].push(s);
      }
      const areaNames = Object.keys(groups).sort((a, b) => {
        if (a === "Andet") return 1;
        if (b === "Andet") return -1;
        return a.localeCompare(b, "da");
      });
      for (const area of areaNames) {
        groups[area].sort((a, b) => a.name.localeCompare(b.name, "da"));
      }
      return areaNames.map(area => ({ area, sensors: groups[area] }));
    };

    const renderSensorRow = (s) => `
      <div class="sm-list-row ${s.enabled ? "" : "disabled"}">
        <div class="sm-list-row-top">
          <span class="sm-list-row-name">${esc(s.name)}</span>
          <span class="badge ${s.sensor_type}" style="flex-shrink:0">${typeLabels[s.sensor_type] || s.sensor_type}</span>
          ${!s.enabled ? `<button class="sm-btn ghost sm" style="padding:4px 8px;font-size:11px;color:var(--sm-danger);flex-shrink:0"
                  data-hide-sensor="${s.entity_id}" title="${this._t("ui_hide_sensor_tip")}">${icon("trash")}</button>` : ''}
          <button class="sm-checkbox ${s.enabled ? "checked" : ""}"
                  data-sensor="${s.entity_id}"
                  style="flex-shrink:0">
            ${s.enabled ? icon("check") : ""}
          </button>
        </div>
        <div class="sm-list-row-eid">${s.entity_id}</div>
        ${s.reason ? `<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">${esc(s.reason)}</div>` : ''}
        ${s.enabled ? `
          <div style="display:flex;align-items:center;gap:6px;margin-top:4px">
            <button class="sm-btn ghost sm ${s.allow_open ? 'active' : ''}"
                    data-allow-open="${s.entity_id}"
                    title="${this._t("ui_allow_open_tip")}"
                    style="padding:3px 8px;font-size:11px;${s.allow_open ? 'color:var(--sm-warning,#f59e0b);border-color:var(--sm-warning,#f59e0b)' : 'color:var(--sm-text-tertiary)'}">
              ${icon("unlock")} ${this._t("ui_allow_open")}
            </button>
            ${s.allow_open ? `<span style="font-size:11px;color:var(--sm-warning,#f59e0b)">${this._t("ui_always_bypassed")}</span>` : ''}
          </div>
        ` : ''}
      </div>
    `;

    const renderAreaGroup = (areaGroups, emptyMessage) => {
      if (areaGroups.length === 0) {
        return `<div style="padding:20px;text-align:center;color:var(--sm-text-tertiary);font-size:13px">${emptyMessage}</div>`;
      }
      return areaGroups.map(({ area, sensors: areaSensors }) => `
        <div class="sm-area-group">
          <div style="padding:6px 16px;font-size:11px;font-weight:600;color:var(--sm-text-tertiary);
                      text-transform:uppercase;letter-spacing:0.3px;background:rgba(255,255,255,0.02)">
            ${area === "Andet" ? this._t("ui_other_area") : area}
          </div>
          ${areaSensors.map(s => renderSensorRow(s)).join("")}
        </div>
      `).join("");
    };

    const renderEnvRow = (s) => `
      <div style="display:flex;flex-direction:column;gap:4px;
                  padding:10px 16px;border-bottom:1px solid var(--sm-border)">
        <div style="font-size:14px;font-weight:500">${esc(s.name)}</div>
        <div style="font-size:11px;color:var(--sm-text-tertiary);font-family:'DM Mono',monospace;
                    overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${s.entity_id}</div>
        <div style="display:flex;align-items:center;gap:8px;margin-top:2px">
          <span class="badge environmental">${this._t("ui_required")}</span>
          <button class="sm-btn ghost sm" style="padding:4px 8px;font-size:11px;color:var(--sm-text-tertiary)"
                  data-unmark-env="${s.entity_id}" title="${this._t("ui_unmark_env_tip")}">
            ${this._t("ui_remove")}
          </button>
        </div>
      </div>
    `;

    const renderHiddenRow = (s) => `
      <div style="display:grid;grid-template-columns:1fr auto auto;align-items:center;
                  padding:8px 16px;border-bottom:1px solid var(--sm-border);opacity:0.65">
        <div>
          <div style="font-size:13px;font-weight:400;color:var(--sm-text-secondary)">${esc(s.name)}</div>
          <div style="font-size:10px;color:var(--sm-text-tertiary);font-family:'DM Mono',monospace">${s.entity_id}</div>
          ${s.reason ? `<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">${esc(s.reason)}</div>` : ''}
        </div>
        <span class="badge" style="background:rgba(255,255,255,0.06);color:var(--sm-text-tertiary)">Automatisk skjult</span>
        <button class="sm-btn ghost sm" style="padding:4px 8px;font-size:11px;margin-left:8px" data-sensor="${s.entity_id}" title="${this._t("ui_activate_sensor_tip")}">
          ${this._t("ui_activate")}
        </button>
        <button class="sm-btn ghost sm" style="padding:4px 8px;font-size:11px;margin-left:8px"
                data-hide-sensor="${s.entity_id}" title="${this._t("ui_exclude_tip")}">
          ${this._t("ui_exclude")}
        </button>
      </div>
    `;

    const __html = `
      <div class="section-header">
        <div>
          <h3 class="section-title">${this._t("ui_available_sensors")}</h3>
          <p class="section-subtitle">${this._t("ui_sensors_active_of", { enabled: enabled.length, total: normalSensors.filter(s=>!s.auto_hidden).length })}</p>
        </div>
        <span class="badge accent">${this._t("ui_active_count", { count: enabled.length })}</span>
      </div>

      ${envSensors.length > 0 ? `
        <div class="sm-card no-pad" style="overflow:hidden;margin-bottom:16px;border-color:rgba(255,59,48,0.3)">
          <div class="collapsible-header ${this._envExpanded ? 'expanded' : ''}"
               data-action="toggle-env-sensors"
               style="background:rgba(255,59,48,0.08);border-bottom:${this._envExpanded ? '1px solid rgba(255,59,48,0.2)' : 'none'};padding:10px 16px;margin:0;display:flex;flex-direction:column;align-items:flex-start;gap:4px">
            <div style="display:flex;justify-content:space-between;align-items:center;width:100%">
              <span style="display:flex;align-items:center;gap:6px;color:var(--sm-danger)">
                ${icon("warn")}
                <span style="font-weight:500">${this._t("ui_env_sensors_title", { count: envSensors.length })}</span>
              </span>
              <span class="chevron">${icon("chevron")}</span>
            </div>
            ${!this._envExpanded ? `
              <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:2px;padding-left:22px">
                ${envSensors.map(s => `<span style="font-size:11px;color:var(--sm-text-secondary);background:rgba(255,59,48,0.10);border:1px solid rgba(255,59,48,0.18);border-radius:4px;padding:1px 6px">${esc(s.name)}</span>`).join("")}
              </div>
            ` : `
              <span style="font-size:11px;color:var(--sm-text-secondary);padding-left:2px">${this._t("ui_notifications_cannot_disable")}</span>
            `}
          </div>
          <div class="collapsible-body ${this._envExpanded ? 'expanded' : ''}">
            ${envSensors.map(s => renderEnvRow(s)).join("")}
          </div>
        </div>
      ` : ""}

      <div class="sensor-two-col">
        <div class="sm-card no-pad" style="overflow:hidden">
          <div class="sm-list-header" style="display:flex;justify-content:space-between;align-items:center">
            <span>${this._t("ui_active_list", { count: enabled.length })}</span><span>${this._t("ui_type_on")}</span>
          </div>
          ${renderAreaGroup(groupByArea(enabled), this._t("ui_no_active_sensors"))}
        </div>

        <div class="sm-card no-pad" style="overflow:hidden">
          <div class="sm-list-header" style="display:flex;justify-content:space-between;align-items:center">
            <span>${this._t("ui_inactive_list", { count: disabled.length })}</span><span>${this._t("ui_type_on")}</span>
          </div>
          ${renderAreaGroup(groupByArea(disabled), this._t("ui_all_sensors_active"))}
        </div>
      </div>

      ${autoHidden.length > 0 ? `
        <div class="sm-card no-pad" style="overflow:hidden;margin-top:16px;border-color:rgba(255,255,255,0.06)">
          <div class="collapsible-header ${this._hiddenSensorsExpanded ? 'expanded' : ''}"
               data-action="toggle-hidden-sensors"
               style="padding:12px 16px;margin:0">
            <span style="font-size:12px;color:var(--sm-text-secondary)">
              ${this._t("ui_auto_hidden", { count: autoHidden.length })}
            </span>
            <span class="chevron">${icon("chevron")}</span>
          </div>
          <div class="collapsible-body ${this._hiddenSensorsExpanded ? 'expanded' : ''}">
            ${autoHidden.map(s => renderHiddenRow(s)).join("")}
          </div>
        </div>
      ` : ""}

      <div class="info-card warning" style="margin-top:16px">
        <span style="color:var(--sm-warning);display:flex;align-items:center">${icon("warn")}</span>
        <div>
          <div class="info-title" style="color:var(--sm-warning)">${this._t("ui_minimum_requirements")}</div>
          <div class="info-text">
            ${this._t("ui_min_requirement_text")}
            ${this._t("ui_presence_optional")}
          </div>
        </div>
      </div>
    `;
    this._sensorsRenderKey = sCacheKey; this._sensorsRenderCache = __html; return __html;
  }

  _renderSensorStatus() {
    if (!this._hass) return '';

    const configuredSensors = this._data.sensors || [];
    if (configuredSensors.length === 0) {
      return `
        <div class="section-header">
          <h3 class="section-title">${this._t("ui_sensor_status")}</h3>
        </div>
        <div class="sm-card" style="text-align:center;padding:24px;color:var(--sm-text-tertiary)">
          ${this._t("ui_no_sensors_configured")}
        </div>
      `;
    }

    const enabledSensors = configuredSensors.filter(s => s.enabled);
    const sensorStatuses = enabledSensors.map(s => {
      const state = this._hass.states[s.entity_id];
      const isOnline = state && state.state !== 'unavailable' && state.state !== 'unknown';
      return {
        entity_id: s.entity_id,
        name: s.name || s.entity_id,
        sensor_type: s.sensor_type,
        online: isOnline,
      };
    });

    const online  = sensorStatuses.filter(s => s.online).length;
    const offline = sensorStatuses.filter(s => !s.online).length;
    const visible = sensorStatuses.slice(0, 7);
    const hidden  = sensorStatuses.slice(7);

    const renderSensorRow = (s, i, border) => `
      <div style="padding:10px 16px;display:flex;align-items:center;gap:12px;
           ${border ? 'border-top:1px solid var(--sm-border)' : ''}">
        <div class="sensor-status-dot ${s.online ? 'online' : 'offline'}"></div>
        <div style="flex:1;min-width:0">
          <div style="font-size:12px;font-weight:500;white-space:nowrap;
               overflow:hidden;text-overflow:ellipsis">${esc(s.name)}</div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);font-family:'DM Mono',monospace">${s.entity_id}</div>
        </div>
        <span class="badge ${s.sensor_type}">${s.sensor_type}</span>
        <span style="font-size:11px;font-weight:600;
              color:${s.online ? 'var(--sm-accent)' : 'var(--sm-danger)'};
              min-width:50px;text-align:right">
          ${s.online ? 'ONLINE' : 'OFFLINE'}
        </span>
      </div>`;

    return `
      <div class="section-header">
        <h3 class="section-title">${this._t("ui_sensor_status")}</h3>
        <span class="badge ${offline > 0 ? 'perimeter' : 'accent'}">${online}/${sensorStatuses.length} online</span>
      </div>

      <div class="sm-card" style="padding:0;overflow:hidden">
        ${visible.map((s, i) => renderSensorRow(s, i, i > 0)).join("")}
        ${hidden.length > 0 ? `
          <div style="border-top:1px solid var(--sm-border)">
            <div class="collapsible-header ${this._sensorStatusExpanded ? 'expanded' : ''}"
                 data-action="toggle-sensor-status-hidden"
                 style="padding:12px 16px;margin:0">
              <span style="font-size:12px;color:var(--sm-text-secondary)">
                ${hidden.length > 1 ? this._t("ui_more_sensors_plural", { count: hidden.length }) : this._t("ui_more_sensors_one", { count: hidden.length })}
              </span>
              <span class="chevron">${icon("chevron")}</span>
            </div>
            <div class="collapsible-body ${this._sensorStatusExpanded ? 'expanded' : ''}">
              ${hidden.map((s, i) => renderSensorRow(s, i, true)).join("")}
            </div>
          </div>
        ` : ''}
      </div>
    `;
  }

  _renderBatteryOverview(batteries) {
    if (!batteries || batteries.length === 0) {
      return `
        <div class="section-header">
          <h3 class="section-title">${this._t("ui_battery_overview")}</h3>
        </div>
        <div class="sm-card" style="text-align:center;padding:32px;color:var(--sm-text-tertiary)">
          ${this._t("ui_no_battery_sensors")}
        </div>
      `;
    }

    const sorted = [...batteries].sort((a, b) => {
      if (a.level == null) return 1;
      if (b.level == null) return -1;
      return a.level - b.level;
    });

    // Split into low (<= 50%) and ok (> 50%)
    const lowBatteries = sorted.filter(b => b.level == null || b.level <= 50);
    const okBatteries = sorted.filter(b => b.level != null && b.level > 50);

    const renderBatteryRow = (bat, i, showBorder) => {
      const level = bat.level;
      const color = level == null ? "var(--sm-text-tertiary)" :
                    level < 10 ? "var(--sm-danger)" :
                    level < 20 ? "var(--sm-warning)" : "var(--sm-accent)";
      const barWidth = level != null ? Math.max(level, 3) : 0;
      const statusLabel = level == null ? "N/A" :
                          level < 10 ? "CRITICAL" :
                          level < 20 ? "LOW" :
                          level <= 50 ? "FAIR" : "OK";
      return `
        <div style="padding:10px 16px;display:flex;align-items:center;gap:12px;
             ${showBorder ? "border-top:1px solid var(--sm-border)" : ""}">
          <div style="min-width:48px;text-align:right;font-size:14px;font-weight:600;color:${color}">
            ${level != null ? level + "%" : "&mdash;"}
          </div>
          <div style="flex:1;min-width:0">
            <div style="font-size:12px;font-weight:500;white-space:nowrap;
                 overflow:hidden;text-overflow:ellipsis">${bat.name}</div>
            <div style="margin-top:4px;height:4px;background:rgba(255,255,255,0.08);
                 border-radius:2px;overflow:hidden">
              <div style="height:100%;width:${barWidth}%;background:${color};
                   border-radius:2px;transition:width 0.3s"></div>
            </div>
          </div>
          <span style="font-size:10px;font-weight:600;color:${color};min-width:52px;
               text-align:right">${statusLabel}</span>
        </div>
      `;
    };

    const visibleBat = sorted.slice(0, 8);
    const hiddenBat  = sorted.slice(8);

    return `
      <div class="section-header">
        <h3 class="section-title">${this._t("ui_battery_overview")}</h3>
        <span class="badge accent">${this._t("ui_tracked_count", { count: batteries.length })}</span>
      </div>

      <div class="sm-card" style="padding:0;overflow:hidden">
        ${visibleBat.map((bat, i) => renderBatteryRow(bat, i, i > 0)).join("")}
        ${hiddenBat.length > 0 ? `
          <div style="border-top:1px solid var(--sm-border)">
            <div class="collapsible-header ${this._batteryOkExpanded ? 'expanded' : ''}"
                 data-action="toggle-battery-ok"
                 style="padding:12px 16px;margin:0">
              <span style="font-size:12px;color:var(--sm-text-secondary)">
                ${this._t("ui_more_batteries", { count: hiddenBat.length })}
              </span>
              <span class="chevron">${icon("chevron")}</span>
            </div>
            <div class="collapsible-body ${this._batteryOkExpanded ? 'expanded' : ''}">
              ${hiddenBat.map((bat, i) => renderBatteryRow(bat, i, true)).join("")}
            </div>
          </div>
        ` : ''}
      </div>
    `;
  }
};
