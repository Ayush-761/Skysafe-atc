# SKYSAFE ATC — Air Traffic Control Tower Simulator

> **An Interactive Data Structures & Algorithms (DSA) Simulation System** modeling real-time airport runway scheduling, emergency landing prioritization, departure queue management, shortest-path taxiway routing, chronological schedule indexing, undoable controller actions, and live SVG radar visualization.

---

## 1. Project Abstract & Problem Statement

### Abstract
**SKYSAFE ATC** is a full-stack educational Air Traffic Control (ATC) Tower Simulator built with **Python (Flask)** and an interactive **HTML5 / SVG / Vanilla JavaScript** frontend. The system demonstrates how six core data structures and algorithms—**FIFO Queue**, **Min-Heap Priority Queue**, **HashMap (Dictionary)**, **LIFO Stack**, **Weighted Graph (Dijkstra, BFS, DFS)**, and **Binary Search Tree (BST)**—work together to solve real-world scheduling, resource contention, routing, and state-recovery problems in aviation traffic management. Users act as air traffic controllers at **SkySafe International (`KSKY`)**, managing arrivals, departures, four runways (`RWY-09L`, `RWY-09R`, `RWY-27L`, `RWY-27R`), eight parking stands (`STAND-1` through `STAND-8`), and time-critical emergencies while inspecting live mutations in a dedicated **DSA Visualization Lab**.

### Problem Statement
Airport control towers coordinate competing aircraft under strict safety, capacity, and latency constraints:
1. **Fairness vs. Urgency:** Routine departures must be cleared fairly in First-In, First-Out (FIFO) order, whereas incoming aircraft experiencing medical, technical, or low-fuel emergencies must immediately preempt normal arrivals—and multiple emergencies must be ordered by Earliest-Deadline-First (EDF) urgency.
2. **Resource Contention & Terminal Capacity:** Each runway can handle at most one aircraft at a time, may be temporarily closed, and cannot finalize a landing if the terminal has reached its `TERMINAL_CAPACITY` (`8/8` stands).
3. **Ground Routing & Rapid Lookup:** Controllers need $O(1)$ average-time flight record retrieval, shortest-path taxiway routing to free stands, chronological schedule range queries, and safe undo recovery for mistaken actions.

---

## 2. Objectives & Scope

### Objectives
- **Integrate Six Core Data Structures:** Implement and connect `AirportQueue`, `LandingPriorityQueue` (backed by `heapq`), `FlightRegistry` (Python `dict`), `UndoStack`, `AirportGraph`, and `ScheduleBST` inside a clean service-layered backend.
- **Visualize Algorithmic Behavior Live:** Expose internal structure states (`dsa_viz`) in real time inside the **DSA Visualization Lab**, including queue pointers, min-heap array/sorted views, HashMap 16-bucket distribution, LIFO undo frames, Graph BFS/DFS/Dijkstra paths, and BST in-order/time-search results.
- **Enforce Realistic Safety Invariants:** Prevent double runway occupancy, block queue bypasses, reject emergency declarations on departing/grounded aircraft, and enforce the `8/8` terminal capacity cap across both automatic completion and manual runway release.
- **Support Persistence & Deterministic Replay:** Provide JSON state persistence (`data/state_save.json` via `Save` / `Load`) alongside deterministic reset (`data/flights.json`).

### Scope & Limitations
- **Educational Simulation:** Designed for academic demonstration of Data Structures and Algorithms; not intended for real-world aviation or certified ATC operations.
- **Simplified Fictional Rules:** Operates on fictional **SkySafe International (`KSKY`)** with predefined 2D SVG coordinates (`1000 × 600` viewBox), discrete simulation ticks, `100`-tick emergency crash deadlines (`EMERGENCY_DEADLINE_TICKS = 100`), a realistic displayed tower clock (`display_seconds`, 2 displayed minutes per auto tick), a 30-minute displayed stand turnaround (`150` internal `sim_seconds`), and a cap of at most `9` concurrently moving aircraft (excluding parked stands and queued FIFO slots).
- **Single-Node In-Memory Execution:** Active state lives in memory with optional JSON snapshot persistence (`data/state_save.json`) rather than a multi-user relational database.

---

## 3. Functional Requirements

