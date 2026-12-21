/**
 * SKYSAFE ATC — Interactive SVG Airport Radar (viewBox 0 0 1000 600)
 * Thin 60fps interpolator driven strictly by backend movement state:
 *   x, y, heading, movement_phase, route_waypoints, waypoint_index,
 *   segment_progress, speed_px_per_sec, route_id, held_by_controller.
 * Supports Pan, Zoom, Fit-to-Airport, Visibility Toggles, Stand Occupancy, and Granular Runway States.
 */
(function (global) {
  const SVG_NS = "http://www.w3.org/2000/svg";

  const DEFAULT_AIRPORT = {
    runways: [
      { runway_id: "RWY-09L", name: "Runway 09L", status: "Available", x1: 220, y1: 125, x2: 720, y2: 125, heading: 90 },
      { runway_id: "RWY-09R", name: "Runway 09R", status: "Available", x1: 250, y1: 195, x2: 750, y2: 195, heading: 90 },
      { runway_id: "RWY-27L", name: "Runway 27L", status: "Available", x1: 750, y1: 445, x2: 250, y2: 445, heading: 270 },
      { runway_id: "RWY-27R", name: "Runway 27R", status: "Available", x1: 780, y1: 515, x2: 280, y2: 515, heading: 270 },
    ],
    taxiways: [
      { id: "TAXIWAY-A", x: 500, y: 255, path: "M 250 255 L 750 255" },
      { id: "TAXIWAY-B", x: 500, y: 385, path: "M 250 385 L 750 385" },
      { id: "TWY-CROSS-W", x: 250, y: 320, path: "M 250 255 L 250 385" },
      { id: "TWY-CROSS-E", x: 750, y: 320, path: "M 750 255 L 750 385" },
      { id: "DEP-QUEUE-LANE", x: 150, y: 385, path: "M 250 385 L 55 385 L 55 265 L 175 265" },
    ],
    terminal: { id: "TERMINAL-A", x: 265, y: 274, width: 470, height: 24 },
    stands: [
      { id: "STAND-1", x: 290, y: 328 },
      { id: "STAND-2", x: 350, y: 328 },
      { id: "STAND-3", x: 410, y: 328 },
      { id: "STAND-4", x: 470, y: 328 },
      { id: "STAND-5", x: 530, y: 328 },
      { id: "STAND-6", x: 590, y: 328 },
      { id: "STAND-7", x: 650, y: 328 },
      { id: "STAND-8", x: 710, y: 328 },
    ],
    departure_queue_slots: [
      { id: "DEP-Q-1", x: 230, y: 385 },
      { id: "DEP-Q-2", x: 195, y: 385 },
      { id: "DEP-Q-3", x: 160, y: 385 },
      { id: "DEP-Q-4", x: 125, y: 385 },
      { id: "DEP-Q-5", x: 90, y: 385 },
      { id: "DEP-Q-6", x: 55, y: 385 },
      { id: "DEP-Q-7", x: 55, y: 345 },
      { id: "DEP-Q-8", x: 55, y: 305 },
      { id: "DEP-OVERFLOW-1", x: 55, y: 265 },
      { id: "DEP-OVERFLOW-2", x: 95, y: 265 },
      { id: "DEP-OVERFLOW-3", x: 135, y: 265 },
      { id: "DEP-OVERFLOW-4", x: 175, y: 265 },
    ],
    waiting_positions: [
      { id: "APPROACH-N", x: 55, y: 85 },
      { id: "APPROACH-S", x: 945, y: 520 },
      { id: "HOLD-NORTH", x: 135, y: 125 },
      { id: "HOLD-SOUTH", x: 865, y: 480 },
      { id: "HOLD-SHORT-09L", x: 210, y: 160 },
      { id: "HOLD-SHORT-09R", x: 250, y: 225 },
      { id: "HOLD-SHORT-27L", x: 750, y: 415 },
      { id: "HOLD-SHORT-27R", x: 790, y: 480 },
    ],
  };

  function el(tag, attrs = {}, textContent = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== undefined && v !== null) {
        node.setAttribute(k, String(v));
      }
    }
    if (textContent !== null) {
      node.textContent = textContent;
    }
    return node;
  }

  function computeBaseDistance(waypoints, wpIdx, segProg) {
    if (!waypoints || waypoints.length < 2) return 0;
    let dist = 0;
    const clampedIdx = Math.max(0, Math.min(wpIdx || 0, waypoints.length - 2));
    for (let i = 0; i < clampedIdx; i++) {
      const [x1, y1] = waypoints[i];
      const [x2, y2] = waypoints[i + 1];
      dist += Math.hypot(x2 - x1, y2 - y1);
    }
    const [sx1, sy1] = waypoints[clampedIdx];
    const [sx2, sy2] = waypoints[clampedIdx + 1];
    const segLen = Math.hypot(sx2 - sx1, sy2 - sy1);
    dist += segLen * Math.max(0, Math.min(1, segProg || 0));
    return dist;
  }

  function samplePolylineAtDistance(waypoints, targetDist, fallbackHeading) {
    if (!waypoints || waypoints.length === 0) return null;
    if (waypoints.length === 1) {
      return { x: waypoints[0][0], y: waypoints[0][1], heading: fallbackHeading ?? 90 };
    }
    let acc = 0;
    for (let i = 0; i < waypoints.length - 1; i++) {
      const [x1, y1] = waypoints[i];
      const [x2, y2] = waypoints[i + 1];
      const segLen = Math.hypot(x2 - x1, y2 - y1);
      if (segLen < 1e-6) continue;
      if (acc + segLen >= targetDist || i === waypoints.length - 2) {
        const localT = Math.max(0, Math.min(1, (targetDist - acc) / segLen));
        const x = x1 + (x2 - x1) * localT;
        const y = y1 + (y2 - y1) * localT;
        const heading = Math.round((Math.atan2(y2 - y1, x2 - x1) * 180) / Math.PI + 90);
        return { x, y, heading };
      }
      acc += segLen;
    }
    const last = waypoints[waypoints.length - 1];
    return { x: last[0], y: last[1], heading: fallbackHeading ?? 90 };
  }

  function getRunwayStyle(rwy) {
    const st = rwy.status || "Available";
    let strokeColor = "#10b981";
    let fillColor = "#152236";
    let label = st.toUpperCase();

    if (st === "Temporarily Closed") {
      strokeColor = "#ef4444";
      fillColor = "rgba(239, 68, 68, 0.14)";
      label = "CLOSED";
    } else if (st === "Reserved") {
      strokeColor = "#38bdf8";
      fillColor = "rgba(56, 189, 248, 0.12)";
      label = rwy.assigned_flight_id ? `RESERVED · ${rwy.assigned_flight_id}` : "RESERVED";
    } else if (st === "Aircraft taxiing towards runway" || st === "Holding short") {
      strokeColor = "#a855f7";
      fillColor = "rgba(168, 85, 247, 0.12)";
      label = rwy.assigned_flight_id ? `${st.toUpperCase()} · ${rwy.assigned_flight_id}` : st.toUpperCase();
    } else if (st === "Clearing runway") {
      strokeColor = "#06b6d4";
      fillColor = "rgba(6, 182, 212, 0.14)";
      label = rwy.assigned_flight_id ? `CLEARING · ${rwy.assigned_flight_id}` : "CLEARING";
    } else if (st === "Lining up" || st === "Occupied" || st === "Landing roll" || st === "Takeoff roll") {
      strokeColor = "#f59e0b";
      fillColor = "rgba(245, 158, 11, 0.14)";
      label = rwy.assigned_flight_id ? `${st.toUpperCase()} · ${rwy.assigned_flight_id}` : st.toUpperCase();
    }
    return { strokeColor, fillColor, label };
  }

  class AirportRadar {
    constructor(svgId, onSelectFlight) {
      this.svg = document.getElementById(svgId);
      this.onSelectFlight = onSelectFlight;
      this.infraLayer = document.getElementById("radar-infrastructure");
      this.runwaysLayer = document.getElementById("radar-runways");
      this.waypointsLayer = document.getElementById("radar-waypoints");
      this.aircraftLayer = document.getElementById("radar-aircraft");
      this.aircraftNodes = new Map();
      this.flightTracks = new Map();
      this.trailHistory = new Map();
      this.trailNodes = new Map();
      this.fadingTrails = new Map();
      this._lastStandSig = "";
      this._lastRwySig = "";
      this._lastRouteSig = "";
      this.infraRendered = false;

      // Pan & Zoom state
      this.zoom = 1.0;
      this.panX = 0;
      this.panY = 0;
      this._isPanning = false;
      this._panStart = { x: 0, y: 0, panX: 0, panY: 0 };

      // Visibility toggles
      this.visibility = {
        routes: true,
        labels: true,
        trails: true,
        taxiways: true,
      };

      this.simRunning = false;
      this.simGameOver = false;
      this.speedMultiplier = 1;
      this.currentTick = 0;
      this.lastState = null;

      this._initPanHandlers();
      this._startAnimLoop();
    }

    _applyViewBox() {
      const w = 1000 / this.zoom;
      const h = 600 / this.zoom;
      const x = Math.max(-200, Math.min(1000 - w + 200, (1000 - w) / 2 + this.panX));
      const y = Math.max(-150, Math.min(600 - h + 150, (600 - h) / 2 + this.panY));
      this.svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
    }

    _initPanHandlers() {
      if (!this.svg) return;
      this.svg.addEventListener("mousedown", (e) => {
        if (e.target.closest(".aircraft-node")) return;
        this._isPanning = true;
        this.svg.classList.add("is-panning");
        this._panStart = { x: e.clientX, y: e.clientY, panX: this.panX, panY: this.panY };
      });
      window.addEventListener("mousemove", (e) => {
        if (!this._isPanning) return;
        const rect = this.svg.getBoundingClientRect();
        const scaleX = (1000 / this.zoom) / Math.max(1, rect.width);
        const scaleY = (600 / this.zoom) / Math.max(1, rect.height);
        this.panX = this._panStart.panX - (e.clientX - this._panStart.x) * scaleX;
        this.panY = this._panStart.panY - (e.clientY - this._panStart.y) * scaleY;
        this._applyViewBox();
      });
      window.addEventListener("mouseup", () => {
        if (this._isPanning) {
          this._isPanning = false;
          this.svg.classList.remove("is-panning");
        }
      });
    }

    setZoom(delta) {
      this.zoom = Math.max(0.8, Math.min(2.2, this.zoom + delta));
      this._applyViewBox();
    }

    resetZoom() {
      this.zoom = 1.0;
      this.panX = 0;
      this.panY = 0;
      this._applyViewBox();
    }

    setLayerVisibility(layer, visible) {
      this.visibility[layer] = Boolean(visible);
      if (this.taxiwayGroup) {
        this.taxiwayGroup.style.display = this.visibility.taxiways ? "" : "none";
      }
      if (this.routeLayer) {
        this.routeLayer.style.display = this.visibility.routes ? "" : "none";
      }
      if (this.trailLayer) {
        this.trailLayer.style.display = this.visibility.trails ? "" : "none";
      }
      if (this.lastState) {
        this.renderAircraft(this.lastState.flights, this.lastSelectedFlightId);
      }
    }

    _startAnimLoop() {
      const tickFrame = (now) => {
        if (!this.simRunning || this.simGameOver || document.hidden) {
          requestAnimationFrame(tickFrame);
          return;
        }
        for (const [fid, track] of this.flightTracks.entries()) {
          const group = this.aircraftNodes.get(fid);
          if (!group) continue;

          const f = track.flight;
          const waypoints = f.route_waypoints;
          let drawX = f.x ?? 500;
          let drawY = f.y ?? 300;
          let drawHeading = f.heading ?? 90;

          if (Array.isArray(waypoints) && waypoints.length >= 2) {
            let speed = Number(f.speed_px_per_sec) || 0;
            if (f.movement_phase === "TAKEOFF_ROLL") {
              speed = Math.min(115, Math.max(speed, 45));
            }
            const activeMove = this.simRunning && !this.simGameOver && !f.held_by_controller && speed > 0;
            const elapsedSec = activeMove ? Math.min(1.2, Math.max(0, (now - track.syncTime) / 1000)) : 0;
            const rateAdj = track.rateAdj ?? 1.0;
            const candidateDist = track.baseDist + speed * this.speedMultiplier * rateAdj * elapsedSec;
            const totalLen = computeBaseDistance(waypoints, waypoints.length - 1, 1);
            const overshootCap =
              f.movement_phase === "TAKEOFF_ROLL" || f.movement_phase === "CLIMB_OUT" || f.movement_phase === "FINAL_APPROACH"
                ? totalLen + 18
                : totalLen;
            const clampedDist = Math.min(overshootCap, Math.max(track.renderedDist, candidateDist));
            track.renderedDist = clampedDist;

            const sampled = samplePolylineAtDistance(waypoints, Math.min(totalLen, clampedDist), drawHeading);
            if (sampled) {
              drawX = sampled.x;
              drawY = sampled.y;
              drawHeading = sampled.heading;
              if (clampedDist > totalLen) {
                const extra = clampedDist - totalLen;
                const rad = ((drawHeading - 90) * Math.PI) / 180;
                drawX += Math.cos(rad) * extra;
                drawY += Math.sin(rad) * extra;
              }
              track.lastDrawnPos = [drawX, drawY];
            }
          } else if (
            f.movement_phase === "HOLDING" &&
            this.simRunning &&
            !this.simGameOver &&
            !f.held_by_controller
          ) {
            const shapeHash = fid.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0);
            const shape = shapeHash % 4;
            const orbitSpeed = 1.25 * Math.min(2.4, this.speedMultiplier);
            const angle = (now / 1000) * orbitSpeed + shapeHash * 0.6;
            const cx = f.x ?? 500;
            const cy = f.y ?? 300;
            let dx = 0;
            let dy = 0;
            let vx = 1;
            let vy = 0;
            if (shape === 0) {
              // Racetrack / horizontal oval hold
              dx = 16 * Math.cos(angle);
              dy = 7.5 * Math.sin(angle);
              vx = -16 * Math.sin(angle);
              vy = 7.5 * Math.cos(angle);
            } else if (shape === 1) {
              // Figure-8 / bowtie hold
              dx = 15 * Math.sin(angle);
              dy = 7.5 * Math.sin(2 * angle);
              vx = 15 * Math.cos(angle);
              vy = 15 * Math.cos(2 * angle);
            } else if (shape === 2) {
              // Tilted elliptical orbit (25 deg)
              const cosT = 0.906;
              const sinT = 0.423;
              const u = 14 * Math.cos(angle);
              const v = 8 * Math.sin(angle);
              const du = -14 * Math.sin(angle);
              const dv = 8 * Math.cos(angle);
              dx = u * cosT - v * sinT;
              dy = u * sinT + v * cosT;
              vx = du * cosT - dv * sinT;
              vy = du * sinT + dv * cosT;
            } else {
              // Circular hold
              dx = 10 * Math.cos(angle);
              dy = 10 * Math.sin(angle);
              vx = -10 * Math.sin(angle);
              vy = 10 * Math.cos(angle);
            }
            drawX = cx + dx;
            drawY = cy + dy;
            drawHeading = Math.round(((Math.atan2(vy, vx) * 180) / Math.PI + 90 + 360) % 360);
          }

          group.style.transform = `translate(${drawX}px, ${drawY}px)`;
          const iconG = group._iconG;
          if (iconG) {
            iconG.setAttribute("transform", `rotate(${drawHeading}) scale(1.2)`);
          }

          if (
            this.visibility.trails &&
            this.trailLayer &&
            f.movement_phase !== "OUTSIDE_RADAR" &&
            f.movement_phase !== "QUEUED_FOR_DEPARTURE" &&
            f.movement_phase !== "AT_STAND" &&
            f.movement_phase !== "HOLDING" &&
            f.status !== "Scheduled" &&
            f.status !== "Departed" &&
            f.status !== "Diverted"
          ) {
            const hist = this.trailHistory.get(fid) || [];
            const last = hist[hist.length - 1];
            const rx = Math.round(drawX * 10) / 10;
            const ry = Math.round(drawY * 10) / 10;
            if (!last || Math.hypot(rx - last[0], ry - last[1]) >= 16) {
              hist.push([rx, ry]);
              if (hist.length > 24) hist.shift();
              this.trailHistory.set(fid, hist);
            }
            if (now - (track._lastTrailDraw || 0) >= 50) {
              track._lastTrailDraw = now;
              const polyEl = this.trailNodes.get(fid);
              if (polyEl && hist.length >= 1) {
                const pts = [...hist, [rx, ry]].map((p) => `${p[0]},${p[1]}`).join(" ");
                polyEl.setAttribute("points", pts);
              }
            }
          }
        }
        requestAnimationFrame(tickFrame);
      };
      requestAnimationFrame(tickFrame);
    }

    renderInfrastructure(airport, flights) {
      const cfg = airport || DEFAULT_AIRPORT;

      if (!this.infraRendered) {
        this.infraLayer.innerHTML = "";
        this.waypointsLayer.innerHTML = "";

        this.taxiwayGroup = el("g", { id: "radar-taxiways-group" });
        this.infraLayer.appendChild(this.taxiwayGroup);

        // Runway exits, hold-short connectors, and stand apron links
        const connectors = [
          "M 220 125 L 210 160 L 250 255",
          "M 720 125 L 765 195 L 750 255",
          "M 250 195 L 250 255",
          "M 750 195 L 750 255",
          "M 250 385 L 250 445",
          "M 750 385 L 750 415 L 750 445",
          "M 250 385 L 235 445 L 280 515",
          "M 750 385 L 790 480 L 780 515",
        ];
        (cfg.stands || DEFAULT_AIRPORT.stands).forEach((st) => {
          connectors.push(`M ${st.x} 385 L ${st.x} ${st.y}`);
        });

        connectors.forEach((d) => {
          this.taxiwayGroup.appendChild(
            el("path", {
              d,
              stroke: "#24344d",
              "stroke-width": 7,
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              fill: "none",
            })
          );
        });

        // Main Unified Taxiways
        (cfg.taxiways || DEFAULT_AIRPORT.taxiways).forEach((tw) => {
          this.taxiwayGroup.appendChild(
            el("path", {
              d: tw.path,
              stroke: "#293b57",
              "stroke-width": 11,
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              fill: "none",
            })
          );
          this.taxiwayGroup.appendChild(
            el("path", {
              d: tw.path,
              stroke: "#f59e0b",
              "stroke-width": 1.1,
              "stroke-dasharray": "7 7",
              opacity: 0.42,
              fill: "none",
            })
          );
          if (tw.id === "TAXIWAY-A" || tw.id === "TAXIWAY-B") {
            this.taxiwayGroup.appendChild(
              el(
                "text",
                {
                  x: tw.x,
                  y: tw.y - 10,
                  "text-anchor": "middle",
                  fill: "#64748b",
                  "font-size": "9.5",
                  "font-family": "JetBrains Mono, monospace",
                },
                tw.id
              )
            );
          }
        });

        // Non-overlapping Terminal-A concourse (y=274..298)
        const term = cfg.terminal || DEFAULT_AIRPORT.terminal;
        this.infraLayer.appendChild(
          el("rect", {
            x: term.x,
            y: term.y,
            width: term.width,
            height: term.height,
            rx: 6,
            fill: "#172234",
            stroke: "#00e5ff",
            "stroke-opacity": 0.4,
            "stroke-width": 1.5,
          })
        );
        this.infraLayer.appendChild(
          el(
            "text",
            {
              x: term.x + term.width / 2,
              y: term.y + term.height / 2 + 4,
              "text-anchor": "middle",
              fill: "#cbd5e1",
              "font-size": "10.5",
              "font-weight": "700",
              "letter-spacing": "2",
              "font-family": "JetBrains Mono, monospace",
            },
            "TERMINAL-A"
          )
        );

        // Stands container (updated dynamically for occupancy)
        this.standsGroup = el("g", { id: "radar-stands-group" });
        this.infraLayer.appendChild(this.standsGroup);

        // Departure Queue Staging Slots (DEP-Q-1..8 & DEP-OVERFLOW-1..4)
        (cfg.departure_queue_slots || DEFAULT_AIRPORT.departure_queue_slots).forEach((slot) => {
          const isOverflow = slot.id.startsWith("DEP-OVERFLOW");
          const shortLbl = isOverflow ? slot.id.replace("DEP-OVERFLOW-", "OV") : slot.id.replace("DEP-Q-", "Q");
          this.waypointsLayer.appendChild(
            el("rect", {
              x: slot.x - 8,
              y: slot.y - 8,
              width: 16,
              height: 16,
              rx: 3,
              fill: isOverflow ? "rgba(245, 158, 11, 0.1)" : "rgba(16, 185, 129, 0.12)",
              stroke: isOverflow ? "rgba(245, 158, 11, 0.45)" : "rgba(16, 185, 129, 0.5)",
              "stroke-width": 1,
            })
          );
          this.waypointsLayer.appendChild(
            el(
              "text",
              {
                x: slot.x,
                y: slot.y + 17,
                "text-anchor": "middle",
                fill: isOverflow ? "#f59e0b" : "#10b981",
                "font-size": "7.5",
                "font-family": "JetBrains Mono, monospace",
                opacity: 0.85,
              },
              shortLbl
            )
          );
        });

        // Holding & Hold-Short Markers
        (cfg.waiting_positions || DEFAULT_AIRPORT.waiting_positions).forEach((wp) => {
          const isHoldShort = wp.id.startsWith("HOLD-SHORT");
          if (isHoldShort) {
            this.waypointsLayer.appendChild(
              el("line", {
                x1: wp.x - 10,
                y1: wp.y,
                x2: wp.x + 10,
                y2: wp.y,
                stroke: "#f59e0b",
                "stroke-width": 2.2,
                "stroke-dasharray": "3 2",
              })
            );
          } else {
            this.waypointsLayer.appendChild(
              el("circle", {
                cx: wp.x,
                cy: wp.y,
                r: 4,
                fill: "none",
                stroke: "rgba(0, 229, 255, 0.45)",
                "stroke-width": 1.2,
              })
            );
          }
          this.waypointsLayer.appendChild(
            el(
              "text",
              {
                x: wp.x,
                y: wp.y + (isHoldShort ? -7 : 15),
                "text-anchor": "middle",
                fill: isHoldShort ? "#f59e0b" : "#64748b",
                "font-size": "8",
                "font-family": "JetBrains Mono, monospace",
              },
              wp.id
            )
          );
        });

        this.infraRendered = true;
      }

      if (this.taxiwayGroup) {
        this.taxiwayGroup.style.display = this.visibility.taxiways ? "" : "none";
      }

      // Render S1-S8 stand occupancy dynamically (cached by signature)
      if (this.standsGroup) {
        const standOccupants = new Map();
        (flights || []).forEach((f) => {
          if (
            f.position &&
            f.position.startsWith("STAND-") &&
            f.status !== "Departed" &&
            f.status !== "Diverted" &&
            f.status !== "Crashed" &&
            (f.movement_phase === "AT_STAND" ||
              f.movement_phase === "TAXI_TO_STAND" ||
              f.movement_phase === "PUSHBACK")
          ) {
            standOccupants.set(f.position, f.flight_id);
          }
        });
        const standSig = (cfg.stands || DEFAULT_AIRPORT.stands)
          .map((s) => `${s.id}:${standOccupants.get(s.id) || ""}`)
          .join("|");
        if (standSig !== this._lastStandSig) {
          this._lastStandSig = standSig;
          this.standsGroup.innerHTML = "";
          (cfg.stands || DEFAULT_AIRPORT.stands).forEach((st) => {
            const occ = standOccupants.get(st.id);
            this.standsGroup.appendChild(
              el("rect", {
                x: st.x - 13,
                y: st.y - 11,
                width: 26,
                height: 22,
                rx: 4,
                fill: occ ? "rgba(245, 158, 11, 0.16)" : "rgba(59, 130, 246, 0.10)",
                stroke: occ ? "rgba(245, 158, 11, 0.75)" : "rgba(56, 189, 248, 0.45)",
                "stroke-dasharray": occ ? "none" : "3 2",
              })
            );
            this.standsGroup.appendChild(
              el(
                "text",
                {
                  x: st.x,
                  y: st.y + 22,
                  "text-anchor": "middle",
                  fill: occ ? "#f59e0b" : "#94a3b8",
                  "font-size": "8.5",
                  "font-weight": "700",
                  "font-family": "JetBrains Mono, monospace",
                },
                occ ? `${st.id.replace("STAND-", "S")}·${occ}` : st.id.replace("STAND-", "S")
              )
            );
          });
        }
      }
    }

    renderRunways(runways, layout) {
      const list = runways && runways.length ? runways : DEFAULT_AIRPORT.runways;
      const rwySig = list.map((r) => `${r.runway_id}:${r.status}:${r.assigned_flight_id || ""}`).join("|");
      if (rwySig === this._lastRwySig) return;
      this._lastRwySig = rwySig;

      this.runwaysLayer.innerHTML = "";
      const layoutMap = new Map(((layout && layout.runways) || DEFAULT_AIRPORT.runways).map((r) => [r.runway_id, r]));

      list.forEach((rwy, idx) => {
        const geo = layoutMap.get(rwy.runway_id) || DEFAULT_AIRPORT.runways[idx] || { x1: 250, x2: 750, y1: 125 + idx * 100 };
        const xLeft = Math.min(geo.x1, geo.x2);
        const xRight = Math.max(geo.x1, geo.x2);
        const y = geo.y1;
        const width = 26;
        const { strokeColor, fillColor, label } = getRunwayStyle(rwy);

        const g = el("g", { class: "runway-group" });
        g.appendChild(
          el("rect", {
            x: xLeft,
            y: y - width / 2,
            width: xRight - xLeft,
            height: width,
            rx: 4,
            fill: fillColor,
            stroke: strokeColor,
            "stroke-width": 2,
          })
        );
        g.appendChild(
          el("line", {
            x1: xLeft + 22,
            y1: y,
            x2: xRight - 22,
            y2: y,
            stroke: rwy.status === "Temporarily Closed" ? "#ef4444" : "#e2e8f0",
            "stroke-width": 1.6,
            "stroke-dasharray": "14 10",
            opacity: 0.65,
          })
        );
        g.appendChild(
          el(
            "text",
            {
              x: xLeft + 12,
              y: y - width / 2 - 7,
              fill: "#e2e8f0",
              "font-size": "11",
              "font-weight": "700",
              "font-family": "JetBrains Mono, monospace",
            },
            rwy.runway_id
          )
        );
        g.appendChild(
          el(
            "text",
            {
              x: xRight - 12,
              y: y - width / 2 - 7,
              "text-anchor": "end",
              fill: strokeColor,
              "font-size": "9.5",
              "font-weight": "700",
              "font-family": "JetBrains Mono, monospace",
            },
            label
          )
        );
        this.runwaysLayer.appendChild(g);
      });
    }

    getAircraftVisualStyle(flight) {
      if (flight.priority === 1) return { color: "#ef4444", emergency: true };
      if (flight.priority === 2) return { color: "#f59e0b", emergency: false };
      if (flight.direction === "Departure") return { color: "#10b981", emergency: false };
      return { color: "#00e5ff", emergency: false };
    }

    _fadeOutTrail(fid) {
      const hist = this.trailHistory.get(fid);
      if (hist && hist.length >= 2) {
        this.fadingTrails.set(fid, {
          points: hist.slice(),
          opacity: 0.35,
          startedAt: performance.now(),
        });
      }
      this.trailHistory.delete(fid);
    }

    renderActiveRoutesAndTrails(flights, selectedFlightId, lastTaxiRoute) {
      if (!this.trailLayer) {
        this.trailLayer = el("g", { id: "radar-trails" });
        this.svg.insertBefore(this.trailLayer, this.aircraftLayer);
      }
      if (!this.routeLayer) {
        this.routeLayer = el("g", { id: "radar-active-routes" });
        this.svg.insertBefore(this.routeLayer, this.aircraftLayer);
      }

      this.trailLayer.style.display = this.visibility.trails ? "" : "none";
      this.routeLayer.style.display = this.visibility.routes ? "" : "none";

      const now = performance.now();
      const activeTrailIds = new Set();
      (flights || []).forEach((f) => {
        if (
          f.movement_phase === "OUTSIDE_RADAR" ||
          f.movement_phase === "QUEUED_FOR_DEPARTURE" ||
          f.movement_phase === "AT_STAND" ||
          f.movement_phase === "HOLDING" ||
          f.status === "Scheduled" ||
          f.status === "Departed" ||
          f.status === "Diverted"
        ) {
          this._fadeOutTrail(f.flight_id);
          const oldEl = this.trailNodes.get(f.flight_id);
          if (oldEl) {
            oldEl.remove();
            this.trailNodes.delete(f.flight_id);
          }
          return;
        }
        activeTrailIds.add(f.flight_id);
        const hist = this.trailHistory.get(f.flight_id) || [];
        const track = this.flightTracks.get(f.flight_id);
        const pos = track && track.lastDrawnPos ? track.lastDrawnPos : [f.x ?? 500, f.y ?? 300];
        const rx = Math.round(pos[0] * 10) / 10;
        const ry = Math.round(pos[1] * 10) / 10;
        const last = hist[hist.length - 1];
        if (!last || Math.hypot(rx - last[0], ry - last[1]) >= 16) {
          hist.push([rx, ry]);
          if (hist.length > 24) hist.shift();
          this.trailHistory.set(f.flight_id, hist);
        }
        const style = this.getAircraftVisualStyle(f);
        const isGround =
          f.movement_phase === "TAXI_TO_STAND" ||
          f.movement_phase === "PUSHBACK" ||
          f.movement_phase === "TAXI_TO_QUEUE" ||
          f.movement_phase === "TAXI_TO_RUNWAY";
        let polyEl = this.trailNodes.get(f.flight_id);
        if (!polyEl) {
          const ptsList = hist.length >= 1 ? [...hist, [rx, ry]] : [[rx, ry], [rx, ry]];
          polyEl = el("polyline", {
            "data-trail-fid": f.flight_id,
            points: ptsList.map((p) => `${p[0]},${p[1]}`).join(" "),
            fill: "none",
            stroke: style.color,
            "stroke-width": isGround ? 1.5 : 1.2,
            "stroke-dasharray": isGround ? "4 3" : "2 3",
            opacity: isGround ? 0.42 : 0.35,
          });
          this.trailLayer.appendChild(polyEl);
          this.trailNodes.set(f.flight_id, polyEl);
        } else {
          polyEl.setAttribute("stroke", style.color);
          polyEl.setAttribute("stroke-width", isGround ? "1.5" : "1.2");
          polyEl.setAttribute("stroke-dasharray", isGround ? "4 3" : "2 3");
          polyEl.setAttribute("opacity", isGround ? "0.42" : "0.35");
        }
      });

      for (const [fid, node] of this.trailNodes.entries()) {
        if (!activeTrailIds.has(fid)) {
          node.remove();
          this.trailNodes.delete(fid);
        }
      }

      // Remove stale fade elements then render active fades
      this.trailLayer.querySelectorAll("[data-fade-fid]").forEach((n) => n.remove());
      for (const [fid, fade] of this.fadingTrails.entries()) {
        const age = now - fade.startedAt;
        if (age > 420) {
          this.fadingTrails.delete(fid);
          continue;
        }
        const alpha = fade.opacity * (1 - age / 420);
        this.trailLayer.appendChild(
          el("polyline", {
            "data-fade-fid": fid,
            points: fade.points.map((p) => `${p[0]},${p[1]}`).join(" "),
            fill: "none",
            stroke: "#64748b",
            "stroke-width": 1.2,
            "stroke-dasharray": "2 3",
            opacity: alpha.toFixed(2),
          })
        );
      }

      if (!this.visibility.routes) {
        if (this._lastRouteSig !== "OFF") {
          this._lastRouteSig = "OFF";
          this.routeLayer.innerHTML = "";
        }
        return;
      }

      const selected = (flights || []).find((f) => f.flight_id === selectedFlightId);
      const routeSig = selected
        ? `SEL:${selected.flight_id}:${selected.route_id ?? 0}`
        : (flights || [])
            .filter((f) => f.movement_phase === "FINAL_APPROACH" || f.movement_phase === "TAXI_TO_RUNWAY" || f.movement_phase === "TAXI_TO_STAND")
            .map((f) => `${f.flight_id}:${f.route_id ?? 0}:${f.priority}`)
            .join("|");
      if (routeSig === this._lastRouteSig) return;
      this._lastRouteSig = routeSig;
      this.routeLayer.innerHTML = "";
      if (selected && Array.isArray(selected.route_waypoints) && selected.route_waypoints.length >= 2) {
        const pts = selected.route_waypoints.map((c) => `${c[0]},${c[1]}`).join(" ");
        this.routeLayer.appendChild(
          el("polyline", {
            points: pts,
            fill: "none",
            stroke: "#38bdf8",
            "stroke-width": 2.6,
            "stroke-dasharray": "6 4",
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            opacity: 0.88,
          })
        );
      } else {
        (flights || []).forEach((f) => {
          if (
            f.movement_phase === "FINAL_APPROACH" ||
            f.movement_phase === "TAXI_TO_RUNWAY" ||
            f.movement_phase === "TAXI_TO_STAND"
          ) {
            if (Array.isArray(f.route_waypoints) && f.route_waypoints.length >= 2) {
              const pts = f.route_waypoints.map((c) => `${c[0]},${c[1]}`).join(" ");
              this.routeLayer.appendChild(
                el("polyline", {
                  points: pts,
                  fill: "none",
                  stroke: f.priority === 1 ? "#ef4444" : "#38bdf8",
                  "stroke-width": 1.7,
                  "stroke-dasharray": "6 4",
                  opacity: 0.45,
                })
              );
            }
          }
        });
      }
    }

    renderAircraft(flights, selectedFlightId) {
      const activeIds = new Set();
      const now = performance.now();

      (flights || []).forEach((f) => {
        if (f.movement_phase === "OUTSIDE_RADAR" || f.status === "Scheduled" || f.status === "Departed" || f.status === "Diverted") {
          return;
        }
        activeIds.add(f.flight_id);

        const style = this.getAircraftVisualStyle(f);
        const isSelected = f.flight_id === selectedFlightId;
        const baseDist = computeBaseDistance(f.route_waypoints, f.waypoint_index, f.segment_progress);
        const prevTrack = this.flightTracks.get(f.flight_id);
        const sameRoute = prevTrack && prevTrack.routeId === (f.route_id ?? 0);
        const unchangedDist = sameRoute && Math.abs(baseDist - prevTrack.baseDist) < 1e-4;

        if (unchangedDist) {
          this.flightTracks.set(f.flight_id, {
            ...prevTrack,
            flight: f,
          });
        } else {
          let rateAdj = 1.0;
          if (sameRoute && prevTrack && now - prevTrack.syncTime > 80) {
            const expectedDelta = (Number(f.speed_px_per_sec) || 0) * this.speedMultiplier * ((now - prevTrack.syncTime) / 1000);
            const actualDelta = baseDist - prevTrack.baseDist;
            if (expectedDelta > 2 && actualDelta > 0) {
              rateAdj = Math.max(0.92, Math.min(1.1, actualDelta / expectedDelta));
            }
          }
          this.flightTracks.set(f.flight_id, {
            flight: f,
            routeId: f.route_id ?? 0,
            baseDist,
            renderedDist: sameRoute ? Math.max(prevTrack.renderedDist, baseDist) : baseDist,
            syncTime: now,
            rateAdj,
            lastDrawnPos: prevTrack ? prevTrack.lastDrawnPos : [f.x ?? 500, f.y ?? 300],
          });
        }

        let group = this.aircraftNodes.get(f.flight_id);
        if (!group) {
          group = el("g", {
            class: "aircraft-node",
            "data-flight-id": f.flight_id,
          });
          group.addEventListener("click", () => {
            if (typeof this.onSelectFlight === "function") {
              this.onSelectFlight(f.flight_id);
            }
          });
          group.style.transform = `translate(${f.x ?? 500}px, ${f.y ?? 300}px)`;
          this.aircraftLayer.appendChild(group);
          this.aircraftNodes.set(f.flight_id, group);
        }

        const remTicks =
          f.priority === 1 && f.emergency_deadline_tick != null && f.status !== "Landed/At Stand" && f.status !== "Departed"
            ? Math.max(0, f.emergency_deadline_tick - this.currentTick)
            : "";
        const visualSig = `${style.color}|${style.emergency}|${isSelected}|${f.status}|${f.held_by_controller}|${remTicks}|${this.visibility.labels}|${Math.round(f.heading ?? 90)}`;
        if (group.dataset.visualSig === visualSig) {
          return;
        }
        group.dataset.visualSig = visualSig;
        group.innerHTML = "";

        if (isSelected || style.emergency) {
          group.appendChild(
            el("circle", {
              cx: 0,
              cy: 0,
              r: isSelected ? 19 : 16,
              fill: "none",
              stroke: style.color,
              "stroke-width": isSelected ? 2 : 1.5,
              "stroke-opacity": isSelected ? 0.95 : 0.75,
              "stroke-dasharray": isSelected ? "none" : "4 3",
              class: style.emergency ? "aircraft-ring aircraft-emergency-pulse" : "aircraft-ring",
            })
          );
        }

        const iconGroup = el("g", {
          class: "aircraft-icon-rot",
          transform: `rotate(${f.heading ?? 90}) scale(1.2)`,
        });
        iconGroup.appendChild(
          el("path", {
            d: "M 0 -11 L 2.5 -3 L 11 2 L 11 4.5 L 2.5 2 L 2.5 7.5 L 6 10 L 6 11.5 L 0 10 L -6 11.5 L -6 10 L -2.5 7.5 L -2.5 2 L -11 4.5 L -11 2 L -2.5 -3 Z",
            fill: style.color,
            stroke: "#080e1a",
            "stroke-width": 0.8,
          })
        );
        group.appendChild(iconGroup);
        group._iconG = iconGroup;

        if (this.visibility.labels) {
          group.appendChild(
            el("rect", {
              x: -26,
              y: 13,
              width: 52,
              height: 14,
              rx: 3,
              fill: "rgba(10, 16, 29, 0.88)",
              stroke: isSelected ? style.color : "rgba(148, 163, 184, 0.25)",
              "stroke-width": 0.9,
            })
          );

          if (f.status === "Crashed") {
            group.appendChild(
              el("text", { x: 0, y: -18, "text-anchor": "middle", fill: "#ef4444", "font-size": "9", "font-weight": "700", "font-family": "JetBrains Mono, monospace" }, "CRASHED")
            );
          } else if (f.held_by_controller) {
            group.appendChild(
              el("text", { x: 0, y: -18, "text-anchor": "middle", fill: "#f59e0b", "font-size": "8.5", "font-weight": "700", "font-family": "JetBrains Mono, monospace" }, "HOLD")
            );
          } else if (f.priority === 1 && f.emergency_deadline_tick != null && f.status !== "Landed/At Stand" && f.status !== "Departed") {
            const left = Math.max(0, f.emergency_deadline_tick - this.currentTick);
            group.appendChild(
              el("text", { x: 0, y: -18, "text-anchor": "middle", fill: "#ef4444", "font-size": "9", "font-weight": "700", "font-family": "JetBrains Mono, monospace" }, `⏱ ${left}t`)
            );
          }

          group.appendChild(
            el(
              "text",
              {
                x: 0,
                y: 23,
                "text-anchor": "middle",
                fill: style.color,
                "font-size": "9.5",
                "font-weight": "700",
                "font-family": "JetBrains Mono, monospace",
              },
              f.flight_id
            )
          );
        }
      });

      for (const [id, node] of this.aircraftNodes.entries()) {
        if (!activeIds.has(id)) {
          node.remove();
          this.aircraftNodes.delete(id);
          this.flightTracks.delete(id);
        }
      }
    }

    reset() {
      this.trailHistory.clear();
      this.trailNodes.forEach((n) => n.remove());
      this.trailNodes.clear();
      this.fadingTrails.clear();
      this.flightTracks.clear();
      this.aircraftNodes.forEach((n) => n.remove());
      this.aircraftNodes.clear();
      this._lastStandSig = "";
      this._lastRwySig = "";
      this._lastRouteSig = "";
      if (this.trailLayer) this.trailLayer.innerHTML = "";
      if (this.routeLayer) this.routeLayer.innerHTML = "";
    }

    update(state, selectedFlightId) {
      if (!state) return;
      this.lastState = state;
      this.lastSelectedFlightId = selectedFlightId;
      const sim = state.simulation || {};
      this.currentTick = sim.tick || 0;
      this.simRunning = Boolean(sim.running);
      this.simGameOver = Boolean(sim.game_over);
      this.speedMultiplier = Number(sim.speed_multiplier) || 1;

      const layout = state.airport ? state.airport.layout : null;
      this.renderInfrastructure(layout, state.flights);
      this.renderRunways(state.runways, layout);
      this.renderActiveRoutesAndTrails(state.flights, selectedFlightId, state.last_taxi_route);
      this.renderAircraft(state.flights, selectedFlightId);
    }
  }

  global.AirportRadar = AirportRadar;
})(window);
