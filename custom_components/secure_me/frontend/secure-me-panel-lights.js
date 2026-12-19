/**
 * Secure Me panel - lights dialog and light picker (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const LightsMixin = (base) => class extends base {
  async _openLightsConfig() {
    await this._loadEntitiesByDomain('light');
    await this._loadAllEntities();
    const cur = this._data.modules?.lights || {};
    this._tempConfig = {
      entities: cur.entities || [],
      steady_entities: cur.steady_entities || [],
      arm_action: cur.arm_action || 'turn_off',
      disarm_action: cur.disarm_action || 'restore',
      trigger_flash: cur.trigger_flash !== false,
      flash_pattern: cur.flash_pattern || 'rapid',
      flash_duration: cur.flash_duration || 30
    };
    this._showDialog = 'lights';
    this._render();
  }

  _removeLightEntity(entityId) {
    this._tempConfig.entities = this._tempConfig.entities.filter(e => e !== entityId);
    this._rebuildDialog();
  }

  _updateLightsField(field, value) {
    if (field === 'trigger_flash') this._tempConfig[field] = (value === true || value === 'true');
    else if (field === 'flash_duration') this._tempConfig[field] = parseInt(value) || 30;
    else this._tempConfig[field] = value;
  }

  async _saveLightsConfig() {
    return this._withSaving('_lightsSaving', () => this._doSaveLightsConfig());
  }

  async _doSaveLightsConfig() {
    if (this._tempConfig.entities.length === 0) { this._toast(this._t("ui_lgt_min_entity"), 'warning'); return; }
    const config = { enabled: true, entities: this._tempConfig.entities, steady_entities: this._tempConfig.steady_entities || [], arm_action: this._tempConfig.arm_action, disarm_action: this._tempConfig.disarm_action, trigger_flash: this._tempConfig.trigger_flash, flash_pattern: this._tempConfig.flash_pattern, flash_duration: this._tempConfig.flash_duration };
    const result = await this._callWS('save_module', { module_id: 'lights', config });
    if (result && result.success !== false) {
      this._showDialog = null; this._tempConfig = null; await this._loadData();
      this._toast(this._t("ui_lgt_saved"), 'success');
    } else { this._toast(this._t("ui_lgt_could_not_save") + (result?.error || this._t("ui_unknown_error")), 'error'); }
  }

  _renderLightPicker(pickerId, available, accentColor) {
    // Inline multi-select picker: search box + scrollable checkbox list
    const rows = available.slice(0, 80).map(e =>
      `<label data-lp-row style="display:flex;align-items:center;gap:8px;padding:5px 8px;border-radius:5px;cursor:pointer;font-size:12px;color:var(--sm-text);">
        <input type="checkbox" data-lp-cb data-entity="${e.entity_id}" style="width:14px;height:14px;cursor:pointer;accent-color:${accentColor};">
        <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(e.name)}</span>
        <span style="font-size:10px;color:var(--sm-text-tertiary);font-family:'DM Mono',monospace;flex-shrink:0">${e.entity_id.split('.')[1]}</span>
      </label>`
    ).join('');
    return `
      <div style="position:relative;margin-top:6px;">
        <input data-lp-search="${pickerId}" type="text" placeholder="${this._t("ui_lgt_search")}" autocomplete="off"
          style="width:100%;padding:7px 10px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px 6px 0 0;color:var(--sm-text,#fff);font-size:12px;box-sizing:border-box;outline:none;">
        <div data-lp-list="${pickerId}"
          style="max-height:160px;overflow-y:auto;background:rgba(28,28,30,0.98);border:1px solid var(--sm-border,#444);border-top:none;border-radius:0 0 6px 6px;padding:2px 0;">
          ${rows || '<span style="display:block;padding:8px 10px;font-size:12px;color:var(--sm-text-tertiary);">' + this._t("ui_lgt_none_available") + '</span>'}
        </div>
        <div style="display:flex;justify-content:flex-end;margin-top:5px;">
          <button data-lp-add="${pickerId}" style="padding:5px 14px;background:${accentColor}22;border:1px solid ${accentColor}66;border-radius:6px;color:${accentColor};font-size:12px;font-weight:600;cursor:pointer;font-family:inherit;">${this._t("ui_lgt_add_selected")}</button>
        </div>
      </div>`;
  }

  _renderLightsDialog() {
    const selected = this._tempConfig?.entities || [];
    const steadySelected = this._tempConfig?.steady_entities || [];
    const domainLights = this._availableEntities.light || [];
    const allUsed = [...selected, ...steadySelected];
    const availableForFlash = domainLights.filter(l => !allUsed.includes(l.entity_id));
    const availableForSteady = domainLights.filter(l => !allUsed.includes(l.entity_id));

    const chipStyle = (color) => `display:inline-flex;align-items:center;gap:6px;padding:4px 10px;background:${color}26;border:1px solid ${color}66;border-radius:20px;font-size:12px;color:${color}`;
    const sectionBox = `padding:12px;background:rgba(255,255,255,0.03);border:1px solid var(--sm-border,#333);border-radius:8px;margin-bottom:14px`;

    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog">
          <div class="dialog-header">
            <div class="dialog-title">${this._t("ui_lgt_title")}</div>
            <button class="dialog-close" data-action="close-dialog">${icon("close")}</button>
          </div>

          <!-- ARM / DISARM behaviour -->
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px;">
            <div>
              <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_lgt_when_armed")}</label>
              <select data-lights-field="arm_action" style="width:100%;padding:8px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;">
                <option value="turn_off" ${this._tempConfig?.arm_action==='turn_off'?'selected':''}>${this._t("ui_lgt_turn_off")}</option>
                <option value="leave" ${this._tempConfig?.arm_action==='leave'?'selected':''}>${this._t("ui_lgt_leave")}</option>
              </select>
            </div>
            <div>
              <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_lgt_when_disarmed")}</label>
              <select data-lights-field="disarm_action" style="width:100%;padding:8px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;">
                <option value="restore" ${this._tempConfig?.disarm_action==='restore'?'selected':''}>${this._t("ui_lgt_restore")}</option>
                <option value="turn_on" ${this._tempConfig?.disarm_action==='turn_on'?'selected':''}>${this._t("ui_lgt_turn_on")}</option>
              </select>
            </div>
          </div>

          <!-- SECTION 1: Flash lights -->
          <div style="${sectionBox}">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
              <div style="display:flex;align-items:center;gap:8px;">
                <span style="font-size:13px;font-weight:500;color:var(--sm-text,#fff);">${this._t("ui_lgt_flash_on_alarm")}</span>
                <span style="font-size:11px;color:var(--sm-text-secondary);">(red / blue)</span>
              </div>
              <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
                <input type="checkbox" data-lights-field="trigger_flash" ${this._tempConfig?.trigger_flash?'checked':''} style="width:16px;height:16px;cursor:pointer;">
                <span style="font-size:12px;color:var(--sm-text-secondary);">${this._t("ui_lgt_enabled")}</span>
              </label>
            </div>

            <div style="min-height:36px;padding:6px;background:rgba(255,255,255,0.04);border:1px solid var(--sm-border,#333);border-radius:8px;display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
              ${selected.length === 0
                ? '<span style="color:#666;font-size:12px;padding:4px 6px;">' + this._t("ui_lgt_no_flash") + '</span>'
                : selected.map(eid => {
                    const e = domainLights.find(l => l.entity_id === eid);
                    return `<span style="${chipStyle('#ff9f0a')}">${e?.name || eid}<button data-action="remove-light" data-entity="${eid}" style="background:none;border:none;color:inherit;cursor:pointer;font-size:14px;line-height:1;padding:0;margin-left:4px;" title="Remove">&#x2715;</button></span>`;
                  }).join('')
              }
            </div>
            ${this._renderLightPicker('flash', availableForFlash, '#ff9f0a')}

            ${this._tempConfig?.trigger_flash ? `
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px;">
              <div>
                <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_lgt_flash_pattern")}</label>
                <select data-lights-field="flash_pattern" style="width:100%;padding:7px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;">
                  <option value="rapid" ${this._tempConfig?.flash_pattern==='rapid'?'selected':''}>${this._t("ui_lgt_rapid")}</option>
                  <option value="slow" ${this._tempConfig?.flash_pattern==='slow'?'selected':''}>${this._t("ui_lgt_slow")}</option>
                  <option value="intermittent" ${this._tempConfig?.flash_pattern==='intermittent'?'selected':''}>${this._t("ui_lgt_periodic")}</option>
                </select>
              </div>
              <div>
                <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_duration_seconds")}</label>
                <input type="number" min="5" max="300" data-lights-field="flash_duration" value="${this._tempConfig?.flash_duration||30}" style="width:100%;padding:7px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;box-sizing:border-box;">
              </div>
            </div>` : ''}
          </div>

          <!-- SECTION 2: Steady white lights -->
          <div style="${sectionBox}">
            <div style="margin-bottom:10px;">
              <span style="font-size:13px;font-weight:500;color:var(--sm-text,#fff);">${this._t("ui_lgt_steady_on_alarm")}</span>
              <div style="font-size:11px;color:var(--sm-text-secondary);margin-top:2px;">Turns on immediately at 100% white brightness. No flashing.</div>
            </div>

            <div style="min-height:36px;padding:6px;background:rgba(255,255,255,0.04);border:1px solid var(--sm-border,#333);border-radius:8px;display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
              ${steadySelected.length === 0
                ? '<span style="color:#666;font-size:12px;padding:4px 6px;">' + this._t("ui_lgt_no_steady") + '</span>'
                : steadySelected.map(eid => {
                    const e = domainLights.find(l => l.entity_id === eid);
                    return `<span style="${chipStyle('#64d2ff')}">${e?.name || eid}<button data-action="remove-steady-light" data-entity="${eid}" style="background:none;border:none;color:inherit;cursor:pointer;font-size:14px;line-height:1;padding:0;margin-left:4px;" title="Remove">&#x2715;</button></span>`;
                  }).join('')
              }
            </div>
            ${this._renderLightPicker('steady', availableForSteady, '#64d2ff')}
          </div>

          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="cancel-dialog">${this._t("ui_cancel")}</button>
            <button class="sm-btn ghost-outlined" data-action="quick-test-lights"
                    ${this._lightsTestRunning ? 'disabled' : ''}
                    style="font-size:12px;padding:6px 12px;display:flex;align-items:center;gap:5px">
              ${icon("bulb")} ${this._lightsTestRunning ? this._t("ui_lgt_testing") : this._t("ui_lgt_test_blink")}
            </button>
            <button class="btn-dialog save" data-action="save-lights-config">${this._t("ui_mod_save_config")}</button>
          </div>
        </div>
      </div>
    `;
  }
};
