/**
 * Secure Me panel - module tab, module list dialogs and camera, siren and lock rows (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { MODULE_DEFS, MODULE_LIST_SPECS, datasetKey, esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const ModulesMixin = (base) => class extends base {
  async _toggleModule(moduleId) {
    const mod = this._data.modules[moduleId];
    if (!mod) return;
    mod.enabled = !mod.enabled;
    if (mod.enabled) this._expandedModule = moduleId;
    const ok = await this._callWS("save_module", { module_id: moduleId, config: mod });
    // F-23: roll back the optimistic toggle when the save failed.
    if (ok === null) mod.enabled = !mod.enabled;
    this._modulesRenderCache = null;  // invalidate cache after save
    this._render();
  }

  _expandModule(moduleId) {
    if (this._expandedModule === moduleId) this._expandedModule = null;
    else this._expandedModule = moduleId;
    this._render();
  }

  _renderModules() {
    const cacheKey = JSON.stringify({ m: this._data.modules, h: this._data.health?.modules });
    if (this._modulesRenderKey === cacheKey && this._modulesRenderCache) return this._modulesRenderCache;
    const modules = this._data.modules || {};
    const enabledCount = Object.values(modules).filter(m => m.enabled).length;

    const html = `
      <div class="section-header">
        <h3 class="section-title">${this._t("ui_mod_title")}</h3>
        <span class="badge accent">${enabledCount} aktive</span>
      </div>

      ${Object.entries(MODULE_DEFS).map(([key, def]) => {
        const mod = modules[key] || { enabled: false };
        const expanded = this._expandedModule === key && mod.enabled;

        // v0.7.0: Module health badge from health data
        const health = this._data.health?.modules?.[key];
        const healthBadge = mod.enabled && health ? (() => {
          const s = health.status || 'unknown';
          const labels = { ok:'OK', healthy:'OK', pass:'OK', warn:'Warning', warning:'Warning', error:'Error', degraded:'Degraded', unknown:'Unknown' };
          const cls = s === 'ok' || s === 'healthy' || s === 'pass' ? 'ok'
                    : s === 'warn' || s === 'warning' ? 'warn'
                    : s === 'error' ? 'error'
                    : s === 'degraded' ? 'degraded' : 'unknown';
          const ico = cls === 'ok' ? icon('ok') : cls === 'warn' ? icon('warn') : icon('fail');
          return `<span class="module-health-badge ${cls}">${ico} ${labels[s] || s}</span>`;
        })() : '';

        return `
          <div class="sm-card" style="padding:0;overflow:hidden;
               border-color:${mod.enabled ? def.color + "33" : "var(--sm-border)"}">
            <div class="module-header ${mod.enabled ? "" : "disabled"}">
              <div class="module-icon ${mod.enabled ? "" : "disabled-icon"}"
                   data-module-expand="${key}"
                   style="background:${mod.enabled ? def.color + "22" : "rgba(255,255,255,0.05)"};
                   color:${mod.enabled ? def.color : "var(--sm-text-tertiary)"}">
                ${icon(def.icon)}
              </div>
              <div class="module-name-area" data-module-expand="${key}"
                   style="cursor:${mod.enabled ? 'pointer' : 'default'}">
                <div style="font-size:14px;font-weight:600">${this._t(def.name)}</div>
                <div style="font-size:12px;color:var(--sm-text-secondary);display:flex;align-items:center;gap:6px">
                  ${this._t(def.desc)}
                  ${healthBadge}
                </div>
              </div>
              ${mod.enabled ? `
                <button class="sm-btn ghost sm" data-module-expand="${key}"
                        style="margin-right:8px;padding:4px 10px;font-size:11px;opacity:0.7">
                  ${icon('settings')}
                </button>` : ''}
              <button class="sm-toggle ${mod.enabled ? "on" : ""}"
                      data-module-toggle="${key}">
                <div class="dot"></div>
              </button>
            </div>
            <!-- Module config opens as dialog via data-module-expand click -->
          </div>
        `;
      }).join("")}
    `;
    this._modulesRenderKey   = cacheKey;
    this._modulesRenderCache = html;
    return html;
  }

  async _loadEntitiesByDomain(domain) {
    if (!this._hass) return [];
    
    // Cache entities to avoid repeated filtering
    if (this._availableEntities[domain]) {
      return this._availableEntities[domain];
    }
    
    const entities = Object.values(this._hass.states)
      .filter(entity => entity.entity_id.startsWith(domain + '.'))
      .map(entity => ({
        entity_id: entity.entity_id,
        name: entity.attributes.friendly_name || entity.entity_id,
        state: entity.state
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
    
    this._availableEntities[domain] = entities;
    return entities;
  }

  async _loadAllEntities() {
    if (this._allEntities) return this._allEntities;
    if (!this._hass) return [];
    this._allEntities = Object.values(this._hass.states)
      .map(e => ({
        entity_id: e.entity_id,
        name: e.attributes.friendly_name || e.entity_id,
        domain: e.entity_id.split('.')[0],
        state: e.state
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
    return this._allEntities;
  }

  async _openModuleListConfig(key) {
    const spec = MODULE_LIST_SPECS[key];
    for (const d of spec.domains) await this._loadEntitiesByDomain(d);
    if (spec.allEntities) await this._loadAllEntities();
    const current = this._data.modules?.[spec.moduleId] || {};
    const rows = (current[spec.listKey] || []).map((r, i) => ({ ...r, id: r.id || Date.now() + i }));
    if (rows.length === 0) rows.push(spec.newRow());
    this._tempConfig = { [spec.listKey]: rows };
    if (spec.search?.reset) this._entitySearch = {};
    this._showDialog = key;
    this._render();
  }

  _renderModuleListDialog(key) {
    const spec = MODULE_LIST_SPECS[key];
    const rows = this._tempConfig?.[spec.listKey] || [];
    const list = rows.length === 0 && spec.emptyHtml
      ? `<div style="text-align:center;color:var(--sm-text-secondary);padding:20px;">${this._t(spec.emptyHtml)}</div>`
      : rows.map((r, idx) => this[spec.renderRow](r, idx)).join("");
    const listStyle = spec.listStyle ? ` style="${spec.listStyle}"` : "";
    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog">
          <div class="dialog-header">
            <div class="dialog-title">${this._t(spec.title)}</div>
            <button class="dialog-close" data-action="close-dialog">${icon("close")}</button>
          </div>

          ${spec.info ? this._renderModuleInfoCard(spec) : ""}

          <button class="add-item-btn" data-action="${spec.addAction}">
            ${icon("plus")} ${this._t(spec.addLabel)}
          </button>

          <div class="item-list"${listStyle}>${list}</div>

          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="cancel-dialog">${this._t("ui_cancel")}</button>
            ${spec.extraFooter ? this[spec.extraFooter]() : ""}
            <button class="btn-dialog save" data-action="${spec.saveAction}">${this._t("ui_mod_save_config")}</button>
          </div>
        </div>
      </div>
    `;
  }

  _renderModuleInfoCard(spec) {
    const n = (this._availableEntities[spec.info.domain] || []).length;
    return `
          <div class="info-card ${n > 0 ? "success" : "warning"}">
            ${n > 0
              ? `<span style="color:var(--sm-accent)">${icon("check")}</span><div>${this._t(spec.info.found, { count: n })}</div>`
              : `<span style="color:var(--sm-warning)">${icon("warn")}</span><div>${this._t(spec.info.missing)}</div>`
            }
          </div>`;
  }

  _renderSirenTestButton() {
    return `
            <button class="sm-btn ghost-outlined" data-action="quick-test-siren"
                    ${this._sirenTestRunning ? "disabled" : ""}
                    style="font-size:12px;padding:6px 12px;display:flex;align-items:center;gap:5px">
              ${icon("siren")} ${this._sirenTestRunning ? this._t("ui_mod_testing") : this._t("ui_mod_test_sound")}
            </button>`;
  }

  _addModuleListRow(key) {
    const spec = MODULE_LIST_SPECS[key];
    this._tempConfig[spec.listKey].push(spec.newRow());
    this._rebuildDialog();  // new/removed rows need fresh listeners (F-8)
  }

  _removeModuleListRow(key, id) {
    const spec = MODULE_LIST_SPECS[key];
    this._tempConfig[spec.listKey] = this._tempConfig[spec.listKey].filter((r) => r.id !== id);
    this._rebuildDialog();  // new/removed rows need fresh listeners (F-8)
  }

  _updateModuleListField(key, id, field, value) {
    const spec = MODULE_LIST_SPECS[key];
    const row = (this._tempConfig?.[spec.listKey] || []).find((r) => r.id === id);
    if (!row) return;
    const coerce = spec.coerce[field];
    row[field] = coerce ? coerce(value) : value;
  }

  async _saveModuleList(key) {
    return this._withSaving(`_${key}Saving`, () => this._doSaveModuleList(key));
  }

  async _doSaveModuleList(key) {
    const spec = MODULE_LIST_SPECS[key];
    const rows = this._tempConfig[spec.listKey];
    if (rows.some((r) => !r.entity_id)) {
      this._toast(this._t(spec.invalidMsg), "warning");
      return;
    }
    const result = await this._callWS("save_module", { module_id: spec.moduleId, config: spec.toPayload(rows) });
    if (result && result.success !== false) {
      this._showDialog = null;
      this._tempConfig = null;
      await this._loadData();
      this._toast(this._t(spec.successMsg), "success");
    } else {
      this._toast(this._t("ui_mod_could_not_save") + (result?.error || this._t("ui_unknown_error")), "error");
    }
  }

  _wireModuleListDialog(root) {
    // Entity search: filters the select options live (camera and siren)
    root.querySelectorAll(".entity-search[data-search-target]").forEach((input) => {
      input.addEventListener("keyup", () => {
        const select = root.querySelector(`#${input.dataset.searchTarget}`);
        if (!select) return;
        const filter = input.value.toLowerCase();
        select.querySelectorAll("option").forEach((option) => {
          if (option.value === "") {
            option.style.display = "";
            return;
          }
          option.style.display = option.textContent.toLowerCase().includes(filter) ? "" : "none";
        });
      });
    });

    for (const [key, spec] of Object.entries(MODULE_LIST_SPECS)) {
      const ds = datasetKey(spec.idAttr);
      root.querySelectorAll(`[data-action='${spec.addAction}']`).forEach((b) =>
        b.addEventListener("click", () => this._addModuleListRow(key)));
      root.querySelectorAll(`[data-action='${spec.saveAction}']`).forEach((b) =>
        b.addEventListener("click", () => this._saveModuleList(key)));
      root.querySelectorAll(`[data-action='${spec.removeAction}']`).forEach((b) =>
        b.addEventListener("click", () => this._removeModuleListRow(key, parseInt(b.dataset[ds]))));
      // Fields: selects, number inputs and checkboxes in each row
      root.querySelectorAll(`select[${spec.idAttr}], input[${spec.idAttr}]`).forEach((el) =>
        el.addEventListener("change", () =>
          this._updateModuleListField(key, parseInt(el.dataset[ds]), el.dataset.field,
            el.type === "checkbox" ? el.checked : el.value)));
      if (spec.radio) {
        root.querySelectorAll(`.radio-option[${spec.idAttr}]`).forEach((option) =>
          option.addEventListener("click", () => {
            const id = parseInt(option.dataset[ds]);
            this._updateModuleListField(key, id, option.dataset.field, option.dataset.value);
            root.querySelectorAll(`.radio-option[${spec.idAttr}="${id}"]`).forEach((opt) => opt.classList.remove("selected"));
            option.classList.add("selected");
            const radio = option.querySelector('input[type="radio"]');
            if (radio) radio.checked = true;
          }));
      }
      if (spec.search) {
        this._wireEntitySearchFilter(root, {
          searchAttr: spec.search.attr, searchProp: spec.search.prop,
          idAttr: spec.search.idAttr, domain: spec.search.domain,
        });
      }
      if (spec.extraAction) {
        root.querySelectorAll(`[data-action='${spec.extraAction.action}']`).forEach((b) =>
          b.addEventListener("click", () => this[spec.extraAction.method]()));
      }
    }
  }

  _renderCameraRow(camera, idx) {
    const availableCameras = this._availableEntities.camera || [];
    const availableSwitches = this._availableEntities.switch || [];
    
    return `
      <div class="item-card">
        <div class="item-header">
          <div class="item-number">Camera ${idx + 1}</div>
          <button class="delete-item-btn" data-action="remove-camera" data-camera-id="${camera.id}">
             Delete
          </button>
        </div>
        
        <div class="form-group">
          <label class="form-label">${this._t("ui_mod_camera_entity")}</label>
          <input type="text" 
                 class="entity-search" 
                 placeholder="${this._t("ui_mod_search_cameras")}"
                 data-search-target="camera-select-${camera.id}">
          <select class="form-select" 
                  id="camera-select-${camera.id}"
                  data-camera-id="${camera.id}"
                  data-field="entity_id">
            <option value="">${this._t("ui_mod_select_camera")}</option>
            ${availableCameras.map(c => `
              <option value="${c.entity_id}" ${c.entity_id === camera.entity_id ? 'selected' : ''}>
                ${c.name} (${c.entity_id})
              </option>
            `).join('')}
          </select>
        </div>
        
        <div class="form-group">
          <label class="form-label">
            POE Port Switch 
            <span class="optional-hint">(Optional)</span>
          </label>
          <select class="form-select"
                  data-camera-id="${camera.id}"
                  data-field="poe_port">
            <option value="">-- No POE Control --</option>
            ${availableSwitches
              .filter(s => s.entity_id.includes('poe') || s.entity_id.includes('port'))
              .map(s => `
                <option value="${s.entity_id}" ${s.entity_id === camera.poe_port ? 'selected' : ''}>
                  ${esc(s.name)} (${s.entity_id})
                </option>
              `).join('')}
          </select>
        </div>
        
        <div class="form-group">
          <label class="form-label">${this._t("ui_mod_rec_mode")}</label>
          <div class="radio-group">
            <div class="radio-option ${camera.recording_mode === 'disabled' ? 'selected' : ''}"
                 data-camera-id="${camera.id}"
                 data-field="recording_mode"
                 data-value="disabled">
              <input type="radio" 
                     name="mode-${camera.id}" 
                     value="disabled"
                     ${camera.recording_mode === 'disabled' ? 'checked' : ''}>
              <label>${this._t("ui_mod_disabled")}</label>
            </div>
            <div class="radio-option ${camera.recording_mode === 'continuous' ? 'selected' : ''}"
                 data-camera-id="${camera.id}"
                 data-field="recording_mode"
                 data-value="continuous">
              <input type="radio" 
                     name="mode-${camera.id}" 
                     value="continuous"
                     ${camera.recording_mode === 'continuous' ? 'checked' : ''}>
              <label>${this._t("ui_mod_continuous_rec")}</label>
            </div>
            <div class="radio-option ${camera.recording_mode === 'motion' ? 'selected' : ''}"
                 data-camera-id="${camera.id}"
                 data-field="recording_mode"
                 data-value="motion">
              <input type="radio" 
                     name="mode-${camera.id}" 
                     value="motion"
                     ${camera.recording_mode === 'motion' ? 'checked' : ''}>
              <label>${this._t("ui_mod_motion_triggered")}</label>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  _renderSirenRow(siren, idx) {
    const availableSirens       = this._availableEntities.siren         || [];
    const availableSwitches     = this._availableEntities.switch        || [];
    const availableInputBooleans = this._availableEntities.input_boolean || [];

    const domainGroups = [
      { label: 'Siren entities',                     entities: availableSirens,        domain: 'siren' },
      { label: 'Switch entities (dumb sirens)',       entities: availableSwitches,      domain: 'switch' },
      { label: 'Input Boolean (virtual triggers)',    entities: availableInputBooleans, domain: 'input_boolean' }
    ];

    const isOnOff = siren.entity_id &&
      (siren.entity_id.startsWith('switch.') || siren.entity_id.startsWith('input_boolean.'));

    const domainColor = siren.entity_id
      ? (siren.entity_id.startsWith('siren.')         ? 'var(--sm-primary)'
       : siren.entity_id.startsWith('input_boolean.') ? 'var(--sm-success)'
       :                                                 'var(--sm-warning)')
      : '';

    const domainLabel = siren.entity_id
      ? (siren.entity_id.startsWith('siren.')         ? 'siren'
       : siren.entity_id.startsWith('input_boolean.') ? 'input_boolean (on/off)'
       :                                                 'switch (on/off)')
      : '';

    return `
      <div class="item-card">
        <div class="item-header">
          <div class="item-number">Siren ${idx + 1}</div>
          <button class="delete-item-btn" data-action="remove-siren" data-siren-id="${siren.id}">${this._t("ui_mod_delete")}</button>
        </div>

        <div class="form-group">
          <label class="form-label">${this._t("ui_mod_siren_entity")}</label>
          <input type="text" class="entity-search" placeholder="${this._t("ui_mod_search_siren")}" data-search-target="siren-select-${siren.id}">
          <select class="form-select" id="siren-select-${siren.id}" data-siren-id="${siren.id}" data-field="entity_id">
            <option value="">${this._t("ui_mod_select_entity")}</option>
            ${domainGroups.map(group => group.entities.length === 0 ? '' : `
              <optgroup label="${group.label}">
                ${group.entities.map(e => `
                  <option value="${e.entity_id}" ${e.entity_id === siren.entity_id ? 'selected' : ''}>${esc(e.name)} (${e.entity_id})</option>
                `).join('')}
              </optgroup>
            `).join('')}
          </select>
          ${siren.entity_id ? `
            <div style="margin-top:6px;font-size:11px;color:var(--sm-text-tertiary)">
              Domain: <span style="font-weight:600;color:${domainColor}">${domainLabel}</span>
            </div>
          ` : ''}
        </div>

        <div class="form-group">
          <label class="form-label">${this._t("ui_mod_alarm_pattern")}</label>
          <select class="form-select" data-siren-id="${siren.id}" data-field="pattern">
            <option value="continuous" ${siren.pattern === 'continuous' ? 'selected' : ''}>${this._t("ui_mod_continuous")}</option>
            <option value="intermittent" ${siren.pattern === 'intermittent' ? 'selected' : ''}>${this._t("ui_mod_periodic")}</option>
            <option value="rapid" ${siren.pattern === 'rapid' ? 'selected' : ''}>${this._t("ui_mod_rapid")}</option>
          </select>
          ${isOnOff ? `
            <div style="margin-top:4px;font-size:11px;color:var(--sm-text-tertiary)">
              This entity type uses on/off only. Pattern has no effect.
            </div>
          ` : ''}
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
          <div class="form-group">
            <label class="form-label">${this._t("ui_duration_seconds")}</label>
            <input type="number" class="form-input" min="10" max="600" step="10" data-siren-id="${siren.id}" data-field="duration" value="${siren.duration}">
          </div>
          <div class="form-group">
            <label class="form-label">Volume (%)</label>
            <input type="number" class="form-input" min="0" max="100" step="5" data-siren-id="${siren.id}" data-field="volume" value="${siren.volume}"
              ${isOnOff ? 'disabled style="opacity:0.4"' : ''}>
          </div>
        </div>
      </div>
    `;
  }

  _renderLockRow(lock, idx) {
    const domainLocks = this._availableEntities.lock || [];
    const allEntities = this._allEntities || [];
    // F-27: the typed text is kept per row, so a re-render does not clear it.
    const searchText = (this._entitySearch || {})[`lockSearch:${lock.id}`] || "";
    const search = searchText.toLowerCase();
    const filtered = search.length > 1
      ? allEntities.filter(e => e.name.toLowerCase().includes(search) || e.entity_id.toLowerCase().includes(search)).slice(0, 20)
      : domainLocks;
    return `
          <div style="background:rgba(255,255,255,0.05);border:1px solid var(--sm-border,#333);border-radius:10px;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
              <span style="font-weight:600;font-size:14px;color:var(--sm-text,#fff);">Lock ${idx + 1}</span>
              <button data-action="remove-lock" data-lock-id="${lock.id}" style="background:rgba(255,69,58,0.15);border:1px solid #ff453a;color:#ff453a;border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px;">${this._t("ui_mod_remove")}</button>
            </div>

            <div style="margin-bottom:12px;">
              <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:6px;">${this._t("ui_mod_entity")}</label>
              ${lock.entity_id ? `<div style="padding:8px 12px;background:rgba(52,199,89,0.1);border:1px solid rgba(52,199,89,0.3);border-radius:6px;font-size:13px;color:#34c759;margin-bottom:6px;"> ${lock.entity_id}</div>` : ''}
              <div style="display:flex;gap:6px;align-items:center;margin-bottom:6px;">
                <input type="text" placeholder="${this._t("ui_mod_search_entities")}" 
                  data-lock-search="${lock.id}"
                  style="flex:1;padding:8px 12px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;" 
                  value="${esc(searchText)}">
              </div>
              <select data-lock-id="${lock.id}" data-field="entity_id" style="width:100%;padding:8px 12px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;">
                <option value="">${this._t("ui_mod_select_entity")}</option>
                ${filtered.map(e => `<option value="${e.entity_id}" ${e.entity_id === lock.entity_id ? 'selected' : ''}>${esc(e.name)} (${e.entity_id})</option>`).join('')}
                ${!filtered.find(e => e.entity_id === lock.entity_id) && lock.entity_id ? `<option value="${lock.entity_id}" selected>${lock.entity_id}</option>` : ''}
              </select>
            </div>

            <div style="margin-bottom:12px;">
              <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:8px;">${this._t("ui_mod_behaviour")}</label>
              <label style="display:flex;align-items:center;gap:8px;margin-bottom:8px;cursor:pointer;">
                <input type="checkbox" data-lock-id="${lock.id}" data-field="lock_on_arm" ${lock.lock_on_arm ? 'checked' : ''} style="width:16px;height:16px;cursor:pointer;">
                <span style="font-size:13px;color:var(--sm-text,#fff);">${this._t("ui_mod_lock_on_arm")}</span>
              </label>
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
                <input type="checkbox" data-lock-id="${lock.id}" data-field="unlock_on_disarm" ${lock.unlock_on_disarm ? 'checked' : ''} style="width:16px;height:16px;cursor:pointer;">
                <span style="font-size:13px;color:var(--sm-text,#fff);">${this._t("ui_mod_unlock_on_disarm")}</span>
              </label>
            </div>

            <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
              <div>
                <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_mod_attempts")}</label>
                <input type="number" min="0" max="10" data-lock-id="${lock.id}" data-field="retry_attempts" value="${lock.retry_attempts}" style="width:100%;padding:8px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;box-sizing:border-box;">
              </div>
              <div>
                <label style="display:block;font-size:12px;color:var(--sm-text-secondary,#999);margin-bottom:4px;">${this._t("ui_mod_retry_delay")}</label>
                <input type="number" min="0" max="60" data-lock-id="${lock.id}" data-field="retry_delay" value="${lock.retry_delay}" style="width:100%;padding:8px;background:rgba(255,255,255,0.07);border:1px solid var(--sm-border,#444);border-radius:6px;color:var(--sm-text,#fff);font-size:13px;box-sizing:border-box;">
              </div>
            </div>
          </div>`;
  }
};
