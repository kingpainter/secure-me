/**
 * Secure Me - Panel styles
 *
 * CSS for the configuration panel, moved out of secure-me-panel.js
 * (F-A2, phase 1). Imported by secure-me-panel.js; no other dependencies.
 */

export const panelStyles = `
  /* Hover states (replaces inline onmouseover/onmouseout, F-36: CSP-safe) */
  .nfc-action-btn { border: 2px solid var(--sm-border); background: transparent; }
  .nfc-action-btn:hover { border-color: var(--sm-accent); background: rgba(124,58,237,0.08); }
  [data-lp-row]:hover { background: rgba(255,255,255,0.06); }

  :host {
    --sm-accent:     #7c3aed;
    --sm-accent2:    #3b82f6;
    --sm-accent3:    #06b6d4;
    --sm-accent-dim: rgba(124,58,237,0.14);
    --sm-accent-glow: rgba(124,58,237,0.22);
    --sm-danger:     #ef4444;  --sm-danger-dim: rgba(239,68,68,0.14);
    --sm-warning:    #f59e0b;  --sm-warning-dim: rgba(245,158,11,0.14);
    --sm-green:      #10b981;  --sm-green-dim: rgba(16,185,129,0.12);
    --sm-blue:       #3b82f6;  --sm-blue-dim: rgba(59,130,246,0.12);
    --sm-cyan:       #06b6d4;  --sm-cyan-dim: rgba(6,182,212,0.12);
    --sm-purple:     #7c3aed;  --sm-purple-dim: rgba(124,58,237,0.12);
    --sm-teal:       #14b8a6;  --sm-teal-dim: rgba(20,184,166,0.12);
    --sm-bg:      var(--primary-background-color,   #0f1923);
    --sm-surface: var(--secondary-background-color, #1a2535);
    --sm-bg3:     #243044;
    --sm-text:           var(--primary-text-color,   #e2e8f0);
    --sm-text-secondary: var(--secondary-text-color, #94a3b8);
    --sm-text-tertiary:  var(--disabled-text-color,  rgba(148,163,184,0.55));
    --sm-border: var(--divider-color, rgba(148,163,184,0.12));
    --sm-card-radius: 18px;
    /* F-16: variables used by the panel but never defined */
    --sm-bg2:      var(--sm-surface);
    --sm-card-bg:  var(--sm-surface);
    --sm-primary:  var(--sm-blue);
    --sm-red:      #ef4444;
    --sm-red-dim:  rgba(239,68,68,0.12);
    --sm-success:  #22c55e;
    --sm-text-dim: var(--sm-text-secondary);
    display: flex; flex-direction: column;
    font-family: 'DM Sans', var(--paper-font-body1_-_font-family, sans-serif);
    background: var(--sm-bg); color: var(--sm-text);
    height: 100%; overflow: hidden; -webkit-font-smoothing: antialiased;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  .panel-topbar { flex-shrink: 0; padding: 16px 28px 12px; background: var(--sm-bg); border-bottom: 1px solid var(--sm-border); }
  @media (max-width: 600px) { .panel-topbar { padding: 12px 16px 8px; } }

  .sm-header { display: flex; align-items: center; gap: 14px; margin-bottom: 12px; }
  .sm-header-icon { width: 42px; height: 42px; border-radius: 12px; background: linear-gradient(135deg, var(--sm-accent), var(--sm-accent2)); display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 16px var(--sm-accent-glow); flex-shrink: 0; }
  .sm-header-icon svg { width: 22px; height: 22px; color: #fff; }
  .sm-header-text { flex: 1; min-width: 0; }
  .sm-header-title { font-size: 20px; font-weight: 700; letter-spacing: -0.3px; color: var(--sm-text); }
  .sm-header-sub { font-size: 11px; color: var(--sm-text-tertiary); font-family: 'DM Mono', monospace; margin-top: 1px; }
  .sm-header-pill { display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px; border-radius: 20px; font-size: 12px; font-weight: 600; flex-shrink: 0; }
  .sm-header-pill .pill-dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; box-shadow: 0 0 6px currentColor; }
  .sm-header-pill.disarmed  { background: var(--sm-green-dim);   color: var(--sm-green); }
  .sm-header-pill.armed     { background: var(--sm-danger-dim);  color: var(--sm-danger); }
  .sm-header-pill.arming    { background: var(--sm-warning-dim); color: var(--sm-warning); }
  .sm-header-pill.triggered { background: var(--sm-danger-dim);  color: var(--sm-danger); animation: sm-pulse-red 1s ease-in-out infinite; }
  .sm-header-pill.pending   { background: var(--sm-warning-dim); color: var(--sm-warning); }
  .sm-ws-banner { display:flex;align-items:center;gap:8px;padding:8px 16px;
    background:var(--sm-warning-dim);color:var(--sm-warning);font-size:12px;font-weight:600;
    border-bottom:1px solid rgba(245,158,11,0.2);animation:sm-fade-in 0.3s ease; }
  .sm-ws-banner svg { flex-shrink:0;animation:sm-spin 1.2s linear infinite; }
  @keyframes sm-spin { to { transform:rotate(360deg); } }
  .sm-skeleton { background:linear-gradient(90deg,var(--sm-bg2) 25%,var(--sm-bg3) 50%,var(--sm-bg2) 75%);
    background-size:200% 100%;animation:sm-shimmer 1.4s infinite;border-radius:8px; }
  @keyframes sm-shimmer { 0%{background-position:200% 0} 100%{background-position:-200% 0} }

  .sm-tabs { display: flex; gap: 2px; flex-wrap: wrap; }
  .sm-tab { padding: 7px 14px; border-radius: 10px; border: none; background: transparent; color: var(--sm-text-secondary); cursor: pointer; font-size: 13px; font-weight: 500; font-family: 'DM Sans', sans-serif; transition: all 0.2s; white-space: nowrap; display: flex; align-items: center; gap: 6px; }
  .sm-tab svg { width: 15px; height: 15px; }
  .sm-tab.active { background: var(--sm-bg3); border: 1px solid var(--sm-border); color: var(--sm-accent); }
  .sm-tab:hover:not(.active) { color: var(--sm-text); background: rgba(255,255,255,0.04); }
  @media (max-width: 600px) { .sm-tab span.tab-label { display: none; } .sm-header-title { font-size: 17px; } }

  .panel-scroll { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; padding: 20px 28px 48px; }
  .panel-scroll::-webkit-scrollbar { width: 5px; }
  .panel-scroll::-webkit-scrollbar-track { background: transparent; }
  .panel-scroll::-webkit-scrollbar-thumb { background: var(--sm-bg3); border-radius: 3px; }
  @media (max-width: 600px) { .panel-scroll { padding: 12px 16px 32px; } }

  .sm-card { background: var(--sm-surface); border-radius: var(--sm-card-radius); border: 1px solid var(--sm-border); padding: 20px; margin-bottom: 12px; transition: border-color 0.2s; }
  .sm-card:hover { border-color: rgba(148,163,184,0.28); }
  .sm-card.no-pad { padding: 0; }

  .sm-list-header { display: grid; gap: 0; align-items: center; padding: 10px 16px; background: rgba(255,255,255,0.03); border-bottom: 1px solid var(--sm-border); font-size: 11px; font-weight: 600; color: var(--sm-text-tertiary); text-transform: uppercase; letter-spacing: 0.05em; }
  .sm-list-row { display: flex; flex-direction: column; align-items: stretch; gap: 5px; padding: 12px 16px; border-bottom: 1px solid var(--sm-border); transition: opacity 0.2s; }
  .sm-list-row:last-child { border-bottom: none; }
  .sm-list-row.disabled { opacity: 0.45; }
  .sm-list-row-top { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .sm-list-row-name { flex: 1; font-size: 14px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
  .sm-list-row-eid { font-size: 11px; color: var(--sm-text-tertiary); font-family: 'DM Mono', monospace; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  .badge { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600; letter-spacing: 0.02em; }
  .badge.contact      { color: var(--sm-blue);    background: var(--sm-blue-dim); }
  .badge.environmental{ color: var(--sm-danger);  background: var(--sm-danger-dim); font-weight: 700; }
  .badge.motion       { color: var(--sm-purple);  background: var(--sm-purple-dim); }
  .badge.presence     { color: var(--sm-teal);    background: var(--sm-teal-dim); }
  .badge.entry        { color: var(--sm-warning); background: var(--sm-warning-dim); }
  .badge.interior     { color: var(--sm-blue);    background: var(--sm-blue-dim); }
  .badge.perimeter    { color: var(--sm-danger);  background: var(--sm-danger-dim); }
  .badge.instant      { color: var(--sm-purple);  background: var(--sm-purple-dim); }
  .badge.accent       { color: var(--sm-accent);  background: var(--sm-accent-dim); }
  .badge.actions      { color: var(--sm-purple);  background: var(--sm-purple-dim); }

  .sm-checkbox { width: 20px; height: 20px; border-radius: 6px; border: 2px solid var(--sm-text-tertiary); background: transparent; cursor: pointer; display: flex; align-items: center; justify-content: center; transition: all 0.15s; padding: 0; flex-shrink: 0; }
  .sm-checkbox.checked { border: none; background: var(--sm-accent); }
  .sm-checkbox svg { width: 14px; height: 14px; color: #fff; }

  .sm-toggle { width: 44px; height: 24px; border-radius: 24px; background: rgba(255,255,255,0.15); cursor: pointer; position: relative; transition: background 0.2s; flex-shrink: 0; border: none; padding: 0; }
  .sm-toggle.on { background: var(--sm-accent); }
  .sm-toggle .dot { width: 18px; height: 18px; border-radius: 50%; background: #fff; position: absolute; top: 3px; left: 3px; transition: left 0.2s; box-shadow: 0 1px 3px rgba(0,0,0,0.3); }
  .sm-toggle.on .dot { left: 23px; }

  .sm-btn { border: none; border-radius: 10px; padding: 8px 16px; font-size: 13px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; transition: all 0.15s; font-family: inherit; }
  .sm-btn.sm { padding: 6px 12px; font-size: 12px; }
  .sm-btn.primary { background: var(--sm-accent); color: #fff; font-weight: 600; }
  .sm-btn.default { background: rgba(255,255,255,0.08); color: var(--sm-text); }
  .sm-btn.danger  { background: var(--sm-danger-dim); color: var(--sm-danger); }
  .sm-btn.ghost   { background: transparent; color: var(--sm-text-secondary); }
  .sm-btn.ghost-outlined { background: transparent; color: var(--sm-text-secondary); border: 1px solid var(--sm-text-tertiary); border-radius: 20px; padding: 6px 14px; font-size: 12px; }
  .sm-btn.ghost-outlined:hover { border-color: var(--sm-text-secondary); background: rgba(255,255,255,0.04); }
  .sm-btn:hover { filter: brightness(1.1); }
  .sm-btn svg { width: 14px; height: 14px; }

  .sm-input, .sm-select { width: 100%; padding: 8px 12px; border-radius: 8px; background: rgba(255,255,255,0.08); color: var(--sm-text); border: 1px solid var(--sm-border); font-size: 13px; font-family: inherit; box-sizing: border-box; }
  .sm-select { appearance: auto; }
  .sm-label { font-size: 11px; color: var(--sm-text-secondary); display: block; margin-bottom: 4px; }

  .section-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
  .section-title  { font-size: 11px; font-weight: 700; color: var(--sm-text-secondary); text-transform: uppercase; letter-spacing: 0.08em; margin: 0 0 10px 2px; }
  .section-subtitle { font-size: 13px; color: var(--sm-text-secondary); margin: 4px 0 0; }

  .info-card { padding: 14px 16px; border-radius: 12px; display: flex; gap: 12px; align-items: flex-start; margin-bottom: 12px; }
  .info-card.warning { background: var(--sm-warning-dim); border: 1px solid rgba(245,158,11,0.2); }
  .info-card.info    { background: var(--sm-blue-dim);    border: 1px solid rgba(59,130,246,0.2); }
  .info-card .info-title { font-size: 13px; font-weight: 600; }
  .info-card .info-text  { font-size: 12px; color: var(--sm-text-secondary); margin-top: 4px; }

  .sensor-two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; align-items: start; }
  @media (max-width: 600px) { .sensor-two-col { grid-template-columns: 1fr; } }
  .zone-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  @media (max-width: 600px) { .zone-grid { grid-template-columns: 1fr; } }
  .zone-card { cursor: pointer; }
  .zone-modes { display: flex; gap: 4px; margin-top: 8px; }
  .zone-mode { padding: 2px 6px; border-radius: 4px; font-size: 10px; background: rgba(255,255,255,0.08); color: var(--sm-text-secondary); }

  .user-avatar { width: 40px; height: 40px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 16px; flex-shrink: 0; }
  .nfc-tag { padding: 8px 12px; border-radius: 8px; display: flex; align-items: center; gap: 8px; border: 1px solid rgba(124,58,237,0.15); background: var(--sm-purple-dim); margin-top: 12px; }
  .nfc-tag-id { font-size: 12px; color: var(--sm-purple); font-family: 'DM Mono', monospace; }

  .module-header { display: flex; align-items: center; gap: 14px; padding: 14px 16px; transition: opacity 0.2s; }
  .module-header.disabled { opacity: 0.45; }
  .module-icon { width: 38px; height: 38px; border-radius: 10px; display: flex; align-items: center; justify-content: center; transition: all 0.2s; cursor: pointer; }
  .module-icon:hover { filter: brightness(1.2); transform: scale(1.05); }
  .module-icon.disabled-icon { cursor: default; }
  .module-icon.disabled-icon:hover { filter: none; transform: none; }
  .module-name-area { flex: 1; cursor: pointer; }
  .module-header.disabled .module-name-area { cursor: default; }
  .module-config { padding: 0 16px 16px; border-top: 1px solid var(--sm-border); padding-top: 16px; }
  .module-entity-row { display: flex; align-items: center; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid var(--sm-border); }

  .segment-control { display: flex; background: var(--sm-bg3); border-radius: 10px; padding: 3px; margin-bottom: 16px; }
  .segment-btn { flex: 1; padding: 8px 12px; border-radius: 8px; border: none; background: transparent; color: var(--sm-text-secondary); font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.2s; font-family: inherit; }
  .segment-btn.active { background: var(--sm-surface); color: var(--sm-text); }

  .notif-message { font-size: 12px; color: var(--sm-text-secondary); margin-top: 6px; padding: 6px 10px; border-radius: 6px; background: rgba(255,255,255,0.04); font-family: 'DM Mono', monospace; }
  .notif-actions { display: flex; gap: 8px; margin-top: 12px; }

  .placeholder { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 60px 20px; text-align: center; }
  .placeholder-icon { width: 64px; height: 64px; border-radius: 16px; display: flex; align-items: center; justify-content: center; font-size: 0; margin-bottom: 16px; }
  .placeholder-icon svg { width: 32px; height: 32px; }
  .placeholder h3 { margin: 0; font-size: 18px; font-weight: 600; }
  .placeholder p { color: var(--sm-text-secondary); font-size: 14px; max-width: 320px; margin-top: 8px; }

  .info-card svg { width: 20px; height: 20px; flex-shrink: 0; }
  .test-overall-icon svg { width: 28px; height: 28px; }
  .module-status-icon svg { width: 16px; height: 16px; }
  .dialog-close svg { width: 18px; height: 18px; }
  .dialog-close { background: none; border: none; color: var(--sm-text-secondary); cursor: pointer; padding: 4px; display: flex; align-items: center; border-radius: 6px; transition: color 0.15s, background 0.15s; }
  .dialog-close:hover { color: var(--sm-text); background: rgba(255,255,255,0.08); }

  .collapsible-header { display: flex; align-items: center; justify-content: space-between; cursor: pointer; padding: 12px 0; user-select: none; }
  .collapsible-header .chevron { width: 16px; height: 16px; transition: transform 0.2s; color: var(--sm-text-tertiary); }
  .collapsible-header.expanded .chevron { transform: rotate(180deg); }
  .collapsible-body { overflow: hidden; max-height: 0; transition: max-height 0.3s ease; }
  .collapsible-body.expanded { max-height: 2000px; }

  .sensor-status-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
  .sensor-status-dot.online  { background: var(--sm-green);  box-shadow: 0 0 6px var(--sm-green); }
  .sensor-status-dot.offline { background: var(--sm-danger); box-shadow: 0 0 6px var(--sm-danger); }

  /* v1.6.0 floorplan room glow */
  @keyframes fp-room-glow {
    0%, 100% { opacity: 0.35; }
    50%       { opacity: 0.55; }
  }
  .fp-room-active { animation: fp-room-glow 1.8s ease-in-out infinite; }
  .fp-room { transition: fill-opacity 0.4s ease, stroke-opacity 0.4s ease; }
  .fp-opening-group { transition: opacity 0.4s ease; }

  .test-grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
  @media (max-width: 600px) { .test-grid-3 { grid-template-columns: 1fr; } }

  .config-dialog-overlay { position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.75); display: flex; align-items: center; justify-content: center; z-index: 10000; backdrop-filter: blur(4px); animation: fadeIn 0.2s ease; }
  @keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
  .config-dialog { max-width: 650px; max-height: 90vh; width: 90%; background: var(--sm-surface); border-radius: var(--sm-card-radius); border: 1px solid var(--sm-border); padding: 24px; overflow-y: auto; animation: slideUp 0.3s ease; }
  @media (max-width: 768px) { .config-dialog-overlay { align-items: flex-end; } .config-dialog { width: 100%; max-height: 90vh; border-radius: 16px 16px 0 0; padding: 20px; } }
  @keyframes slideUp { from { transform: translateY(20px); opacity: 0; } to { transform: translateY(0); opacity: 1; } }
  .dialog-header { display: flex; align-items: center; gap: 12px; margin-bottom: 24px; padding-bottom: 16px; border-bottom: 1px solid var(--sm-border); }
  .dialog-title  { font-size: 20px; font-weight: 700; flex: 1; }
  .item-list { display: flex; flex-direction: column; gap: 16px; margin-bottom: 20px; }
  .item-card { background: var(--sm-bg3); border: 1px solid var(--sm-border); border-radius: 12px; padding: 16px; }
  .item-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
  .item-number { font-size: 16px; font-weight: 600; color: var(--sm-text); }
  .form-group { margin-bottom: 16px; }
  .form-group:last-child { margin-bottom: 0; }
  .form-label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 6px; color: var(--sm-text-secondary); }
  .form-label .optional-hint { font-size: 12px; color: var(--sm-text-tertiary); font-style: italic; font-weight: 400; }
  .form-select, .form-input { width: 100%; padding: 10px 12px; background: rgba(255,255,255,0.08); border: 1px solid var(--sm-border); border-radius: 8px; color: var(--sm-text); font-size: 14px; font-family: inherit; box-sizing: border-box; }
  .form-select { cursor: pointer; }
  select { background: #1a2535; color: var(--sm-text); border: 1px solid var(--sm-border); font-family: inherit; cursor: pointer; }
  select option { background: #1a2535; color: var(--sm-text); padding: 8px; }
  select option:hover, select option:focus, select option:checked { background: #243044; color: var(--sm-text); }
  .form-select option { background: #1a2535; color: var(--sm-text); padding: 8px; }
  .form-select option:hover, .form-select option:focus { background: rgba(124,58,237,0.22); color: #fff; }
  .form-select:focus, .form-input:focus { outline: none; border-color: var(--sm-accent); background: rgba(255,255,255,0.1); }
  .entity-search { width: 100%; padding: 8px 12px; background: rgba(255,255,255,0.08); border: 1px solid var(--sm-border); border-radius: 8px; color: var(--sm-text); font-size: 14px; font-family: inherit; box-sizing: border-box; }
  .form-slider { width: 100%; height: 6px; border-radius: 3px; background: var(--sm-border); outline: none; -webkit-appearance: none; }
  .form-slider::-webkit-slider-thumb { -webkit-appearance: none; appearance: none; width: 18px; height: 18px; border-radius: 50%; background: var(--sm-accent); cursor: pointer; }
  .form-slider::-moz-range-thumb { width: 18px; height: 18px; border-radius: 50%; background: var(--sm-accent); cursor: pointer; border: none; }
  .entity-chip { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; background: var(--sm-accent-dim); border: 1px solid var(--sm-accent); border-radius: 16px; font-size: 12px; margin: 4px; }
  .entity-chip button { background: none; border: none; color: var(--sm-text); cursor: pointer; font-size: 16px; line-height: 1; padding: 0; margin-left: 4px; }
  .checkbox-option { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 8px; cursor: pointer; transition: background 0.2s; margin-bottom: 8px; }
  .checkbox-option:hover { background: rgba(255,255,255,0.05); }
  .checkbox-option input[type="checkbox"] { width: 18px; height: 18px; cursor: pointer; margin: 0; }
  .checkbox-option span { cursor: pointer; font-size: 14px; flex: 1; }
  .sm-confirm-cancel { padding: 8px 16px; border-radius: 8px; border: 1px solid var(--sm-border); background: transparent; color: var(--sm-text-secondary); font-size: 13px; font-weight: 500; cursor: pointer; font-family: inherit; }
  .sm-confirm-ok     { padding: 8px 16px; border-radius: 8px; border: none; background: var(--sm-danger); color: #fff; font-size: 13px; font-weight: 600; cursor: pointer; font-family: inherit; }
  .sm-confirm-cancel:hover { filter: brightness(1.1); }
  .sm-confirm-ok:hover     { filter: brightness(1.1); }
  .sm-toast-container { position: fixed; bottom: 24px; right: 24px; z-index: 20000; display: flex; flex-direction: column; gap: 8px; }
  .sm-toast { padding: 12px 16px; border-radius: 10px; font-size: 13px; font-weight: 500; color: var(--sm-text); max-width: 320px; animation: slideUp 0.3s ease; display: flex; align-items: center; gap: 8px; border: 1px solid var(--sm-border); }
  .sm-toast.success { background: var(--sm-green-dim);   border-color: rgba(16,185,129,0.3);  color: var(--sm-green); }
  .sm-toast.error   { background: var(--sm-danger-dim);  border-color: rgba(239,68,68,0.3);   color: var(--sm-danger); }
  .sm-toast.warning { background: var(--sm-warning-dim); border-color: rgba(245,158,11,0.3);  color: var(--sm-warning); }
  .sm-toast.info    { background: var(--sm-accent-dim);  border-color: rgba(124,58,237,0.3);  color: var(--sm-accent); }
  .sm-toast.fading  { animation: sm-toast-out 0.2s ease forwards; }
  @keyframes sm-toast-out { to { opacity: 0; transform: translateX(20px); } }
  .module-health-badge { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 20px; font-size: 10px; font-weight: 600; letter-spacing: 0.3px; }
  .module-health-badge.ok      { background: var(--sm-green-dim);   color: var(--sm-green); }
  .module-health-badge.warn    { background: var(--sm-warning-dim); color: var(--sm-warning); }
  .module-health-badge.error   { background: var(--sm-danger-dim);  color: var(--sm-danger); }
  .module-health-badge.degraded{ background: var(--sm-danger-dim);  color: var(--sm-danger); }
  .module-health-badge.unknown { background: rgba(255,255,255,0.07);color: var(--sm-text-tertiary); }
  .module-health-badge svg { width: 10px; height: 10px; }
  .arming-countdown { font-variant-numeric: tabular-nums; font-family: 'DM Mono', monospace; }
  @keyframes sm-pulse-red {
    0%, 100% { box-shadow: 0 0 0 0 rgba(239,68,68,0.4); }
    50%       { box-shadow: 0 0 0 8px rgba(239,68,68,0); }
  }
`;
