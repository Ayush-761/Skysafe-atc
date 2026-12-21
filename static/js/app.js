/**
 * SKYSAFE ATC — Main Frontend Application Controller
 * Synchronizes with Flask REST APIs for Auto Simulation, Emergency Decisions,
 * Radar/List Views, DSA Visualization Lab, Reports, and Settings.
 */
(function () {
  const state = {
    data: null,
    selectedFlightId: null,
    activeView: "dashboard",
    dsaHashQuery: "",
    graphTab: "visual",
    bstTab: "tree",
    dsaMode: "live",
    demoViz: null,
    graphTrace: null,
    graphTraceStep: 0,
    bstTrace: null,
    bstAnimTimer: null,
    bstAnimStep: -1,
    hashTrace: null,
    lastDemoBanner: "",
    pollTimer: null,
    autoStepTimer: null,
    steppingInFlight: false,
  };

  const _htmlCache = new WeakMap();
  function setHtmlIfChanged(el, html) {
    if (!el) return false;
    if (_htmlCache.get(el) === html) return false;
    _htmlCache.set(el, html);
    el.innerHTML = html;
    return true;
  }

  let radar = null;

  async function apiRequest(url, options = {}) {
    const cfg = {
      headers: { "Content-Type": "application/json" },
      ...options,
    };
    const res = await fetch(url, cfg);
    let payload = {};
    try {
      payload = await res.json();
    } catch (_) {
      payload = {};
    }
    if (!res.ok) {
      throw new Error(payload.error || payload.message || `Request failed (${res.status})`);
    }
    return payload;
  }

  function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function priorityBadge(priority) {
    if (priority === 1) return `<span class="badge-danger mono">P1 · EMERGENCY</span>`;
    if (priority === 2) return `<span class="badge-amber mono">P2 · LOW FUEL</span>`;
    return `<span class="badge-cyan mono">P3 · NORMAL</span>`;
  }

  function statusBadge(status) {
    if (!status) return `<span class="badge-muted">—</span>`;
    if (status === "Crashed" || status === "Diverted") return `<span class="badge-danger">${escapeHtml(status)}</span>`;
    if (status === "Landing" || status === "Taking Off") return `<span class="badge-amber">${escapeHtml(status)}</span>`;
    if (status === "Landed/At Stand" || status === "Departed") return `<span class="badge-green">${escapeHtml(status)}</span>`;
    if (status.includes("Waiting")) return `<span class="badge-cyan">${escapeHtml(status)}</span>`;
    return `<span class="badge-muted">${escapeHtml(status)}</span>`;
  }

  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    document.querySelectorAll(".view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `view-${viewName}`);
    });
    if (state.data) renderAll();
  }

  async function fetchState() {
    try {
      const data = await apiRequest("/api/state", { method: "GET" });
      state.data = data;
      renderAll();
    } catch (err) {
      console.error("State poll error:", err);
    }
  }

  function selectFlight(flightId) {
    state.selectedFlightId = flightId;
    renderAll();
  }

  function syncAutoStepTimer(sim) {
    const intervalMs = 400;
    if (state.autoStepTimer) return;
    state.autoStepTimer = setInterval(async () => {
      if (
        state.steppingInFlight ||
        !state.data ||
        !state.data.simulation ||
        !state.data.simulation.running ||
        state.data.simulation.game_over
      ) {
        return;
      }
      state.steppingInFlight = true;
      try {
        const nextState = await apiRequest("/api/sim/step", {
          method: "POST",
          body: JSON.stringify({ auto: true, dt: 0.4 }),
        });
        state.data = nextState;
        renderAll();
      } catch (err) {
        console.error("Auto-step error:", err);
      } finally {
        state.steppingInFlight = false;
      }
    }, intervalMs);
  }

  // ==================== RENDERERS ====================
  function renderAll() {
    const d = state.data;
    if (!d) return;

    syncAutoStepTimer(d.simulation);
    renderTopBar(d);
    renderStats(d);
    renderSimControls(d);
    if (radar) {
      radar.update(d, state.selectedFlightId);
    }
    if (state.activeView === "dashboard") {
      renderRadarListView(d);
      renderRightAlertCard(d);
      renderInspector(d);
      renderDashboardBottom(d);
    } else if (state.activeView === "flights") {
      renderFlightsView(d);
    } else if (state.activeView === "arrivals") {
      renderArrivalsView(d);
    } else if (state.activeView === "departures") {
      renderDeparturesView(d);
    } else if (state.activeView === "runways") {
      renderRunwaysView(d);
    } else if (state.activeView === "emergency") {
      renderEmergencyView(d);
    } else if (state.activeView === "dsa") {
      renderDsaLab(d);
    } else if (state.activeView === "reports") {
      renderReportsView(d);
    } else if (state.activeView === "settings") {
      renderSettingsView(d);
    }
  }

  function renderTopBar(d) {
    const sim = d.simulation || {};
    const airport = d.airport || {};
    const wx = airport.weather || {};

    if (airport.name) document.getElementById("airport-name").textContent = airport.name;
    if (wx.temp) document.getElementById("wx-temp").textContent = wx.temp;
    if (wx.condition) document.getElementById("wx-cond").textContent = wx.condition;
    if (wx.wind) document.getElementById("wx-wind").textContent = wx.wind;

    document.getElementById("sim-clock").textContent = sim.time_str || "14:00:00";
    document.getElementById("sim-tick").textContent = `T+${sim.tick ?? 0}`;

    const badge = document.getElementById("airport-status-badge");
    const badgeText = document.getElementById("airport-status-text");
    const op = airport.operational_status || "OPERATIONAL";
    badge.className = "status-pill";
    if (op.includes("EMERGENCY") || op.includes("CRASH")) badge.classList.add("status-alert");
    else if (op.includes("RESTRICTED")) badge.classList.add("status-caution");
    else badge.classList.add("status-operational");
    badgeText.textContent = op;

    const btnUndo = document.getElementById("btn-sim-undo");
    const undoStack = d.dsa_viz && d.dsa_viz.undo_stack;
    if (btnUndo && undoStack) btnUndo.disabled = Boolean(undoStack.is_empty);

    const gameOverBanner = document.getElementById("game-over-banner");
    const gameOverText = document.getElementById("game-over-text");
    if (sim.game_over) {
      gameOverBanner.classList.remove("hidden");
      const crashed = (d.flights || []).filter((f) => f.status === "Crashed").map((f) => f.flight_id);
      gameOverText.textContent = `CRASH: ${crashed.join(", ") || "Emergency aircraft"} ran out of time! Safety Score: ${sim.safety_score ?? 0}%`;
    } else {
      gameOverBanner.classList.add("hidden");
    }

    document.getElementById("nav-badge-arrivals").textContent = (d.landing_queue || []).length;
    document.getElementById("nav-badge-departures").textContent = (d.departure_queue || []).length;
    document.getElementById("nav-badge-emergency").textContent = (d.emergencies || []).length;
  }

  function renderStats(d) {
    const s = d.stats || {};
    document.getElementById("stat-total-active").textContent = s.total_active ?? 0;
    document.getElementById("stat-incoming").textContent = s.incoming ?? 0;
    document.getElementById("stat-outgoing").textContent = s.outgoing ?? 0;
    document.getElementById("stat-waiting-landing").textContent = s.waiting_landing ?? 0;
    document.getElementById("stat-waiting-departure").textContent = s.waiting_departure ?? 0;
    document.getElementById("stat-runways").textContent = `${s.available_runways ?? 0} / ${s.occupied_runways ?? 0} / ${s.reserved_runways ?? 0}`;
    document.getElementById("stat-emergencies").textContent = s.emergency_count ?? 0;
    document.getElementById("stat-terminal").textContent = `${s.terminal_count ?? 0}/${s.terminal_capacity ?? 8}`;
    document.getElementById("stat-safety-score").textContent = `${s.safety_score ?? 100}%`;
  }

  function renderSimControls(d) {
    const sim = d.simulation || {};
    const startBtn = document.getElementById("btn-sim-start");
    const autoBtn = document.getElementById("btn-auto-sim");
    const autoLabel = document.getElementById("btn-auto-sim-label");
    const btnPause = document.getElementById("btn-sim-pause");
    const btnResume = document.getElementById("btn-sim-resume");

    const isAutoOn = Boolean(sim.auto_mode && sim.running);
    const isManualRunning = Boolean(sim.running && !sim.auto_mode);
    if (startBtn) {
      startBtn.disabled = isManualRunning || Boolean(sim.game_over);
      startBtn.textContent = isManualRunning ? "▶ Running" : "▶ Start";
    }
    autoBtn.classList.toggle("active", isAutoOn);
    autoLabel.textContent = isAutoOn ? "Auto Simulation (ON)" : "Auto Simulation (OFF)";

    if (sim.running) {
      btnPause.classList.remove("hidden");
      btnResume.classList.add("hidden");
    } else {
      btnPause.classList.add("hidden");
      btnResume.classList.remove("hidden");
      btnResume.disabled = Boolean(sim.game_over);
    }

    const mult = sim.speed_multiplier || 1;
    document.querySelectorAll(".speed-btn").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.speed) === mult);
    });

    const ovBadge = document.getElementById("emergency-speed-badge");
    if (ovBadge) {
      if (sim.emergency_speed_override) {
        ovBadge.textContent = `EMERGENCY SPEED OVERRIDE - 1x${sim.saved_speed_multiplier ? ` (Saved ${sim.saved_speed_multiplier}x)` : ""}`;
        ovBadge.classList.remove("hidden");
      } else {
        ovBadge.classList.add("hidden");
      }
    }

    document.getElementById("sim-next-event").textContent = sim.next_event || "Idle";
  }

  function runwayBadgeClass(status) {
    if (status === "Temporarily Closed") return "badge-danger";
    if (status === "Available") return "badge-green";
    if (status === "Reserved" || status === "Clearing runway") return "badge-cyan";
    return "badge-amber";
  }

  function renderRadarListView(d) {
    const wrap = document.getElementById("radar-list-view");
    if (wrap && wrap.classList.contains("hidden")) return;
    const tbody = document.getElementById("radar-list-tbody");
    if (!tbody) return;
    const flights = (d.flights || []).filter((f) => f.status !== "Departed" && f.status !== "Diverted");
    const html = flights.length
      ? flights
          .map(
            (f) => `<tr>
              <td class="mono"><strong>${escapeHtml(f.flight_id)}</strong></td>
              <td>${escapeHtml(f.direction)}</td>
              <td>${statusBadge(f.status)}</td>
              <td class="mono" style="font-size:11px;">${escapeHtml(f.movement_phase || "—")}</td>
              <td>${priorityBadge(f.priority)}</td>
              <td class="mono">${escapeHtml(f.fuel_pct ?? 100)}%</td>
              <td class="mono">${escapeHtml(f.assigned_runway || f.position || "—")}</td>
              <td><button class="btn btn-secondary btn-xs" data-select-flight="${escapeHtml(f.flight_id)}">Inspect</button></td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="8" class="muted-text">No active flights.</td></tr>`;
    setHtmlIfChanged(tbody, html);
  }

  function renderRightAlertCard(d) {
    const panel = document.getElementById("right-alert-panel");
    const titleEl = document.getElementById("right-alert-title");
    const badgeEl = document.getElementById("right-alert-badge");
    const bodyEl = document.getElementById("right-alert-body");
    const sim = d.simulation || {};
    const currentTick = sim.tick ?? 0;

    const alerts = d.alerts && d.alerts.length ? d.alerts : d.emergencies || [];
    panel.classList.remove("is-emergency", "is-warning");

    if (alerts.length === 0) {
      titleEl.textContent = "AUTO SUPERVISOR";
      badgeEl.className = sim.auto_mode && sim.running ? "badge-green mono" : "badge-muted mono";
      badgeEl.textContent = sim.auto_mode && sim.running ? "AUTO ACTIVE" : "MANUAL";
      const activities = (d.supervisor_activities || []).slice(-6).reverse();
      const tasks = (d.supervisor_tasks || []).filter((t) => t.status === "ACTIVE" || t.status === "PENDING").slice(-4).reverse();

      const tasksHtml = tasks.length
        ? `<div class="sup-section-label">Active Tasks</div>${tasks
            .map(
              (t) => `<div class="sup-task-row">
                <div class="mono" style="font-size:11px;"><strong>${escapeHtml(t.flight_id)}</strong> · ${escapeHtml(t.task_type)}${t.target ? ` → ${escapeHtml(t.target)}` : ""}</div>
                <button class="btn btn-ghost btn-xs" data-cancel-task="${escapeHtml(t.task_id)}">Cancel</button>
              </div>`
            )
            .join("")}`
        : "";

      const feedHtml = activities.length
        ? `<div class="sup-section-label">Decision Feed (AUTO &amp; MANUAL)</div>${activities
            .map(
              (a) => `<div class="sup-feed-item">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                  <span class="${a.source === "AUTO" ? "badge-cyan" : "badge-amber"} mono" style="font-size:9.5px;padding:1px 5px;">${escapeHtml(a.source)}</span>
                  <strong class="mono" style="font-size:11px;">${escapeHtml(a.flight_id || "SYS")} · ${escapeHtml(a.action)}</strong>
                  <span class="muted-text mono" style="font-size:10px;margin-left:auto;">${escapeHtml(a.timestamp)}</span>
                </div>
                <div class="muted-text" style="font-size:10.5px;margin-top:2px;">${escapeHtml(a.reason)} → <span class="text-cyan">${escapeHtml(a.outcome)}</span></div>
              </div>`
            )
            .join("")}`
        : `<p class="muted-text" style="font-size:11.5px;margin-top:6px;">No supervisor decisions logged yet. Start Auto Simulation or issue a manual clearance.</p>`;

      setHtmlIfChanged(
        bodyEl,
        `<p class="muted-text" style="font-size:11.5px;margin-bottom:6px;">
          ${sim.auto_mode
            ? "Supervisor is managing routine landings, FIFO departures, and emergency overrides."
            : "Click <strong>Auto Simulation</strong> to enable autonomous tower decisions."}
        </p>${tasksHtml}${feedHtml}`
      );
      return;
    }

    const topAlert = alerts[0];
    const isCritical = topAlert.priority === 1 || topAlert.fault_severity === "CRITICAL";
    panel.classList.add(isCritical ? "is-emergency" : "is-warning");
    titleEl.textContent = isCritical ? "⚠ EMERGENCY ALERT" : "⚠ FUEL / FAULT WARNING";
    badgeEl.className = isCritical ? "badge-danger mono" : "badge-amber mono";
    badgeEl.textContent = "LIVE";

    const left =
      topAlert.emergency_deadline_tick != null
        ? Math.max(0, topAlert.emergency_deadline_tick - currentTick)
        : null;
    const reason =
      topAlert.fault_type ||
      topAlert.emergency_category ||
      (topAlert.fuel_pct <= 25 ? `Low Fuel (${topAlert.fuel_pct}%)` : "Emergency");

    const showResolveFault = Boolean(topAlert.fault_type && !topAlert.fault_type.includes("Medical"));
    const showPriorityLand = topAlert.direction === "Arrival";

    bodyEl.innerHTML = alerts
      .slice(0, 2)
      .map((a) => {
        const aLeft =
          a.emergency_deadline_tick != null
            ? Math.max(0, a.emergency_deadline_tick - currentTick)
            : null;
        const aReason = a.fault_type || a.emergency_category || "Emergency";
        return `<div class="alert-item-box" data-select-flight="${escapeHtml(a.flight_id)}">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong class="mono text-red" style="font-size:14px;">${escapeHtml(a.flight_id)} — ${escapeHtml(aReason)}</strong>
            <span class="badge-danger mono">${aLeft != null ? `⏱ ${aLeft}t` : escapeHtml(a.fault_severity || "HIGH")}</span>
          </div>
          <div class="muted-text" style="font-size:11.5px;">
            Status: <strong>${escapeHtml(a.status)}</strong> · Fuel: <strong class="mono">${escapeHtml(a.fuel_pct ?? 100)}%</strong>
            ${a.held_by_controller ? "· <span class='text-amber'>HELD FOR DECISION</span>" : ""}
          </div>
          <div class="alert-actions-row">
            ${a.direction === "Arrival"
              ? `<button class="btn btn-green btn-xs" data-decide-flight="${escapeHtml(a.flight_id)}" data-decision="approve_priority_landing">✓ Priority Land</button>`
              : `<button class="btn btn-cyan btn-xs" data-decide-flight="${escapeHtml(a.flight_id)}" data-decision="resolve_fault">✓ Resolve &amp; Resume</button>`}
            <button class="btn btn-danger btn-xs" data-decide-flight="${escapeHtml(a.flight_id)}" data-decision="divert">✕ Divert</button>
            <button class="btn btn-secondary btn-xs" data-decide-flight="${escapeHtml(a.flight_id)}" data-decision="hold">⏸ Hold</button>
            ${a.fault_type && a.direction === "Arrival"
              ? `<button class="btn btn-cyan btn-xs" data-decide-flight="${escapeHtml(a.flight_id)}" data-decision="resolve_fault">🔧 Clear Fault</button>`
              : ""}
          </div>
        </div>`;
      })
      .join("");
  }

  function renderInspector(d) {
    const emptyEl = document.getElementById("inspector-empty");
    const detailsEl = document.getElementById("inspector-details");
    const badgeEl = document.getElementById("selected-flight-badge");
    const panelEl = document.querySelector(".inspector-panel");

    const flight = (d.flights || []).find((f) => f.flight_id === state.selectedFlightId);
    if (!flight) {
      state.selectedFlightId = null;
      emptyEl.classList.remove("hidden");
      detailsEl.classList.add("hidden");
      badgeEl.textContent = "NO SELECTION";
      if (panelEl) panelEl.style.borderColor = "";
      return;
    }

    if (panelEl) {
      panelEl.style.borderColor =
        flight.priority === 1 || flight.alert_pending
          ? "#ef4444"
          : flight.priority === 2
          ? "#f59e0b"
          : "";
    }

    emptyEl.classList.add("hidden");
    detailsEl.classList.remove("hidden");
    badgeEl.textContent = flight.flight_id;

    document.getElementById("det-flight-id").textContent = flight.flight_id;
    document.getElementById("det-airline").textContent = flight.airline;
    document.getElementById("det-aircraft-type").textContent = flight.aircraft_type;
    document.getElementById("det-direction").textContent = flight.direction;
    document.getElementById("det-status").innerHTML = statusBadge(flight.status);
    const detPhase = document.getElementById("det-phase");
    if (detPhase) detPhase.textContent = flight.movement_phase || "—";
    document.getElementById("det-priority").innerHTML = priorityBadge(flight.priority);
    document.getElementById("det-fuel").textContent = `${flight.fuel_pct ?? 100}%`;
    document.getElementById("det-position").textContent = flight.position || "—";
    document.getElementById("det-runway").textContent = flight.assigned_runway || "None";

    document.getElementById("btn-act-request-landing").disabled = !(flight.direction === "Arrival" && flight.status === "Scheduled");
    document.getElementById("btn-act-declare-emergency").disabled =
      flight.direction !== "Arrival" ||
      ["Taking Off", "Landed/At Stand", "Departed", "Crashed", "Diverted"].includes(flight.status);
    document.getElementById("btn-act-assign-runway").disabled = !(flight.status === "Waiting Landing" || flight.status === "Waiting Departure");
    document.getElementById("btn-act-complete-op").disabled = !(flight.status === "Landing" || flight.status === "Taking Off");
    document.getElementById("btn-act-remove-flight").disabled = !["Landed/At Stand", "Departed", "Crashed", "Diverted"].includes(flight.status);
  }

  function renderDashboardBottom(d) {
    const flightMap = new Map((d.flights || []).map((f) => [f.flight_id, f]));

    // 1. Landing Priority Queue
    const lq = d.landing_queue || [];
    document.getElementById("dash-lpq-count").textContent = `${lq.length}`;
    document.getElementById("dash-landing-queue").innerHTML = lq.length
      ? lq
          .map((item, i) => {
            const fid = typeof item === "string" ? item : item.flight_id;
            const f = flightMap.get(fid) || {};
            const p = item.priority ?? f.priority ?? 3;
            return `<div class="queue-row" data-select-flight="${escapeHtml(fid)}">
              <div><strong class="mono">#${i + 1} ${escapeHtml(fid)}</strong> <span class="muted-text">${escapeHtml(f.aircraft_type || "")}</span></div>
              ${priorityBadge(p)}
            </div>`;
          })
          .join("")
      : `<p class="muted-text">No aircraft waiting for landing.</p>`;

    // 2. Departure FIFO Queue
    const dq = d.departure_queue || [];
    document.getElementById("dash-dfq-count").textContent = `${dq.length}`;
    document.getElementById("dash-departure-queue").innerHTML = dq.length
      ? dq
          .map((item, i) => {
            const fid = typeof item === "string" ? item : item.flight_id;
            const f = flightMap.get(fid) || (typeof item === "object" && item ? item : {});
            return `<div class="queue-row" data-select-flight="${escapeHtml(fid)}">
              <div><strong class="mono">#${i + 1} ${escapeHtml(fid)}</strong> <span class="muted-text">${escapeHtml(f.airline || "")}</span></div>
              <span class="badge-green mono">[${i + 1}]</span>
            </div>`;
          })
          .join("")
      : `<p class="muted-text">No aircraft waiting for departure.</p>`;

    // 3. Runway Status
    const runways = d.runways || [];
    document.getElementById("dash-runway-status").innerHTML = runways
      .map((r) => {
        const cls = runwayBadgeClass(r.status);
        const lbl = r.assigned_flight_id ? `${r.status} (${r.assigned_flight_id})` : r.status;
        return `<div class="queue-row">
          <strong class="mono">${escapeHtml(r.runway_id)}</strong>
          <span class="${cls}">${escapeHtml(lbl)}</span>
        </div>`;
      })
      .join("");

    // 4. Live Event Log
    const logs = d.event_log || [];
    document.getElementById("dash-event-log").innerHTML = logs.length
      ? [...logs]
          .reverse()
          .slice(0, 25)
          .map((entry) => {
            const etype = (entry.type || "INFO").toUpperCase();
            let lvl = "info";
            if (etype === "EMERGENCY") lvl = "danger";
            else if (etype === "RUNWAY") lvl = "warning";
            else if (etype === "LANDING" || etype === "DEPARTURE") lvl = "success";
            const ts = entry.timestamp || entry.time || "";
            const msg = entry.message || entry;
            return `<div class="log-entry log-${lvl}">${ts ? `[${escapeHtml(ts)}] ` : ""}${escapeHtml(msg)}</div>`;
          })
          .join("")
      : `<p class="muted-text">No events logged yet.</p>`;
  }

  function renderFlightsView(d) {
    const flights = d.flights || [];
    document.getElementById("flights-table-count").textContent = `${flights.length} flights`;
    document.getElementById("flights-table-body").innerHTML = flights.length
      ? flights
          .map(
            (f) => `<tr>
              <td class="mono"><strong>${escapeHtml(f.flight_id)}</strong></td>
              <td>${escapeHtml(f.airline)}</td>
              <td class="mono">${escapeHtml(f.aircraft_type)}</td>
              <td>${escapeHtml(f.direction)}</td>
              <td class="mono">${escapeHtml(f.scheduled_time)}</td>
              <td>${statusBadge(f.status)}</td>
              <td>${priorityBadge(f.priority)}</td>
              <td class="mono">${escapeHtml(f.fuel_pct ?? 100)}%</td>
              <td class="mono">${escapeHtml(f.position)}</td>
              <td>
                <button class="btn btn-secondary btn-xs" data-inspect-flight="${escapeHtml(f.flight_id)}">Inspect</button>
                <button class="btn btn-ghost btn-xs" data-remove-flight="${escapeHtml(f.flight_id)}">Remove</button>
              </td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="10" class="muted-text">No flights registered.</td></tr>`;
  }

  function renderArrivalsView(d) {
    const flightMap = new Map((d.flights || []).map((f) => [f.flight_id, f]));
    const lq = d.landing_queue || [];
    document.getElementById("arrivals-table-body").innerHTML = lq.length
      ? lq
          .map((item, idx) => {
            const fid = typeof item === "string" ? item : item.flight_id;
            const f = flightMap.get(fid) || {};
            const p = item.priority ?? f.priority ?? 3;
            return `<tr>
              <td class="mono">#${idx + 1}</td>
              <td class="mono"><strong>${escapeHtml(fid)}</strong></td>
              <td>${escapeHtml(f.airline || "—")} · <span class="mono">${escapeHtml(f.aircraft_type || "")}</span></td>
              <td>${priorityBadge(p)}</td>
              <td class="mono">${escapeHtml(f.fuel_pct ?? 100)}%</td>
              <td class="mono">${escapeHtml(f.position || "—")}</td>
              <td><button class="btn btn-secondary btn-xs" data-inspect-flight="${escapeHtml(fid)}">Inspect</button></td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="muted-text">Landing Priority Queue is empty.</td></tr>`;
  }

  function renderDeparturesView(d) {
    const flightMap = new Map((d.flights || []).map((f) => [f.flight_id, f]));
    const dq = d.departure_queue || [];
    document.getElementById("departures-table-body").innerHTML = dq.length
      ? dq
          .map((item, idx) => {
            const fid = typeof item === "string" ? item : item.flight_id;
            const f = flightMap.get(fid) || (typeof item === "object" && item ? item : {});
            return `<tr>
              <td class="mono">#${idx + 1}</td>
              <td class="mono"><strong>${escapeHtml(fid)}</strong></td>
              <td>${escapeHtml(f.airline || "—")} · <span class="mono">${escapeHtml(f.aircraft_type || "")}</span></td>
              <td class="mono">${escapeHtml(f.scheduled_time || "—")}</td>
              <td class="mono">${escapeHtml(f.position || "—")}</td>
              <td>${statusBadge(f.status)}</td>
              <td><button class="btn btn-secondary btn-xs" data-inspect-flight="${escapeHtml(fid)}">Inspect</button></td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="muted-text">Departure FIFO Queue is empty.</td></tr>`;
  }

  function renderRunwaysView(d) {
    const runways = d.runways || [];
    document.getElementById("runways-cards-container").innerHTML = runways
      .map((r) => {
        const isClosed = r.status === "Temporarily Closed";
        const isBusy = r.status !== "Available" && !isClosed;
        const badgeClass = runwayBadgeClass(r.status);
        return `<div class="runway-card">
          <div class="panel-header">
            <h3 class="panel-title mono">${escapeHtml(r.runway_id)}</h3>
            <span class="${badgeClass}">${escapeHtml(r.status)}</span>
          </div>
          <div class="detail-grid">
            <div><span class="detail-label">Assigned Aircraft</span><span class="detail-value mono">${escapeHtml(r.assigned_flight_id || "None")}</span></div>
            <div><span class="detail-label">Operation</span><span class="detail-value">${escapeHtml(r.operation || "Idle")}</span></div>
          </div>
          <div class="inline-action-group">
            <button class="btn btn-cyan btn-sm" data-release-runway="${escapeHtml(r.runway_id)}" ${!isBusy ? "disabled" : ""}>Release Runway</button>
            <button class="btn btn-secondary btn-sm" data-toggle-runway="${escapeHtml(r.runway_id)}" ${isBusy ? "disabled" : ""}>${isClosed ? "Reopen Runway" : "Close Temporarily"}</button>
          </div>
        </div>`;
      })
      .join("");
  }

  function renderEmergencyView(d) {
    const select = document.getElementById("emg-flight-select");
    const eligible = (d.flights || []).filter(
      (f) => f.direction === "Arrival" && !["Landed/At Stand", "Departed", "Crashed", "Diverted"].includes(f.status)
    );
    const prev = select.value;
    select.innerHTML = eligible.length
      ? eligible.map((f) => `<option value="${escapeHtml(f.flight_id)}">${escapeHtml(f.flight_id)} (${escapeHtml(f.status)})</option>`).join("")
      : `<option value="">No eligible arrival flights</option>`;
    if (prev && eligible.some((f) => f.flight_id === prev)) select.value = prev;

    const emergencies = d.emergencies || [];
    document.getElementById("emg-view-count").textContent = `${emergencies.length} active`;
    document.getElementById("emg-active-list").innerHTML = emergencies.length
      ? emergencies
          .map(
            (f) => `<div class="queue-row" data-inspect-flight="${escapeHtml(f.flight_id)}">
              <div><strong class="mono text-red">${escapeHtml(f.flight_id)}</strong> · ${escapeHtml(f.fault_type || f.emergency_category || "Emergency")}</div>
              ${statusBadge(f.status)}
            </div>`
          )
          .join("")
      : `<p class="muted-text">No active emergencies.</p>`;
  }

  function renderGraphSvg(graph, trace, stepIdx) {
    const pos = graph.positions || {};
    const edges = graph.edges || [];
    const nodes = Object.keys(pos);
    if (!nodes.length) return `<p class="muted-text">No graph node coordinates available.</p>`;

    let visitedSet = new Set();
    let pathSet = new Set();
    let currentNode = null;
    if (trace) {
      if (Array.isArray(trace.steps) && trace.steps.length) {
        const s = trace.steps[Math.min(stepIdx, trace.steps.length - 1)];
        currentNode = s.current || null;
        (s.visited || []).forEach((n) => visitedSet.add(n));
      } else if (Array.isArray(trace.visited)) {
        trace.visited.forEach((n) => visitedSet.add(n));
      }
      if (!trace.steps || stepIdx >= trace.steps.length - 1) {
        (trace.path || []).forEach((n) => pathSet.add(n));
      }
    } else if (graph.last_route && Array.isArray(graph.last_route.path)) {
      graph.last_route.path.forEach((n) => pathSet.add(n));
    }

    const pathPairs = new Set();
    const activePath = trace && (!trace.steps || stepIdx >= trace.steps.length - 1) ? (trace.path || []) : (graph.last_route && graph.last_route.path) || [];
    for (let i = 0; i < activePath.length - 1; i++) {
      pathPairs.add(`${activePath[i]}|${activePath[i + 1]}`);
      pathPairs.add(`${activePath[i + 1]}|${activePath[i]}`);
    }

    const edgesSvg = edges
      .map((e) => {
        const u = e.from || e[0];
        const v = e.to || e[1];
        const p1 = pos[u];
        const p2 = pos[v];
        if (!p1 || !p2) return "";
        const isPath = pathPairs.has(`${u}|${v}`);
        return `<line x1="${p1[0]}" y1="${p1[1]}" x2="${p2[0]}" y2="${p2[1]}" stroke="${isPath ? "#00e5ff" : "#264063"}" stroke-width="${isPath ? 3.2 : 1.3}" stroke-opacity="${isPath ? 0.95 : 0.7}"/>`;
      })
      .join("");

    const nodesSvg = nodes
      .map((n) => {
        const [x, y] = pos[n];
        const isCurr = n === currentNode;
        const isPath = pathSet.has(n);
        const isVis = visitedSet.has(n);
        const fill = isCurr ? "#f59e0b" : isPath ? "#00e5ff" : isVis ? "#10b981" : "#1e3a5f";
        const r = isCurr || isPath ? 6.5 : 4.5;
        const shortLbl = n.replace("STAND-", "S").replace("DEP-Q-", "Q").replace("HOLD-SHORT-", "HS-");
        return `<g>
          <circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="#08101d" stroke-width="1.2"/>
          <text x="${x}" y="${y - 8}" text-anchor="middle" fill="${isPath || isCurr ? "#f8fafc" : "#94a3b8"}" font-size="8.5" font-family="JetBrains Mono, monospace">${escapeHtml(shortLbl)}</text>
        </g>`;
      })
      .join("");

    return `<div class="dsa-svg-box"><svg viewBox="0 0 1000 600" width="100%" height="260" style="background:#070e1b;border-radius:8px;border:1px solid #1e3252;">${edgesSvg}${nodesSvg}</svg></div>`;
  }

  function applyBstHighlight(bstTrace, stepLimit) {
    const viz = document.getElementById("dsa-bst-viz");
    if (!viz) return;
    const visitedArr = (bstTrace && Array.isArray(bstTrace.visited)) ? bstTrace.visited : [];
    const activeCount = stepLimit >= 0 ? Math.min(visitedArr.length, stepLimit + 1) : visitedArr.length;
    const visitedMap = new Map();
    for (let i = 0; i < activeCount; i++) {
      const v = visitedArr[i];
      visitedMap.set(`${v.scheduled_time}|${v.flight_id}`, i + 1);
    }
    const doneAnim = stepLimit < 0 || activeCount >= visitedArr.length;
    const matchSet = new Set();
    if (doneAnim && bstTrace) {
      if (bstTrace.match) matchSet.add(`${bstTrace.match.scheduled_time}|${bstTrace.match.flight_id}`);
      if (Array.isArray(bstTrace.matches)) {
        bstTrace.matches.forEach((m) => matchSet.add(`${m.scheduled_time}|${m.flight_id}`));
      }
    }
    const currentKey =
      stepLimit >= 0 && activeCount > 0 && activeCount <= visitedArr.length
        ? `${visitedArr[activeCount - 1].scheduled_time}|${visitedArr[activeCount - 1].flight_id}`
        : null;

    viz.querySelectorAll("[data-bst-key]").forEach((el) => {
      const key = el.getAttribute("data-bst-key");
      const visitOrder = visitedMap.get(key);
      const isVisited = visitOrder != null;
      const isMatch = matchSet.has(key);
      const isCurrent = key === currentKey;
      const stroke = isCurrent ? "#00e5ff" : isMatch ? "#10b981" : isVisited ? "#f59e0b" : "#38bdf8";
      const fill = isCurrent
        ? "rgba(0,229,255,0.24)"
        : isMatch
        ? "rgba(16,185,129,0.26)"
        : isVisited
        ? "rgba(245,158,11,0.18)"
        : "#0f1e34";
      if (el.tagName && el.tagName.toLowerCase() === "g") {
        const rect = el.querySelector("rect");
        if (rect) {
          rect.setAttribute("stroke", stroke);
          rect.setAttribute("fill", fill);
          rect.setAttribute("stroke-width", isCurrent || isMatch ? "2.8" : isVisited ? "2.2" : "1.2");
        }
        const sub = el.querySelector(".bst-sub-lbl");
        if (sub) {
          const baseTime = sub.getAttribute("data-time") || "";
          sub.textContent = `${baseTime}${isVisited ? ` #${visitOrder}` : ""}`;
          sub.setAttribute("fill", isMatch ? "#6ee7b7" : isCurrent ? "#67e8f9" : "#94a3b8");
        }
      } else {
        el.style.borderColor = isCurrent ? "#00e5ff" : isMatch ? "#10b981" : isVisited ? "#f59e0b" : "";
        el.style.background = isCurrent
          ? "rgba(0,229,255,0.18)"
          : isMatch
          ? "rgba(16,185,129,0.2)"
          : isVisited
          ? "rgba(245,158,11,0.16)"
          : "";
      }
    });
  }

  function startBstAnimation(trace) {
    if (state.bstAnimTimer) {
      clearInterval(state.bstAnimTimer);
      state.bstAnimTimer = null;
    }
    state.bstTrace = trace;
    const total = (trace && Array.isArray(trace.visited)) ? trace.visited.length : 0;
    if (!total) {
      state.bstAnimStep = -1;
      applyBstHighlight(trace, -1);
      return;
    }
    state.bstAnimStep = 0;
    applyBstHighlight(trace, 0);
    state.bstAnimTimer = setInterval(() => {
      state.bstAnimStep += 1;
      if (state.bstAnimStep >= total) {
        clearInterval(state.bstAnimTimer);
        state.bstAnimTimer = null;
        state.bstAnimStep = -1;
        applyBstHighlight(trace, -1);
        return;
      }
      applyBstHighlight(trace, state.bstAnimStep);
    }, 200);
  }

  function renderBstTreeSvg(bst, bstTrace) {
    const nodes = bst.nodes || [];
    if (!nodes.length) return `<p class="muted-text">BST is empty.</p>`;

    const maxDepth = Math.max(...nodes.map((n) => n.depth), 0);
    const total = Math.max(1, (bst.inorder || []).length);
    const width = Math.max(820, total * 74);
    const rowH = 64;
    const height = Math.max(220, (maxDepth + 1) * rowH + 40);

    const inorderIdx = new Map();
    (bst.inorder || []).forEach((item, idx) => inorderIdx.set(`${item.scheduled_time}|${item.flight_id}`, idx));
    const coords = new Map();
    nodes.forEach((n) => {
      const key = `${n.scheduled_time}|${n.flight_id}`;
      const ix = inorderIdx.has(key) ? inorderIdx.get(key) : 0;
      const x = 44 + ((ix + 0.5) / total) * (width - 88);
      const y = 32 + n.depth * rowH;
      coords.set(n.flight_id, [x, y]);
    });

    const edgesSvg = nodes
      .map((n) => {
        const p = coords.get(n.flight_id);
        let out = "";
        if (n.left && coords.has(n.left)) {
          const c = coords.get(n.left);
          out += `<line x1="${p[0]}" y1="${p[1]}" x2="${c[0]}" y2="${c[1]}" stroke="#2a4569" stroke-width="1.5"/>`;
        }
        if (n.right && coords.has(n.right)) {
          const c = coords.get(n.right);
          out += `<line x1="${p[0]}" y1="${p[1]}" x2="${c[0]}" y2="${c[1]}" stroke="#2a4569" stroke-width="1.5"/>`;
        }
        return out;
      })
      .join("");

    const nodesSvg = nodes
      .map((n) => {
        const [x, y] = coords.get(n.flight_id);
        const key = `${n.scheduled_time}|${n.flight_id}`;
        return `<g data-bst-key="${escapeHtml(key)}">
          <rect x="${x - 32}" y="${y - 16}" width="64" height="32" rx="6" fill="#0f1e34" stroke="#38bdf8" stroke-width="1.2"/>
          <text x="${x}" y="${y - 2}" text-anchor="middle" fill="#f8fafc" font-size="10" font-weight="700" font-family="JetBrains Mono, monospace">${escapeHtml(n.flight_id)}</text>
          <text class="bst-sub-lbl" data-time="${escapeHtml(n.scheduled_time)}" x="${x}" y="${y + 10}" text-anchor="middle" fill="#94a3b8" font-size="8.5" font-family="JetBrains Mono, monospace">${escapeHtml(n.scheduled_time)}</text>
        </g>`;
      })
      .join("");

    return `<div class="dsa-svg-box"><svg viewBox="0 0 ${width} ${height}" style="width:100%;min-width:${width}px;height:${height}px;background:#070e1b;border-radius:8px;border:1px solid #1e3252;">${edgesSvg}${nodesSvg}</svg></div>`;
  }

  function renderDsaLab(d) {
    const useDemo = state.dsaMode === "demo" && state.demoViz;
    const dsa = useDemo ? state.demoViz : (d.dsa_viz || {});
    const liveGraph = (d.dsa_viz && d.dsa_viz.airport_graph) || {};
    const bannerEl = document.getElementById("dsa-demo-banner");
    if (bannerEl) {
      if (state.lastDemoBanner) {
        bannerEl.classList.remove("hidden");
        setHtmlIfChanged(bannerEl, state.lastDemoBanner);
      } else {
        bannerEl.classList.add("hidden");
      }
    }

    // 1. FIFO Queue
    const fifo = dsa.departure_queue || { items: [], size: 0, recent_operations: [] };
    document.getElementById("dsa-fifo-meta").textContent = `Size: ${fifo.size ?? 0}`;
    const fifoViz = document.getElementById("dsa-fifo-viz");
    setHtmlIfChanged(
      fifoViz,
      !fifo.items || fifo.items.length === 0
        ? `<span class="fifo-marker">FRONT</span><span class="muted-text">Queue Empty</span><span class="fifo-marker">REAR</span>`
        : `<span class="fifo-marker">FRONT</span>${fifo.items
            .map((fid, i) => `<div class="fifo-block ${i === 0 ? "dsa-anim-pop" : ""}"><span class="muted-text mono">${i === 0 ? "FRONT (0)" : i === fifo.items.length - 1 ? `REAR (${i})` : `idx ${i}`}</span><strong class="mono text-green">${escapeHtml(fid)}</strong></div>`)
            .join(`<span class="fifo-arrow">&rarr;</span>`)}<span class="fifo-marker">REAR</span>`
    );
    setHtmlIfChanged(
      document.getElementById("dsa-fifo-ops"),
      (fifo.recent_operations || [])
        .slice(0, 5)
        .map((op) => `<span class="badge-muted">${escapeHtml(op)}</span>`)
        .join("")
    );

    // 2. Priority Queue
    const pq = dsa.landing_priority_queue || { heap: [], sorted: [], size: 0 };
    document.getElementById("dsa-pq-meta").textContent = `Heap Size: ${pq.size ?? 0}`;
    setHtmlIfChanged(
      document.getElementById("dsa-pq-heap"),
      (pq.heap || []).length
        ? pq.heap
            .map((n, idx) => `<div class="heap-node ${n.priority === 1 ? "p1" : n.priority === 2 ? "p2" : ""}">
              <span class="muted-text mono">heap[${idx}]</span>
              <strong class="mono">${escapeHtml(n.flight_id)}</strong>
              <span class="mono" style="font-size:11px">P${escapeHtml(n.priority)} · seq ${escapeHtml(n.seq)}</span>
            </div>`)
            .join("")
        : `<span class="muted-text">Heap Empty</span>`
    );
    setHtmlIfChanged(
      document.getElementById("dsa-pq-sorted"),
      (pq.sorted || []).length
        ? pq.sorted
            .map((n, idx) => `<div class="heap-node ${n.priority === 1 ? "p1" : n.priority === 2 ? "p2" : ""}">
              <span class="muted-text mono">#${idx + 1}</span>
              <strong class="mono">${escapeHtml(n.flight_id)}</strong>
              ${priorityBadge(n.priority)}
            </div>`)
            .join("")
        : `<span class="muted-text">No waiting arrivals</span>`
    );

    const treeEl = document.getElementById("dsa-pq-tree");
    if (treeEl) {
      const heapArr = pq.heap || [];
      if (!heapArr.length) {
        setHtmlIfChanged(treeEl, `<span class="muted-text">Heap Tree Empty</span>`);
      } else {
        const levels = [];
        let start = 0;
        let count = 1;
        while (start < heapArr.length) {
          levels.push(heapArr.slice(start, start + count).map((node, offset) => ({ node, idx: start + offset })));
          start += count;
          count *= 2;
        }
        setHtmlIfChanged(
          treeEl,
          levels
            .map(
              (lvl) => `<div class="heap-tree-level">${lvl
                .map(({ node, idx }) => {
                  const pCls = node.priority === 1 ? "p1" : node.priority === 2 ? "p2" : "";
                  const pIdx = node.parent_index != null ? `P:${node.parent_index}` : "ROOT";
                  const lIdx = node.left_child != null ? `L:${node.left_child}` : "L:-";
                  const rIdx = node.right_child != null ? `R:${node.right_child}` : "R:-";
                  return `<div class="heap-tree-node ${pCls}">
                    <span class="muted-text mono">[${idx}] ${pIdx}</span>
                    <strong class="mono">${escapeHtml(node.flight_id)} (P${escapeHtml(node.priority)})</strong>
                    <span class="muted-text mono">${lIdx} · ${rIdx}</span>
                  </div>`;
                })
                .join("")}</div>`
            )
            .join("")
        );
      }
    }

    // 3. HashMap + Educational Separate Chaining Demo
    const reg = dsa.flight_registry || { buckets: [], educational_chaining_demo: [] };
    const q = (state.dsaHashQuery || "").trim().toUpperCase();
    const traceEl = document.getElementById("dsa-hash-trace");
    if (traceEl) {
      setHtmlIfChanged(
        traceEl,
        state.hashTrace
          ? `<span class="badge-cyan">${escapeHtml(state.hashTrace.label)}</span> <span class="muted-text">${escapeHtml(state.hashTrace.message)}</span>`
          : `<span class="muted-text">Enter a Flight ID above and click Search, Insert, Update, or Delete to trace O(1) bucket placement.</span>`
      );
    }
    const nonEmpty = (reg.buckets || []).filter((b) => b.entries && b.entries.length > 0);
    setHtmlIfChanged(
      document.getElementById("dsa-hashmap-viz"),
      nonEmpty.length
        ? nonEmpty
            .map((b) => {
              const traceMatch = state.hashTrace && state.hashTrace.bucket_index === b.bucket;
              const match = traceMatch || (q && b.entries.some((e) => (e.key || e.flight_id || "").toUpperCase().includes(q)));
              return `<div class="hash-bucket ${match ? "highlighted" : ""}">
                <div class="bucket-header"><span>Bucket [${b.bucket}]</span><span>${b.entries.length} key(s)</span></div>
                ${b.entries
                  .map((e) => {
                    const k = e.key || e.flight_id || "";
                    return `<div class="bucket-entry"><strong class="mono">${escapeHtml(k)}</strong><span class="muted-text">${escapeHtml(e.status)}</span></div>`;
                  })
                  .join("")}
              </div>`;
            })
            .join("")
        : `<p class="muted-text">HashMap empty.</p>`
    );

    const chainEl = document.getElementById("dsa-chaining-demo");
    if (chainEl) {
      const chainDemo = reg.educational_chaining_demo;
      const chainBuckets = Array.isArray(chainDemo)
        ? chainDemo
        : (chainDemo && chainDemo.buckets) || [];
      setHtmlIfChanged(
        chainEl,
        chainBuckets.length
          ? chainBuckets
              .map(
                (b) => `<div class="hash-bucket">
                  <div class="bucket-header"><span>Chain [${b.bucket}]</span><span>${(b.chain || []).length} node(s)</span></div>
                  ${
                    (b.chain || []).length
                      ? b.chain
                          .map((item) => {
                            const k = typeof item === "string" ? item : item.key || item.flight_id || "";
                            return `<div class="bucket-entry"><strong class="mono text-cyan">${escapeHtml(k)}</strong><span class="muted-text mono">node</span></div>`;
                          })
                          .join("")
                      : `<span class="muted-text mono" style="font-size:11px;">null</span>`
                  }
                </div>`
              )
              .join("")
          : `<p class="muted-text">No chaining demo data.</p>`
      );
    }

    // 4. Undo Stack
    const stack = dsa.undo_stack || { items: [], size: 0, max_size: 25, recent_operations: [] };
    document.getElementById("dsa-stack-meta").textContent = `Depth: ${stack.size ?? 0} / ${stack.max_size ?? 25}`;
    setHtmlIfChanged(
      document.getElementById("dsa-stack-viz"),
      !stack.items || stack.items.length === 0
        ? `<span class="fifo-marker">TOP</span><span class="muted-text">Stack Empty</span><span class="fifo-marker">BOTTOM</span>`
        : `<span class="fifo-marker">TOP</span>${stack.items
            .map((item, i) => `<div class="fifo-block ${i === 0 ? "dsa-anim-pop" : ""}"><span class="muted-text mono">${i === 0 ? "TOP (Next Undo)" : `-${i}`}</span><strong class="mono text-amber">${escapeHtml(item.action)}</strong></div>`)
            .join(`<span class="fifo-arrow">&darr;</span>`)}<span class="fifo-marker">BOTTOM</span>`
    );
    setHtmlIfChanged(
      document.getElementById("dsa-stack-ops"),
      (stack.recent_operations || [])
        .slice(0, 5)
        .map((op) => `<span class="badge-muted">${escapeHtml(op)}</span>`)
        .join("")
    );

    // 5. Graph (Interactive Map + Dijkstra/BFS/DFS trace + Adjacency List / Matrix / Edge List)
    const graph = dsa.airport_graph || liveGraph || {
      node_count: 0,
      edge_count: 0,
      last_route: null,
      bfs_sample: [],
      reachable_count: 0,
      adjacency: {},
      adjacency_matrix: { nodes: [], matrix: [] },
      edge_list: [],
    };
    const startSel = document.getElementById("demo-graph-start");
    const targetSel = document.getElementById("demo-graph-target");
    const adjKeys = Object.keys(graph.adjacency || {});
    if (startSel && adjKeys.length && startSel.options.length !== adjKeys.length) {
      const prevS = startSel.value || "DEP-Q-1";
      const prevT = targetSel ? targetSel.value || "HOLD-SHORT-27L" : "HOLD-SHORT-27L";
      const opts = adjKeys.map((n) => `<option value="${escapeHtml(n)}">${escapeHtml(n)}</option>`).join("");
      startSel.innerHTML = opts;
      if (targetSel) targetSel.innerHTML = opts;
      if (adjKeys.includes(prevS)) startSel.value = prevS;
      if (targetSel && adjKeys.includes(prevT)) targetSel.value = prevT;
    }

    document.getElementById("dsa-graph-meta").textContent = `Nodes: ${graph.node_count ?? 0} · Edges: ${graph.edge_count ?? 0} · DFS Reachable: ${graph.reachable_count ?? 0}`;
    const gTraceEl = document.getElementById("dsa-graph-trace");
    if (gTraceEl) {
      if (state.graphTrace) {
        const gt = state.graphTrace;
        const steps = gt.steps || [];
        const curIdx = Math.min(state.graphTraceStep, Math.max(0, steps.length - 1));
        const curStep = steps[curIdx];
        const pathTxt = (gt.path || []).length ? gt.path.join(" → ") : "—";
        setHtmlIfChanged(
          gTraceEl,
          `<span class="badge-cyan">${escapeHtml(gt.algorithm)} (${curIdx + 1}/${Math.max(1, steps.length)})</span> ${curStep ? `<span>Current: <strong class="text-amber">${escapeHtml(curStep.current)}</strong>${curStep.distance != null ? ` (dist=${curStep.distance})` : ""}</span>` : ""} · <span class="text-green">Path: ${escapeHtml(pathTxt)}${gt.distance != null ? ` (Cost ${gt.distance})` : ""}</span>`
        );
      } else {
        const route = graph.last_route;
        setHtmlIfChanged(
          gTraceEl,
          route
            ? `<span class="badge-green">LIVE ROUTE (${escapeHtml(route.flight_id)})</span> <span class="text-cyan">${escapeHtml((route.path || []).join(" → "))}</span> · Dist: ${escapeHtml(route.distance)}`
            : `<span class="muted-text">Select Start &amp; Target nodes above and run Dijkstra, BFS, or DFS step-by-step.</span>`
        );
      }
    }

    let graphBodyHtml = "";
    if (state.graphTab === "visual") {
      graphBodyHtml = renderGraphSvg(graph, state.graphTrace, state.graphTraceStep);
    } else if (state.graphTab === "matrix") {
      const mData = graph.adjacency_matrix || { nodes: [], matrix: [] };
      const nodes = (mData.nodes || []).slice(0, 12);
      const matrix = mData.matrix || [];
      graphBodyHtml = nodes.length
        ? `<div class="table-wrap"><table class="data-table matrix-table">
            <thead><tr><th>Node</th>${nodes.map((n) => `<th>${escapeHtml(n)}</th>`).join("")}</tr></thead>
            <tbody>${nodes
              .map((rowNode, rIdx) => {
                const row = (matrix[rIdx] || []).slice(0, nodes.length);
                return `<tr><th>${escapeHtml(rowNode)}</th>${row
                  .map((val) => `<td class="${val > 0 ? "matrix-cell-active" : "muted-text"}">${val > 0 ? escapeHtml(val) : "0"}</td>`)
                  .join("")}</tr>`;
              })
              .join("")}</tbody>
          </table></div>`
        : `<p class="muted-text">No matrix data.</p>`;
    } else if (state.graphTab === "edges") {
      const edges = graph.edge_list || [];
      graphBodyHtml = edges.length
        ? `<div class="dsa-ops-log mono">${edges
            .slice(0, 24)
            .map((e) => `<span class="badge-muted">${escapeHtml(e.from || e[0])} &harr; ${escapeHtml(e.to || e[1])} (${escapeHtml(e.weight ?? e[2])})</span>`)
            .join("")}</div>`
        : `<p class="muted-text">No edges.</p>`;
    } else {
      graphBodyHtml = Object.entries(graph.adjacency || {})
        .slice(0, 8)
        .map(([node, nbrs]) => `<div class="queue-row"><strong class="mono text-cyan">${escapeHtml(node)}</strong><span class="muted-text mono" style="font-size:11px">${nbrs.map((n) => `${escapeHtml(n.to)}(${n.weight})`).join(", ")}</span></div>`)
        .join("");
    }
    setHtmlIfChanged(document.getElementById("dsa-graph-viz"), graphBodyHtml);

    // 6. Schedule BST (Tree View, In-Order, Pre-Order, Post-Order)
    const bst = dsa.schedule_bst || { size: 0, root: null, nodes: [], inorder: [], preorder: [], postorder: [] };
    document.getElementById("dsa-bst-meta").textContent = `Nodes: ${bst.size ?? 0} · Root: ${bst.root || "None"}`;
    const bstVizEl = document.getElementById("dsa-bst-viz");
    const treeHtml = renderBstTreeSvg(bst, state.bstTrace);
    if (state.bstTab === "tree") {
      setHtmlIfChanged(bstVizEl, treeHtml);
    } else {
      const travList =
        state.bstTab === "preorder"
          ? bst.preorder || []
          : state.bstTab === "postorder"
          ? bst.postorder || []
          : bst.inorder || [];
      const seqHtml = travList.length
        ? `<div class="fifo-visualizer" style="margin-top:8px;">${travList
            .map((n) => `<div class="fifo-block" data-bst-key="${escapeHtml(n.scheduled_time)}|${escapeHtml(n.flight_id)}"><span class="muted-text mono">${escapeHtml(n.scheduled_time)}</span><strong class="mono text-green">${escapeHtml(n.flight_id)}</strong><span class="muted-text" style="font-size:10px">${escapeHtml(n.status)}</span></div>`)
            .join(`<span class="fifo-arrow">&rarr;</span>`)}</div>`
        : `<p class="muted-text">BST is empty.</p>`;
      setHtmlIfChanged(bstVizEl, treeHtml + seqHtml);
    }
    if (state.bstTrace) {
      applyBstHighlight(state.bstTrace, state.bstAnimStep);
    }
  }

  function renderReportsView(d) {
    const s = d.stats || {};
    document.getElementById("rep-landings").textContent = s.completed_landings ?? 0;
    document.getElementById("rep-departures").textContent = s.completed_departures ?? 0;
    document.getElementById("rep-resolved").textContent = s.resolved_emergencies ?? 0;
    document.getElementById("rep-div-crash").textContent = `${s.diverted_count ?? 0} / ${s.crashed_count ?? 0}`;
    document.getElementById("reports-breakdown").innerHTML = `
      <div class="queue-row"><span>Terminal Occupancy</span><strong class="mono text-cyan">${s.terminal_count ?? 0} / ${s.terminal_capacity ?? 8} stands</strong></div>
      <div class="queue-row"><span>Safety Score</span><strong class="mono text-green">${s.safety_score ?? 100}%</strong></div>
      <div class="queue-row"><span>Total Tower Score</span><strong class="mono text-amber">${s.score ?? 0} pts</strong></div>
      <div class="queue-row"><span>Waiting Queues (Landing / Departure)</span><strong class="mono">${s.waiting_landing ?? 0} / ${s.waiting_departure ?? 0}</strong></div>`;
  }

  function renderSettingsView(d) {
    const sim = d.simulation || {};
    const freqEl = document.getElementById("set-event-freq");
    const spawnEl = document.getElementById("set-auto-spawn");
    if (freqEl && document.activeElement !== freqEl) freqEl.value = sim.event_frequency || "medium";
    if (spawnEl && document.activeElement !== spawnEl) spawnEl.value = String(sim.auto_spawn_enabled !== false);

    const trigSelect = document.getElementById("trig-flight-select");
    const active = (d.flights || []).filter((f) => !["Landed/At Stand", "Departed", "Crashed", "Diverted"].includes(f.status));
    const prev = trigSelect.value;
    trigSelect.innerHTML = active.length
      ? active.map((f) => `<option value="${escapeHtml(f.flight_id)}">${escapeHtml(f.flight_id)} (${escapeHtml(f.direction)} · ${escapeHtml(f.status)})</option>`).join("")
      : `<option value="">No eligible active flights</option>`;
    if (prev && active.some((f) => f.flight_id === prev)) trigSelect.value = prev;
  }

  // ==================== ACTIONS & EVENTS ====================
  async function runAction(fn, successMsg) {
    try {
      const res = await fn();
      if (successMsg) showToast(successMsg, "success");
      await fetchState();
      return res;
    } catch (err) {
      showToast(err.message, "error");
      return null;
    }
  }

  function bindEvents() {
    const appShell = document.querySelector(".app-shell");
    const toggleSidebar = (forceCollapse) => {
      if (!appShell) return;
      const collapsed =
        typeof forceCollapse === "boolean"
          ? forceCollapse
          : !appShell.classList.contains("sidebar-collapsed");
      appShell.classList.toggle("sidebar-collapsed", collapsed);
      try {
        localStorage.setItem("skysafe_sidebar_collapsed", collapsed ? "1" : "0");
      } catch (_) {}
    };
    try {
      if (localStorage.getItem("skysafe_sidebar_collapsed") === "1") {
        toggleSidebar(true);
      }
    } catch (_) {}
    const sbToggleBtn = document.getElementById("btn-sidebar-toggle");
    if (sbToggleBtn) sbToggleBtn.addEventListener("click", () => toggleSidebar());
    const sbCloseBtn = document.getElementById("btn-sidebar-close");
    if (sbCloseBtn) sbCloseBtn.addEventListener("click", () => toggleSidebar(true));

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    // Topbar utility buttons
    document.getElementById("btn-sim-save").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/save", { method: "POST" }), "Simulation saved to JSON")
    );
    document.getElementById("btn-sim-load").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/load", { method: "POST" }), "Loaded saved simulation")
    );
    document.getElementById("btn-sim-undo").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/undo", { method: "POST" }), "Undid last controller action")
    );
    document.getElementById("btn-sim-reset").addEventListener("click", () => {
      if (radar) radar.reset();
      runAction(() => apiRequest("/api/sim/reset", { method: "POST" }), "Simulation reset");
    });
    document.getElementById("btn-gameover-reset").addEventListener("click", () => {
      if (radar) radar.reset();
      runAction(() => apiRequest("/api/sim/reset", { method: "POST" }), "Simulation reset");
    });

    // Simulation Control Bar
    document.getElementById("btn-sim-start").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/start", { method: "POST" }), "Simulation timing started")
    );
    document.getElementById("btn-auto-sim").addEventListener("click", () => {
      const isAutoOn = state.data && state.data.simulation && state.data.simulation.auto_mode && state.data.simulation.running;
      if (isAutoOn) {
        runAction(() => apiRequest("/api/sim/stop", { method: "POST" }), "Auto Simulation stopped");
      } else {
        runAction(() => apiRequest("/api/sim/auto", { method: "POST" }), "Auto Simulation ON");
      }
    });
    document.getElementById("btn-sim-pause").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/pause", { method: "POST" }), "Simulation paused")
    );
    document.getElementById("btn-sim-resume").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/resume", { method: "POST" }), "Simulation resumed")
    );
    document.getElementById("btn-sim-stop").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/stop", { method: "POST" }), "Stopped — Manual control active")
    );
    document.getElementById("btn-sim-step").addEventListener("click", () =>
      runAction(() => apiRequest("/api/sim/step", { method: "POST", body: JSON.stringify({ auto: false }) }))
    );

    document.querySelectorAll(".speed-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mult = Number(btn.dataset.speed) || 1;
        runAction(() => apiRequest("/api/sim/speed", { method: "POST", body: JSON.stringify({ multiplier: mult }) }), `Speed set to ${mult}x`);
      });
    });

    // Radar / List toggle & Zoom
    document.getElementById("btn-radar-view").addEventListener("click", () => {
      document.getElementById("btn-radar-view").classList.add("active");
      document.getElementById("btn-list-view").classList.remove("active");
      document.getElementById("radar-viewport-wrap").classList.remove("hidden");
      document.getElementById("radar-list-view").classList.add("hidden");
    });
    document.getElementById("btn-list-view").addEventListener("click", () => {
      document.getElementById("btn-list-view").classList.add("active");
      document.getElementById("btn-radar-view").classList.remove("active");
      document.getElementById("radar-viewport-wrap").classList.add("hidden");
      document.getElementById("radar-list-view").classList.remove("hidden");
    });
    document.getElementById("btn-zoom-in").addEventListener("click", () => radar && radar.setZoom(0.2));
    document.getElementById("btn-zoom-out").addEventListener("click", () => radar && radar.setZoom(-0.2));
    document.getElementById("btn-zoom-reset").addEventListener("click", () => radar && radar.resetZoom());

    // Radar Visibility Toggles
    document.querySelectorAll(".radar-layer-toggles [data-layer]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextActive = !btn.classList.contains("active");
        btn.classList.toggle("active", nextActive);
        if (radar) radar.setLayerVisibility(btn.dataset.layer, nextActive);
      });
    });

    // Graph & BST DSA Lab Tabs
    document.querySelectorAll("#dsa-graph-tabs [data-graph-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.graphTab = btn.dataset.graphTab;
        document.querySelectorAll("#dsa-graph-tabs [data-graph-tab]").forEach((b) => b.classList.toggle("active", b === btn));
        if (state.data) renderDsaLab(state.data);
      });
    });
    document.querySelectorAll("#dsa-bst-tabs [data-bst-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.bstTab = btn.dataset.bstTab;
        document.querySelectorAll("#dsa-bst-tabs [data-bst-tab]").forEach((b) => b.classList.toggle("active", b === btn));
        if (state.data) {
          const bstData = (state.dsaMode === "demo" && state.demoViz && state.demoViz.schedule_bst) || (state.data.dsa_viz && state.data.dsa_viz.schedule_bst) || {};
          renderDsaLab(state.data);
          if (state.bstTab === "inorder" || state.bstTab === "preorder" || state.bstTab === "postorder") {
            const list = bstData[state.bstTab] || [];
            startBstAnimation({ visited: list, matches: list });
          }
        }
      });
    });

    // Process Next buttons
    document.getElementById("btn-dash-process-landing").addEventListener("click", () =>
      runAction(() => apiRequest("/api/landing/process_next", { method: "POST" }))
    );
    document.getElementById("btn-arrivals-process-next").addEventListener("click", () =>
      runAction(() => apiRequest("/api/landing/process_next", { method: "POST" }))
    );
    document.getElementById("btn-dash-process-departure").addEventListener("click", () =>
      runAction(() => apiRequest("/api/departure/process_next", { method: "POST" }))
    );
    document.getElementById("btn-departures-process-next").addEventListener("click", () =>
      runAction(() => apiRequest("/api/departure/process_next", { method: "POST" }))
    );

    // Selected flight manual actions
    document.getElementById("btn-act-request-landing").addEventListener("click", () => {
      if (state.selectedFlightId) runAction(() => apiRequest(`/api/flights/${encodeURIComponent(state.selectedFlightId)}/request_landing`, { method: "POST" }));
    });
    document.getElementById("btn-act-declare-emergency").addEventListener("click", () => {
      if (!state.selectedFlightId) return;
      const category = document.getElementById("select-emergency-category").value;
      runAction(() => apiRequest(`/api/flights/${encodeURIComponent(state.selectedFlightId)}/emergency`, { method: "POST", body: JSON.stringify({ category }) }));
    });
    document.getElementById("btn-act-assign-runway").addEventListener("click", () => {
      if (!state.selectedFlightId) return;
      const runway_id = document.getElementById("select-assign-runway").value || null;
      runAction(() => apiRequest(`/api/flights/${encodeURIComponent(state.selectedFlightId)}/assign_runway`, { method: "POST", body: JSON.stringify({ runway_id }) }));
    });
    document.getElementById("btn-act-complete-op").addEventListener("click", () => {
      if (state.selectedFlightId) runAction(() => apiRequest(`/api/flights/${encodeURIComponent(state.selectedFlightId)}/complete_operation`, { method: "POST" }));
    });
    document.getElementById("btn-act-remove-flight").addEventListener("click", () => {
      if (!state.selectedFlightId) return;
      const id = state.selectedFlightId;
      runAction(async () => {
        await apiRequest(`/api/flights/${encodeURIComponent(id)}`, { method: "DELETE" });
        state.selectedFlightId = null;
      }, `Removed ${id}`);
    });

    // Register Flight Form
    document.getElementById("form-register-flight").addEventListener("submit", (e) => {
      e.preventDefault();
      const payload = {
        flight_id: document.getElementById("reg-flight-id").value.trim().toUpperCase(),
        airline: document.getElementById("reg-airline").value.trim(),
        aircraft_type: document.getElementById("reg-aircraft-type").value.trim().toUpperCase(),
        direction: document.getElementById("reg-direction").value,
        scheduled_time: document.getElementById("reg-scheduled-time").value.trim(),
        priority: Number(document.getElementById("reg-priority").value),
      };
      runAction(async () => {
        await apiRequest("/api/flights/register", { method: "POST", body: JSON.stringify(payload) });
        e.target.reset();
        document.getElementById("reg-scheduled-time").value = "14:30";
      }, `Registered ${payload.flight_id}`);
    });

    // Search Flight
    async function performSearch() {
      const q = document.getElementById("flight-search-input").value.trim();
      const box = document.getElementById("flight-search-results");
      if (!q) {
        box.innerHTML = `<p class="muted-text">Enter a Flight ID or prefix to query the FlightRegistry HashMap.</p>`;
        return;
      }
      try {
        const res = await apiRequest(`/api/flights/search?q=${encodeURIComponent(q)}`);
        const matches = res.results || [];
        box.innerHTML = matches.length
          ? matches.map((f) => `<div class="queue-row" data-inspect-flight="${escapeHtml(f.flight_id)}"><div><strong class="mono">${escapeHtml(f.flight_id)}</strong> · ${escapeHtml(f.airline)}</div><div>${statusBadge(f.status)}</div></div>`).join("")
          : `<p class="muted-text">No flights matching "${escapeHtml(q)}".</p>`;
      } catch (err) {
        showToast(err.message, "error");
      }
    }
    document.getElementById("btn-flight-search").addEventListener("click", performSearch);
    document.getElementById("flight-search-input").addEventListener("keydown", (e) => e.key === "Enter" && performSearch());
    document.getElementById("btn-flight-search-clear").addEventListener("click", () => {
      document.getElementById("flight-search-input").value = "";
      document.getElementById("flight-search-results").innerHTML = `<p class="muted-text">Enter a Flight ID or prefix to query the FlightRegistry HashMap.</p>`;
    });

    // Emergency Form
    document.getElementById("form-declare-emergency").addEventListener("submit", (e) => {
      e.preventDefault();
      const fid = document.getElementById("emg-flight-select").value;
      const category = document.getElementById("emg-category-select").value;
      if (fid) runAction(() => apiRequest(`/api/flights/${encodeURIComponent(fid)}/emergency`, { method: "POST", body: JSON.stringify({ category }) }));
    });

    // DSA HashMap & BST Range Query
    document.getElementById("dsa-hash-search").addEventListener("input", (e) => {
      state.dsaHashQuery = e.target.value;
      if (state.data) renderDsaLab(state.data);
    });
    document.getElementById("bst-range-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const start = document.getElementById("bst-start-time").value.trim() || "00:00";
      const end = document.getElementById("bst-end-time").value.trim() || "23:59";
      try {
        const res = await apiRequest("/api/dsa/demo", {
          method: "POST",
          body: JSON.stringify({ dsa: "bst", op: "range", start_time: start, end_time: end, mode: state.dsaMode }),
        });
        const matches = (res.trace && res.trace.matches) || [];
        const out = document.getElementById("dsa-bst-range-result");
        out.innerHTML = matches.length
          ? matches.map((r) => `<span class="badge-cyan">${escapeHtml(r.scheduled_time)} · ${escapeHtml(r.flight_id)} (${escapeHtml(r.status)})</span>`).join("")
          : `<span class="muted-text">No flights in [${escapeHtml(start)} - ${escapeHtml(end)}]</span>`;
        if (state.data) renderDsaLab(state.data);
        if (res.trace) startBstAnimation(res.trace);
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    // Settings & Deterministic Event Injector
    document.getElementById("form-sim-settings").addEventListener("submit", (e) => {
      e.preventDefault();
      const event_frequency = document.getElementById("set-event-freq").value;
      const auto_spawn_enabled = document.getElementById("set-auto-spawn").value === "true";
      runAction(() => apiRequest("/api/sim/settings", { method: "POST", body: JSON.stringify({ event_frequency, auto_spawn_enabled }) }), "Settings updated");
    });
    document.getElementById("form-trigger-event").addEventListener("submit", (e) => {
      e.preventDefault();
      const flight_id = document.getElementById("trig-flight-select").value;
      const event_type = document.getElementById("trig-event-type").value;
      if (!flight_id) return;
      runAction(() => apiRequest("/api/events/trigger", { method: "POST", body: JSON.stringify({ flight_id, event_type }) }), `Triggered ${event_type} on ${flight_id}`);
    });

    // Delegated clicks
    document.addEventListener("click", (e) => {
      const dec = e.target.closest("[data-decide-flight]");
      if (dec) {
        const fid = dec.dataset.decideFlight;
        const decision = dec.dataset.decision;
        runAction(() => apiRequest(`/api/emergencies/${encodeURIComponent(fid)}/decide`, { method: "POST", body: JSON.stringify({ decision }) }), `Decision applied to ${fid}`);
        return;
      }
      const sel = e.target.closest("[data-select-flight]");
      if (sel) {
        selectFlight(sel.dataset.selectFlight);
        return;
      }
      const insp = e.target.closest("[data-inspect-flight]");
      if (insp) {
        selectFlight(insp.dataset.inspectFlight);
        switchView("dashboard");
        return;
      }
      const rem = e.target.closest("[data-remove-flight]");
      if (rem) {
        const fid = rem.dataset.removeFlight;
        runAction(() => apiRequest(`/api/flights/${encodeURIComponent(fid)}`, { method: "DELETE" }));
        return;
      }
      const rel = e.target.closest("[data-release-runway]");
      if (rel) {
        const rid = rel.dataset.releaseRunway;
        runAction(() => apiRequest(`/api/runways/${encodeURIComponent(rid)}/release`, { method: "POST" }));
        return;
      }
      const tog = e.target.closest("[data-toggle-runway]");
      if (tog) {
        const rid = tog.dataset.toggleRunway;
        runAction(() => apiRequest(`/api/runways/${encodeURIComponent(rid)}/toggle_close`, { method: "POST" }));
        return;
      }
      const cTask = e.target.closest("[data-cancel-task]");
      if (cTask) {
        const tid = cTask.dataset.cancelTask;
        runAction(() => apiRequest(`/api/supervisor/tasks/${encodeURIComponent(tid)}/cancel`, { method: "POST" }), `Cancelled task ${tid}`);
      }
    });

    // Interactive DSA Lab Demo Handlers
    async function runDsaDemo(payload) {
      try {
        const res = await apiRequest("/api/dsa/demo", { method: "POST", body: JSON.stringify(payload) });
        state.dsaMode = "demo";
        document.querySelectorAll("#dsa-mode-tabs [data-dsa-mode]").forEach((b) =>
          b.classList.toggle("active", b.dataset.dsaMode === "demo")
        );
        if (!state.demoViz) {
          state.demoViz = JSON.parse(JSON.stringify((state.data && state.data.dsa_viz) || {}));
        }
        if (res.viz) {
          state.demoViz = res.viz;
        } else if (res.after) {
          if (res.dsa === "queue") state.demoViz.departure_queue = res.after;
          if (res.dsa === "pq") state.demoViz.landing_priority_queue = res.after;
          if (res.dsa === "hashmap") state.demoViz.flight_registry = res.after;
          if (res.dsa === "bst") state.demoViz.schedule_bst = res.after;
          if (res.dsa === "stack") state.demoViz.undo_stack = res.after;
        }
        if (res.dsa === "hashmap" && res.trace) {
          state.hashTrace = { ...res.trace, label: res.operation_label, message: res.message };
        }
        if (res.dsa === "graph" && res.trace) {
          state.graphTrace = res.trace;
          state.graphTraceStep = Math.max(0, (res.trace.steps || []).length - 1);
          state.graphTab = "visual";
          document.querySelectorAll("#dsa-graph-tabs [data-graph-tab]").forEach((b) =>
            b.classList.toggle("active", b.dataset.graphTab === "visual")
          );
        }
        if (res.dsa === "bst" && res.trace) {
          state.bstTrace = res.trace;
        }
        state.lastDemoBanner = `<span class="badge-cyan">${escapeHtml(res.operation_label || res.op)}</span> <span>${escapeHtml(res.message || "")}</span>`;
        if (state.data) renderDsaLab(state.data);
        if (res.dsa === "bst" && res.trace) {
          startBstAnimation(res.trace);
        }
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    document.querySelectorAll("#dsa-mode-tabs [data-dsa-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.dsaMode = btn.dataset.dsaMode;
        document.querySelectorAll("#dsa-mode-tabs [data-dsa-mode]").forEach((b) => b.classList.toggle("active", b === btn));
        if (state.dsaMode === "demo" && !state.demoViz) {
          runDsaDemo({ op: "sync" });
        } else if (state.data) {
          renderDsaLab(state.data);
        }
      });
    });
    const syncBtn = document.getElementById("btn-dsa-sync");
    if (syncBtn) syncBtn.addEventListener("click", () => runDsaDemo({ op: "sync" }));

    const bindClick = (id, fn) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("click", fn);
    };
    bindClick("btn-demo-q-enq", () => runDsaDemo({ dsa: "queue", op: "enqueue", flight_id: document.getElementById("demo-q-fid")?.value }));
    bindClick("btn-demo-q-deq", () => runDsaDemo({ dsa: "queue", op: "dequeue" }));
    bindClick("btn-demo-pq-push", () => runDsaDemo({ dsa: "pq", op: "push", flight_id: document.getElementById("demo-pq-fid")?.value, priority: document.getElementById("demo-pq-prio")?.value }));
    bindClick("btn-demo-pq-esc", () => runDsaDemo({ dsa: "pq", op: "escalate", flight_id: document.getElementById("demo-pq-fid")?.value }));
    bindClick("btn-demo-pq-pop", () => runDsaDemo({ dsa: "pq", op: "pop" }));
    bindClick("btn-demo-hash-search", () => runDsaDemo({ dsa: "hashmap", op: "search", flight_id: document.getElementById("dsa-hash-search")?.value }));
    bindClick("btn-demo-hash-insert", () => runDsaDemo({ dsa: "hashmap", op: "insert", flight_id: document.getElementById("dsa-hash-search")?.value }));
    bindClick("btn-demo-hash-update", () => runDsaDemo({ dsa: "hashmap", op: "update", flight_id: document.getElementById("dsa-hash-search")?.value, status: "Landing" }));
    bindClick("btn-demo-hash-delete", () => runDsaDemo({ dsa: "hashmap", op: "delete", flight_id: document.getElementById("dsa-hash-search")?.value }));
    bindClick("btn-demo-stack-push", () => runDsaDemo({ dsa: "stack", op: "push", action: document.getElementById("demo-stack-action")?.value }));
    bindClick("btn-demo-stack-pop", () => runDsaDemo({ dsa: "stack", op: "pop" }));
    bindClick("btn-demo-graph-dijkstra", () => runDsaDemo({ dsa: "graph", op: "dijkstra", start: document.getElementById("demo-graph-start")?.value, target: document.getElementById("demo-graph-target")?.value }));
    bindClick("btn-demo-graph-bfs", () => runDsaDemo({ dsa: "graph", op: "bfs", start: document.getElementById("demo-graph-start")?.value, target: document.getElementById("demo-graph-target")?.value }));
    bindClick("btn-demo-graph-dfs", () => runDsaDemo({ dsa: "graph", op: "dfs", start: document.getElementById("demo-graph-start")?.value, target: document.getElementById("demo-graph-target")?.value }));
    bindClick("btn-demo-graph-step", () => {
      if (!state.graphTrace || !Array.isArray(state.graphTrace.steps) || !state.graphTrace.steps.length) {
        showToast("Run Dijkstra, BFS, or DFS first.", "info");
        return;
      }
      state.graphTraceStep = (state.graphTraceStep + 1) % state.graphTrace.steps.length;
      if (state.data) renderDsaLab(state.data);
    });
    bindClick("btn-demo-bst-search", () => {
      const rawQuery = (document.getElementById("demo-bst-fid")?.value || "").trim();
      const qUpper = rawQuery.toUpperCase();
      const qLower = rawQuery.toLowerCase();
      let sched = (document.getElementById("bst-start-time")?.value || "").trim();
      const bstData = (state.dsaMode === "demo" && state.demoViz && state.demoViz.schedule_bst) || (state.data && state.data.dsa_viz && state.data.dsa_viz.schedule_bst) || {};
      const allNodes = bstData.inorder || [];
      const exactMatch = allNodes.find((n) => n.flight_id === qUpper);
      if (exactMatch) {
        sched = exactMatch.scheduled_time;
        const stEl = document.getElementById("bst-start-time");
        if (stEl) stEl.value = sched;
        runDsaDemo({ dsa: "bst", op: "search", scheduled_time: sched, flight_id: qUpper, mode: state.dsaMode });
        return;
      }
      if (rawQuery) {
        const travList =
          state.bstTab === "preorder"
            ? bstData.preorder || allNodes
            : state.bstTab === "postorder"
            ? bstData.postorder || allNodes
            : allNodes;
        const matches = travList.filter((n) =>
          `${n.flight_id} ${n.scheduled_time} ${n.airline} ${n.direction} ${n.status}`.toLowerCase().includes(qLower)
        );
        const out = document.getElementById("dsa-bst-range-result");
        if (out) {
          out.innerHTML = matches.length
            ? matches.map((r) => `<span class="badge-cyan">${escapeHtml(r.scheduled_time)} · ${escapeHtml(r.flight_id)} (${escapeHtml(r.status)})</span>`).join("")
            : `<span class="muted-text">No BST nodes matched "${escapeHtml(rawQuery)}"</span>`;
        }
        if (state.data) renderDsaLab(state.data);
        startBstAnimation({ visited: travList, matches });
        return;
      }
      runDsaDemo({ dsa: "bst", op: "search", scheduled_time: sched, flight_id: qUpper, mode: state.dsaMode });
    });
    bindClick("btn-bst-fullscreen", () => {
      const panel = document.getElementById("dsa-bst-panel");
      const btn = document.getElementById("btn-bst-fullscreen");
      if (!panel) return;
      const isFull = panel.classList.toggle("dsa-fullscreen");
      if (btn) btn.textContent = isFull ? "✕ Exit Full Screen" : "⛶ Full Screen";
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        const panel = document.getElementById("dsa-bst-panel");
        const btn = document.getElementById("btn-bst-fullscreen");
        if (panel && panel.classList.contains("dsa-fullscreen")) {
          panel.classList.remove("dsa-fullscreen");
          if (btn) btn.textContent = "⛶ Full Screen";
        }
      }
    });
    bindClick("btn-demo-bst-insert", () => runDsaDemo({
      dsa: "bst",
      op: "insert",
      scheduled_time: document.getElementById("bst-start-time")?.value,
      flight_id: document.getElementById("demo-bst-fid")?.value,
    }));
  }

  document.addEventListener("DOMContentLoaded", () => {
    radar = new window.AirportRadar("airport-radar", selectFlight);
    bindEvents();
    fetchState();
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(() => {
      if (state.data && state.data.simulation && state.data.simulation.running) return;
      fetchState();
    }, 2000);
  });
})();
