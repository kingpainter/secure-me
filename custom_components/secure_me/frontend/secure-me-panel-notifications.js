/**
 * Secure Me panel - notification dialog (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const NotificationsMixin = (base) => class extends base {
  async _openNotificationDialog(editId = null) {
    await this._loadNotifyServices();
    const existing = editId ? this._data.notifications[editId] : null;
    this._tempConfig = {
      _editId: editId,
      name: existing?.name || '',
      trigger: existing?.trigger || 'armed',
      service: existing?.service || (this._availableServices?.[0] || 'notify.notify'),
      message: existing?.message || '',
      channels: existing?.channels || ['push'],
      enabled: existing?.enabled !== false,
      actions: existing?.actions || [],
      tts_speakers: existing?.tts_speakers || [],  // v1.4.3: [] = all speakers
      cooldown_seconds: existing?.cooldown_seconds ?? '',  // smoke / water_leak only; '' = default
    };
    this._showDialog = 'notification';
    this._render();
  }

  async _openNotificationLog() {
    const result = await this._callWS('get_notification_log', {});
    this._notifLog = result?.entries || [];
    this._showDialog = 'notif-log';
    this._render();
  }

  _renderNotificationLogDialog() {
    const rows = (this._notifLog || []).map(e => `
      <tr>
        <td style="white-space:nowrap;padding:4px 6px">${esc(e.time || '')}</td>
        <td style="padding:4px 6px">${esc(e.channel || '')}</td>
        <td style="padding:4px 6px">${esc(e.target || '')}</td>
        <td style="padding:4px 6px">${esc(e.title || '')}</td>
        <td style="padding:4px 6px;color:${e.ok ? 'var(--sm-text-secondary)' : 'var(--sm-red)'}">${e.ok ? 'OK' : 'Fejl'}</td>
        <td style="padding:4px 6px">${esc(e.detail || '')}</td>
      </tr>`).join('');
    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:860px">
          <div class="dialog-header">
            <div class="dialog-title">Notifikationslog</div>
            <button class="dialog-close" data-action="close-dialog">${icon('close')}</button>
          </div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">
            Seneste 50 forsøg. Loggen er kun i hukommelsen og nulstilles ved genstart af Home Assistant.
          </div>
          <div style="overflow:auto;max-height:60vh">
            <table style="width:100%;font-size:12px;border-collapse:collapse">
              <thead>
                <tr style="text-align:left;color:var(--sm-text-tertiary)">
                  <th style="padding:4px 6px">Tidspunkt</th>
                  <th style="padding:4px 6px">Kanal</th>
                  <th style="padding:4px 6px">Modtager</th>
                  <th style="padding:4px 6px">Titel</th>
                  <th style="padding:4px 6px">Status</th>
                  <th style="padding:4px 6px">Detalje</th>
                </tr>
              </thead>
              <tbody>${rows || '<tr><td colspan="6" style="text-align:center;padding:12px">Ingen poster endnu.</td></tr>'}</tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  async _loadNotifyServices() {
    if (this._availableServices) return;
    try {
      const result = await this._callWS('get_notify_services', {});
      this._availableServices = result?.services || ['notify.notify'];
    } catch { this._availableServices = ['notify.notify']; }
  }

  async _saveNotificationDialog() {
    return this._withSaving("_notifSaving", () => this._doSaveNotificationDialog());
  }

  async _doSaveNotificationDialog() {
    if (!this._tempConfig.name) { this._toast('Indtast et notifikationsnavn.', 'warning'); return; }
    if (!this._tempConfig.channels?.length) { this._toast('Vælg mindst én kanal.', 'warning'); return; }

    const notifId = this._tempConfig._editId || Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 10);
    const config = {
      name: this._tempConfig.name,
      trigger: this._tempConfig.trigger,
      service: this._tempConfig.service,
      message: this._tempConfig.message,
      channels: this._tempConfig.channels,
      enabled: this._tempConfig.enabled !== false,
      tts_speakers: this._tempConfig.tts_speakers || [],
    };

    const cooldownRaw = String(this._tempConfig.cooldown_seconds ?? '').trim();
    if (['smoke', 'water_leak'].includes(this._tempConfig.trigger) && cooldownRaw !== '') {
      const cooldown = Number(cooldownRaw);
      if (!Number.isInteger(cooldown) || cooldown < 0 || cooldown > 3600) {
        this._toast('Gentagelsesspærre skal være et helt tal fra 0 til 3600.', 'warning');
        return;
      }
      config.cooldown_seconds = cooldown;
    }

    const result = await this._callWS('save_notification', { notification_id: notifId, config });
    this._automationsRenderCache = null;
    if (result && result.success !== false) {
      this._showDialog = null;
      this._tempConfig = null;
      await this._loadData();
      this._toast('Notifikation gemt!', 'success');
    } else {
      this._toast('Kunne ikke gemme: ' + (result?.error || 'Ukendt fejl'), 'error');
    }
  }

  async _deleteNotification(notifId) {
    if (!notifId) return;
    const result = await this._callWS('delete_notification', { notification_id: notifId });
    this._automationsRenderCache = null;
    if (result && result.success !== false) {
      await this._loadData();
      this._toast('Notifikation slettet.', 'success');
    } else {
      this._toast('Kunne ikke slette notifikation.', 'error');
    }
  }

  _renderNotificationDialog() {
    const tc = this._tempConfig || {};
    const services = this._availableServices || ['notify.notify'];
    const channels = tc.channels || ['push'];
    const hasPush = channels.includes('push');
    const hasTTS  = channels.includes('tts');
    const ttsEnabled = this._data.modules?.tts?.enabled;

    const TRIGGERS = [
      { value: 'armed',             label: 'Armed (any mode)' },
      { value: 'disarmed',          label: 'Disarmed' },
      { value: 'triggered',         label: 'Triggered' },
      { value: 'arming',            label: 'Arming (exit delay)' },
      { value: 'pending',           label: 'Pending (entry delay)' },
      { value: 'low_battery',       label: 'Low Battery' },
      { value: 'smoke',             label: 'Smoke detected (critical)' },
      { value: 'water_leak',        label: 'Water leak (critical)' },
      { value: 'home_alone_action', label: 'Home Alone quick message' },
    ];

    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:500px">
          <div class="dialog-header">
            <div class="dialog-title">${tc._editId ? 'Rediger' : 'Tilføj'} notifikation</div>
            <button class="dialog-close" data-action="close-dialog">${icon('close')}</button>
          </div>

          <div class="form-group">
            <label class="form-label">Navn</label>
            <input type="text" class="form-input" id="notif-name"
                   placeholder="f.eks. Push ved tilkobling Borte" value="${esc(tc.name || '')}">
          </div>

          <div class="form-group">
            <label class="form-label">Udløser</label>
            <select class="form-select" id="notif-trigger">
              ${TRIGGERS.map(t => `<option value="${t.value}" ${tc.trigger===t.value?'selected':''}>${t.label}</option>`).join('')}
            </select>
          </div>

          <div class="form-group">
            <label class="form-label">Besked</label>
            <input type="text" class="form-input" id="notif-message"
                   placeholder="e.g. Alarm armed by {armed_by}" value="${tc.message || ''}">
            <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:4px">
              Variables: {state} {armed_by} {disarmed_by} {triggered_by} {sensor_list} {count}
            </div>
          </div>

          <div class="form-group">
            <label class="form-label">Gentagelsesspærre (sekunder)</label>
            <input type="number" class="form-input" id="notif-cooldown_seconds" min="0" max="3600" step="1"
                   placeholder="120" value="${esc(String(tc.cooldown_seconds ?? ''))}">
            <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:4px">
              Kun for Røg og Vand (kritisk). Gentagne alarmer fra samme sensor inden for denne tid sender ikke push eller TTS igen. Tom = 120. 0 = ingen spærre.
            </div>
          </div>

          <div class="form-group">
            <label class="form-label">Kanaler</label>
            <div style="display:flex;gap:12px;flex-wrap:wrap">
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:14px">
                <input type="checkbox" id="notif-ch-push" ${hasPush?'checked':''}>
                ${icon('bell')} Mobile push
              </label>
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-size:14px;${!ttsEnabled?'opacity:0.5':''}"
                     title="${!ttsEnabled?'Aktiver TTS-modulet først':''}">
                <input type="checkbox" id="notif-ch-tts" ${hasTTS?'checked':''} ${!ttsEnabled?'disabled':''}>
                ${icon('speaker')} TTS voice
              </label>
            </div>
            ${!ttsEnabled ? '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:4px">TTS-kanal kræver at TTS-modulet er aktiveret.</div>' : ''}
          </div>

          ${hasTTS && ttsEnabled && this._speakerProfiles?.length > 0 ? `
          <div class="form-group" id="notif-tts-speakers" style="padding:10px;background:rgba(255,255,255,0.03);border:1px solid var(--sm-border);border-radius:8px">
            <label class="form-label" style="font-size:11px;margin-bottom:6px">TTS Speakers (all selected = use all)</label>
            <div style="display:flex;flex-wrap:wrap;gap:6px">
              ${(this._speakerProfiles || []).map(p => {
                const selected = !tc.tts_speakers?.length || tc.tts_speakers.includes(p.entity_id);
                return '<label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer;background:rgba(255,255,255,0.05);padding:3px 8px;border-radius:6px">' +
                  '<input type="checkbox" class="notif-tts-sp" data-sp-eid="' + p.entity_id + '" ' + (selected ? 'checked' : '') + '>' +
                  (p.name || p.entity_id) + '</label>';
              }).join('')}
            </div>
          </div>
          ` : ''}

          <div class="form-group" id="notif-service-group" style="${!hasPush?'display:none':''}">
            <label class="form-label">Notifikationstjeneste</label>
            <select class="form-select" id="notif-service">
              ${services.map(s => `<option value="${s}" ${tc.service===s?'selected':''}>${s}</option>`).join('')}
            </select>
          </div>

          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="cancel-dialog">Annuller</button>
            <button class="btn-dialog save" data-action="save-notification-dialog">Gem</button>
          </div>
        </div>
      </div>
    `;
  }
};
