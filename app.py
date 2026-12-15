"""Flask application and REST API for SKYSAFE ATC."""

from __future__ import annotations

from typing import Any

from flask import Flask, jsonify, render_template, request

from config import (
    DIRECTION_ARRIVAL,
    EMERGENCY_MEDICAL,
    PRIORITY_EMERGENCY,
    PRIORITY_NORMAL,
    STATUS_SCHEDULED,
    STATUS_WAITING_LANDING,
)
from dsa.bst_ds import ScheduleBST
from dsa.flight_registry import FlightRegistry
from dsa.priority_queue import LandingPriorityQueue
from dsa.queue_ds import AirportQueue
from dsa.stack_ds import UndoStack
from models.aircraft import Aircraft
from services.simulation import SimulationEngine


def create_app(engine: SimulationEngine | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    sim = engine or SimulationEngine()
    app.config["SIM_ENGINE"] = sim

    def _json_body() -> dict[str, Any]:
        return request.get_json(silent=True) or {}

    @app.errorhandler(KeyError)
    def handle_not_found(exc: KeyError):
        msg = exc.args[0] if exc.args else str(exc)
        return jsonify({"error": str(msg)}), 404

    @app.errorhandler(ValueError)
    def handle_bad_request(exc: ValueError):
        return jsonify({"error": str(exc)}), 400

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def get_state():
        return jsonify(sim.get_state())

    @app.post("/api/flights/register")
    def register_flight():
        data = _json_body()
        ac = sim.register_flight(data)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()}), 201

    @app.post("/api/flights/<flight_id>/request_landing")
    def request_landing(flight_id: str):
        ac = sim.request_landing(flight_id)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/flights/<flight_id>/enqueue_departure")
    def enqueue_departure(flight_id: str):
        ac = sim.enqueue_departure(flight_id)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/flights/<flight_id>/emergency")
    def declare_emergency(flight_id: str):
        data = _json_body()
        category = data.get("category") or data.get("emergency_category") or EMERGENCY_MEDICAL
        ac = sim.declare_emergency(flight_id, str(category))
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/flights/<flight_id>/assign_runway")
    def assign_runway(flight_id: str):
        data = _json_body()
        runway_id = data.get("runway_id") or None
        ac, rwy = sim.assign_runway(flight_id, runway_id=runway_id)
        return jsonify(
            {
                "flight": ac.to_dict(),
                "runway": rwy.to_dict(),
                "state": sim.get_state(),
            }
        )

    @app.post("/api/flights/<flight_id>/complete_operation")
    def complete_operation(flight_id: str):
        ac = sim.complete_operation(flight_id)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/flights/<flight_id>/hold")
    def hold_flight(flight_id: str):
        ac = sim.hold_flight(flight_id)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/flights/<flight_id>/resume")
    def resume_flight(flight_id: str):
        ac = sim.resume_flight(flight_id)
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.delete("/api/flights/<flight_id>")
    def delete_flight(flight_id: str):
        removed = sim.remove_flight(flight_id)
        return jsonify({"removed": removed.to_dict(), "state": sim.get_state()})

    @app.get("/api/flights/search")
    def search_flights():
        query = request.args.get("q", "")
        results = sim.search_flights(query)
        return jsonify(
            {
                "query": query,
                "count": len(results),
                "results": [ac.to_dict() for ac in results],
            }
        )

    @app.get("/api/schedule/range")
    def schedule_range():
        start = request.args.get("start", "00:00")
        end = request.args.get("end", "23:59")
        results = sim.search_schedule_range(start, end)
        return jsonify(
            {
                "start": start,
                "end": end,
                "count": len(results),
                "results": results,
            }
        )

    @app.post("/api/landing/process_next")
    def process_next_landing():
        data = _json_body()
        runway_id = data.get("runway_id") or None
        ac, rwy = sim.process_next_landing(runway_id=runway_id)
        return jsonify(
            {
                "flight": ac.to_dict(),
                "runway": rwy.to_dict(),
                "state": sim.get_state(),
            }
        )

    @app.post("/api/departure/process_next")
    def process_next_departure():
        data = _json_body()
        runway_id = data.get("runway_id") or None
        ac, rwy = sim.process_next_departure(runway_id=runway_id)
        return jsonify(
            {
                "flight": ac.to_dict(),
                "runway": rwy.to_dict(),
                "state": sim.get_state(),
            }
        )

    @app.post("/api/runways/<runway_id>/release")
    def release_runway(runway_id: str):
        rwy = sim.release_runway(runway_id)
        return jsonify({"runway": rwy.to_dict(), "state": sim.get_state()})

    @app.post("/api/runways/<runway_id>/toggle_close")
    def toggle_runway_close(runway_id: str):
        rwy = sim.toggle_runway_close(runway_id)
        return jsonify({"runway": rwy.to_dict(), "state": sim.get_state()})

    @app.post("/api/sim/start")
    def sim_start():
        return jsonify(sim.start())

    @app.post("/api/sim/auto")
    def sim_auto():
        return jsonify(sim.start_auto())

    @app.post("/api/sim/pause")
    def sim_pause():
        return jsonify(sim.pause())

    @app.post("/api/sim/resume")
    def sim_resume():
        return jsonify(sim.resume())

    @app.post("/api/sim/stop")
    def sim_stop():
        return jsonify(sim.stop())

    @app.post("/api/sim/speed")
    def sim_speed():
        data = _json_body()
        mult = int(data.get("speed") or data.get("multiplier") or 1)
        return jsonify(sim.set_speed(mult))

    @app.post("/api/sim/settings")
    def sim_settings():
        data = _json_body()
        return jsonify(
            sim.set_settings(
                event_frequency=data.get("event_frequency"),
                auto_spawn_enabled=data.get("auto_spawn_enabled"),
            )
        )

    @app.post("/api/events/trigger")
    def trigger_event():
        data = _json_body()
        fid = str(data.get("flight_id", "")).strip()
        etype = str(data.get("event_type", "medical")).strip()
        if not fid:
            raise ValueError("flight_id is required.")
        ac = sim.trigger_event(
            fid,
            etype,
            category=data.get("category"),
            severity=str(data.get("severity", "CRITICAL")),
        )
        return jsonify({"flight": ac.to_dict(), "state": sim.get_state()})

    @app.post("/api/emergencies/<flight_id>/decide")
    def decide_emergency(flight_id: str):
        data = _json_body()
        decision = str(data.get("decision", "")).strip()
        if not decision:
            raise ValueError("decision is required.")
        return jsonify(sim.resolve_alert(flight_id, decision))

    @app.post("/api/supervisor/tasks/<task_id>/cancel")
    def cancel_supervisor_task(task_id: str):
        return jsonify(sim.cancel_supervisor_task(task_id))

    # --- Sandboxed Educational DSA Lab Demo Engine (never mutates live sim) ---
    demo_state: dict[str, Any] = {}

    def _init_demo_sandbox() -> None:
        q = AirportQueue()
        for fid in sim.departure_manager.queue.to_list():
            q.enqueue(fid)
        pq = LandingPriorityQueue()
        for item in sim.landing_manager.pq.to_sorted_list():
            pq.push(item["flight_id"], item["priority"], deadline_tick=item.get("deadline_tick"))
        reg = FlightRegistry()
        for ac in sim.flight_manager.list_all():
            reg.add_flight(Aircraft.from_dict(ac.to_dict()))
        bst = ScheduleBST()
        for item in sim.schedule_bst.inorder():
            bst.insert(
                item["scheduled_time"],
                item["flight_id"],
                item["airline"],
                item["direction"],
                item["status"],
            )
        stk = UndoStack(max_size=25)
        for item in reversed(sim.undo_stack.get_viz_data().get("items", [])):
            stk.push(item["action"], item["tick"], item["timestamp"], {})
        demo_state["queue"] = q
        demo_state["pq"] = pq
        demo_state["hashmap"] = reg
        demo_state["bst"] = bst
        demo_state["stack"] = stk

    @app.post("/api/dsa/demo")
    def dsa_demo():
        if not demo_state:
            _init_demo_sandbox()
        data = _json_body()
        dsa_name = str(data.get("dsa", "")).strip().lower()
        op = str(data.get("op", "")).strip().lower()

        if op == "sync":
            _init_demo_sandbox()
            return jsonify({
                "dsa": dsa_name or "all",
                "op": "sync",
                "operation_label": "SYNC FROM LIVE SIM",
                "message": "Demo sandbox synchronized with live simulation DSA structures.",
                "viz": {
                    "departure_queue": demo_state["queue"].get_viz_data(),
                    "landing_priority_queue": demo_state["pq"].get_heap_snapshot(),
                    "flight_registry": demo_state["hashmap"].get_viz_data(),
                    "schedule_bst": demo_state["bst"].get_viz_data(),
                    "undo_stack": demo_state["stack"].get_viz_data(),
                    "airport_graph": sim.airport_graph.get_viz_data(sim.last_taxi_route),
                },
            })

        if dsa_name == "queue":
            q: AirportQueue = demo_state["queue"]
            before = q.get_viz_data()
            if op == "enqueue":
                fid = str(data.get("flight_id", "")).strip().upper() or f"DEMO{q.size() + 101}"
                q.enqueue(fid)
                label = f"ENQUEUE({fid})"
                msg = f"Enqueued {fid} at REAR."
            elif op == "dequeue":
                popped = q.dequeue()
                if popped is None:
                    raise ValueError("Demo Queue is empty — nothing to dequeue.")
                label = f"DEQUEUE() -> {popped}"
                msg = f"Dequeued {popped} from FRONT (FIFO)."
            else:
                raise ValueError(f"Unsupported queue op: {op!r}")
            after = q.get_viz_data()
            return jsonify({"dsa": "queue", "op": op, "operation_label": label, "before": before, "after": after, "message": msg})

        if dsa_name == "pq":
            pq: LandingPriorityQueue = demo_state["pq"]
            before = pq.get_heap_snapshot()
            if op == "push":
                fid = str(data.get("flight_id", "")).strip().upper() or f"ARR{pq.size() + 201}"
                prio = int(data.get("priority", PRIORITY_NORMAL))
                pq.push(fid, prio)
                label = f"PUSH({fid}, P{prio})"
                msg = f"Inserted {fid} (Priority {prio}) and bubbled up min-heap."
            elif op == "escalate":
                fid = str(data.get("flight_id", "")).strip().upper()
                if not fid and pq.size() > 0:
                    fid = pq.to_sorted_list()[-1]["flight_id"]
                if not fid:
                    raise ValueError("Priority Queue is empty.")
                pq.update_priority(fid, PRIORITY_EMERGENCY, deadline_tick=sim.tick + 100)
                label = f"ESCALATE({fid} -> P1)"
                msg = f"Escalated {fid} to Priority 1 Emergency (bubble-up to root)."
            elif op == "pop":
                item = pq.pop_next()
                if item is None:
                    raise ValueError("Priority Queue is empty.")
                label = f"POP_MIN() -> {item['flight_id']} (P{item['priority']})"
                msg = f"Extracted minimum-priority flight {item['flight_id']} (P{item['priority']}) and heapified."
            else:
                raise ValueError(f"Unsupported pq op: {op!r}")
            after = pq.get_heap_snapshot()
            return jsonify({"dsa": "pq", "op": op, "operation_label": label, "before": before, "after": after, "message": msg})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
