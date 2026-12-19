/**
 * Secure Me panel - TTS dialog and speaker profiles (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const TTSMixin = (base) => class extends base {
  async _openTTSConfig() {
    await this._loadEntitiesByDomain('media_player');
    await this._loadEntitiesByDomain('tts');

    const currentConfig = this._data.modules.tts?.config || this._data.modules.tts || {};
    this._tempConfig = {
      entities: currentConfig.entities || [],
      tts_service: currentConfig.tts_service || 'tts.cloud_say',
      language: currentConfig.language || 'da',
      volume: currentConfig.volume !== undefined ? Math.round(currentConfig.volume * 100) : 50,
      custom_messages: (currentConfig.custom_messages || []).map(m => ({...m})),
      // v1.4.3: speaker profiles
      speaker_profiles: (this._speakerProfiles || []).map(p => ({...p})),
    };

    this._showDialog = 'tts';
    const dlgMount = this.shadowRoot?.getElementById('shell-dialog-mount');
    if (dlgMount) dlgMount.dataset.currentDialog = '';
    this._render();
  }

  _removeTTSEntity(entityId) {
    this._tempConfig.entities = this._tempConfig.entities.filter(e => e !== entityId);
    this._patchTTSDialog();
  }

  _addSpeakerProfile(entityId) {
    if (!entityId) return;
    const existing = (this._tempConfig.speaker_profiles || []).find(p => p.entity_id === entityId);
    if (existing) return;
    const avail = this._availableEntities.media_player || [];
    const entity = avail.find(e => e.entity_id === entityId);
    this._tempConfig.speaker_profiles = this._tempConfig.speaker_profiles || [];
    this._tempConfig.speaker_profiles.push({
      entity_id: entityId,
      name: entity?.name || entityId,
      volume: 0.5,
      tts_service: 'tts.cloud_say',
      tts_entity: 'tts.home_assistant_cloud',
    });
    this._rebuildDialog();
  }

  _removeSpeakerProfile(entityId) {
    this._tempConfig.speaker_profiles = (this._tempConfig.speaker_profiles || [])
      .filter(p => p.entity_id !== entityId);
    this._rebuildDialog();
  }

  _updateSpeakerProfile(entityId, field, value) {
    const profile = (this._tempConfig.speaker_profiles || []).find(p => p.entity_id === entityId);
    if (!profile) return;
    if (field === 'volume') {
      profile.volume = parseFloat(value) / 100;
    } else {
      profile[field] = value;
    }
    // Update volume label inline without full rebuild
    if (field === 'volume') {
      const dlg = this.shadowRoot?.getElementById('shell-dialog-mount');
      const label = dlg?.querySelector('[data-vol-label="' + entityId + '"]');
      if (label) label.textContent = value + '%';
    }
  }

  _updateCustomMessageSpeakers(msgId, entityId, checked) {
    const msg = this._tempConfig?.custom_messages?.find(m => m.id === msgId);
    if (!msg) return;
    msg.speakers = msg.speakers || [];
    if (checked) {
      if (!msg.speakers.includes(entityId)) msg.speakers.push(entityId);
    } else {
      msg.speakers = msg.speakers.filter(s => s !== entityId);
    }
  }

  _patchTTSDialog() {
    const dialogMount = this.shadowRoot.getElementById('shell-dialog-mount');
    if (!dialogMount) { this._render(); return; }
    const availableMP = this._availableEntities.media_player || [];
    const selectedEntities = this._tempConfig.entities;
    const unselected = availableMP.filter(e => !selectedEntities.includes(e.entity_id));
    const chipsEl = dialogMount.querySelector('[data-tts-chips]');
    if (chipsEl) {
      chipsEl.innerHTML = selectedEntities.length === 0
        ? '<div style="text-align:center;color:var(--sm-text-tertiary);padding:16px;font-size:12px">' + this._t("ui_tts_no_speakers") + '</div>'
        : selectedEntities.map(entityId => {
            const entity = availableMP.find(e => e.entity_id === entityId);
            return `<span class="entity-chip">${esc(entity?.name || entityId)}<button data-action="remove-tts" data-entity="${esc(entityId)}">${icon('close')}</button></span>`;
          }).join('');
      chipsEl.querySelectorAll('[data-action="remove-tts"]').forEach(b => {
        b.addEventListener('click', () => this._removeTTSEntity(b.dataset.entity));
      });
    }
    const addSelect = dialogMount.querySelector('#tts-add-select');
    if (addSelect) {
      addSelect.innerHTML = '<option value="">' + this._t("ui_tts_add_speaker_opt") + '</option>' +
        unselected.map(e => `<option value="${e.entity_id}">${esc(e.name)} (${e.entity_id})</option>`).join('');
    }
  }

  _updateTTSField(field, value) {
    if (field === 'volume') {
      this._tempConfig.volume = parseInt(value) || 0;
    } else if (field === 'tts_service') {
      const customInput = this.shadowRoot.querySelector('#tts-service-custom');
      if (value === 'custom') {
        if (customInput) customInput.style.display = 'block';
      } else {
        if (customInput) customInput.style.display = 'none';
        this._tempConfig.tts_service = value;
      }
    } else {
      this._tempConfig[field] = value;
    }
  }

  _updateTTSCustomService(value) {
    if (value && value.trim()) {
      this._tempConfig.tts_service = value.trim();
    }
  }

  _addTTSCustomMessage() {
    const newMsg = {
      id: 'msg_' + Date.now().toString(36),
      name: 'New message',
      type: 'tts',
      trigger: 'triggered',
      message: '',
      media_url: '',
      media_content_type: 'music',
      enabled: true,
    };
    this._tempConfig.custom_messages.push(newMsg);
    this._rebuildDialog();
  }

  _removeTTSCustomMessage(id) {
    this._tempConfig.custom_messages = this._tempConfig.custom_messages.filter(m => m.id !== id);
    this._rebuildDialog();
  }

  _rebuildDialog() {
    // Force dialog rebuild by resetting currentDialog marker,
    // then render (which rebuilds HTML) and attaches fresh listeners.
    const dlg = this.shadowRoot?.getElementById('shell-dialog-mount');
    if (dlg) {
      const scrollTop = dlg.querySelector('.config-dialog')?.scrollTop || 0;
      dlg.dataset.currentDialog = '';
      this._render();
      requestAnimationFrame(() => {
        const d = dlg.querySelector('.config-dialog');
        if (d && scrollTop) d.scrollTop = scrollTop;
      });
    } else {
      this._render();
    }
  }

  _updateTTSCustomMessage(id, field, value) {
    const msg = this._tempConfig.custom_messages.find(m => m.id === id);
    if (msg) {
      msg[field] = value;
      // Re-render only if type changes (shows/hides fields)
      if (field === 'type') this._rebuildDialog();
    }
  }

  async _testTTSMessage(message) {
    if (!message) { this._toast(this._t("ui_tts_enter_msg"), 'warning'); return; }
    const result = await this._callWS('test_tts', { message });
    if (result && result.success !== false) {
      this._toast(this._t("ui_tts_test_sent"), 'success');
    } else {
      this._toast(this._t("ui_tts_test_failed") + (result?.error || this._t("ui_tts_module_not_enabled")), 'error');
    }
  }

  async _saveTTSConfig() {
    return this._withSaving("_ttsSaving", () => this._doSaveTTSConfig());
  }

  async _doSaveTTSConfig() {
    const config = {
      enabled: true,
      entities: this._tempConfig.entities,
      tts_service: this._tempConfig.tts_service || 'tts.cloud_say',
      language: this._tempConfig.language || 'da',
      volume: (this._tempConfig.volume ?? 50) / 100,
      custom_messages: this._tempConfig.custom_messages || [],
    };

    // Save TTS module config and speaker profiles in parallel
    const [result, spResult] = await Promise.all([
      this._callWS('save_module', { module_id: 'tts', config }),
      this._callWS('save_speaker_profiles', { profiles: this._tempConfig.speaker_profiles || [] }),
    ]);

    // F-10: report success only when both the TTS config and the profiles were saved
    const profilesOk = spResult && spResult.success !== false;
    if (result && result.success !== false && profilesOk) {
      this._speakerProfiles = this._tempConfig.speaker_profiles || [];
      this._showDialog = null;
      this._tempConfig = null;
      await this._loadData();
      this._toast(this._t("ui_tts_config_saved"), 'success');
    } else {
      const err = result?.error || spResult?.error || this._t("ui_unknown_error");
      this._toast(this._t("ui_tts_could_not_save") + err, 'error');
    }
  }

  _renderTTSDialog() {
    const tc               = this._tempConfig || {};
    const profiles         = tc.speaker_profiles || [];
    const customMessages   = tc.custom_messages || [];
    const availableMP      = this._availableEntities.media_player || [];
    const unselected       = availableMP.filter(e => !profiles.some(p => p.entity_id === e.entity_id));
    const knownServices    = ['tts.cloud_say','tts.google_translate_say','tts.google_say','tts.piper','tts.voice_rss'];
    const isCustomService  = tc.tts_service && !knownServices.includes(tc.tts_service);

    const TRIGGERS = [
      { value: 'armed_away',       label: 'Armed Away' },
      { value: 'armed_home',       label: 'Armed Home' },
      { value: 'armed_night',      label: 'Armed Night' },
      { value: 'armed_vacation',   label: 'Armed Vacation' },
      { value: 'armed_home_alone', label: 'Home Alone' },
      { value: 'disarmed',         label: 'Disarmed' },
      { value: 'triggered',        label: 'Triggered' },
      { value: 'arming',           label: 'Arming (exit delay)' },
      { value: 'pending',          label: 'Pending (entry delay)' },
    ];

    const speakerCheckboxes = (msgId, msgSpeakers) =>
      profiles.length === 0
        ? '<div style="font-size:11px;color:var(--sm-text-tertiary)">' + this._t("ui_tts_no_profiles_cfg") + '</div>'
        : '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px">' +
          profiles.map(p => {
            const checked = !msgSpeakers || msgSpeakers.length === 0 || msgSpeakers.includes(p.entity_id);
            return '<label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer;background:rgba(255,255,255,0.05);padding:3px 8px;border-radius:6px">' +
              '<input type="checkbox" data-msg-speaker-id="' + msgId + '" data-msg-speaker-eid="' + p.entity_id + '" ' + (checked ? 'checked' : '') + '>' +
              (p.name || p.entity_id) +
              '</label>';
          }).join('') +
          '</div>';

    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:580px">
          <div class="dialog-header">
            <div class="dialog-title">${this._t("ui_tts_module_title")}</div>
            <button class="dialog-close" data-action="close-dialog">${icon('close')}</button>
          </div>

          <!-- GLOBAL SETTINGS -->
          <div class="form-group">
            <label class="form-label">${this._t("ui_tts_default_service")}</label>
            <select class="form-select" data-tts-field="tts_service" id="tts-service-select">
              <option value="tts.cloud_say" ${(tc.tts_service||'tts.cloud_say')==='tts.cloud_say'?'selected':''}>tts.cloud_say (Nabu Casa)</option>
              <option value="tts.google_translate_say" ${tc.tts_service==='tts.google_translate_say'?'selected':''}>tts.google_translate_say</option>
              <option value="tts.google_say" ${tc.tts_service==='tts.google_say'?'selected':''}>tts.google_say (Cast)</option>
              <option value="tts.piper" ${tc.tts_service==='tts.piper'?'selected':''}>tts.piper (local)</option>
              <option value="custom" ${isCustomService?'selected':''}>Brugerdefineret...</option>
            </select>
            ${isCustomService ? `<input type="text" class="form-input" id="tts-service-custom" style="margin-top:6px" placeholder="e.g. tts.my_custom_say" value="${tc.tts_service||''}">` : `<input type="text" class="form-input" id="tts-service-custom" style="margin-top:6px;display:none" placeholder="e.g. tts.my_custom_say">`}
          </div>

          <div class="form-group">
            <label class="form-label">${this._t("ui_tts_language")}</label>
            <select class="form-select" data-tts-field="language">
              <option value="da" ${(tc.language||'da')==='da'?'selected':''}>${this._t("ui_tts_lang_da")}</option>
              <option value="en" ${tc.language==='en'?'selected':''}>${this._t("ui_tts_lang_en")}</option>
              <option value="de" ${tc.language==='de'?'selected':''}>Tysk</option>
              <option value="sv" ${tc.language==='sv'?'selected':''}>Svensk</option>
              <option value="nb" ${tc.language==='nb'?'selected':''}>Norsk</option>
            </select>
          </div>

          <!-- SPEAKER PROFILES -->
          <div class="form-group">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <label class="form-label" style="margin:0">${this._t("ui_tts_speaker_profiles")}</label>
              <select class="form-select" id="sp-add-select" style="max-width:220px;font-size:12px">
                <option value="">${this._t("ui_tts_add_speaker_opt")}</option>
                ${unselected.map(e => `<option value="${e.entity_id}">${esc(e.name)}</option>`).join('')}
              </select>
            </div>

            ${profiles.length === 0
              ? `<div style="text-align:center;color:var(--sm-text-tertiary);padding:16px;border:1px dashed var(--sm-border);border-radius:8px;font-size:12px">
                   ${this._t("ui_tts_no_profiles_yet")}
                 </div>`
              : profiles.map(p => {
                  const vol = Math.round((p.volume || 0.5) * 100);
                  const spServices = ['tts.cloud_say','tts.google_translate_say','tts.google_say','tts.piper'];
                  return `<div style="border:1px solid var(--sm-border);border-radius:8px;padding:12px;margin-bottom:8px;background:rgba(255,255,255,0.03)">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                      <div>
                        <input type="text" class="form-input" style="font-size:13px;font-weight:500;width:180px"
                               placeholder="${this._t("ui_tts_profile_name_ph")}" value="${esc(p.name||'')}"
                               data-sp-eid="${p.entity_id}" data-sp-field="name">
                        <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">${p.entity_id}</div>
                      </div>
                      <button class="sm-btn ghost sm" data-sp-remove="${p.entity_id}">${icon('trash')}</button>
                    </div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                      <div>
                        <label class="form-label" style="font-size:11px">${this._t("ui_tts_service")}</label>
                        <select class="form-select" style="font-size:12px"
                                data-sp-eid="${p.entity_id}" data-sp-field="tts_service">
                          ${spServices.map(s => `<option value="${s}" ${p.tts_service===s?'selected':''}>${s}</option>`).join('')}
                        </select>
                      </div>
                      <div>
                        <label class="form-label" style="font-size:11px">Volume: <span data-vol-label="${p.entity_id}">${vol}</span>%</label>
                        <input type="range" class="form-slider" min="0" max="100" step="5"
                               value="${vol}" data-sp-eid="${p.entity_id}" data-sp-field="volume">
                      </div>
                    </div>
                  </div>`;
                }).join('')
            }
          </div>

          <!-- CUSTOM MESSAGES -->
          <div class="form-group">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
              <label class="form-label" style="margin:0">Brugerdefinerede beskeder</label>
              <button class="sm-btn primary sm" data-action="add-tts-message">${icon('plus')} Add</button>
            </div>

            ${customMessages.length === 0
              ? `<div style="text-align:center;color:var(--sm-text-tertiary);padding:20px;border:1px dashed var(--sm-border);border-radius:8px;font-size:12px">
                   No custom messages yet. Add a message to play when the alarm changes state.
                 </div>`
              : customMessages.map((msg) => {
                  const msgSpeakers = msg.speakers || [];
                  return `<div style="border:1px solid var(--sm-border);border-radius:8px;padding:12px;margin-bottom:8px;background:rgba(255,255,255,0.03)">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
                      <input type="text" class="form-input" style="flex:1;margin-right:8px;font-size:13px"
                             placeholder="${this._t("ui_tts_msg_name_ph")}" value="${esc(msg.name||'')}"
                             data-tts-msg-id="${msg.id}" data-tts-msg-field="name">
                      <label style="display:flex;align-items:center;gap:6px;font-size:12px;margin-right:8px;cursor:pointer">
                        <span class="sm-toggle ${msg.enabled?'on':''}" data-tts-msg-toggle="${msg.id}" style="width:32px;height:18px">
                          <div class="dot"></div>
                        </span>
                      </label>
                      <button class="sm-btn ghost sm" data-tts-msg-remove="${msg.id}">${icon('trash')}</button>
                    </div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
                      <div>
                        <label class="form-label" style="font-size:11px">${this._t("ui_tts_trigger")}</label>
                        <select class="form-select" style="font-size:12px"
                                data-tts-msg-id="${msg.id}" data-tts-msg-field="trigger">
                          ${TRIGGERS.map(t => `<option value="${t.value}" ${msg.trigger===t.value?'selected':''}>${t.label}</option>`).join('')}
                        </select>
                      </div>
                      <div>
                        <label class="form-label" style="font-size:11px">Type</label>
                        <select class="form-select" style="font-size:12px"
                                data-tts-msg-id="${msg.id}" data-tts-msg-field="type">
                          <option value="tts" ${(msg.type||'tts')==='tts'?'selected':''}>TTS (text)</option>
                          <option value="media" ${msg.type==='media'?'selected':''}>Media (MP3/URL)</option>
                        </select>
                      </div>
                    </div>
                    ${(msg.type||'tts')==='tts' ? `
                      <div style="display:flex;gap:6px;margin-bottom:8px">
                        <input type="text" class="form-input" style="flex:1;font-size:12px"
                               placeholder="${this._t("ui_tts_example_enabled")}"
                               value="${msg.message||''}"
                               data-tts-msg-id="${msg.id}" data-tts-msg-field="message">
                        <button class="sm-btn default sm" data-tts-test-msg="${msg.id}" title="Test">${icon('play')}</button>
                      </div>
                    ` : `
                      <div style="margin-bottom:8px">
                        <input type="text" class="form-input" style="font-size:12px;margin-bottom:4px"
                               placeholder="${this._t("ui_tts_mp3_ph")}"
                               value="${msg.media_url||''}"
                               data-tts-msg-id="${msg.id}" data-tts-msg-field="media_url">
                      </div>
                    `}
                    <div>
                      <label class="form-label" style="font-size:11px">${this._t("ui_tts_speakers_untick")}</label>
                      ${speakerCheckboxes(msg.id, msgSpeakers)}
                    </div>
                  </div>`;
                }).join('')
            }
          </div>

          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="cancel-dialog">${this._t("ui_cancel")}</button>
            <button class="btn-dialog save" data-action="save-tts-config">${this._t("ui_save")}</button>
          </div>
        </div>
      </div>
    `;
  }
};
