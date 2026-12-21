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
