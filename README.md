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

```text
DSA proj/
├── app.py                      # Flask application factory & REST API endpoints
├── config.py                   # Airport constants, priorities, statuses, SVG coordinates
├── requirements.txt            # Python dependencies (Flask>=3.0, pytest>=8.0)
├── README.md                   # Academic documentation
├── data/
│   ├── airport.json            # KSKY layout (4 runways, taxiways, terminal, 8 stands)
│   ├── flights.json            # Clean seed flights for deterministic reset
│   └── state_save.json         # Saved simulation snapshot (created by Save State)
├── models/
│   ├── __init__.py
│   ├── aircraft.py             # Aircraft dataclass with SVG coordinates & serialization
│   └── runway.py               # Runway dataclass with availability/assignment methods
├── dsa/
│   ├── __init__.py
│   ├── queue_ds.py             # AirportQueue (FIFO Queue via collections.deque)
│   ├── priority_queue.py       # LandingPriorityQueue (Min-Heap via heapq + lazy deletion)
│   ├── flight_registry.py      # FlightRegistry (HashMap via Python dict)
│   ├── stack_ds.py             # UndoStack (Bounded LIFO Stack via collections.deque)
│   ├── graph_ds.py             # AirportGraph (Weighted Graph: Dijkstra, BFS, DFS)
│   └── bst_ds.py               # ScheduleBST (Binary Search Tree for schedule queries)
├── services/
│   ├── __init__.py
│   ├── flight_manager.py       # Flight CRUD, validation, and status updates
│   ├── runway_manager.py       # Runway allocation, release, and closure rules
│   ├── landing_manager.py      # Priority landing queue orchestration & emergencies
│   ├── departure_manager.py    # FIFO departure queue orchestration
│   └── simulation.py           # Central SimulationEngine, clock ticks, undo, save/load
├── templates/
│   └── index.html              # Single-page ATC Tower & DSA Visualization Lab UI
├── static/
│   ├── css/
│   │   └── style.css           # Dark ATC radar theme & responsive layout
│   └── js/
│       ├── radar.js            # SVG airport rendering & aircraft movement
│       └── app.js              # API client, state polling, and DSA Lab renderers
├── docs/
│   ├── DSA_Viva_Guide.md         # Comprehensive DSA Viva & Technical Reference Guide (42 Q&As)
│   └── DSA_Viva_Guide.docx       # Formatted Word document version of the Viva Guide
└── tests/
    ├── __init__.py
    ├── test_dsa.py             # 19 unit tests for all 6 DSA modules
    └── test_simulation.py      # 22 integration & Flask API tests
```

---

## 5. Complete DSA Mapping, Algorithms & Time Complexity

### 5.1 Data Structures & Algorithms Mapping Table

