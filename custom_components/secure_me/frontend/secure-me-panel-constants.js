/**
 * Secure Me - Panel constants and helpers
 *
 * Tab and module definitions, escape/convert helpers and the list-dialog
 * specs, moved out of secure-me-panel.js (F-A2, phase 1). Pure data and
 * pure functions; no DOM access at load time.
 */

// === Tab Definitions ===
export const TABS = [
  { key: "sensors", label: "ui_tab_sensors", icon: "sensor" },
  { key: "zones", label: "ui_tab_zones", icon: "zone" },
  { key: "users", label: "ui_tab_users", icon: "user" },
  { key: "modules", label: "ui_tab_modules", icon: "module" },
  { key: "floorplan", label: "ui_tab_floorplan", icon: "map" },
  { key: "automations", label: "ui_tab_automations", icon: "bell" },
  { key: "testing", label: "ui_tab_testing", icon: "flask" },
  { key: "special", label: "ui_tab_special", icon: "shield" },
];

// Module definitions
export const MODULE_DEFS = {
  camera: { name: "ui_def_camera", icon: "camera", desc: "ui_def_camera_desc", color: "var(--sm-blue)", domain: "camera" },
  lock: { name: "ui_def_lock", icon: "lock", desc: "ui_def_lock_desc", color: "var(--sm-accent)", domain: "lock" },
  lights: { name: "ui_def_lights", icon: "bulb", desc: "ui_def_lights_desc", color: "var(--sm-warning)", domain: "light" },
  siren: { name: "ui_def_siren", icon: "siren", desc: "ui_def_siren_desc", color: "var(--sm-danger)", domain: "siren" },
  tts: { name: "ui_def_tts", icon: "speaker", desc: "ui_def_tts_desc", color: "var(--sm-purple)", domain: "tts" },
};



export const toBool = (v) => v === true || v === "true";
export const toInt = (v) => parseInt(v) || 0;
export const toFloat = (v) => parseFloat(v) || 0;
// data-camera-id -> cameraId (dataset key for a data-* attribute)
export const datasetKey = (attr) => attr.replace(/^data-/, "").replace(/-([a-z])/g, (_, c) => c.toUpperCase());

// F-13: escape names from Home Assistant or users before they go into innerHTML.
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

// Shared spec for the list-style module dialogs (camera, lock, siren).
// Only data lives here; rendering and listeners are generic (F-38).
export const MODULE_LIST_SPECS = {
  camera: {
    moduleId: "camera",
    listKey: "cameras",
    idAttr: "data-camera-id",
    domains: ["camera", "switch"],
    openAction: "open-camera-config",
    addAction: "add-camera",
    removeAction: "remove-camera",
    saveAction: "save-camera-config",
    title: "ui_ms_camera_title",
    addLabel: "ui_ms_camera_add",
    emptyHtml: "ui_ms_camera_empty",
    listStyle: "",
    newRow: () => ({ id: Date.now(), entity_id: "", poe_port: "", recording_mode: "continuous" }),
    coerce: {},
    invalidMsg: "ui_ms_camera_invalid",
    successMsg: "ui_ms_camera_saved",
    toPayload: (rows) => ({
      enabled: true,
      cameras: rows.map((c) => ({
        entity_id: c.entity_id,
        poe_port: c.poe_port || null,
        recording_mode: c.recording_mode || "continuous",
      })),
    }),
    renderRow: "_renderCameraRow",
    radio: true,
  },
  lock: {
    moduleId: "lock",
    listKey: "locks",
    idAttr: "data-lock-id",
    domains: ["lock"],
    allEntities: true,
    openAction: "open-lock-config",
    addAction: "add-lock",
    removeAction: "remove-lock",
    saveAction: "save-lock-config",
    title: "ui_ms_lock_title",
    addLabel: "ui_ms_lock_add",
    listStyle: "display:flex;flex-direction:column;gap:12px;",
    newRow: () => ({ id: Date.now(), entity_id: "", lock_on_arm: true, unlock_on_disarm: false, retry_attempts: 3, retry_delay: 5 }),
    coerce: { lock_on_arm: toBool, unlock_on_disarm: toBool, retry_attempts: toInt, retry_delay: toInt },
    invalidMsg: "ui_ms_lock_invalid",
    successMsg: "ui_ms_lock_saved",
    toPayload: (rows) => ({
      enabled: true,
      locks: rows.map((l) => ({
        entity_id: l.entity_id,
        lock_on_arm: l.lock_on_arm,
        unlock_on_disarm: l.unlock_on_disarm,
        retry_attempts: l.retry_attempts,
        retry_delay: l.retry_delay,
      })),
    }),
    renderRow: "_renderLockRow",
    info: {
      domain: "lock",
      found: "ui_ms_lock_found",
      missing: "ui_ms_lock_missing",
    },
    search: { attr: "data-lock-search", prop: "lockSearch", idAttr: "data-lock-id", domain: "lock", reset: true },
  },
  siren: {
    moduleId: "siren",
    listKey: "sirens",
    idAttr: "data-siren-id",
    domains: ["siren", "switch", "input_boolean"],
    openAction: "open-siren-config",
    addAction: "add-siren",
    removeAction: "remove-siren",
    saveAction: "save-siren-config",
    title: "ui_ms_siren_title",
    addLabel: "ui_ms_siren_add",
    emptyHtml: "ui_ms_siren_empty",
    listStyle: "",
    newRow: () => ({ id: Date.now(), entity_id: "", pattern: "continuous", duration: 300, volume: 100 }),
    coerce: { duration: toInt, volume: toInt },
    invalidMsg: "ui_ms_siren_invalid",
    successMsg: "ui_ms_siren_saved",
    toPayload: (rows) => ({
      enabled: true,
      sirens: rows.map((s) => ({
        entity_id: s.entity_id,
        pattern: s.pattern,
        duration: s.duration,
        volume: s.volume,
      })),
    }),
    renderRow: "_renderSirenRow",
    extraFooter: "_renderSirenTestButton",
    extraAction: { action: "quick-test-siren", method: "_quickTestSiren" },
  },
};

export const DOMAIN = "secure_me";
export const VERSION = "3.6.1";