| ID | Module | Requirement Description |
| :--- | :--- | :--- |
| **FR-1** | **Flight Registration & Lookup** | Register Arrival/Departure flights with unique `flight_id`, airline, aircraft type, scheduled time, and priority; retrieve in $O(1)$ average time and search by prefix. |
| **FR-2** | **Priority Landing & EDF Emergencies** | Order arriving aircraft in a min-heap by `(priority, deadline_key, seq_counter, flight_id)` where `1 = Emergency`, `2 = Low Fuel`, `3 = Normal`. |
| **FR-3** | **Emergency Validation & Escalation** | Promote eligible Arrival/Waiting Landing flights to `Emergency` (`priority = 1`, `deadline_tick = tick + 6`) in $O(\log n)$ time; reject `Departure` or `Taking Off` / `Landed/At Stand` / `Departed` / `Crashed` flights. |
| **FR-4** | **FIFO Departure & Overflow Staging** | Enqueue departing aircraft into `AirportQueue` and assign unique physical slots across `DEP-Q-1..8` and `DEP-OVERFLOW-1..4` (shifting remaining aircraft forward on queue changes). |
| **FR-5** | **Granular Runway & Terminal Safety** | Enforce single-occupancy across 4 runways through 9 states (`Available`, `Reserved`, `Aircraft taxiing towards runway`, `Holding short`, `Occupied`, `Landing roll`, `Takeoff roll`, `Clearing runway`, `Temporarily Closed`), block queue bypasses, and block finalizing a landing when terminal occupancy is `8/8`. |
| **FR-6** | **Unified Taxiway Graph Routing** | Compute shortest weighted taxiway path (`Dijkstra`), minimum-hop path (`BFS`), and reachable node count (`DFS`) across the 54-node / 54-edge `AirportGraph` (`TWY-A-W/1..8/E`, `TWY-B-W/1..8/E`, `DEP-Q-1..8`, `DEP-OVERFLOW-1..4`, `HOLD-SHORT-*`, `STAND-1..8`) without crossing `TERMINAL-A` (`y=274..298`) or unrelated runways. |
| **FR-7** | **Continuous Movement State Machine** | Drive aircraft along `route_waypoints` through `16` `MOVEMENT_PHASES` (arrival `OUTSIDE_RADAR` → `INBOUND_APPROACH` → `HOLDING` → `FINAL_APPROACH` → `LANDING_ROLL` → `RUNWAY_EXIT` → `TAXI_TO_STAND` → `AT_STAND`; departure `PUSHBACK` → `TAXI_TO_QUEUE` → `QUEUED_FOR_DEPARTURE` → `TAXI_TO_RUNWAY` → `HOLDING_SHORT` → `LINE_UP` → `TAKEOFF_ROLL` → `CLIMB_OUT` → `OUTSIDE_RADAR`) with `1x`/`2x`/`5x` speed scaling, exact `(x, y)` hold/resume, and 60fps `requestAnimationFrame` SVG interpolation. |
| **FR-7** | **Chronological Schedule Indexing** | Index flights by `(scheduled_time, flight_id)` in `ScheduleBST` supporting exact search, time search (`HH:MM`), in-order traversal, and range queries. |
| **FR-8** | **Undo & JSON Persistence** | Push reversible controller snapshots onto `UndoStack` (`POST /api/sim/undo`) and persist/restore full state via `POST /api/sim/save` and `POST /api/sim/load`. |
| **FR-9** | **Cyclic Turnaround & Radar UI** | Support cyclic Arrival → Stand → Departure turnaround, animated SVG radar movement, and live **DSA Visualization Lab** inspection. |

---

## 4. System Architecture

SKYSAFE ATC uses a **Model–View–Controller (MVC) / Service-Layered Architecture**:

```mermaid
flowchart TB
    subgraph Frontend["Presentation Layer (HTML5 / CSS3 / Vanilla JS + SVG)"]
        UI["Dashboard, Topbar & Sidebar Views\n(templates/index.html, static/js/app.js)"]
        Radar["Animated SVG Radar\n(static/js/radar.js)"]
        DSALab["DSA Visualization Lab (6 Cards)\nQueue, Heap/PQ, HashMap, Stack, Graph, BST"]
    end

    subgraph Backend["Controller & Service Layer (Flask)"]
        API["REST API Controller\n(app.py)"]
        Sim["SimulationEngine\n(services/simulation.py)"]
        FM["FlightManager"]
        RM["RunwayManager"]
        LM["LandingManager"]
        DM["DepartureManager"]
    end

    subgraph DataLayer["DSA & Domain Layer"]
        FQ["AirportQueue\n(dsa/queue_ds.py)"]
        PQ["LandingPriorityQueue\n(dsa/priority_queue.py)"]
        FR["FlightRegistry\n(dsa/flight_registry.py)"]
        US["UndoStack\n(dsa/stack_ds.py)"]
        AG["AirportGraph\n(dsa/graph_ds.py)"]
        BST["ScheduleBST\n(dsa/bst_ds.py)"]
        Models["Aircraft & Runway\n(models/)"]
    end

    UI <-->|"JSON / Fetch API"| API
    Radar <-->|"State Polling"| API
    DSALab <-->|"dsa_viz Payload"| API
    API --> Sim
    Sim --> FM & RM & LM & DM
    Sim --> US & AG & BST
    FM --> FR
    LM --> PQ
    DM --> FQ
    FR & PQ & FQ & US & AG & BST --> Models
```

### Directory Structure
