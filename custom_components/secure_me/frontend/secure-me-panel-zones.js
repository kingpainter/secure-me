/**
 * Secure Me panel - zones tab and zone dialog (F-A2, phase 2)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const ZonesMixin = (base) => class extends base {
  _renderZones() {
    const zCacheKey = JSON.stringify({ z: this._data.zones, s: this._data.sensors });
    if (this._zonesRenderKey === zCacheKey && this._zonesRenderCache) return this._zonesRenderCache;
    const zones = this._data.zones || {};
    const enabledSensors = (this._data.sensors || []).filter(s => s.enabled);
    const typeLabels = { entry: this._t("ui_zone_type_entry"), interior: this._t("ui_zone_type_interior"), perimeter: this._t("ui_zone_type_perimeter"), instant: this._t("ui_zone_type_instant") };
    const modeColors = { away: "var(--sm-danger)", home: "var(--sm-accent)", night: "var(--sm-blue)", vacation: "var(--sm-purple)", home_alone: "var(--sm-green)" };

    const __zhtml = `
      <div class="section-header">
        <h3 class="section-title">${this._t("ui_zones")}</h3>
        <button class="sm-btn primary sm" data-action="add-zone">
          ${icon("plus")} ${this._t("ui_add_zone")}
        </button>
      </div>

      <div class="zone-grid">
        ${Object.entries(zones).map(([id, z]) => {
          const armModes = z.arm_modes || z.modes || ["away"];
          return `
          <div class="sm-card zone-card" style="padding:16px;
               border-color:${z.enabled ? "var(--sm-" + (z.type === "entry" ? "warning" : z.type === "perimeter" ? "danger" : "blue") + ")" : "var(--sm-border)"};
               opacity:${z.enabled ? 1 : 0.5}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start">
              <div>
                <div style="font-size:15px;font-weight:600">${esc(z.name || id)}</div>
                <span class="badge ${z.type}">${typeLabels[z.type] || z.type}</span>
              </div>
              <div style="display:flex;gap:8px;align-items:center">
                <button class="sm-btn default sm" data-edit-zone="${id}" title="${this._t("ui_edit_zone")}" style="font-size:11px;padding:4px 10px">${this._t("ui_edit")}</button>
                <button class="sm-btn ghost sm" data-delete-zone="${id}" title="${this._t("ui_delete_zone")}">${icon("trash")}</button>
                <button class="sm-toggle ${z.enabled ? "on" : ""}" data-zone-toggle="${id}">
                  <div class="dot"></div>
                </button>
              </div>
            </div>
            <div style="margin-top:10px;font-size:12px;color:var(--sm-text-secondary)">
              ${(z.sensors || []).length} ${this._t("ui_zone_sensors_linked")}
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:8px">
              ${armModes.map(m => `
                <span style="font-size:10px;font-weight:600;padding:2px 8px;border-radius:10px;
                             background:${modeColors[m] || "var(--sm-primary)"}22;
                             color:${modeColors[m] || "var(--sm-primary)"}">
                  ${m}
                </span>
              `).join("")}
            </div>
          </div>
        `}).join("") || `<div class="sm-card" style="text-align:center;color:var(--sm-text-secondary)">${this._t("ui_no_zones")}</div>`}
      </div>

    `;
    this._zonesRenderKey = zCacheKey; this._zonesRenderCache = __zhtml; return __zhtml;
  }

  _renderZoneDialog() {
    const enabledSensors = (this._data.sensors || []).filter(s => s.enabled);
    const temp = this._tempConfig || {};
    const isEdit = !!temp._zoneId;
    const armModes = temp.arm_modes || ['away'];
    const modeColors = { away: 'var(--sm-danger)', home: 'var(--sm-accent)', night: 'var(--sm-blue)', vacation: 'var(--sm-purple)', home_alone: 'var(--sm-green)' };
    const modeDesc = {
      away: this._t("ui_mode_away_desc"),
      home: this._t("ui_mode_home_desc"),
      night: this._t("ui_mode_night_desc"),
      vacation: this._t("ui_mode_vacation_desc"),
      home_alone: this._t("ui_mode_home_alone_desc"),
    };

    return '<div class="config-dialog-overlay">' +
      '<div class="config-dialog">' +
        '<div class="dialog-header">' +
          icon('shield') +
          '<div class="dialog-title">' + (isEdit ? this._t("ui_edit_zone") : this._t("ui_add_zone")) + '</div>' +
          '<button class="dialog-close" data-action="close-dialog">' + icon("close") + '</button>' +
        '</div>' +

        '<div class="form-group">' +
          '<label class="form-label">' + this._t("ui_zone_name") + '</label>' +
          '<input type="text" class="form-input" id="zone-name" placeholder="' + this._t("ui_zone_name_placeholder") + '" value="' + esc(temp.name || '') + '">' +
        '</div>' +

        '<div class="form-group">' +
          '<label class="form-label">' + this._t("ui_zone_type") + '</label>' +
          '<select class="form-select" id="zone-type">' +
            '<option value="entry"' + (temp.type === 'entry' ? ' selected' : '') + '>' + this._t("ui_zone_type_entry_desc") + '</option>' +
            '<option value="interior"' + (temp.type === 'interior' ? ' selected' : '') + '>' + this._t("ui_zone_type_interior_desc") + '</option>' +
            '<option value="perimeter"' + (temp.type === 'perimeter' ? ' selected' : '') + '>' + this._t("ui_zone_type_perimeter_desc") + '</option>' +
            '<option value="instant"' + (temp.type === 'instant' ? ' selected' : '') + '>' + this._t("ui_zone_type_instant_desc") + '</option>' +
          '</select>' +
        '</div>' +

        '<div class="form-group">' +
          '<label class="form-label">' + this._t("ui_active_in_modes") + '</label>' +
          '<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">' +
            ['away', 'home', 'night', 'vacation', 'home_alone'].map(m => {
              const checked = armModes.includes(m);
              const c = modeColors[m];
              return '<label style="display:flex;align-items:center;gap:8px;padding:8px 12px;border-radius:8px;cursor:pointer;' +
                'background:' + (checked ? c + '18' : 'rgba(255,255,255,0.04)') + ';' +
                'border:1px solid ' + (checked ? c + '66' : 'var(--sm-border)') + ';font-size:12px">' +
                '<input type="checkbox" class="zone-mode-cb" value="' + m + '"' + (checked ? ' checked' : '') + '>' +
                '<div>' +
                  '<div style="font-weight:600;color:' + (checked ? c : 'var(--sm-text)') + '">' + (m === 'home_alone' ? this._t("ui_mode_label_home_alone") : m === 'away' ? this._t("ui_mode_label_away") : m === 'home' ? this._t("ui_mode_label_home") : m === 'night' ? this._t("ui_mode_label_night") : this._t("ui_mode_label_vacation")) + '</div>' +
                  '<div style="font-size:10px;color:var(--sm-text-tertiary)">' + modeDesc[m] + '</div>' +
                '</div>' +
              '</label>';
            }).join('') +
          '</div>' +
        '</div>' +

        '<div class="form-group">' +
          '<label class="form-label">' + this._t("ui_assign_sensors_count", { count: enabledSensors.length }) + '</label>' +
          (enabledSensors.length > 0 ?
            enabledSensors.map(s =>
              '<label style="display:flex;align-items:center;gap:8px;padding:8px 12px;border-radius:8px;cursor:pointer;border:1px solid var(--sm-border);margin-bottom:6px;font-size:13px">' +
                '<input type="checkbox" class="zone-sensor-cb" value="' + s.entity_id + '"' + ((temp.sensors || []).includes(s.entity_id) ? ' checked' : '') + '>' +
                '<span style="flex:1">' + s.name + '</span>' +
                '<span style="font-size:10px;color:var(--sm-text-tertiary);margin-right:4px">' + s.entity_id + '</span>' +
                '<span class="badge ' + s.sensor_type + '" style="font-size:10px">' + s.sensor_type + '</span>' +
              '</label>'
            ).join('') :
            '<div style="padding:12px;text-align:center;color:var(--sm-text-tertiary);font-size:12px">' + this._t("ui_no_sensors_enabled_zone") + '</div>'
          ) +
        '</div>' +

        // v1.4.3: Per-sensor auto-bypass per arm mode.
        // Bypass is a sensor property (stored globally on the sensor), but
        // edited here in the zone dialog because that's where the user
        // already manages mode-specific behaviour. The dropdown below shows
        // every sensor currently assigned to this zone and lets you tick
        // which arm modes silently bypass the sensor when it's open at arm
        // time. Empty = sensor must be closed before that mode can arm.
        ((temp.sensors || []).length > 0 ? (
          '<div class="form-group" style="border-top:1px solid var(--sm-border);padding-top:16px;margin-top:4px">' +
            '<label class="form-label">' + icon('shield') + ' ' + this._t("ui_auto_bypass_per_sensor") + '' + '</label>' +
            '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:10px">' +
              this._t("ui_auto_bypass_hint") +
            '</div>' +
            (temp.sensors || []).map(eid => {
              const s = (this._data.sensors || []).find(x => x.entity_id === eid);
              const sName = s ? s.name : eid;
              const sType = s ? s.sensor_type : '';
              const currentModes = (s && Array.isArray(s.auto_bypass_modes)) ? s.auto_bypass_modes : [];
              const allModes = ['away', 'home', 'night', 'vacation', 'home_alone'];
              const modeLabel = { away: this._t("ui_mode_label_away"), home: this._t("ui_mode_label_home"), night: this._t("ui_mode_label_night"), vacation: this._t("ui_mode_label_vacation"), home_alone: 'Alene' };
              return '<div style="padding:10px 12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:6px">' +
                '<div style="display:flex;align-items:center;gap:6px;margin-bottom:8px">' +
                  '<span class="badge ' + sType + '" style="font-size:10px">' + sType + '</span>' +
                  '<span style="font-size:13px;font-weight:600">' + sName + '</span>' +
                '</div>' +
                '<div style="display:grid;grid-template-columns:repeat(5,1fr);gap:4px">' +
                  allModes.map(m => {
                    const checked = currentModes.includes(m);
                    const c = modeColors[m];
                    return '<label style="display:flex;align-items:center;justify-content:center;gap:4px;padding:6px 4px;border-radius:6px;cursor:pointer;font-size:11px;' +
                      'background:' + (checked ? c + '18' : 'rgba(255,255,255,0.04)') + ';' +
                      'border:1px solid ' + (checked ? c + '66' : 'var(--sm-border)') + ';' +
                      'color:' + (checked ? c : 'var(--sm-text-secondary)') + '">' +
                      '<input type="checkbox" class="sensor-bypass-cb" data-sensor-eid="' + eid + '" data-mode="' + m + '"' + (checked ? ' checked' : '') + ' style="margin:0">' +
                      '<span>' + modeLabel[m] + '</span>' +
                    '</label>';
                  }).join('') +
                '</div>' +
              '</div>';
            }).join('') +
          '</div>'
        ) : '') +

        // Home Alone per-sensor config — only shown when home_alone mode is selected
        (armModes.includes('home_alone') && (temp.sensors || []).length > 0 ? (
          '<div class="form-group" style="border-top:1px solid var(--sm-border);padding-top:16px;margin-top:4px">' +
            '<label class="form-label" style="color:var(--sm-green)">' +
              icon('user') + ' ' + this._t("ui_home_alone_config") + '' +
            '</label>' +
            '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:10px">' +
              this._t("ui_home_alone_hint") +
            '</div>' +
            (temp.sensors || []).map(eid => {
              const s = (this._data.sensors || []).find(x => x.entity_id === eid);
              const sName = s ? s.name : eid;
              const sType = s ? s.sensor_type : '';
              const haCfg = (temp.home_alone_sensor_config || {})[eid] || {};
              const availCams = this._availableEntities.camera || [];
              const availSpeakers = this._availableEntities.media_player || [];
              return '<div style="padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:8px">' +
                '<div style="display:flex;align-items:center;gap:6px;margin-bottom:10px">' +
                  '<span class="badge ' + sType + '" style="font-size:10px">' + sType + '</span>' +
                  '<span style="font-size:13px;font-weight:600">' + sName + '</span>' +
                '</div>' +
                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">' +
                  '<div>' +
                    '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:4px">' + this._t("ui_camera_snapshot") + '</div>' +
                    '<select class="form-select ha-sensor-cam" data-sensor-eid="' + eid + '" style="font-size:12px">' +
                      '<option value="">' + this._t("ui_none_option") + '</option>' +
                      availCams.map(c => '<option value="' + c.entity_id + '"' + (haCfg.home_alone_camera === c.entity_id ? ' selected' : '') + '>' + (c.name || c.entity_id) + '</option>').join('') +
                    '</select>' +
                  '</div>' +
                  '<div>' +
                    '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:4px">' + this._t("ui_tts_speaker") + '</div>' +
                    '<select class="form-select ha-sensor-speaker" data-sensor-eid="' + eid + '" style="font-size:12px">' +
                      '<option value="">' + this._t("ui_none_option") + '</option>' +
                      availSpeakers.map(sp => '<option value="' + sp.entity_id + '"' + (haCfg.home_alone_tts_speaker === sp.entity_id ? ' selected' : '') + '>' + (sp.name || sp.entity_id) + '</option>').join('') +
                    '</select>' +
                  '</div>' +
                '</div>' +
                '<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">' +
                  '<div>' +
                    '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:4px">' + this._t("ui_action_1_text") + '</div>' +
                    '<input type="text" class="form-input ha-sensor-action1" data-sensor-eid="' + eid + '"' +
                      ' style="font-size:12px" placeholder="' + this._t("ui_action_1_placeholder") + '"' +
                      ' value="' + (haCfg.home_alone_action_1 || '') + '">' +
                  '</div>' +
                  '<div>' +
                    '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:4px">' + this._t("ui_action_2_text") + '</div>' +
                    '<input type="text" class="form-input ha-sensor-action2" data-sensor-eid="' + eid + '"' +
                      ' style="font-size:12px" placeholder="' + this._t("ui_action_2_placeholder") + '"' +
                      ' value="' + (haCfg.home_alone_action_2 || '') + '">' +
                  '</div>' +
                '</div>' +
              '</div>';
            }).join('') +
          '</div>'
        ) : '') +

        // ── NFC Tags ──
        '<div style="border-top:1px solid var(--sm-border);margin:12px 0 8px;padding-top:12px">' +
          '<div style="font-size:13px;font-weight:600;color:var(--sm-text-secondary);margin-bottom:10px">' +
            icon('nfc') + ' ' + this._t("ui_nfc_tags") + '' +
          '</div>' +
          '<div id="nfc-tags-list" style="max-height:200px;overflow-y:auto;margin-bottom:10px"></div>' +
          '<button class="sm-btn default sm" id="btn-register-nfc-tag" style="width:100%;margin-bottom:8px">' +
            icon('plus') + ' ' + this._t("ui_register_nfc_tag") + '' +
          '</button>' +
        '</div>' +

        '<div class="dialog-footer">' +
          '<button class="btn-dialog cancel" data-action="close-dialog">' + this._t("ui_cancel") + '</button>' +
          '<button class="btn-dialog save" data-action="save-zone">' + this._t("ui_save_zone") + '</button>' +
        '</div>' +
      '</div>' +
    '</div>';
  }

  async _saveZone() {
    return this._withSaving("_zoneSaving", () => this._doSaveZone());
  }

  async _doSaveZone() {
    const root = this.shadowRoot;
    const name = root.querySelector('#zone-name')?.value?.trim();
    const type = root.querySelector('#zone-type')?.value || 'entry';
    const armModes = Array.from(root.querySelectorAll('.zone-mode-cb:checked')).map(cb => cb.value);
    const sensors = Array.from(root.querySelectorAll('.zone-sensor-cb:checked')).map(cb => cb.value);

    if (!name) { this._toast(this._t("ui_enter_zone_name"), 'warning'); return; }
    if (armModes.length === 0) { this._toast(this._t("ui_pick_arm_mode"), 'warning'); return; }

    const temp = this._tempConfig || {};
    const zoneId = temp._zoneId || ('zone_' + Date.now());

    // Collect Home Alone per-sensor config from dialog inputs (only if home_alone mode is active)
    const homeAloneSensorConfig = {};
    if (armModes.includes('home_alone')) {
      const root2 = this.shadowRoot;
      root2.querySelectorAll('.ha-sensor-cam').forEach(el => {
        const eid = el.dataset.sensorEid;
        if (!homeAloneSensorConfig[eid]) homeAloneSensorConfig[eid] = {};
        homeAloneSensorConfig[eid].home_alone_camera = el.value || null;
      });
      root2.querySelectorAll('.ha-sensor-speaker').forEach(el => {
        const eid = el.dataset.sensorEid;
        if (!homeAloneSensorConfig[eid]) homeAloneSensorConfig[eid] = {};
        homeAloneSensorConfig[eid].home_alone_tts_speaker = el.value || null;
      });
      root2.querySelectorAll('.ha-sensor-action1').forEach(el => {
        const eid = el.dataset.sensorEid;
        if (!homeAloneSensorConfig[eid]) homeAloneSensorConfig[eid] = {};
        homeAloneSensorConfig[eid].home_alone_action_1 = el.value.trim() || null;
      });
      root2.querySelectorAll('.ha-sensor-action2').forEach(el => {
        const eid = el.dataset.sensorEid;
        if (!homeAloneSensorConfig[eid]) homeAloneSensorConfig[eid] = {};
        homeAloneSensorConfig[eid].home_alone_action_2 = el.value.trim() || null;
      });
    }

    const config = {
      name,
      type,
      enabled: temp.enabled !== false,
      arm_modes: armModes,
      sensors,
      home_alone_sensor_config: homeAloneSensorConfig,
    };

    const result = await this._callWS('save_zone', { zone_id: zoneId, config });
    this._zonesRenderCache = null;
    if (result && result.success !== false) {
      // v1.4.3: Persist per-sensor auto_bypass_modes via bulk save_sensors.
      // Only sends sensors that were actually shown in this dialog (sensors
      // currently assigned to the zone) -- merging with existing config so
      // we don't accidentally clobber other sensors' settings.
      try {
        const root3 = this.shadowRoot;
        const bypassByEid = {};
        root3.querySelectorAll('.sensor-bypass-cb').forEach(cb => {
          const eid = cb.dataset.sensorEid;
          const mode = cb.dataset.mode;
          if (!bypassByEid[eid]) bypassByEid[eid] = [];
          if (cb.checked) bypassByEid[eid].push(mode);
        });
        if (Object.keys(bypassByEid).length > 0) {
          // Build full sensors map: keep all existing fields, only override
          // auto_bypass_modes for sensors that appeared in this dialog.
          const allSensors = this._data.sensors || [];
          const merged = {};
          for (const s of allSensors) {
            merged[s.entity_id] = {
              enabled: !!s.enabled,
              sensor_type: s.sensor_type,
              entry_delay: s.entry_delay !== undefined ? s.entry_delay : null,
              auto_bypass: !!s.auto_bypass,
              auto_bypass_modes: Array.isArray(s.auto_bypass_modes) ? s.auto_bypass_modes : [],
              arm_on_close: !!s.arm_on_close,
            };
            if (s.env_unmarked) merged[s.entity_id].env_unmarked = true;
            if (s.is_environmental) merged[s.entity_id].is_environmental = true;
          }
          for (const [eid, modes] of Object.entries(bypassByEid)) {
            if (!merged[eid]) merged[eid] = { enabled: true, sensor_type: 'contact' };
            merged[eid].auto_bypass_modes = modes;
          }
          await this._callWS('save_sensors', { sensors: merged });
        }
      } catch (err) {
        console.warn('[secure-me] Could not persist auto_bypass_modes:', err);
      }

      this._showDialog = null;
      this._tempConfig = null;
      this._toast((temp._zoneId ? this._t("ui_zone_updated") : this._t("ui_zone_created")), 'success');
      await this._loadData();
    } else {
      this._toast('' + this._t("ui_could_not_save_zone") + ': ' + (result?.error || this._t("ui_unknown_error")), 'error');
    }
  }

  _editZone(zoneId) {
    const zones = this._data.zones || {};
    const z = zones[zoneId];
    if (!z) return;
    this._tempConfig = {
      _zoneId: zoneId,
      name: z.name || '',
      type: z.type || 'entry',
      arm_modes: z.arm_modes || z.modes || ['away'],
      sensors: z.sensors || [],
      enabled: z.enabled !== false,
      home_alone_sensor_config: z.home_alone_sensor_config || {},
    };
    this._showDialog = 'zone';
    // Pre-load cameras and media_players for Home Alone config dropdowns
    if (!this._availableEntities.camera) this._loadEntitiesByDomain('camera');
    if (!this._availableEntities.media_player) this._loadEntitiesByDomain('media_player');
    this._render();
  }

  async _deleteZone(zoneId) {
    if (!await this._confirm(this._t("ui_delete_zone_text"), this._t("ui_delete_zone_title"))) return;
    await this._callWS('delete_zone', { zone_id: zoneId });
    this._toast(this._t("ui_zone_deleted"), 'success');
    this._zonesRenderCache = null;
    await this._loadData();
  }
};