| Data Structure | Implementation & File | Role in SKYSAFE ATC | Core Algorithms / Operations | Avg Time Complexity | Worst Time Complexity |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **FIFO Queue** | `AirportQueue` (`collections.deque`) in [dsa/queue_ds.py](file:///d:/DSA%20proj/dsa/queue_ds.py) | Fair takeoff ordering for departing aircraft | `enqueue`, `dequeue`, `peek`, `remove` | `enqueue`/`dequeue`/`peek`: $O(1)$<br>`remove`: $O(n)$ | `enqueue`/`dequeue`/`peek`: $O(1)$<br>`remove`: $O(n)$ |
| **Priority Queue + Binary Min-Heap** | `LandingPriorityQueue` (`heapq` + `_active` dict) in [dsa/priority_queue.py](file:///d:/DSA%20proj/dsa/priority_queue.py) | **Priority Queue** (ADT) implemented with a **Binary Min-Heap** (`heapq`) for urgency & EDF emergency landing | `push`, `pop`, `peek`, `update_priority` (lazy deletion), `remove` | `push`/`pop`/`update_priority`: $O(\log n)$<br>`peek`: $O(1)$ | `push`/`pop`: $O(\log n)$<br>Compaction: $O(n)$ amortized $O(\log n)$ |
| **HashMap (Dictionary)** | `FlightRegistry` (`dict[str, Aircraft]`) in [dsa/flight_registry.py](file:///d:/DSA%20proj/dsa/flight_registry.py) | Instantaneous flight record storage, lookup, and 16-bucket hash visualization | `add_flight`, `get_flight`, `update_status`, `remove_flight`, `search_by_prefix` | CRUD: $O(1)$<br>`search_by_prefix`: $O(n \log n)$ | CRUD: $O(n)$ (hash collision)<br>`search_by_prefix`: $O(n \log n)$ |
| **LIFO Stack** | `UndoStack` (`collections.deque(maxlen=25)`) in [dsa/stack_ds.py](file:///d:/DSA%20proj/dsa/stack_ds.py) | Reversible controller action history (`Undo`) | `push`, `pop`, `peek` | $O(1)$ | $O(1)$ |
| **Weighted Graph** | `AirportGraph` (adjacency list) in [dsa/graph_ds.py](file:///d:/DSA%20proj/dsa/graph_ds.py) | Airport taxiway network routing & reachability analysis | `dijkstra` (shortest distance), `bfs_route` (min-hop), `dfs_reachable` (traversal), `find_nearest_stand` | `bfs`/`dfs`: $O(V + E)$<br>`dijkstra`: $O((V + E) \log V)$ | `bfs`/`dfs`: $O(V + E)$<br>`dijkstra`: $O((V + E) \log V)$ |
| **Binary Search Tree (BST)** | `ScheduleBST` (recursive node tree) in [dsa/bst_ds.py](file:///d:/DSA%20proj/dsa/bst_ds.py) | Chronological flight schedule indexing by `(scheduled_time, flight_id)` | `insert`, `search`, `search_by_time`, `inorder`, `range_query`, `delete` | `insert`/`search`/`delete`: $O(\log n)$<br>`inorder`: $O(n)$ | `insert`/`search`/`delete`: $O(n)$ (skewed)<br>`inorder`: $O(n)$ |

### 5.2 Key Algorithm Explanations

1. **Priority Queue & Min-Heap Relationship (`LandingPriorityQueue`):**
   - **Priority Queue** is the abstract data type (ADT) defining "highest urgency out first," while **Binary Min-Heap** (`heapq`) is the concrete data structure implementing it.
   - Each heap element is a 4-tuple: `(priority, deadline_key, seq_counter, flight_id)`.
   - Lower `priority` wins (`1 = Emergency` < `2 = Low Fuel` < `3 = Normal`). Ties at `priority = 1` are broken by **Earliest-Deadline-First (`deadline_key`)**, and remaining ties use `seq_counter` (FIFO).
   - **`update_priority` in $O(\log n)$ via Lazy Deletion:** Instead of linearly scanning or rebuilding the heap on every emergency escalation, `update_priority` updates `self._active[flight_id]` and pushes a new tuple via `heapq.heappush`. Stale entries are skipped lazily in `_discard_stale()` during `pop()`/`peek()`, and the heap is compacted only when `len(self._heap) > 2 * len(self._active) + 8`.

2. **HashMap Average-Case vs. Worst-Case Complexity (`FlightRegistry`):**
   - Python's `dict` uses open addressing with pseudo-random probing. Under normal hash distribution and dynamic resizing, `get_flight`, `add_flight`, and `update_status` run in **$O(1)$ average time**.
   - In the theoretical worst case where keys collide heavily, probing degrades to **$O(n)$**. For educational visualization, `get_viz_data(num_buckets=16)` computes `hash(fid) % 16` to display bucket distribution.

3. **Graph Algorithms & Unified Airport Geometry (`AirportGraph`):**
   - **Unified 54-Node / 54-Edge Network:** Models 4 runways (`RWY-09L`, `RWY-09R`, `RWY-27L`, `RWY-27R`) with hold-short nodes (`HOLD-SHORT-*`) and exits (`RWY-09L-EXIT`, `RWY-27R-EXIT`), North/South taxiway spines (`TWY-A-W/1..8/E`, `TWY-B-W/1..8/E`), 12 physical departure staging slots (`DEP-Q-1..8`, `DEP-OVERFLOW-1..4`), and 8 non-overlapping stands (`STAND-1..8` at `y=328`, `TERMINAL-A` at `y=274..298`). Exports `adjacency`, `adjacency_matrix` (`{nodes, matrix}`), and `edge_list`.
   - **Dijkstra's Algorithm:** Uses a min-heap over cumulative Euclidean edge weights to find the shortest taxiway path from runway exits to the nearest free parking stand (`find_nearest_stand`), and from stands/departure slots to hold-short/runway thresholds.
   - **BFS (`bfs_route`):** Uses `collections.deque` to find the minimum-hop path between any two airport nodes in $O(V + E)$ time.
   - **DFS (`dfs_reachable`):** Traverses connected taxiway/stand nodes in $O(V + E)$ time to verify ground network connectivity.

4. **Continuous Movement State Machine (`SimulationEngine` + `radar.js`):**
   - The backend owns all kinematics (`x`, `y`, `heading`, `movement_phase`, `route_waypoints`, `waypoint_index`, `segment_progress`, `speed_px_per_sec`, `route_id`, `held_by_controller`) across `INBOUND_CORRIDORS`, `FINAL_APPROACH_ROUTES`, `AirportGraph` taxiways, and `CLIMB_OUT_ROUTES`.
   - `POST /api/sim/step` advances `segment_progress` and `waypoint_index` by `dt * speed_multiplier` (`1x`, `2x`, `5x`), while `static/js/radar.js` performs smooth 60fps `requestAnimationFrame` interpolation between polls without inventing routes or resetting on `/api/state` refreshes.

4. **Chronological BST (`ScheduleBST`):**
   - Orders nodes by `(scheduled_time, flight_id)` so `inorder()` yields all flights sorted chronologically, `search(scheduled_time, flight_id)` and `search_by_time(scheduled_time)` locate scheduled flights, and `range_query(start_time, end_time)` prunes subtrees outside the requested time window.

---

## 6. Setup & Running Instructions (Windows)

### Prerequisites
- **Python 3.11+** installed and available on `PATH`.

### Setup & Launch (PowerShell)
1. **Navigate to the project directory (`d:\DSA proj`):**
   ```powershell
   cd "d:\DSA proj"
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Start the Flask server:**
   ```powershell
   python app.py
   ```
5. **Open the simulator:**
   Visit **`http://127.0.0.1:5000`** in your browser.

---

## 7. Demo Walkthrough

1. **Inspect Initial State:** On launch, `SkySafe International (KSKY)` loads 8 seed flights across 4 runways (`RWY-09L`, `RWY-09R`, `RWY-27L`, `RWY-27R`) and 8 stands (`STAND-1..8`).
2. **Process Priority Landing & Emergency:** Open the **Landing Queue** or **Emergency Management** panel, declare an emergency (`Medical` / `Technical` / `Low Fuel`) on a waiting arrival, and watch it jump to the front of the Min-Heap in the **DSA Visualization Lab** before clicking **Process Next Landing**.
3. **Observe Dijkstra Taxiway Routing:** Complete the landing operation; the aircraft automatically routes via `AirportGraph.find_nearest_stand` to the closest free stand.
4. **Process FIFO Departures & Turnaround:** Process the **Departure Queue** in strict FIFO order, or turn around a `Landed/At Stand` aircraft into a new departure.
5. **Test Undo & Save/Load:** Click **Undo** (`POST /api/sim/undo`) to pop the last snapshot from `UndoStack`, or use **Save** (`POST /api/sim/save`) and **Load** (`POST /api/sim/load`) in the topbar to persist and restore `data/state_save.json`.
6. **Explore the DSA Visualization Lab:** Switch to the **DSA Visualization Lab** sidebar view to inspect all 6 live data structures, test **Search Time (`HH:MM`)** on `ScheduleBST`, and view `AirportGraph` BFS minimum-hop routes and DFS connectivity counts.

---

## 8. Automated Test Results

Running `python -m pytest -v` executes **41 automated tests**, with **41/41 passing** (verified in `0.81s`):

- **[tests/test_dsa.py](file:///d:/DSA%20proj/tests/test_dsa.py) — 19/19 passed:**
  - `AirportQueue` FIFO ordering, `remove`, `clear`, and `get_viz_data`.
  - `LandingPriorityQueue` min-heap priority ordering, EDF `deadline_tick` tie-breaking, $O(\log n)$ lazy-deletion `update_priority`, `remove`, and Heap Tree `parent_index` / `left_child` / `right_child` snapshot metadata.
  - `FlightRegistry` HashMap CRUD, duplicate/empty validation, case-insensitive prefix search, 16-bucket visualization, and 8-bucket `educational_chaining_demo`.
  - `UndoStack` LIFO `push`/`pop`/`peek` and bounded `max_size` behavior.
  - `AirportGraph` `bfs_route`, `dfs_reachable`, `dijkstra` shortest path, `adjacency_matrix`, `edge_list`, and `find_nearest_stand` across all `STAND-1..8`, `DEP-Q-1..8`, `DEP-OVERFLOW-1..4`, `HOLD-SHORT-*`, and `RWY-*-END/EXIT` nodes.
  - `ScheduleBST` `insert`, `search`, `search_by_time`, `inorder`, `preorder`, `postorder`, `range_query`, `update_record`, and `delete`.

- **[tests/test_simulation.py](file:///d:/DSA%20proj/tests/test_simulation.py) — 28/28 passed (Total 47/47 tests):**
  - Departure queue overflow (`>6` and `>8` aircraft) with unique `DEP-Q-1..8` / `DEP-OVERFLOW-1..4` slots and FIFO forward shifting.
  - Scheduled arrivals entering radar automatically at `scheduled_time` into `INBOUND_APPROACH`.
  - Fuel consumption proportional to simulated time (`dt_sim_sec`) with single-fire `25%` Warning and `12%` Critical alerts, plus `event_frequency` (`off`/`low`/`medium`/`high`) and deterministic `trigger_event()`.
  - `ScheduleBST` synchronization matching `FlightRegistry` across every status/direction/time transition.
  - Granular runway lifecycle (`Reserved` → `Aircraft taxiing towards runway` / `Holding short` → `Lining up` → `Takeoff roll` / `Landing roll` → `Clearing runway` → `Available`) and separated Available / Occupied / Reserved metrics.
  - Auto Supervisor decision feed (`AUTO` and `MANUAL`), safe task cancellation (`POST /api/supervisor/tasks/<task_id>/cancel`), and Emergency `1x` Speed Override with automatic restoration only when all actionable emergencies resolve.
  - Complete Arrival (`HOLDING` → `AT_STAND`) and Departure (`AT_STAND` → `PUSHBACK` → `DEP-Q-*` → `Dijkstra` → `HOLDING_SHORT` → `TAKEOFF_ROLL` → `CLIMB_OUT` → `DEPARTED`) cycles, interactive DSA Visualization Lab sandbox APIs (`POST /api/dsa/demo`), `1x`/`2x`/`5x` speed scaling, pause/resume exact `(x, y)` preservation, `UndoStack` excluding `step(auto=True)`, terminal capacity (`8/8` strict 1-aircraft-per-stand tracking), cyclic turnaround, JSON `save_state`/`load_state`, and Flask `test_client` endpoints (`200`/`201`/`400`/`404`).

---

## 9. Conclusion & Future Scope

### Conclusion
SKYSAFE ATC demonstrates how pairing domain constraints with appropriate data structures produces a clean, predictable, and verifiable simulation. Every core tower operation—from $O(1)$ flight lookup and FIFO departure fairness to $O(\log n)$ emergency heap preemption, $O((V+E)\log V)$ taxiway routing, chronological BST queries, and $O(1)$ undo recovery—is directly observable in both the live radar and the DSA Visualization Lab.

### Future Scope
- **Dynamic Multi-Agent Ground Collision Avoidance:** Add time-windowed edge reservation on `AirportGraph` taxiways so multiple taxiing aircraft never occupy the same taxiway segment simultaneously.
- **Weather & Wind-Shift Automation:** Dynamically close/reopen runway headings based on simulated crosswinds and visibility.
- **WebSocket Real-Time Sync:** Replace polling with Flask-SocketIO push updates for multi-controller collaboration.
- **Persistent Analytics Database:** Record historical wait times, emergency response times, and runway utilization in SQLite for post-simulation reporting.
