/**
 * Secure Me panel - testing tab, scheduled tests and quick tests (F-A2, phase 3)
 *
 * Mixin with methods moved out of secure-me-panel.js. secure-me-panel.js
 * applies it on top of SecureMePanelCore.
 */

import { MODULE_DEFS, esc } from "./secure-me-panel-constants.js";
import { icon } from "./secure-me-panel-shared.js";

export const TestingMixin = (base) => class extends base {
  async _loadTestingData() {
    // F-5: remember the old health data, so a change can be detected
    const healthBefore = JSON.stringify(this._data.health ?? null);
    const [health, testResults, scheduledTests] = await Promise.all([
      this._callWS("get_health_summary"),
      this._callWS("get_test_results"),
      this._callWS("get_scheduled_tests"),
    ]);
    if (health) this._data.health = health;
    if (testResults) this._data.testResults = testResults.results || [];
    if (scheduledTests) this._data.scheduledTests = scheduledTests.scheduled_tests || {};
    // Re-render on the testing tab, or anywhere the module status changed
    const healthChanged = JSON.stringify(this._data.health ?? null) !== healthBefore;
    if (this._activeTab === "testing" || healthChanged) this._queueRender();
  }

  _renderTesting() {
    const health  = this._data.health || {};
    const results = this._data.testResults || [];
    const lastResult = results[0] || null;
    const score   = health.health_score ?? 100;
    const modules = health.modules || {};
    const batteries = health.batteries || [];
    const isRunning = this._testRunning || false;

    const scoreColor = score >= 90 ? "var(--sm-accent)" :
                       score >= 70 ? "var(--sm-warning)" : "var(--sm-danger)";

    // Weighted: modules with problems dominate the label over raw score
    const problemModules = Object.entries(modules)
      .filter(([,m]) => m.enabled && m.status !== "ok")
      .map(([id]) => id);
    const weightedLabel = problemModules.length > 0
      ? `${this._t("ui_tst_modules_with_problems", { count: problemModules.length })}`
      : score >= 90 ? this._t("ui_tst_sys_healthy")
      : score >= 70 ? this._t("ui_tst_minor") : this._t("ui_tst_critical");

    // Test level definitions shown as descriptions on hover/below button
    const TEST_LEVELS = [
      {
        key: "quick",
        label: this._t("ui_tst_quick_test"),
        desc: this._t("ui_tst_quick_desc"),
        checks: [this._t("ui_tst_chk_entities"), this._t("ui_tst_chk_unconfigured")],
        notChecked: ["Enhedsrespons", "Batteriniveauer", "Sensorsignal"],
        color: "var(--sm-accent)",
        btnClass: "sm-btn primary",
      },
      {
        key: "standard",
        label: "Standard test",
        desc: this._t("ui_tst_standard_desc"),
        checks: [this._t("ui_tst_chk_all_quick"), this._t("ui_tst_chk_lock"), this._t("ui_tst_chk_siren"), this._t("ui_tst_chk_tts"), this._t("ui_tst_chk_lights"), this._t("ui_tst_chk_batteries")],
        notChecked: ["Sensorsignalkvalitet"],
        color: "var(--sm-blue)",
        btnClass: "sm-btn default",
      },
      {
        key: "full",
        label: this._t("ui_tst_full_test"),
        desc: this._t("ui_tst_full_desc"),
        checks: [this._t("ui_tst_chk_all_standard"), this._t("ui_tst_chk_online"), this._t("ui_tst_chk_zones")],
        notChecked: [],
        color: "var(--sm-purple)",
        btnClass: "sm-btn",
      },
    ];

    return `
      <!-- ── System Health ─────────────────────────────────────────── -->
      <div class="section-header">
        <h3 class="section-title">Systemhelbred</h3>
        <span class="badge accent">${score}%</span>
      </div>

      <div class="sm-card" style="padding:0;overflow:hidden">
        <div style="padding:16px 20px">
          <div style="display:flex;align-items:center;gap:16px;margin-bottom:14px">
            <div style="width:56px;height:56px;border-radius:50%;flex-shrink:0;
                 border:4px solid ${scoreColor};
                 display:flex;align-items:center;justify-content:center;
                 font-size:20px;font-weight:700;color:${scoreColor}">
              ${score}
            </div>
            <div>
              <div style="font-size:15px;font-weight:600">
                ${weightedLabel}
              </div>
              <div style="font-size:12px;color:var(--sm-text-secondary);margin-top:2px">
                ${health.available_entities || 0}/${health.total_entities || 0} ${this._t("ui_tst_devices_available")}
                &middot; ${health.low_battery_count || 0} lave batterier
              </div>
              ${health.armed_by ? `<div style="font-size:11px;color:var(--sm-text-tertiary);margin-top:3px">${this._t("ui_tst_armed_by")}${health.armed_by}</div>` : ""}
              ${health.triggered_by ? `<div style="font-size:11px;color:var(--sm-danger);margin-top:3px">${this._t("ui_tst_last_triggered")}${this._hass?.states?.[health.triggered_by]?.attributes?.friendly_name || health.triggered_by}</div>` : ""}
              ${(health.open_sensors || []).length > 0 ? `<div style="font-size:11px;color:var(--sm-warning);margin-top:3px">${this._t("ui_tst_open")}${(health.open_sensors||[]).map(e=>this._hass?.states?.[e]?.attributes?.friendly_name||e.split(".").pop().replace(/_/g," ")).join(", ")}</div>` : ""}
            </div>
          </div>

          <!-- ${this._t("ui_tst_level_module")}e Status Grid -->
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:6px">
            ${Object.entries(modules).map(([id, m]) => {
              const color = !m.enabled ? "var(--sm-text-tertiary)" :
                            m.status === "ok" ? "var(--sm-accent)" : "var(--sm-danger)";
              const statusIcon = !m.enabled ? icon("circle") :
                                 m.status === "ok" ? icon("check") : icon("fail");
              return `
                <div style="padding:8px 10px;background:rgba(255,255,255,0.04);
                     border-radius:8px;border:1px solid ${color}22;
                     display:flex;align-items:center;gap:8px">
                  <span style="color:${color};font-size:13px">${statusIcon}</span>
                  <div>
                    <div style="font-size:12px;font-weight:600;text-transform:capitalize">${id}</div>
                    <div style="font-size:10px;color:var(--sm-text-secondary)">
                      ${!m.enabled ? this._t("ui_tst_disabled") : m.total === 0 ? this._t("ui_tst_not_configured") : m.available + "/" + m.total + " ok"}
                    </div>
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        </div>
      </div>

      <!-- ── Arm History ─────────────────────────────────────────── -->
      ${this._renderArmHistory(health.arm_history || [])}

      <!-- ── Run Tests ─────────────────────────────────────────────── -->
      <div class="section-header" style="margin-top:20px">
        <h3 class="section-title">${this._t("ui_tst_run_tests")}</h3>
        ${isRunning ? '<span class="badge entry">' + this._t("ui_tst_running") + '</span>' : ""}
      </div>

      <div class="sm-card" style="padding:14px">
        <!-- Three test level buttons -->
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:12px">
          ${TEST_LEVELS.map(t => `
            <button class="${t.btnClass}" data-run-test="${t.key}"
                    ${isRunning ? "disabled" : ""}
                    style="padding:12px 8px;flex-direction:column;gap:4px;
                    display:flex;align-items:center;justify-content:center;
                    ${t.key === "full" ? "background:var(--sm-purple-dim);color:var(--sm-purple);border:1px solid var(--sm-purple)44" : ""}">
              <span style="font-size:13px;font-weight:600">${t.label}</span>
              <span style="font-size:10px;opacity:0.7;text-align:center;line-height:1.3">${t.desc}</span>
            </button>
          `).join("")}
        </div>

        <!-- Test descriptions accordion -->
        <div style="border-top:1px solid var(--sm-border);padding-top:10px">
          <div style="display:flex;justify-content:space-between;align-items:center;cursor:pointer;user-select:none"
               data-action="toggle-test-desc">
            <span style="font-size:12px;color:var(--sm-text-secondary)">${this._t("ui_tst_what_checks")}</span>
            <span style="font-size:11px;color:var(--sm-text-tertiary)">${this._testDescExpanded ? this._t("ui_tst_hide") : this._t("ui_tst_show")}</span>
          </div>
          ${this._testDescExpanded ? `
            <div style="margin-top:10px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">
              ${TEST_LEVELS.map(t => `
                <div style="padding:10px;background:rgba(255,255,255,0.03);border-radius:8px;
                     border-left:3px solid ${t.color}">
                  <div style="font-size:12px;font-weight:600;margin-bottom:6px;color:${t.color}">${t.label}</div>
                  ${t.checks.map(c => `
                    <div style="font-size:11px;color:var(--sm-text-secondary);margin-bottom:3px;
                         display:flex;gap:4px;align-items:flex-start">
                      <span style="color:var(--sm-accent);flex-shrink:0">${icon("check")}</span>${c}
                    </div>
                  `).join("")}
                  ${t.notChecked.length > 0 ? t.notChecked.map(c => `
                    <div style="font-size:11px;color:var(--sm-text-tertiary);margin-bottom:3px;
                         display:flex;gap:4px;align-items:flex-start">
                      <span style="flex-shrink:0;opacity:0.4">${icon("circle")}</span>${c}
                    </div>
                  `).join("") : ""}
                </div>
              `).join("")}
            </div>
          ` : ""}
        </div>

      </div>

      <!-- ── Scheduled Tests ───────────────────────────────────────── -->
      ` + this._renderScheduledTests() + `

      <!-- Row 1: Last Test Run | Test History -->
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:20px">

        <!-- Last Test Run -->
        <div style="display:flex;flex-direction:column">
          <div class="section-header">
            <h3 class="section-title">${this._t("ui_tst_latest_run")}</h3>
            ${lastResult ? `<span class="badge ${
              lastResult.overall === "pass" ? "accent" :
              lastResult.overall === "warning" ? "entry" : "perimeter"
            }">${lastResult.overall.toUpperCase()}</span>` : ""}
          </div>
          <div style="flex:1">
            ${lastResult ? this._renderTestResult(lastResult) : `
              <div class="sm-card" style="text-align:center;padding:28px;color:var(--sm-text-tertiary)">
                ${this._t("ui_tst_no_runs")}
              </div>
            `}
          </div>
        </div>

        <!-- Test History -->
        <div style="display:flex;flex-direction:column">
          <div class="section-header">
            <h3 class="section-title">Testhistorik</h3>
            ${results.length > 1 ? `<span class="badge actions">${results.length} resultater</span>` : ""}
          </div>
          ${results.length > 1 ? (() => {
            const renderRow = (r, i) => {
              const col = r.overall === "pass" ? "var(--sm-accent)" :
                          r.overall === "warning" ? "var(--sm-warning)" : "var(--sm-danger)";
              const ic  = r.overall === "pass" ? icon("ok") :
                          r.overall === "warning" ? icon("warn") : icon("fail");
              const passed = r.summary ? r.summary.passed || 0 : 0;
              const total  = r.summary ? (r.summary.passed||0)+(r.summary.failed||0)+(r.summary.warned||0) : 0;
              return `
                <div style="padding:10px 16px;display:flex;align-items:center;gap:10px;
                     ${i > 0 ? "border-top:1px solid var(--sm-border)" : ""}">
                  <span style="color:${col};font-size:14px">${ic}</span>
                  <div style="flex:1;min-width:0">
                    <div style="font-size:13px;font-weight:600">${{quick:this._t("ui_tst_level_quick"),standard:"Standard",full:this._t("ui_tst_level_full"),lights:this._t("ui_tst_level_lights"),sensor:"Sensor",module:this._t("ui_tst_level_module")}[r.test_type] || r.test_type} test</div>
                    <div style="font-size:11px;color:var(--sm-text-secondary)">${r.timestamp}</div>
                  </div>
                  <div style="text-align:right;flex-shrink:0">
                    <div style="font-size:12px;font-weight:600;color:${col}">${r.overall.toUpperCase()}</div>
                    <div style="font-size:11px;color:var(--sm-text-secondary)">
                      ${passed}/${total} ${this._t("ui_tst_passed")} &middot; ${r.duration_seconds}s
                      ${r.summary?.failed ? ` &middot; <span style="color:var(--sm-danger)">${r.summary.failed} fejlede</span>` : ""}
                    </div>
                  </div>
                </div>`;
            };
            const recent = results.slice(0, 3);
            const older  = results.slice(3, 50);
            return `
              <div class="sm-card" style="padding:0;overflow:hidden;flex:1">
                ${recent.map((r, i) => renderRow(r, i)).join("")}
                ${older.length > 0 ? `
                  <div class="collapsible-header ${this._testHistoryExpanded ? 'expanded' : ''}"
                       data-action="toggle-test-history"
                       style="padding:8px 16px;margin:0;border-top:1px solid var(--sm-border);background:rgba(255,255,255,0.02);">
                    <span style="font-size:12px;color:var(--sm-text-secondary)">
                      ${this._testHistoryExpanded ? this._t("ui_tst_hide_older") : this._t("ui_tst_show_older", { count: older.length })}
                    </span>
                    <span class="chevron">${icon("chevron")}</span>
                  </div>
                  <div class="collapsible-body ${this._testHistoryExpanded ? 'expanded' : ''}">
                    ${older.map((r, i) => renderRow(r, i + recent.length)).join("")}
                  </div>
                ` : ''}
              </div>`;
          })() : `
            <div class="sm-card" style="text-align:center;padding:28px;color:var(--sm-text-tertiary);font-size:13px">${this._t("ui_tst_no_history")}</div>
          `}
        </div>

      </div>

      <!-- Row 2: Sensor Status | Battery Overview -->
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px;align-items:start">
        <div style="display:flex;flex-direction:column">${this._renderSensorStatus()}</div>
        <div style="display:flex;flex-direction:column">${this._renderBatteryOverview(batteries)}</div>
      </div>
    `;
  }

  _renderScheduledTests() {
    const scheduled = this._data.scheduledTests || {};
    const entries = Object.entries(scheduled);
    const WEEKDAYS = [this._t("ui_tst_day_mon"),this._t("ui_tst_day_tue"),this._t("ui_tst_day_wed"),this._t("ui_tst_day_thu"),this._t("ui_tst_day_fri"),this._t("ui_tst_day_sat"),this._t("ui_tst_day_sun")];
    const TEST_LABELS = { quick: this._t("ui_tst_level_quick"), standard: 'Standard', full: this._t("ui_tst_level_full") };

    const schedCard = ([id, s]) => {
      const sched = s.schedule || {};
      const mode = sched.mode || 'weekly';
      const timeStr = String(sched.hour ?? 8).padStart(2,'0') + ':' + String(sched.minute ?? 0).padStart(2,'0');
      const testLabel = TEST_LABELS[s.test_type] || s.test_type;
      const resultColor = !s.last_result ? 'var(--sm-text-tertiary)' :
        s.last_result === 'pass' ? 'var(--sm-accent)' :
        s.last_result === 'warning' ? 'var(--sm-warning)' : 'var(--sm-danger)';
      let schedDesc = '';
      if (mode === 'daily') schedDesc = this._t("ui_tst_every_day");
      else if (mode === 'weekly') schedDesc = this._t("ui_tst_every") + (WEEKDAYS[sched.weekday ?? 6] || this._t("ui_tst_day_sun"));
      else if (mode === 'interval') schedDesc = this._t("ui_tst_every") + (sched.interval_weeks || 2) + this._t("ui_tst_interval_suffix");

      return `
        <div class="sm-card" style="padding:10px 14px;display:flex;align-items:center;gap:10px;opacity:${s.enabled !== false ? 1 : 0.5}">
          <div style="flex:1;min-width:0">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span style="font-size:13px;font-weight:600">${esc(s.name || this._t("ui_tst_sched_default_name"))}</span>
              <span class="badge" style="background:var(--sm-blue-dim);color:var(--sm-blue);font-size:10px">${testLabel}</span>
              ${s.notify_on_fail !== false ? '<span class="badge" style="background:var(--sm-warning-dim);color:var(--sm-warning);font-size:10px">' + this._t("ui_tst_notify_fail") + '</span>' : ''}
              ${s.enabled === false ? '<span class="badge" style="opacity:0.5;font-size:10px">' + this._t("ui_tst_badge_disabled") + '</span>' : ''}
            </div>
            <div style="font-size:11px;color:var(--sm-text-secondary);margin-top:3px">
              ${schedDesc} kl. ${timeStr}
              ${s.last_run ? ` &middot; ${this._t("ui_tst_last")}: <span style="color:${resultColor};font-weight:600">${(s.last_result || '?').toUpperCase()}</span> (${s.last_run.slice(0,16)})` : ''}
            </div>
          </div>
          <div style="display:flex;gap:4px;flex-shrink:0">
            <button class="sm-btn default sm" data-run-sched="${id}" title="${this._t("ui_tst_run_now")}" style="padding:4px 8px">${icon('play')}</button>
            <button class="sm-btn ghost sm" data-edit-sched="${id}" title="${this._t("ui_tst_edit")}" style="padding:4px 8px">${icon('edit')}</button>
            <button class="sm-btn ghost sm" data-delete-sched="${id}" title="${this._t("ui_tst_delete")}" style="padding:4px 8px">${icon('trash')}</button>
          </div>
        </div>`;
    };

    return `
      <div class="section-header" style="margin-top:20px">
        <h3 class="section-title">${this._t("ui_tst_scheduled_tests")}</h3>
        <button class="sm-btn primary sm" data-action="add-sched-test">${icon('plus')} ${this._t("ui_tst_add")}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">
        ${entries.length > 0
          ? entries.map(schedCard).join('')
          : '<div class="sm-card" style="text-align:center;padding:20px;color:var(--sm-text-tertiary);font-size:13px">' + this._t("ui_tst_no_sched") + '</div>'
        }
      </div>
    `;
  }

  _renderSchedDialog() {
    const t = this._schedTemp || {};
    const sched = t.schedule || {};
    const isEdit = !!t._id;
    const WEEKDAYS = [this._t("ui_tst_day_mon"),this._t("ui_tst_day_tue"),this._t("ui_tst_day_wed"),this._t("ui_tst_day_thu"),this._t("ui_tst_day_fri"),this._t("ui_tst_day_sat"),this._t("ui_tst_day_sun")];

    return `
      <div class="config-dialog-overlay">
        <div class="config-dialog" style="max-width:460px">
          <div class="dialog-header">
            ${icon('clock')}
            <div class="dialog-title">${isEdit ? this._t("ui_tst_edit_sched") : this._t("ui_tst_add_sched")}</div>
            <button class="dialog-close" data-action="close-sched-dialog">${icon('close')}</button>
          </div>

          <div class="form-group">
            <label class="form-label">Navn</label>
            <input type="text" class="form-input" id="sched-name"
              placeholder="${this._t("ui_tst_name_placeholder")}" value="${esc(t.name || '')}">
          </div>

          <div class="form-group">
            <label class="form-label">Testtype</label>
            <select class="form-select" id="sched-test-type">
              <option value="quick"    ${(t.test_type || 'quick') === 'quick'    ? 'selected' : ''}>${this._t("ui_tst_opt_quick")}</option>
              <option value="standard" ${t.test_type === 'standard' ? 'selected' : ''}>${this._t("ui_tst_opt_standard")}</option>
              <option value="full"     ${t.test_type === 'full'     ? 'selected' : ''}>${this._t("ui_tst_opt_full")}</option>
            </select>
          </div>

          <div class="form-group">
            <label class="form-label">${this._t("ui_tst_schedule")}</label>
            <select class="form-select" id="sched-mode">
              <option value="weekly"   ${(sched.mode || 'weekly') === 'weekly'   ? 'selected' : ''}>Ugentlig - bestemt ugedag</option>
              <option value="interval" ${sched.mode === 'interval' ? 'selected' : ''}>${this._t("ui_tst_opt_interval")}</option>
              <option value="daily"    ${sched.mode === 'daily'    ? 'selected' : ''}>Dagligt</option>
            </select>
          </div>

          <div id="sched-weekly-opts" style="${(sched.mode || 'weekly') === 'weekly' ? '' : 'display:none'}">
            <div class="form-group">
              <label class="form-label">Hverdag</label>
              <select class="form-select" id="sched-weekday">
                ${WEEKDAYS.map((d, i) => '<option value="' + i + '"' + ((sched.weekday ?? 6) === i ? ' selected' : '') + '>' + d + '</option>').join('')}
              </select>
            </div>
          </div>

          <div id="sched-interval-opts" style="${sched.mode === 'interval' ? '' : 'display:none'}">
            <div class="form-group">
              <label class="form-label">Interval</label>
              <select class="form-select" id="sched-interval-weeks">
                <option value="2" ${(sched.interval_weeks || 2) === 2 ? 'selected' : ''}>${this._t("ui_tst_every2")}</option>
                <option value="3" ${sched.interval_weeks === 3 ? 'selected' : ''}>${this._t("ui_tst_every3")}</option>
                <option value="4" ${sched.interval_weeks === 4 ? 'selected' : ''}>${this._t("ui_tst_every4")}</option>
              </select>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label">${this._t("ui_tst_time_of_day")}</label>
            <div style="display:flex;align-items:center;gap:8px">
              <input type="number" class="form-input" id="sched-hour"
                min="0" max="23" value="${sched.hour ?? 8}" style="width:70px;text-align:center">
              <span style="color:var(--sm-text-secondary)">:</span>
              <input type="number" class="form-input" id="sched-minute"
                min="0" max="59" step="5" value="${sched.minute ?? 0}" style="width:70px;text-align:center">
              <span style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_tst_time_fmt")}</span>
            </div>
          </div>

          <div class="form-group">
            <label style="display:flex;align-items:center;gap:10px;cursor:pointer;padding:10px 12px;border-radius:8px;background:rgba(255,255,255,0.04);font-size:14px">
              <input type="checkbox" id="sched-notify-fail" ${t.notify_on_fail !== false ? 'checked' : ''}>
              <span style="flex:1">${this._t("ui_tst_notify_admins")}</span>
              <span style="font-size:11px;color:var(--sm-text-tertiary)">${this._t("ui_tst_push_admins")}</span>
            </label>
          </div>

          <div class="form-group">
            <label style="display:flex;align-items:center;gap:10px;cursor:pointer;padding:10px 12px;border-radius:8px;background:rgba(255,255,255,0.04);font-size:14px">
              <input type="checkbox" id="sched-enabled" ${t.enabled !== false ? 'checked' : ''}>
              <span style="flex:1">${this._t("ui_tst_enabled")}</span>
            </label>
          </div>

          <div class="dialog-footer">
            <button class="btn-dialog cancel" data-action="close-sched-dialog">${this._t("ui_cancel")}</button>
            <button class="btn-dialog save" data-action="save-sched-test">
              ${isEdit ? this._t("ui_tst_save_changes") : this._t("ui_tst_add_schedule")}
            </button>
          </div>
        </div>
      </div>`;
  }

  _onSchedModeChange(mode) {
    const root = this.shadowRoot;
    const weekly   = root.querySelector('#sched-weekly-opts');
    const interval = root.querySelector('#sched-interval-opts');
    if (weekly)   weekly.style.display   = mode === 'weekly'   ? '' : 'none';
    if (interval) interval.style.display = mode === 'interval' ? '' : 'none';
  }

  async _saveSchedTest() {
    return this._withSaving("_schedSaving", () => this._doSaveSchedTest());
  }

  async _doSaveSchedTest() {
    const root = this.shadowRoot;
    const name        = root.querySelector('#sched-name')?.value?.trim();
    const testType    = root.querySelector('#sched-test-type')?.value || 'quick';
    const mode        = root.querySelector('#sched-mode')?.value || 'weekly';
    const weekday     = parseInt(root.querySelector('#sched-weekday')?.value ?? 6);
    const intervalWks = parseInt(root.querySelector('#sched-interval-weeks')?.value ?? 2);
    const hour        = parseInt(root.querySelector('#sched-hour')?.value ?? 8);
    const minute      = parseInt(root.querySelector('#sched-minute')?.value ?? 0);
    const notifyFail  = root.querySelector('#sched-notify-fail')?.checked !== false;
    const enabled     = root.querySelector('#sched-enabled')?.checked !== false;
    const isEdit      = !!this._schedTemp?._id;
    const testId      = this._schedTemp?._id || '';

    if (!name) { this._toast(this._t("ui_tst_enter_name_short"), 'warning'); return; }
    const saveBtn = root.querySelector("[data-action='save-sched-test']");
    if (saveBtn) { saveBtn.disabled = true; }

    const schedule = { mode, hour, minute };
    if (mode === 'weekly')   schedule.weekday        = weekday;
    if (mode === 'interval') schedule.interval_weeks = intervalWks;

    const config = {
      name, test_type: testType, schedule,
      notify_on_fail: notifyFail, enabled,
      last_run:    this._schedTemp?.last_run    || null,
      last_result: this._schedTemp?.last_result || null,
    };

    const result = await this._callWS('save_scheduled_test', { test_id: testId, config });
    if (result?.success) {
      this._showDialog = null;
      this._schedTemp  = null;
      await this._loadTestingData();
      this._render();
      this._toast(isEdit ? this._t("ui_tst_sched_updated") : this._t("ui_tst_sched_added"), 'success');
    } else {
      if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = isEdit ? this._t("ui_tst_save_changes") : this._t("ui_tst_add_schedule"); }
      this._toast(this._t("ui_tst_save_failed"), 'error');
    }
  }

  _renderTestResult(result) {
    const mods    = result.modules  || {};
    const bats    = result.batteries || {};
    const sensors = result.sensors  || {};
    const summary = result.summary  || {};

    const overallColor = result.overall === "pass"    ? "var(--sm-accent)" :
                         result.overall === "warning" ? "var(--sm-warning)" : "var(--sm-danger)";
    const overallBg    = result.overall === "pass"    ? "var(--sm-accent-dim)" :
                         result.overall === "warning" ? "var(--sm-warning-dim)" : "var(--sm-danger-dim)";
    const overallIcon  = result.overall === "pass"    ? icon("ok") :
                         result.overall === "warning" ? icon("warn") : icon("fail");

    return `
      <div class="sm-card" style="padding:0;overflow:hidden">

        <!-- Header bar -->
        <div style="padding:14px 18px;background:${overallBg};display:flex;align-items:center;gap:12px">
          <span style="font-size:22px;color:${overallColor}">${overallIcon}</span>
          <div style="flex:1">
            <div style="font-size:14px;font-weight:600;text-transform:capitalize">
              ${result.test_type} Test &mdash;
              <span style="color:${overallColor}">${result.overall.toUpperCase()}</span>
            </div>
            <div style="font-size:11px;opacity:0.75;margin-top:2px">
              ${result.timestamp} &middot; ${result.duration_seconds}s &middot;
              <span style="color:var(--sm-accent)">${summary.passed || 0} ${this._t("ui_tst_passed")}</span>
              ${summary.failed  ? ` &middot; <span style="color:var(--sm-danger)">${summary.failed} fejlede</span>` : ""}
              ${summary.warned  ? ` &middot; <span style="color:var(--sm-warning)">${summary.warned} ${this._t("ui_tst_warnings")}</span>` : ""}
              ${summary.skipped ? ` &middot; ${summary.skipped} sprunget over` : ""}
            </div>
          </div>
        </div>

        <!-- ${this._t("ui_tst_level_module")}e results -->
        <div style="padding:8px 14px">
          <div style="font-size:10px;font-weight:600;color:var(--sm-text-tertiary);
               text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px">${this._t("ui_tst_level_module")}er</div>
          ${Object.entries(mods).map(([id, m]) => {
            const color = m.status === "pass"    ? "var(--sm-accent)" :
                          m.status === "skipped" ? "var(--sm-text-tertiary)" :
                          m.status === "warning" ? "var(--sm-warning)" :
                          m.status === "fail"    ? "var(--sm-danger)" : "var(--sm-danger)";
            const label = m.status === "pass"    ? "PASS" :
                          m.status === "skipped" ? "SKIP" :
                          m.status === "warning" ? "WARN" :
                          m.status === "fail"    ? "FAIL" : "ERR";

            // Build reason string — informative and actionable
            let reason = "";
            if (m.status === "warning" && m.reason === "no_entities") {
              reason = this._t("ui_tst_r_not_configured");
            } else if (m.status === "skipped" && m.reason === "disabled") {
              reason = this._t("ui_tst_r_disabled");
            } else if (m.status === "skipped" && m.reason === "not selected") {
              reason = this._t("ui_tst_r_not_selected");
            } else if (m.status === "fail" && m.unavailable && m.unavailable.length > 0) {
              reason = this._t("ui_tst_r_unavailable") + m.unavailable.slice(0, 2).join(", ") +
                       (m.unavailable.length > 2 ? " +" + (m.unavailable.length-2) + this._t("ui_tst_more") : "");
            } else if (m.test_result?.message) {
              reason = m.test_result.message;
            } else if (m.message) {
              reason = m.message;
            }

            return `
              <div style="display:flex;align-items:flex-start;gap:10px;padding:7px 0;
                   border-bottom:1px solid var(--sm-border)22">
                <span style="color:${color};font-weight:700;font-size:10px;
                     min-width:36px;padding-top:2px">${label}</span>
                <div style="flex:1;min-width:0">
                  <div style="display:flex;align-items:center;gap:8px">
                    <span style="font-size:13px;font-weight:500">${MODULE_DEFS[id] ? this._t(MODULE_DEFS[id].name) : id}</span>
                    ${m.entities_total != null && m.entities_total > 0 ? `
                      <span style="font-size:11px;color:var(--sm-text-secondary)">
                        ${m.entities_available}/${m.entities_total} ${this._t("ui_tst_devices")}
                      </span>
                    ` : ""}
                  </div>
                  ${reason ? `
                    <div style="font-size:11px;color:${m.status === "fail" ? "var(--sm-danger)" : "var(--sm-text-secondary)"};
                         margin-top:2px;line-height:1.4">${reason}</div>
                  ` : ""}
                  ${m.test_result?.details && m.status === "fail" ? `
                    <div style="margin-top:4px;padding:6px 8px;background:rgba(255,255,255,0.03);
                         border-radius:6px;border-left:2px solid var(--sm-danger)">
                      ${Object.entries(m.test_result.details).slice(0,3).map(([k,v]) =>
                        typeof v === "string" || typeof v === "number" ? `
                          <div style="font-size:10px;color:var(--sm-text-tertiary);font-family:'DM Mono',monospace">
                            ${k}: ${v}
                          </div>` : ""
                      ).join("")}
                    </div>
                  ` : ""}
                </div>
              </div>
            `;
          }).join("")}

          <!-- Sensor summary (Full test) -->
          ${sensors.total > 0 ? `
            <div style="display:flex;align-items:center;gap:10px;padding:7px 0;
                 border-bottom:1px solid var(--sm-border)22">
              <span style="color:${sensors.offline > 0 ? "var(--sm-danger)" : "var(--sm-accent)"};
                   font-weight:700;font-size:10px;min-width:36px">
                ${sensors.offline > 0 ? "FAIL" : "PASS"}
              </span>
              <div style="flex:1">
                <span style="font-size:13px;font-weight:500">${this._t("ui_tab_sensors")}</span>
                <span style="font-size:11px;color:var(--sm-text-secondary);margin-left:8px">
                  ${sensors.online}/${sensors.total} online
                </span>
                ${sensors.offline > 0 ? `
                  <div style="font-size:11px;color:var(--sm-danger);margin-top:2px">
                    ${this._t("ui_tst_sensors_offline", { count: sensors.offline })}
                  </div>
                ` : ""}
              </div>
            </div>
          ` : ""}

          <!-- Battery summary -->
          ${bats.total > 0 ? `
            <div style="padding:8px 0;margin-top:2px">
              <div style="font-size:10px;font-weight:600;color:var(--sm-text-tertiary);
                   text-transform:uppercase;letter-spacing:0.06em;margin-bottom:5px">
                Batterier (informativt)
              </div>
              <div style="display:flex;gap:14px;font-size:12px;align-items:center">
                <span>${bats.total} ${this._t("ui_tst_bat_tracked")}</span>
                ${bats.low_count > 0 ? `
                  <span style="color:var(--sm-warning)">${bats.low_count} ${this._t("ui_tst_bat_low")}</span>
                ` : ""}
                ${bats.critical_count > 0 ? `
                  <span style="color:var(--sm-danger)">${bats.critical_count} ${this._t("ui_tst_bat_critical")}</span>
                ` : ""}
                ${bats.low_count === 0 && bats.critical_count === 0 ? `
                  <span style="color:var(--sm-accent)">${this._t("ui_tst_all_ok")}</span>
                ` : ""}
                <span style="font-size:10px;color:var(--sm-text-tertiary);margin-left:auto">
                  ${this._t("ui_tst_no_effect")}
                </span>
              </div>
            </div>
          ` : ""}
        </div>
      </div>
    `;
  }

  async _runTest(testType) {
    if (this._testRunning) return;
    this._testRunning = true;
    this._render();

    try {
      const result = await this._callWS("run_test", { test_type: testType });
      // F-24: _callWS returns null on failure. Say so instead of failing silently.
      if (!result) this._toast(this._t("ui_tst_could_not_run"), "error");
      if (result) {
        const [health, testResults] = await Promise.all([
          this._callWS("get_health_summary"),
          this._callWS("get_test_results"),
        ]);
        if (health) this._data.health = health;
        if (testResults) this._data.testResults = testResults.results || [];
      }
    } catch (err) {
      console.error("Test failed:", err);
      this._toast(this._t("ui_tst_failed"), "error");
    }

    this._testRunning = false;
    this._testDescExpanded = false;
    this._schedTemp   = null;    // temp config for scheduled test editing
    this._schedSaving  = false;   // prevents double-submit
    this._render();
  }

  async _quickTestSiren() {
    if (this._sirenTestRunning || this._testRunning) return;
    this._sirenTestRunning = true;

    // Update button in-place without re-render (which would close the dialog)
    const btn = this.shadowRoot.querySelector("[data-action='quick-test-siren']");
    if (btn) { btn.disabled = true; btn.textContent = 'Tester...'; }

    try {
      const result = await this._callWS('quick_test_siren');
      if (result?.success) {
        const tested = result.details?.entities_tested?.map(e => e.entity_id).join(', ') || 'done';
        this._toast(this._t("ui_tst_siren_ok") + tested, 'success');
      } else {
        this._toast(this._t("ui_tst_siren_failed") + (result?.message || this._t("ui_unknown_error")), 'error');
      }
    } catch (err) {
      this._toast(this._t("ui_tst_siren_error") + String(err), 'error');
    }

    this._sirenTestRunning = false;
    if (btn) { btn.disabled = false; btn.innerHTML = icon('siren') + ' ' + this._t("ui_tst_test_sound") + ''; }
  }

  async _quickTestLights() {
    if (this._lightsTestRunning || this._testRunning) return;
    this._lightsTestRunning = true;

    // Update button in-place without re-render (which would close the dialog)
    const btn = this.shadowRoot.querySelector("[data-action='quick-test-lights']");
    if (btn) { btn.disabled = true; btn.textContent = 'Tester...'; }

    try {
      const result = await this._callWS('quick_test_lights');
      if (result?.success) {
        const tested = result.details?.lights_tested?.join(', ') || 'done';
        this._toast(this._t("ui_tst_blink_ok") + tested, 'success');
      } else {
        this._toast(this._t("ui_tst_blink_failed") + (result?.message || this._t("ui_unknown_error")), 'error');
      }
    } catch (err) {
      this._toast(this._t("ui_tst_blink_error") + String(err), 'error');
    }

    this._lightsTestRunning = false;
    if (btn) { btn.disabled = false; btn.innerHTML = icon('lights') + ' ' + this._t("ui_tst_test_blink") + ''; }
  }
};
