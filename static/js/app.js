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
