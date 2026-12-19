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
      this._toast("Testnotifikation sendt!", "success");
    } else {
      this._toast("Kunne ikke sende: " + (result?.error || "Ukendt fejl"), "error");
    }
  }

  async _testAutomation(autoId) {
    const result = await this._callWS("test_automation", { automation_id: autoId });
    if (result && result.success) {
      this._toast("Testautomatisering udført!", "success");
    } else {
      this._toast("Kunne ikke udføre: " + (result?.error || "Ukendt fejl"), "error");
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
      <div class="sm-card" title="Sendes én gang om dagen, og kun når et batteri er under 15 %."
           style="padding:12px 14px;display:flex;align-items:center;gap:10px;margin-bottom:12px">
        <div style="flex:1;font-size:13px">Batteri-oversigt sendes kl.</div>
        <input type="time" id="digest-time" value="${digestTime}" style="font-size:13px">
        <button class="sm-btn primary sm" data-action="save-digest-time">Gem</button>
      </div>
    `;
    const __ahtml = `
      <div class="segment-control">
        <button class="segment-btn ${section === "notifications" ? "active" : ""}"
                data-auto-section="notifications">Notifikationer</button>
        <button class="segment-btn ${section === "automations" ? "active" : ""}"
                data-auto-section="automations">Automatiseringer</button>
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
                <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(n.name || 'Notifikation')}</div>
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
             <button class="sm-btn ghost sm" data-edit-notif="${id}" title="Rediger" style="padding:3px 7px">${icon('edit')}</button>
             <button class="sm-btn ghost sm" data-delete-notif="${id}" title="Slet" style="padding:3px 7px">${icon('trash')}</button>`);

          return `
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <div>
              <h3 class="section-title" style="margin:0">Systemnotifikationer</h3>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">Altid aktiv — dirigeres per bruger. Test sendes kun til admin-brugere.</div>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:16px">
            ${systemNotifs.map(systemNotifCard).join('') || '<div style="grid-column:1/-1;text-align:center;color:var(--sm-text-tertiary);font-size:12px;padding:12px">Ingen systemnotifikationer endnu.</div>'}
          </div>

          <div style="border-top:1px solid var(--sm-border);margin:16px 0 12px"></div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <div>
              <h3 class="section-title" style="margin:0">Brugerdefinerede notifikationer</h3>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">Brugerdefinerede alarmer og automatiseringer</div>
            </div>
            <div style="display:flex;gap:8px">
              <button class="sm-btn sm" data-action="open-notif-log">Log</button>
              <button class="sm-btn primary sm" data-action="add-notification">${icon('plus')} Tilføj</button>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:8px">
            ${customNotifs.map(customNotifCard).join('') || '<div style="grid-column:1/-1;text-align:center;color:var(--sm-text-tertiary);font-size:12px;padding:12px">Ingen brugerdefinerede notifikationer. Klik Tilføj for at oprette en.</div>'}
          </div>`;
        })() + `
      ` : `
        <div class="section-header">
          <h3 class="section-title">Automatiseringer</h3>
        </div>
        ${Object.entries(automations).map(([id, a]) => `
          <div class="sm-card" style="padding:16px;opacity:${a.enabled ? 1 : 0.5}">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <div>
                <div style="font-size:14px;font-weight:600">${esc(a.name || "Automatisering")}</div>
                <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:4px">
                  Udløser: <span class="badge entry">${a.trigger || "?"}</span>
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
        `).join("") || '<div class="sm-card" style="text-align:center;color:var(--sm-text-secondary)">Ingen automatiseringer oprettet endnu.</div>'}

      `}
    `;
    this._automationsRenderKey   = aCacheKey;
    this._automationsRenderCache = __ahtml;
    return __ahtml;
  }

  _renderSpecialFeatures() {
    if (this._data.autoActions === null) {
      return `<div style="padding:40px;text-align:center;color:var(--sm-text-secondary);font-size:13px">Indlæser...</div>`;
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
        <h2>Specialfunktioner</h2>
        <p>Tilstedeværelsesbaseret automatisering og Fake Presence. Hold musen over en indstilling for at se, hvad den gør.</p>
      </div>

      <!-- AUTO ACTIONS -->
      <div class="sm-card" style="padding:20px;margin-bottom:16px">
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px" ${tip("Handlinger der kører automatisk, når alle personer har forladt hjemmet.")}>
          <div style="width:38px;height:38px;border-radius:10px;background:var(--sm-accent-dim);
                      display:flex;align-items:center;justify-content:center;flex-shrink:0">
            ${icon("shield")}
          </div>
          <div style="flex:1">
            <div style="font-size:15px;font-weight:600">Auto-handlinger</div>
            <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:2px">
              Automatiske handlinger når alle personer forlader hjemmet
            </div>
          </div>
        </div>

        ${groupLabel("Når alle er væk")}

        <!-- LOCKS -->
        <div ${tip("Låser alle døre, når den sidste person er væk, efter forsinkelsen. Slå fra, hvis døre ikke skal låses automatisk.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaLockEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("lock")}
              <span style="font-size:13px;font-weight:600">Lås døre</span>
            </div>
            <button class="sm-toggle ${aaLockEnabled ? 'on' : ''}" data-aa-toggle="auto_lock_enabled" ${tip("Slå automatisk låsning til eller fra")}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaLockEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip("Ventetid fra den sidste person forlader hjemmet, til dørene låses")}>Forsinkelse: <span data-aa-value="auto_lock_delay">${delayLabel(aaLockDelay)}</span></label>
              <input type="range" min="0" max="900" step="30" value="${aaLockDelay}"
                     data-aa-range="auto_lock_delay" ${tip("Ventetid fra den sidste person forlader hjemmet, til dørene låses")}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        <!-- ALARM -->
        <div ${tip("Tilkobler alarmen i Borte-tilstand, når den sidste person er væk, efter forsinkelsen.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaAlarmEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("shield")}
              <span style="font-size:13px;font-weight:600">Tilkobl alarm (Borte)</span>
            </div>
            <button class="sm-toggle ${aaAlarmEnabled ? 'on' : ''}" data-aa-toggle="auto_alarm_enabled" ${tip("Slå automatisk tilkobling af alarmen til eller fra")}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaAlarmEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip("Ventetid fra den sidste person forlader hjemmet, til alarmen tilkobles")}>Forsinkelse: <span data-aa-value="auto_alarm_delay">${delayLabel(aaAlarmDelay)}</span></label>
              <input type="range" min="0" max="1800" step="30" value="${aaAlarmDelay}"
                     data-aa-range="auto_alarm_delay" ${tip("Ventetid fra den sidste person forlader hjemmet, til alarmen tilkobles")}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        <!-- CAMERAS -->
        <div ${tip("Aktiverer kameraerne, når den sidste person er væk, efter forsinkelsen.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaCamEnabled ? '12px' : '0'}">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("camera")}
              <span style="font-size:13px;font-weight:600">Aktivér kameraer</span>
            </div>
            <button class="sm-toggle ${aaCamEnabled ? 'on' : ''}" data-aa-toggle="auto_camera_enabled" ${tip("Slå automatisk kameraaktivering til eller fra")}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaCamEnabled ? `
            <div style="display:flex;align-items:center;gap:8px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip("Ventetid fra den sidste person forlader hjemmet, til kameraerne aktiveres")}>Forsinkelse: <span data-aa-value="auto_camera_delay">${delayLabel(aaCamDelay)}</span></label>
              <input type="range" min="0" max="300" step="10" value="${aaCamDelay}"
                     data-aa-range="auto_camera_delay" ${tip("Ventetid fra den sidste person forlader hjemmet, til kameraerne aktiveres")}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
          ` : ''}
        </div>

        ${groupLabel("Ankomst og trackere")}

        <!-- ARRIVAL CONFIRMATION -->
        <div ${tip("Venter så længe efter en ankomst, før ventende handlinger annulleres. Hindrer at GPS-udsving nulstiller timerne.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
            ${icon("user")}
            <span style="font-size:13px;font-weight:600">Bekræftelse ved ankomst</span>
            <span data-aa-value="arrival_confirmation_delay" style="font-size:11px;color:var(--sm-text-tertiary);margin-left:auto">${delayLabel(aaArrivalDelay)}</span>
          </div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">
            Vent så længe efter en person ankommer, før ventende handlinger annulleres. Forhindrer at GPS-udsving nulstiller timerne.
          </div>
          <input type="range" min="0" max="300" step="15" value="${aaArrivalDelay}"
                 data-aa-range="arrival_confirmation_delay" ${tip("Venter så længe efter en ankomst, før ventende handlinger annulleres")}
                 style="width:100%;accent-color:var(--sm-accent)">
        </div>

        <!-- STALE TRACKER TIMEOUT -->
        <div ${tip("Hvor længe en tracker må sidde fast på ukendt eller utilgængelig, før den ikke længere blokerer 'hjem tomt'-vurderingen.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
            ${icon("user")}
            <span style="font-size:13px;font-weight:600">Fastlåst tracker-timeout</span>
            <span data-aa-value="stale_tracker_timeout" style="font-size:11px;color:var(--sm-text-tertiary);margin-left:auto">${delayLabel(aaStaleTimeout)}</span>
          </div>
          <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">
            Hvis en persons tracker sidder fast på "ukendt"/"utilgængelig" (fejlende GPS/wifi) i mindst denne tid, mens alle andre er væk, stopper den med at blokere "hjem tomt"-vurderingen. Under denne tid gælder den normale sikre regel: en uafklaret tracker forhindrer auto-arm/lås/kamera.
          </div>
          <input type="range" min="300" max="7200" step="300" value="${aaStaleTimeout}"
                 data-aa-range="stale_tracker_timeout" ${tip("Hvor længe en tracker må sidde fast på ukendt eller utilgængelig, før den ikke længere blokerer")}
                 style="width:100%;accent-color:var(--sm-accent)">
        </div>

        ${groupLabel("Besked og kontrol")}

        <!-- NOTIFICATION TARGET -->
        <div ${tip("Til: alle brugere får besked om auto-handlinger. Fra: kun administratorer.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:10px">
          <div style="display:flex;align-items:center;justify-content:space-between">
            <div>
              <div style="font-size:13px;font-weight:600">Giv besked til alle brugere</div>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">
                TIL = alle brugere &nbsp;&bull;&nbsp; FRA = kun administratorer
              </div>
            </div>
            <button class="sm-toggle ${aaNotifyAll ? 'on' : ''}" data-aa-toggle="notify_all_users" ${tip("Til: alle brugere. Fra: kun administratorer")}>
              <div class="dot"></div>
            </button>
          </div>
        </div>

        <!-- RECHECK ON REMOTE DISARM -->
        <div ${tip("Hvis alarmen frakobles fjernt, mens alle stadig er ude, genstartes timerne som om alle netop var gået.")} style="padding:14px;background:rgba(0,0,0,0.2);border-radius:10px;margin-bottom:16px">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:${aaRecheckOnDisarm ? '12px' : '0'}">
            <div>
              <div style="font-size:13px;font-weight:600">Genstart tjek ved fjern-disarm</div>
              <div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:2px">
                Hvis alarmen frakobles fjernt (f.eks. via appen) mens alle stadig er ude, genstartes disse timere som om alle netop var gået.
              </div>
            </div>
            <button class="sm-toggle ${aaRecheckOnDisarm ? 'on' : ''}" data-aa-toggle="recheck_on_disarm" ${tip("Genstart timerne, hvis alarmen frakobles fjernt, mens alle stadig er ude")}>
              <div class="dot"></div>
            </button>
          </div>
          ${aaRecheckOnDisarm ? `
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip("Ventetid efter fjern-disarm, før tjekket kører")}>Vent efter disarm: <span data-aa-value="recheck_delay">${delayLabel(aaRecheckDelay)}</span></label>
              <input type="range" min="0" max="300" step="15" value="${aaRecheckDelay}"
                     data-aa-range="recheck_delay" ${tip("Ventetid efter fjern-disarm, før tjekket kører")}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px">
              <label style="font-size:12px;color:var(--sm-text-secondary);white-space:nowrap" ${tip("Hvor længe alle skal have været væk, før tjekket starter timerne igen")}>Min. tomgangstid: <span data-aa-value="recheck_min_away_duration">${delayLabel(aaRecheckMinAway)}</span></label>
              <input type="range" min="0" max="1800" step="60" value="${aaRecheckMinAway}"
                     data-aa-range="recheck_min_away_duration" ${tip("Hvor længe alle skal have været væk, før tjekket starter timerne igen")}
                     style="flex:1;accent-color:var(--sm-accent)">
            </div>
            <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:8px">Omfatter:</div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px" ${tip("Genstarter også timeren for låsning af døre")}>
              <span style="font-size:12px">Lås</span>
              <button class="sm-toggle ${aaRecheckIncLock ? 'on' : ''}" data-aa-toggle="recheck_include_lock" ${tip("Genstarter også timeren for låsning af døre")}>
                <div class="dot"></div>
              </button>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px" ${tip("Genstarter også timeren for tilkobling af alarmen")}>
              <span style="font-size:12px">Alarm</span>
              <button class="sm-toggle ${aaRecheckIncAlarm ? 'on' : ''}" data-aa-toggle="recheck_include_alarm" ${tip("Genstarter også timeren for tilkobling af alarmen")}>
                <div class="dot"></div>
              </button>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between" ${tip("Genstarter også timeren for aktivering af kameraer")}>
              <span style="font-size:12px">Kamera</span>
              <button class="sm-toggle ${aaRecheckIncCamera ? 'on' : ''}" data-aa-toggle="recheck_include_camera" ${tip("Genstarter også timeren for aktivering af kameraer")}>
                <div class="dot"></div>
              </button>
            </div>
          ` : ''}
        </div>

        <button class="sm-btn primary" data-action="save-auto-actions">Gem auto-handlinger</button>
      </div>

      <!-- FAKE PRESENCE v2 -->
      <div class="sm-card" style="padding:20px;margin-bottom:16px;border-color:${fpActive ? 'var(--sm-warning)' : 'var(--sm-border)'}" ${tip("Simulerer tilstedeværelse, så valgte auto-handlinger ikke kører, mens personer er hjemme")}>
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
              ${fpActive ? 'Aktiv &mdash; valgte auto-handlinger er blokeret' : 'Simulerer tilstedeværelse for at blokere valgte automatiske handlinger'}
            </div>
          </div>
          <button class="sm-toggle ${fpActive ? 'on' : ''}" data-fp-toggle="active" ${tip("Slå Fake Presence til eller fra")}>
            <div class="dot"></div>
          </button>
        </div>

        ${fpActive ? `
          <div style="font-size:12px;color:var(--sm-text-secondary);margin-bottom:12px">
            Vælg hvilke automatiske handlinger Fake Presence skal blokere:
          </div>

          <!-- BLOCK ALARM -->
          <div ${tip("Alarmen tilkobles ikke automatisk, mens Fake Presence er til")} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:8px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("shield")}
              <div>
                <div style="font-size:13px;font-weight:500">Blokér tilkobling af alarm</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">Alarmen tilkobles ikke automatisk</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockAlarm ? 'on' : ''}" data-fp-toggle="block_alarm" ${tip("Blokér automatisk tilkobling af alarmen")}>
              <div class="dot"></div>
            </button>
          </div>

          <!-- BLOCK LOCKS -->
          <div ${tip("Døre låses ikke automatisk, mens Fake Presence er til")} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:8px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("lock")}
              <div>
                <div style="font-size:13px;font-weight:500">Blokér auto-lås</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">Døre låses ikke automatisk</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockLocks ? 'on' : ''}" data-fp-toggle="block_locks" ${tip("Blokér automatisk låsning af døre")}>
              <div class="dot"></div>
            </button>
          </div>

          <!-- BLOCK CAMERAS -->
          <div ${tip("Kameraer aktiveres ikke automatisk, mens Fake Presence er til")} style="display:flex;align-items:center;justify-content:space-between;
                      padding:12px;background:rgba(0,0,0,0.2);border-radius:8px;margin-bottom:16px">
            <div style="display:flex;align-items:center;gap:8px">
              ${icon("camera")}
              <div>
                <div style="font-size:13px;font-weight:500">Blokér kameraaktivering</div>
                <div style="font-size:11px;color:var(--sm-text-tertiary)">Kameraer aktiveres ikke automatisk</div>
              </div>
            </div>
            <button class="sm-toggle ${fpBlockCameras ? 'on' : ''}" data-fp-toggle="block_cameras" ${tip("Blokér automatisk aktivering af kameraer")}>
              <div class="dot"></div>
            </button>
          </div>

          <div style="padding:10px 12px;border-radius:8px;background:var(--sm-warning-dim);
                      border:1px solid rgba(255,159,10,0.2);font-size:12px;color:var(--sm-warning);margin-bottom:16px">
            Fake Presence er slået TIL. Husk at slå det fra igen når du rent faktisk forlader hjemmet.
          </div>

          <button class="sm-btn primary" data-action="save-fake-presence-v2">Gem Fake Presence</button>
        ` : ''}
      </div>
    `;
  }

  _renderArmHistory(events) {
    if (!events || events.length === 0) return "";
    const STATE_LABELS = {
      disarmed: "Deaktiveret", armed_away: "Tilkoblet Borte", armed_home: "Tilkoblet Hjemme",
      armed_night: "Tilkoblet Nat", armed_vacation: "Tilkoblet Ferie",
      armed_home_alone: "Alene", triggered: "Udløst",
      arming: "Tilkobler", pending: "Afventer",
    };
    return `
      <div class="section-header" style="margin-top:16px">
        <h3 class="section-title">Seneste hændelser</h3>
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
              ${ev.by ? `<span style="font-size:11px;color:var(--sm-text-tertiary)">by ${ev.by}</span>` : ""}
            </div>
            <span style="font-size:11px;color:var(--sm-text-tertiary)">${timeStr}</span>
          </div>`;
        }).join("")}
      </div>
    `;
  }
};
