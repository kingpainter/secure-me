/**
 * Secure Me - Panel constants and helpers
 *
 * Tab and module definitions, escape/convert helpers and the list-dialog
 * specs, moved out of secure-me-panel.js (F-A2, phase 1). Pure data and
 * pure functions; no DOM access at load time.
 */

// === Tab Definitions ===
export const TABS = [
  { key: "sensors", label: "Sensorer", icon: "sensor" },
  { key: "zones", label: "Zoner", icon: "zone" },
  { key: "users", label: "Brugere", icon: "user" },
  { key: "modules", label: "Moduler", icon: "module" },
  { key: "floorplan", label: "Etageplan", icon: "map" },
  { key: "automations", label: "Handlinger", icon: "bell" },
  { key: "testing", label: "Test", icon: "flask" },
  { key: "special", label: "Special", icon: "shield" },
];

// Module definitions
export const MODULE_DEFS = {
  camera: { name: "Kamera", icon: "camera", desc: "POE-styring & optagelse", color: "var(--sm-blue)", domain: "camera" },
  lock: { name: "Lås", icon: "lock", desc: "Smart låsestyring med automatisk gentagelse", color: "var(--sm-accent)", domain: "lock" },
  lights: { name: "Lys", icon: "bulb", desc: "Automatisk lys & alarmblink", color: "var(--sm-warning)", domain: "light" },
  siren: { name: "Sirene", icon: "siren", desc: "Alarmlyd med failsafe", color: "var(--sm-danger)", domain: "siren" },
  tts: { name: "TTS", icon: "speaker", desc: "Danske talebeskeder", color: "var(--sm-purple)", domain: "tts" },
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
    title: "Konfiguration af kameramodul",
    addLabel: "Tilføj kamera",
    emptyHtml: '<div style="text-align:center;color:var(--sm-text-secondary);padding:20px;">Ingen kameraer konfigureret. Klik "Tilføj kamera" for at starte.</div>',
    listStyle: "",
    newRow: () => ({ id: Date.now(), entity_id: "", poe_port: "", recording_mode: "continuous" }),
    coerce: {},
    invalidMsg: "Vælg en kamera-entitet for alle kameraer før du gemmer.",
    successMsg: "Kamerakonfiguration gemt! Aktiv med det samme.",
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
    title: "Konfiguration af låsemodul",
    addLabel: "Tilføj lås",
    listStyle: "display:flex;flex-direction:column;gap:12px;",
    newRow: () => ({ id: Date.now(), entity_id: "", lock_on_arm: true, unlock_on_disarm: false, retry_attempts: 3, retry_delay: 5 }),
    coerce: { lock_on_arm: toBool, unlock_on_disarm: toBool, retry_attempts: toInt, retry_delay: toInt },
    invalidMsg: "Vælg en entitet for alle låse.",
    successMsg: "Låsekonfiguration gemt! Aktiv med det samme.",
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
      found: (n) => `Fandt ${n} låse-entitet(er) i Home Assistant`,
      missing: "Ingen låse-entiteter fundet. Brug manuel søgning nedenfor for at tilføje en entitet.",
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
    title: "Konfiguration af sirenemodul",
    addLabel: "Tilføj sirene",
    emptyHtml: '<div style="text-align:center;color:var(--sm-text-secondary);padding:20px;">Ingen sirener konfigureret.</div>',
    listStyle: "",
    newRow: () => ({ id: Date.now(), entity_id: "", pattern: "continuous", duration: 300, volume: 100 }),
    coerce: { duration: toInt, volume: toInt },
    invalidMsg: "Vælg en sirene-entitet for alle sirener før du gemmer.",
    successMsg: "Sirenekonfiguration gemt! Aktiv med det samme.",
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
export const VERSION = "3.1.8";
