/**
 * Secure Me panel - users tab, user dialog, NFC tags and import (F-A2, phase 2)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const UsersMixin = (base) => class extends base {
  _renderUsers() {
    const users = this._data.users || {};

    return `
      <div class="section-header">
        <h3 class="section-title">Brugere & Koder</h3>
        <button class="sm-btn primary sm" data-action="add-user">
          ${icon("plus")} Tilføj bruger
        </button>
      </div>

      ${Object.entries(users).map(([id, u]) => `
        <div class="sm-card" style="padding:16px">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <div style="display:flex;align-items:center;gap:12px">
              <div class="user-avatar" style="background:${u.admin ? "var(--sm-accent-dim)" : "var(--sm-blue-dim)"};
                   color:${u.admin ? "var(--sm-accent)" : "var(--sm-blue)"}">
                ${esc((u.name || "?")[0].toUpperCase())}
              </div>
              <div>
                <div style="font-size:14px;font-weight:600">
                  ${esc(u.name || id)}
                  ${u.admin ? '<span class="badge accent" style="margin-left:8px">Admin</span>' : ""}
                </div>
                <div style="font-size:12px;color:var(--sm-text-secondary)">
                  Kode: &#8226;&#8226;&#8226;&#8226;
                </div>
                ${u.person_entity ? `
                  <div style="font-size:11px;color:var(--sm-blue);margin-top:4px">
                    Sporing: <span style="font-family:'DM Mono',monospace">${u.person_entity.replace("person.","")}</span>
                  </div>` : ""}
                <div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:5px">
                  ${u.notify_service ? `<span class="badge" style="background:var(--sm-blue-dim);color:var(--sm-blue);font-size:10px">${u.notify_service.replace('notify.','')}</span>` : '<span class="badge" style="opacity:0.4;font-size:10px">Ingen push-tjeneste</span>'}
                  ${u.receive_critical !== false ? '<span class="badge" style="background:var(--sm-red-dim);color:var(--sm-red);font-size:10px">Kritisk</span>' : ''}
                  ${u.tts_quiet_start != null && u.tts_quiet_end != null ? `<span class="badge" style="background:var(--sm-purple-dim);color:var(--sm-purple);font-size:10px">Stille ${u.tts_quiet_start}-${u.tts_quiet_end}t</span>` : ''}
                </div>
              </div>
            </div>
            <div style="display:flex;gap:6px">
              <button class="sm-btn default sm" data-edit-user="${id}">${icon("settings")} Rediger</button>
              <button class="sm-btn ghost sm" data-delete-user="${id}">${icon("trash")}</button>
            </div>
          </div>
          ${u.nfc_tag ? `
            <div class="nfc-tag">
              <span style="color:var(--sm-purple)">${icon("nfc")}</span>
              <span class="nfc-tag-id">${u.nfc_tag}</span>
              <span style="font-size:11px;color:var(--sm-text-secondary);margin-left:auto">NFC-tag</span>
            </div>
          ` : ""}
          ${u.person_entity ? `
            <div style="margin-top:8px;padding:8px 12px;border-radius:8px;background:var(--sm-blue-dim);
                        border:1px solid rgba(10,132,255,0.15);display:flex;align-items:center;gap:8px">
              <span style="color:var(--sm-blue);font-size:13px">Person-tracker tilknyttet</span>
              <span style="font-size:11px;color:var(--sm-text-secondary);font-family:'DM Mono',monospace;margin-left:auto">${u.person_entity}</span>
            </div>
          ` : ""}
        </div>
      `).join("") || '<div class="sm-card" style="text-align:center;color:var(--sm-text-secondary)">Ingen brugere oprettet endnu. Klik "Tilføj bruger" for at starte.</div>'}

      ${(() => {
        const nfcTags = this._data.nfc_tags || {};
        const tagsList = Object.entries(nfcTags).map(([tagId, tag]) => `
          <div class="sm-card" style="padding:12px 14px;background:var(--sm-purple-dim);border:1px solid rgba(124,58,237,0.15)">
            <div style="display:flex;align-items:center;gap:10px">
              <span style="color:var(--sm-purple);font-size:16px">${icon("nfc")}</span>
              <div style="flex:1;min-width:0">
                <div style="font-size:13px;font-weight:600;color:var(--sm-text)">${esc(tag.name || "Unavngivet tag")}</div>
                <div style="font-size:11px;color:var(--sm-text-secondary);font-family:'DM Mono',monospace;margin-top:2px;word-break:break-all">${tagId}</div>
              </div>
              <div style="text-align:right">
                <span class="badge" style="background:var(--sm-purple);color:white;font-size:11px">${tag.action === "disarm" ? "Fjern alarm" : "Arm Away"}</span>
              </div>
            </div>
          </div>
        `).join("");
        
        return tagsList ? `
          <div style="margin-bottom:16px">
            <h4 style="font-size:12px;font-weight:700;color:var(--sm-text-secondary);text-transform:uppercase;letter-spacing:0.08em;margin:0 0 10px 2px">Importerede NFC-tags</h4>
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-bottom:8px">
              ${tagsList}
            </div>
          </div>
        ` : "";
      })()}

      <div class="info-card info">
        <span style="color:var(--sm-blue)">${icon("nfc")}</span>
        <div style="flex:1">
          <div class="info-title" style="color:var(--sm-blue)">Importér NFC-tags</div>
          <div class="info-text">Importér eksisterende NFC-tags fra Home Assistant</div>
        </div>
        <button class="sm-btn default sm" data-action="import-nfc">Importér</button>
      </div>

    `;
  }

  _renderUserDialog() {
    const temp = this._tempConfig || {};
    const isEdit = !!temp._userId;
    const title = isEdit ? 'Rediger bruger' : 'Tilføj bruger';
    const services = this._availableServices || [];

    // Notification settings with defaults
    const ns = temp.notification_settings || {};
    const notifyService   = ns.notify_service   ?? '';
    const recvCritical    = ns.receive_critical  !== false;
    const recvAlerts      = ns.receive_alerts    !== false;
    const recvOwnActions  = ns.receive_own_actions !== false;
    const quietStart      = ns.tts_quiet_start   ?? '';
    const quietEnd        = ns.tts_quiet_end      ?? '';

    const checkRow = (id, label, checked, hint) =>
      '<label style="display:flex;align-items:center;gap:10px;cursor:pointer;padding:8px 12px;' +
      'border-radius:8px;background:rgba(255,255,255,0.03);font-size:14px;margin-bottom:4px">' +
        '<input type="checkbox" id="' + id + '"' + (checked ? ' checked' : '') + '>' +
        '<span style="flex:1">' + label + '</span>' +
        '<span style="font-size:11px;color:var(--sm-text-tertiary)">' + hint + '</span>' +
      '</label>';

    return '<div class="config-dialog-overlay">' +
      '<div class="config-dialog" style="max-width:520px">' +
        '<div class="dialog-header">' +
          icon('user') +
          '<div class="dialog-title">' + title + '</div>' +
          '<button class="dialog-close" data-action="close-dialog">' + icon("close") + '</button>' +
        '</div>' +

        // Name
        '<div class="form-group">' +
          '<label class="form-label">Brugernavn</label>' +
          '<input type="text" class="form-input" id="user-name" placeholder="f.eks. Flemming, Lucas" value="' + esc(temp.name || '') + '">' +
        '</div>' +

        // Code
        '<div class="form-group">' +
          '<label class="form-label">' + (isEdit ? 'Ny adgangskode (lad stå tom for at beholde)' : 'Adgangskode (4-6 cifre)') + '</label>' +
          '<input type="password" class="form-input" id="user-code" placeholder="' + (isEdit ? 'Lad stå tom for at beholde nuværende' : 'f.eks. 1234') + '" maxlength="6" pattern="[0-9]*" inputmode="numeric" value="">' +
        '</div>' +
        '<div class="form-group">' +
          '<label class="form-label">' + (isEdit ? 'Bekræft ny kode' : 'Bekræft kode') + '</label>' +
          '<input type="password" class="form-input" id="user-code-confirm" placeholder="' + (isEdit ? 'Lad stå tom for at beholde nuværende' : 'Gentag kode') + '" maxlength="6" pattern="[0-9]*" inputmode="numeric" value="">' +
        '</div>' +

        // Admin
        '<div class="form-group">' +
          checkRow('user-admin', 'Administrator', temp.admin, 'Fuld adgang') +
        '</div>' +

        // Person tracker
        '<div class="form-group">' +
          '<label class="form-label">Tilknyt personsporing (valgfrit)</label>' +
          '<select class="form-select" id="user-person-entity">' +
            '<option value="">-- Ingen --</option>' +
            (this._availablePersons || []).map(p =>
              '<option value="' + p.entity_id + '"' + (temp.person_entity === p.entity_id ? ' selected' : '') + '>' +
                p.name + ' (' + p.entity_id + ')' +
              '</option>'
            ).join('') +
          '</select>' +
        '</div>' +

        // Koblet Home Assistant-konto (bruges til at forhindre selvsletning)
        '<div class="form-group">' +
          '<label class="form-label">Koblet Home Assistant-konto (valgfrit)</label>' +
          '<select class="form-select" id="user-ha-account">' +
            '<option value="">-- Ingen --</option>' +
            (this._availableHaUsers || []).map(u =>
              '<option value="' + u.id + '"' + (temp.ha_user_id === u.id ? ' selected' : '') + '>' +
                String(u.name || u.id).replace(/&/g, '&amp;').replace(/</g, '&lt;') +
              '</option>'
            ).join('') +
          '</select>' +
          '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:4px">' +
            'Brugeren kan ikke slette sig selv via panelet, så længe kontoen er koblet.' +
          '</div>' +
        '</div>' +

        // ── Notification Settings ──
        '<div style="border-top:1px solid var(--sm-border);margin:12px 0 8px;padding-top:12px">' +
          '<div style="font-size:13px;font-weight:600;color:var(--sm-text-secondary);margin-bottom:10px">' +
            icon('bell') + ' Notifikationsindstillinger' +
          '</div>' +

          '<div class="form-group">' +
            '<label class="form-label">Push-notifikationstjeneste</label>' +
            '<select class="form-select" id="user-notify-service">' +
              '<option value="">-- Ingen (brug notifikationens standard) --</option>' +
              services.map(s =>
                '<option value="' + s + '"' + (notifyService === s ? ' selected' : '') + '>' + s + '</option>'
              ).join('') +
            '</select>' +
            '<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:4px">' +
              'Personlig push-tjeneste, f.eks. notify.mobile_app_flemming' +
            '</div>' +
          '</div>' +

          checkRow('user-recv-critical',   'Modtag kritiske alarmer',    recvCritical,   'Udløst / røg / vand / indgangsforsinkelse') +
          checkRow('user-recv-alerts',      'Modtag systemadvarsler',      recvAlerts,     'Lavt batteri, fejl ved tilkobling') +
          checkRow('user-recv-own-actions', 'Modtag egne til-/frakoblinger',     recvOwnActions, 'Bekræftelse når du til- eller frakobler') +

          // TTS quiet hours
          '<div style="margin-top:10px">' +
            '<label class="form-label">TTS-stilletimer (valgfrit)</label>' +
            '<div style="display:flex;align-items:center;gap:8px">' +
              '<input type="number" class="form-input" id="user-tts-quiet-start" min="0" max="23" placeholder="22" ' +
                'value="' + quietStart + '" style="width:70px;text-align:center">' +
              '<span style="color:var(--sm-text-tertiary)">til</span>' +
              '<input type="number" class="form-input" id="user-tts-quiet-end" min="0" max="23" placeholder="7" ' +
                'value="' + quietEnd + '" style="width:70px;text-align:center">' +
              '<span style="font-size:11px;color:var(--sm-text-tertiary)">time (0-23). TTS er tavs i denne periode.</span>' +
            '</div>' +
          '</div>' +
        '</div>' +

        '<div class="dialog-footer">' +
          '<button class="btn-dialog cancel" data-action="close-dialog">Annuller</button>' +
          '<button class="btn-dialog save" data-action="save-user">' + (isEdit ? 'Gem ændringer' : 'Gem bruger') + '</button>' +
        '</div>' +
      '</div>' +
    '</div>';
  }

  async _loadHaUsers() {
    try {
      const result = await this._callWS('get_ha_users');
      this._availableHaUsers = result?.users || [];
    } catch (e) {
      this._availableHaUsers = [];
    }
  }

  async _saveUser() {
    return this._withSaving("_userSaving", () => this._doSaveUser());
  }

  async _doSaveUser() {
    const root = this.shadowRoot;
    const name        = root.querySelector('#user-name')?.value?.trim();
    const code        = root.querySelector('#user-code')?.value?.trim();
    const codeConfirm = root.querySelector('#user-code-confirm')?.value?.trim();
    const admin       = root.querySelector('#user-admin')?.checked || false;
    const personEntity = root.querySelector('#user-person-entity')?.value || null;
    const haUserId     = root.querySelector('#user-ha-account')?.value || null;
    const isEdit      = !!this._tempConfig?._userId;
    const userId      = this._tempConfig?._userId || '';

    // Notification settings
    const notifyService  = root.querySelector('#user-notify-service')?.value || '';
    const recvCritical   = root.querySelector('#user-recv-critical')?.checked !== false;
    const recvAlerts     = root.querySelector('#user-recv-alerts')?.checked !== false;
    const recvOwnActions = root.querySelector('#user-recv-own-actions')?.checked !== false;
    const quietStartRaw  = root.querySelector('#user-tts-quiet-start')?.value;
    const quietEndRaw    = root.querySelector('#user-tts-quiet-end')?.value;
    const ttsQuietStart  = quietStartRaw !== '' && quietStartRaw !== null ? parseInt(quietStartRaw) : null;
    const ttsQuietEnd    = quietEndRaw   !== '' && quietEndRaw   !== null ? parseInt(quietEndRaw)   : null;

    if (!name) { this._toast('Indtast et brugernavn.', 'warning'); return; }

    const notificationSettings = {
      notify_service:    notifyService,
      receive_critical:  recvCritical,
      receive_alerts:    recvAlerts,
      receive_own_actions: recvOwnActions,
      tts_quiet_start:   ttsQuietStart,
      tts_quiet_end:     ttsQuietEnd,
    };

    if (isEdit) {
      if (code) {
        if (code.length < 4) { this._toast('Koden skal være mindst 4 cifre.', 'warning'); return; }
        if (code !== codeConfirm) { this._toast('Koderne matcher ikke.', 'warning'); return; }
        if (!/^[0-9]+$/.test(code)) { this._toast('Koden må kun bestå af tal.', 'warning'); return; }
      }
      const existing = this._data.users[userId] || {};
      const config = {
        ...existing,
        name,
        admin,
        person_entity: personEntity || null,
        ha_user_id: haUserId,
        ...notificationSettings,
      };
      if (code) config.code = code;

      const result = await this._callWS('save_user', { user_id: userId, config });
      if (result && result.success !== false) {
        this._showDialog = null;
        this._tempConfig = null;
        await this._loadData();
        this._toast('Bruger opdateret', 'success');
      } else {
        this._toast('Kunne ikke opdatere bruger: ' + (result?.error || 'Ukendt fejl'), 'error');
      }
    } else {
      if (!code || code.length < 4) { this._toast('Koden skal være mindst 4 cifre.', 'warning'); return; }
      if (code !== codeConfirm) { this._toast('Koderne matcher ikke.', 'warning'); return; }
      if (!/^[0-9]+$/.test(code)) { this._toast('Koden må kun bestå af tal.', 'warning'); return; }

      const config = {
        name,
        code,
        admin,
        nfc_tag: null,
        person_entity: personEntity || null,
        ha_user_id: haUserId,
        ...notificationSettings,
      };
      const result = await this._callWS('save_user', { user_id: '', config });
      if (result && result.success !== false) {
        this._showDialog = null;
        this._tempConfig = null;
        await this._loadData();
        this._toast('Bruger gemt!', 'success');
      } else {
        this._toast('Kunne ikke gemme bruger: ' + (result?.error || 'Ukendt fejl'), 'error');
      }
    }
  }

  async _deleteUser(userId) {
    if (!await this._confirm('Denne bruger vil blive fjernet permanent.', 'Slet bruger?')) return;
    try {
      await this._callWS('delete_user', { user_id: userId });
    } catch (err) {
      this._toast(err?.message || 'Kunne ikke slette bruger', 'error');
      return;
    }
    this._toast('Bruger slettet', 'success');
    await this._loadData();
  }

  async _showNFCRegisterDialog(userId) {
    if (!userId) {
      this._toast('Gem brugeren først', 'warning');
      return;
    }

    const actions = [
      { value: 'disarm', label: 'Disarm (lås op)' },
      { value: 'arm_away', label: 'Arm Away (lås)' }
    ];

    const html = `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:420px">
          <div class="dialog-header">
            <span style="font-size:20px">${icon('nfc')}</span>
            <div class="dialog-title">Registrer NFC-tag</div>
            <button class="dialog-close" data-action="close-nfc-dialog">${icon('close')}</button>
          </div>
          
          <div style="padding:16px;border-bottom:1px solid var(--sm-border)">
            <div style="font-size:12px;color:var(--sm-text-tertiary);margin-bottom:12px">Vælg en handling, og scan derefter tagget med dit iPhone</div>
            <div style="display:flex;gap:8px;flex-direction:column">
              ${actions.map(a => `
                <button class="nfc-action-btn" data-nfc-action="${a.value}" 
                  style="padding:12px;border-radius:8px;
                  color:var(--sm-text);cursor:pointer;font-weight:500;transition:all 0.2s">
                  ${a.label}
                </button>
              `).join('')}
            </div>
          </div>
          
          <div id="nfc-status" style="padding:16px;text-align:center;color:var(--sm-text-tertiary);display:none">
            <div style="font-size:13px;margin-bottom:12px">Venter på tag scan...</div>
            <div style="font-size:12px">Hold dit iPhone tæt på tagget</div>
          </div>
          
          <div class="dialog-footer" id="nfc-footer">
            <button class="btn-dialog cancel" data-action="close-nfc-dialog">Annuller</button>
          </div>
        </div>
      </div>
    `;

    this._showDialog = 'nfc-register';
    this.shadowRoot.querySelector('.panel-topbar')?.insertAdjacentHTML('afterend', html);
    
    // Attach action handlers
    this.shadowRoot.querySelectorAll('.nfc-action-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        const action = btn.dataset.nfcAction;
        btn.parentElement.style.display = 'none';
        this.shadowRoot.querySelector('#nfc-status').style.display = 'block';
        const tagId = await this._waitForNFCTagScan();
        
        if (!tagId) {
          // User cancelled
          this.shadowRoot.querySelector('[data-action="close-nfc-dialog"]')?.click();
          return;
        }
        
        // Ask for tag name
        const tagName = prompt('Taggets navn (f.eks. "Nøgle, lommebog")', '') || tagId;
        
        // Save the tag
        const requiresPin = confirm('Kræv PIN-kode ved scanning af dette tag?');
        const success = await this._callWS('register_nfc_tag', {
          tag_id: tagId,
          user_id: userId,
          action: action,
          name: tagName,
          requires_pin: requiresPin
        });
        
        if (success) {
          this._toast('NFC-tag registreret', 'success');
          this.shadowRoot.querySelector('[data-action="close-nfc-dialog"]')?.click();
          await this._loadData();
          // Refresh user dialog
          const userBtn = this.shadowRoot.querySelector('[data-edit-user="' + userId + '"]');
          if (userBtn) userBtn.click();
        } else {
          this._toast('Fejl ved registrering af tag', 'error');
        }
      });
    });
    
    // Close handler
    this.shadowRoot.querySelectorAll('[data-action="close-nfc-dialog"]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.shadowRoot.querySelector('.config-dialog-overlay')?.remove();
        this._showDialog = null;
      });
    });
  }

  async _waitForNFCTagScan() {
    return new Promise((resolve) => {
      const timeout = setTimeout(() => {
        if (unsub) unsub();
        this._toast('Tag scan timeout', 'warning');
        resolve(null);
      }, 30000); // 30 second timeout

      let unsub;
      
      // Subscribe to tag_scanned events from Home Assistant
      if (!this._hass) {
        resolve(null);
        return;
      }

      unsub = this._hass.connection.subscribeEvents(
        (event) => {
          clearTimeout(timeout);
          if (unsub) unsub();
          const tagId = event.data?.tag_id;
          resolve(tagId || null);
        },
        'tag_scanned'
      );
    });
  }

  async _deleteNFCTag(userId, tagId) {
    if (!await this._confirm('Dette NFC-tag vil blive fjernet.', 'Slet tag?')) return;
    
    const success = await this._callWS('delete_nfc_tag', { tag_id: tagId });
    
    if (success) {
      this._toast('NFC-tag slettet', 'success');
      await this._loadData();
      // Refresh user dialog
      const userBtn = this.shadowRoot.querySelector('[data-edit-user="' + userId + '"]');
      if (userBtn) userBtn.click();
    } else {
      this._toast('Fejl ved sletning af tag', 'error');
    }
  }

  async _importNFCTags() {
    this._toast('Henter eksisterende NFC-tags fra Home Assistant...', 'info');
    
    // Call the WebSocket endpoint to get available HA tags
    const haTags = await this._callWS('get_ha_nfc_tags', {});
    
    if (!haTags || haTags.length === 0) {
      this._toast('Ingen NFC-tags fundet i Home Assistant', 'info');
      return;
    }

    // Get already registered tags to avoid duplicates
    const registeredTags = this._data.nfc_tags || {};
    const unregisteredTags = haTags.filter(tag => !registeredTags[tag]);

    if (unregisteredTags.length === 0) {
      this._toast('Alle HA tags er allerede registreret', 'info');
      return;
    }

    // Show import dialog
    const html = `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:500px">
          <div class="dialog-header">
            <span style="font-size:20px">${icon('nfc')}</span>
            <div class="dialog-title">Importer NFC-tags</div>
            <button class="dialog-close" data-action="close-import-dialog">${icon('close')}</button>
          </div>
          
          <div style="padding:16px;border-bottom:1px solid var(--sm-border);max-height:300px;overflow-y:auto">
            <div style="font-size:12px;color:var(--sm-text-tertiary);margin-bottom:12px">
              ${unregisteredTags.length} nye tag(s) fundet. Vælg handling for hver tag:
            </div>
            <div id="import-tags-list" style="display:flex;flex-direction:column;gap:8px">
              ${unregisteredTags.map((tagId, idx) => `
                <div style="padding:10px;border:1px solid var(--sm-border);border-radius:8px;background:var(--sm-bg2)">
                  <div style="font-weight:500;color:var(--sm-text);margin-bottom:8px;font-family:'DM Mono';font-size:12px">${tagId}</div>
                  <div style="display:flex;gap:8px;margin-bottom:8px">
                    <select class="import-tag-action" data-tag-id="${tagId}" style="flex:1;padding:6px;border-radius:4px;border:1px solid var(--sm-border);background:var(--sm-bg);color:var(--sm-text)">
                      <option value="">-- Vælg handling --</option>
                      <option value="disarm">Unlock (Disarm)</option>
                      <option value="arm_away">Arm Away</option>
                    </select>
                  </div>
                  <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--sm-text)">
                    <input type="checkbox" class="import-tag-requires-pin" data-tag-id="${tagId}" />
                    <span>Kræv PIN</span>
                  </label>
                </div>
              `).join('')}
            </div>
          </div>
          
          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="close-import-dialog">Annuller</button>
            <button class="btn-dialog primary" data-action="do-import-nfc">Importer</button>
          </div>
        </div>
      </div>
    `;

    this._showDialog = 'import-nfc';
    this.shadowRoot.querySelector('.panel-topbar')?.insertAdjacentHTML('afterend', html);
    
    // Close handler
    this.shadowRoot.querySelectorAll('[data-action="close-import-dialog"]').forEach(btn => {
      btn.addEventListener("click", () => {
        this.shadowRoot.querySelector('.config-dialog-overlay')?.remove();
        this._showDialog = null;
      });
    });

    // Import handler
    const doImportBtn = this.shadowRoot.querySelector('[data-action="do-import-nfc"]');
    if (doImportBtn) {
      doImportBtn.addEventListener("click", async () => {
        const selects = this.shadowRoot.querySelectorAll('.import-tag-action');
        const tagsToImport = [];
        
        selects.forEach(sel => {
          const action = sel.value;
          if (action) {
            tagsToImport.push({
              tag_id: sel.dataset.tagId,
              action: action
            });
          }
        });

        if (tagsToImport.length === 0) {
          this._toast('Vælg mindst én handling', 'warning');
          return;
        }

        // Import selected tags (without assigning to specific user yet)
        for (const tagInfo of tagsToImport) {
          // Get requires_pin checkbox state for this tag
          const checkboxEl = this.shadowRoot.querySelector('.import-tag-requires-pin[data-tag-id="' + tagInfo.tag_id + '"]');
          const requiresPin = checkboxEl?.checked || false;
          
          const success = await this._callWS('import_nfc_tag', {
            tag_id: tagInfo.tag_id,
            action: tagInfo.action,
            name: tagInfo.tag_id,  // Use tag ID as default name
            requires_pin: requiresPin
          });

          if (!success) {
            this._toast(`Fejl ved import af ${tagInfo.tag_id}`, 'error');
            return;
          }
        }

        this._toast(`${tagsToImport.length} tag(s) importeret`, 'success');
        this.shadowRoot.querySelector('[data-action="close-import-dialog"]')?.click();
        await this._loadData();
      });
    }
  }
};
