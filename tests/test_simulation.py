"""Integration and Flask API tests for SKYSAFE ATC SimulationEngine (Phase 6 & Issue 7)."""

from __future__ import annotations

import pytest

from app import create_app
from config import (
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
    EMERGENCY_MEDICAL,
    PRIORITY_EMERGENCY,
    PRIORITY_LOW_FUEL,
    PRIORITY_NORMAL,
    RUNWAY_AVAILABLE,
    RUNWAY_CLOSED,
    RUNWAY_IDS,
    RUNWAY_OCCUPIED,
    STATUS_DEPARTED,
    STATUS_LANDED_AT_STAND,
    STATUS_LANDING,
    STATUS_SCHEDULED,
    STATUS_TAKING_OFF,
    STATUS_WAITING_DEPARTURE,
    STATUS_WAITING_LANDING,
    TERMINAL_CAPACITY,
)
from services.simulation import SimulationEngine


@pytest.fixture()
def engine() -> SimulationEngine:
    """Fresh SimulationEngine loaded from default airport/flights JSON."""
    return SimulationEngine()


@pytest.fixture()
def client(engine: SimulationEngine):
    """Flask test client backed by a fresh SimulationEngine."""
    app = create_app(engine=engine)
    app.config["TESTING"] = True
    return app.test_client()


def _clear_queues_and_runways(engine: SimulationEngine) -> None:
    """Helper to start from a clean slate with no pre-queued flights."""
    for ac in list(engine.flight_manager.list_all()):
        engine.remove_flight(ac.flight_id)


# ---------------------------------------------------------------------------
# SimulationEngine Workflow Tests
# ---------------------------------------------------------------------------


class TestSimulationWorkflows:
    def test_normal_landing_workflow(self, engine: SimulationEngine) -> None:
        from config import PHASE_HOLDING, PHASE_INBOUND_APPROACH, RUNWAY_RESERVED

        _clear_queues_and_runways(engine)

        ac = engine.register_flight(
            {
                "flight_id": "TST101",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
                "priority": PRIORITY_NORMAL,
            }
        )
        assert ac.status == STATUS_SCHEDULED

        engine.request_landing("TST101")
        assert engine.flight_manager.get_flight("TST101").status == STATUS_WAITING_LANDING
        assert engine.flight_manager.get_flight("TST101").movement_phase == PHASE_INBOUND_APPROACH
        assert engine.landing_manager.pq.size() == 1

        # Advance until TST101 reaches HOLDING pattern
        for _ in range(25):
            if engine.flight_manager.get_flight("TST101").movement_phase == PHASE_HOLDING:
                break
            engine.step(auto=True, dt=1.0)
        assert engine.flight_manager.get_flight("TST101").movement_phase == PHASE_HOLDING

        landed_ac, rwy = engine.process_next_landing()
        assert landed_ac.flight_id == "TST101"
        assert landed_ac.status == STATUS_LANDING
        assert rwy.status == RUNWAY_RESERVED
        assert rwy.assigned_flight_id == "TST101"

        completed = engine.complete_operation("TST101")
        assert completed.status == STATUS_LANDED_AT_STAND
        assert completed.assigned_runway is None
        assert engine.runway_manager.get_runway(rwy.runway_id).status == RUNWAY_AVAILABLE
        assert engine.completed_landings == 1

    def test_emergency_priority_jumps_ahead_and_rejects_departures(
        self, engine: SimulationEngine
    ) -> None:
        _clear_queues_and_runways(engine)

        engine.register_flight(
            {
                "flight_id": "NORM1",
                "airline": "TestAir",
                "aircraft_type": "B737",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "priority": PRIORITY_NORMAL,
            }
        )
        engine.register_flight(
            {
                "flight_id": "FUEL1",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "priority": PRIORITY_LOW_FUEL,
            }
        )
        engine.register_flight(
            {
                "flight_id": "NORM2",
                "airline": "TestAir",
                "aircraft_type": "A350",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "priority": PRIORITY_NORMAL,
            }
        )
        engine.register_flight(
            {
                "flight_id": "DEP99",
                "airline": "TestAir",
                "aircraft_type": "B737",
                "direction": DIRECTION_DEPARTURE,
                "status": STATUS_WAITING_DEPARTURE,
            }
        )

        # Emergency on a departure flight must be rejected
        with pytest.raises(ValueError):
            engine.declare_emergency("DEP99", EMERGENCY_MEDICAL)

        # Emergency on a Taking Off flight must be rejected
        engine.process_next_departure(runway_id="RWY-27L")
        with pytest.raises(ValueError):
            engine.declare_emergency("DEP99", EMERGENCY_MEDICAL)
        engine.complete_operation("DEP99")

        # Declare emergency on NORM2 -> should jump ahead of both FUEL1 and NORM1
        emerg_ac = engine.declare_emergency("NORM2", EMERGENCY_MEDICAL)
        assert emerg_ac.priority == PRIORITY_EMERGENCY
        assert emerg_ac.emergency_category == EMERGENCY_MEDICAL

        first, _ = engine.process_next_landing()
        second, _ = engine.process_next_landing()
        assert first.flight_id == "NORM2"
        assert second.flight_id == "FUEL1"

        engine.complete_operation("NORM2")
        third, _ = engine.process_next_landing()
        assert third.flight_id == "NORM1"

    def test_departure_fifo_processing(self, engine: SimulationEngine) -> None:
        _clear_queues_and_runways(engine)

        for fid in ("DEP1", "DEP2", "DEP3"):
            engine.register_flight(
                {
                    "flight_id": fid,
                    "airline": "TestAir",
                    "aircraft_type": "B787",
                    "direction": DIRECTION_DEPARTURE,
                    "status": STATUS_SCHEDULED,
                }
            )
            engine.enqueue_departure(fid)

        assert engine.departure_manager.queue.to_list() == ["DEP1", "DEP2", "DEP3"]

        d1, r1 = engine.process_next_departure()
        d2, r2 = engine.process_next_departure()
        assert d1.flight_id == "DEP1"
        assert d1.status == STATUS_TAKING_OFF
        assert d2.flight_id == "DEP2"
        assert r1.runway_id != r2.runway_id

        engine.complete_operation("DEP1")
        assert engine.flight_manager.get_flight("DEP1").status == STATUS_DEPARTED
        assert engine.completed_departures == 1

        d3, _ = engine.process_next_departure()
        assert d3.flight_id == "DEP3"

    def test_occupied_closed_and_queue_bypass_restrictions(
        self, engine: SimulationEngine
    ) -> None:
        _clear_queues_and_runways(engine)

        engine.register_flight(
            {
                "flight_id": "ARR_SCHED",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
            }
        )
        engine.register_flight(
            {
                "flight_id": "DEP_STAND",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_DEPARTURE,
                "status": STATUS_LANDED_AT_STAND,
            }
        )
        # Queue bypass must be blocked
        with pytest.raises(ValueError, match="Waiting Landing"):
            engine.assign_runway("ARR_SCHED", runway_id="RWY-09L")
        with pytest.raises(ValueError, match="Waiting Departure"):
            engine.assign_runway("DEP_STAND", runway_id="RWY-09L")

        engine.register_flight(
            {
                "flight_id": "ARR1",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.register_flight(
            {
                "flight_id": "ARR2",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.register_flight(
            {
                "flight_id": "ARR3",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )

        # Occupy RWY-09L with ARR1
        _, rwy1 = engine.process_next_landing(runway_id="RWY-09L")
        assert rwy1.runway_id == "RWY-09L"

        # Assigning ARR2 to occupied RWY-09L must fail
        with pytest.raises(ValueError, match="occupied"):
            engine.assign_runway("ARR2", runway_id="RWY-09L")

        # Closing an occupied runway must fail
        with pytest.raises(ValueError, match="occupied"):
            engine.toggle_runway_close("RWY-09L")

        # Close all remaining available runways (RWY-09R, RWY-27L, RWY-27R)
        for rid in ("RWY-09R", "RWY-27L", "RWY-27R"):
            closed_rwy = engine.toggle_runway_close(rid)
            assert closed_rwy.status == RUNWAY_CLOSED

        # Now no runways are available -> processing ARR3 must fail
        with pytest.raises(ValueError, match="No available runway"):
            engine.process_next_landing()

        # Reopen RWY-27R -> ARR2 (preserved in queue after failed assign_runway) lands first!
        reopened = engine.toggle_runway_close("RWY-27R")
        assert reopened.status == RUNWAY_AVAILABLE
        ac2, rwy2 = engine.process_next_landing()
        assert ac2.flight_id == "ARR2"
        assert rwy2.runway_id == "RWY-27R"

    def test_terminal_capacity_blocks_complete_and_manual_release(
        self, engine: SimulationEngine
    ) -> None:
        _clear_queues_and_runways(engine)

        # Fill terminal to TERMINAL_CAPACITY (8/8)
        for i in range(1, TERMINAL_CAPACITY + 1):
            engine.register_flight(
                {
                    "flight_id": f"TERM{i}",
                    "airline": "TestAir",
                    "aircraft_type": "A320",
                    "direction": DIRECTION_DEPARTURE,
                    "status": STATUS_LANDED_AT_STAND,
                    "position": f"STAND-{i}",
                }
            )

        # Land a 9th flight onto RWY-09L
        engine.register_flight(
            {
                "flight_id": "OVER9",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.process_next_landing(runway_id="RWY-09L")

        # Both complete_operation and manual release_runway must be blocked
        with pytest.raises(ValueError, match="Terminal full"):
            engine.complete_operation("OVER9")
        with pytest.raises(ValueError, match="Terminal full"):
            engine.release_runway("RWY-09L")

    def test_cyclic_flight_scheduling_and_undo(self, engine: SimulationEngine) -> None:
        _clear_queues_and_runways(engine)

        # 1. Arrival lands -> turnaround -> Departure
        engine.register_flight(
            {
                "flight_id": "CYC101",
                "airline": "CycleAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.process_next_landing(runway_id="RWY-09L")
        landed = engine.complete_operation("CYC101")
        assert landed.status == STATUS_LANDED_AT_STAND
        assert landed.direction == DIRECTION_ARRIVAL
        assert landed.ready_at_sec is not None

        # Manual step (+1800s) exceeds 30s turnaround -> transitions to Departure
        engine.step(auto=False)
        turned = engine.flight_manager.get_flight("CYC101")
        assert turned.status == STATUS_LANDED_AT_STAND
        assert turned.direction == DIRECTION_DEPARTURE

        # 2. Enqueue departure, take off, depart, then advance past return delay
        engine.enqueue_departure("CYC101")
        engine.process_next_departure(runway_id="RWY-27L")
        departed = engine.complete_operation("CYC101")
        assert departed.status == STATUS_DEPARTED
        assert departed.ready_at_sec is not None

        # Advance sim_seconds to just before ready_at_sec, then step()
        engine.sim_seconds = departed.ready_at_sec
        engine.step(auto=False)
        returned = engine.flight_manager.get_flight("CYC101")
        assert returned.status == STATUS_SCHEDULED
        assert returned.direction == DIRECTION_ARRIVAL

        # 3. Undo reverts the step back to Departed
        engine.undo()
        reverted = engine.flight_manager.get_flight("CYC101")
        assert reverted.status == STATUS_DEPARTED

    def test_save_and_load_state(self, engine: SimulationEngine, tmp_path) -> None:
        save_file = str(tmp_path / "state_save.json")

        with pytest.raises(ValueError, match="No saved state file"):
            engine.load_state(save_file)

        engine.step(auto=False)
        saved_tick = engine.tick
        engine.save_state(save_file)

        engine.step(auto=False)
        assert engine.tick == saved_tick + 1

        loaded = engine.load_state(save_file)
        assert loaded["simulation"]["tick"] == saved_tick


# ---------------------------------------------------------------------------
# Flask API & Error Handling Tests
# ---------------------------------------------------------------------------


class TestFlaskAPI:
    def test_dashboard_and_initial_state(self, client) -> None:
        resp_html = client.get("/")
        assert resp_html.status_code == 200
        assert b"SKYSAFE" in resp_html.data

        resp_state = client.get("/api/state")
        assert resp_state.status_code == 200
        data = resp_state.get_json()
        assert data["airport"]["code"] == "KSKY"
        assert len(data["runways"]) == 4
        assert len(data["flights"]) >= 8
        assert "dsa_viz" in data
        assert "bfs_sample" in data["dsa_viz"]["airport_graph"]
        assert "reachable_count" in data["dsa_viz"]["airport_graph"]

    def test_api_lifecycle_search_save_load_and_undo(self, client) -> None:
        # Register new arrival
        reg_resp = client.post(
            "/api/flights/register",
            json={
                "flight_id": "API777",
                "airline": "ApiAir",
                "aircraft_type": "A321",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
            },
        )
        assert reg_resp.status_code == 201
        assert reg_resp.get_json()["flight"]["flight_id"] == "API777"

        # Search via HashMap prefix
        search_resp = client.get("/api/flights/search?q=api")
        assert search_resp.status_code == 200
        search_data = search_resp.get_json()
        assert search_data["count"] == 1
        assert search_data["results"][0]["flight_id"] == "API777"

        # Request landing & declare emergency
        assert client.post("/api/flights/API777/request_landing").status_code == 200
        emerg_resp = client.post(
            "/api/flights/API777/emergency",
            json={"category": EMERGENCY_MEDICAL},
        )
        assert emerg_resp.status_code == 200
        assert emerg_resp.get_json()["flight"]["priority"] == PRIORITY_EMERGENCY

        # Advance API777 from INBOUND_APPROACH into HOLDING
        for _ in range(25):
            st = client.get("/api/state").get_json()
            f_api = next(f for f in st["flights"] if f["flight_id"] == "API777")
            if f_api["movement_phase"] == "HOLDING":
                break
            client.post("/api/sim/step", json={"auto": True, "dt": 1.0})

        # Process next landing -> API777 (priority 1)
        proc_resp = client.post("/api/landing/process_next", json={})
        assert proc_resp.status_code == 200
        proc_data = proc_resp.get_json()
        assert proc_data["flight"]["flight_id"] == "API777"
        runway_id = proc_data["runway"]["runway_id"]

        # Release runway completes the operation
        rel_resp = client.post(f"/api/runways/{runway_id}/release")
        assert rel_resp.status_code == 200
        assert rel_resp.get_json()["runway"]["status"] == RUNWAY_AVAILABLE

        # Save, undo, and load via API
        assert client.post("/api/sim/save").status_code == 200
        assert client.post("/api/sim/undo").status_code == 200
        load_resp = client.post("/api/sim/load")
        assert load_resp.status_code == 200
        assert load_resp.get_json()["airport"]["code"] == "KSKY"

        # Delete flight
        del_resp = client.delete("/api/flights/API777")
        assert del_resp.status_code == 200
        assert del_resp.get_json()["removed"]["flight_id"] == "API777"

    def test_sim_controls(self, client) -> None:
        assert client.post("/api/sim/start").get_json()["simulation"]["running"] is True
        step_data = client.post("/api/sim/step").get_json()
        assert step_data["simulation"]["tick"] == 1
        assert client.post("/api/sim/pause").get_json()["simulation"]["running"] is False
        reset_data = client.post("/api/sim/reset").get_json()
        assert reset_data["simulation"]["tick"] == 0
        assert reset_data["simulation"]["running"] is False

    def test_invalid_operations_return_400_and_404(self, client) -> None:
        # 404 on unknown flight / runway
        assert client.get("/api/flights/search?q=ZZZ999").get_json()["count"] == 0
        assert client.post("/api/flights/NOPE999/request_landing").status_code == 404
        assert client.delete("/api/flights/NOPE999").status_code == 404
        assert client.post("/api/runways/RWY-NONE/toggle_close").status_code == 404

        # 400 on duplicate registration
        dup_payload = {
            "flight_id": "DUP101",
            "airline": "DupAir",
            "aircraft_type": "A320",
            "direction": DIRECTION_ARRIVAL,
            "status": STATUS_SCHEDULED,
        }
        assert client.post("/api/flights/register", json=dup_payload).status_code == 201
        assert client.post("/api/flights/register", json=dup_payload).status_code == 400

        # 400 on wrong direction queue operation (Arrival -> enqueue_departure)
        assert client.post("/api/flights/DUP101/enqueue_departure").status_code == 400

        # 400 on queue bypass (Scheduled arrival -> assign_runway)
        assert client.post("/api/flights/DUP101/assign_runway", json={"runway_id": "RWY-09L"}).status_code == 400

        # 400 on completing an operation for a Scheduled flight
        assert client.post("/api/flights/DUP101/complete_operation").status_code == 400

        # Drain landing queue and verify empty queue returns 400
        while client.post("/api/landing/process_next", json={}).status_code == 200:
            for rid in RUNWAY_IDS:
                client.post(f"/api/runways/{rid}/release")
        assert client.post("/api/landing/process_next", json={}).status_code == 400

    def test_auto_simulation_lifecycle_and_spawning(self, client) -> None:
        engine = client.application.config["SIM_ENGINE"]
        engine.set_settings(event_frequency="off", auto_spawn_enabled=True)
        engine.start_auto()
        assert engine.auto_mode is True
        assert engine.running is True

        initial_total = engine.flight_manager.registry.size()
        for _ in range(30):
            state = engine.step(auto=True, dt=1.5)

        assert engine.flight_manager.registry.size() > initial_total
        assert state["stats"]["completed_landings"] >= 1
        assert state["stats"]["completed_departures"] >= 1

    def test_medical_fuel_technical_alerts_and_controller_decisions(self, client) -> None:
        engine = client.application.config["SIM_ENGINE"]
        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.start_auto()

        engine.register_flight(
            {
                "flight_id": "MED100",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.register_flight(
            {
                "flight_id": "NORM200",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.register_flight(
            {
                "flight_id": "TECH300",
                "airline": "TestAir",
                "aircraft_type": "B737",
                "direction": DIRECTION_DEPARTURE,
                "status": STATUS_WAITING_DEPARTURE,
            }
        )

        engine.trigger_event("MED100", "medical")
        assert engine.flight_manager.get_flight("MED100").held_by_controller is True
        engine.trigger_event("TECH300", "technical", category="Engine Fault", severity="HIGH")
        assert engine.flight_manager.get_flight("TECH300").held_by_controller is True

        # Unrelated NORM200 progresses to Landing while held aircraft stay held
        engine.step(auto=True)
        assert engine.flight_manager.get_flight("MED100").status == STATUS_WAITING_LANDING
        assert engine.flight_manager.get_flight("TECH300").status == STATUS_WAITING_DEPARTURE
        assert engine.flight_manager.get_flight("NORM200").status == STATUS_LANDING

        # Controller decisions resume affected flights
        engine.resolve_alert("MED100", "approve_priority_landing")
        engine.step(auto=True)
        assert engine.flight_manager.get_flight("MED100").status == STATUS_LANDING

        engine.resolve_alert("TECH300", "resolve_fault")
        engine.step(auto=True)
        assert engine.flight_manager.get_flight("TECH300").status == STATUS_TAKING_OFF

        # Fuel warning + Divert
        engine.register_flight(
            {
                "flight_id": "FUEL400",
                "airline": "TestAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
            }
        )
        engine.trigger_event("FUEL400", "fuel_warning")
        assert engine.flight_manager.get_flight("FUEL400").priority == PRIORITY_LOW_FUEL
        engine.resolve_alert("FUEL400", "divert")
        assert engine.flight_manager.get_flight("FUEL400").status == "Diverted"

    def test_auto_speed_and_alert_api_endpoints(self, client) -> None:
        assert client.post("/api/sim/auto").status_code == 200
        sp = client.post("/api/sim/speed", json={"multiplier": 5})
        assert sp.status_code == 200
        assert sp.get_json()["simulation"]["speed_multiplier"] == 5

        trig = client.post(
            "/api/events/trigger",
            json={"flight_id": "SK104", "event_type": "medical"},
        )
        assert trig.status_code == 200
        assert trig.get_json()["flight"]["alert_pending"] is True

        dec = client.post(
            "/api/emergencies/SK104/decide",
            json={"decision": "approve_priority_landing"},
        )
        assert dec.status_code == 200
        assert dec.get_json()["simulation"]["resolved_emergencies"] >= 1
        assert client.post("/api/sim/stop").get_json()["simulation"]["auto_mode"] is False


class TestContinuousMovementStateMachine:
    def test_complete_arrival_phase_progression(self, engine: SimulationEngine) -> None:
        from config import (
            PHASE_AT_STAND,
            PHASE_FINAL_APPROACH,
            PHASE_HOLDING,
            PHASE_INBOUND_APPROACH,
            PHASE_LANDING_ROLL,
            PHASE_OUTSIDE_RADAR,
            PHASE_RUNWAY_EXIT,
            PHASE_TAXI_TO_STAND,
        )

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.register_flight(
            {
                "flight_id": "ARR-FULL",
                "airline": "FlowAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
                "movement_phase": PHASE_OUTSIDE_RADAR,
            }
        )
        seen_phases: list[str] = [
            engine.flight_manager.get_flight("ARR-FULL").movement_phase
        ]
        engine.request_landing("ARR-FULL")
        seen_phases.append(engine.flight_manager.get_flight("ARR-FULL").movement_phase)

        engine.start_auto()
        for _ in range(150):
            engine.step(auto=True, dt=0.5)
            ph = engine.flight_manager.get_flight("ARR-FULL").movement_phase
            if ph != seen_phases[-1]:
                seen_phases.append(ph)
            if ph == PHASE_AT_STAND:
                break

        expected = [
            PHASE_OUTSIDE_RADAR,
            PHASE_INBOUND_APPROACH,
            PHASE_HOLDING,
            PHASE_FINAL_APPROACH,
            PHASE_LANDING_ROLL,
            PHASE_RUNWAY_EXIT,
            PHASE_TAXI_TO_STAND,
            PHASE_AT_STAND,
        ]
        assert seen_phases == expected

    def test_complete_departure_phase_progression_and_no_stale_taxi_coords(
        self, engine: SimulationEngine
    ) -> None:
        from config import (
            PHASE_AT_STAND,
            PHASE_CLIMB_OUT,
            PHASE_HOLDING_SHORT,
            PHASE_LINE_UP,
            PHASE_OUTSIDE_RADAR,
            PHASE_PUSHBACK,
            PHASE_QUEUED_FOR_DEPARTURE,
            PHASE_TAKEOFF_ROLL,
            PHASE_TAXI_TO_QUEUE,
            PHASE_TAXI_TO_RUNWAY,
        )

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.register_flight(
            {
                "flight_id": "DEP-FULL",
                "airline": "FlowAir",
                "aircraft_type": "B737",
                "direction": DIRECTION_DEPARTURE,
                "status": STATUS_LANDED_AT_STAND,
                "position": "STAND-2",
                "movement_phase": PHASE_AT_STAND,
                "taxi_coords": [[999, 999]],  # stale arrival taxi coords
            }
        )
        seen_phases: list[str] = [
            engine.flight_manager.get_flight("DEP-FULL").movement_phase
        ]
        engine.enqueue_departure("DEP-FULL")
        ac = engine.flight_manager.get_flight("DEP-FULL")
        assert ac.taxi_coords == []
        seen_phases.append(ac.movement_phase)

        engine.start_auto()
        for _ in range(200):
            engine.step(auto=True, dt=0.5)
            ph = engine.flight_manager.get_flight("DEP-FULL").movement_phase
            if ph != seen_phases[-1]:
                seen_phases.append(ph)
            if ph == PHASE_OUTSIDE_RADAR:
                break

        expected = [
            PHASE_AT_STAND,
            PHASE_PUSHBACK,
            PHASE_TAXI_TO_QUEUE,
            PHASE_QUEUED_FOR_DEPARTURE,
            PHASE_TAXI_TO_RUNWAY,
            PHASE_HOLDING_SHORT,
            PHASE_LINE_UP,
            PHASE_TAKEOFF_ROLL,
            PHASE_CLIMB_OUT,
            PHASE_OUTSIDE_RADAR,
        ]
        assert seen_phases == expected

    def test_unique_dep_queue_slots_match_fifo_order(
        self, engine: SimulationEngine
    ) -> None:
        from config import DEP_QUEUE_SLOTS, PHASE_QUEUED_FOR_DEPARTURE

        _clear_queues_and_runways(engine)
        for i in range(1, 5):
            engine.register_flight(
                {
                    "flight_id": f"QDEP{i}",
                    "airline": "QueueAir",
                    "aircraft_type": "A320",
                    "direction": DIRECTION_DEPARTURE,
                    "status": STATUS_WAITING_DEPARTURE,
                    "position": DEP_QUEUE_SLOTS[i - 1],
                    "movement_phase": PHASE_QUEUED_FOR_DEPARTURE,
                }
            )
        positions = [
            engine.flight_manager.get_flight(f"QDEP{i}").position
            for i in range(1, 5)
        ]
        assert len(set(positions)) == 4
        assert positions == DEP_QUEUE_SLOTS[:4]

    def test_speed_scaling_hold_resume_and_read_only_state_poll(
        self, engine: SimulationEngine
    ) -> None:
        import math

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.register_flight(
            {
                "flight_id": "SPD1",
                "airline": "SpeedAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
            }
        )
        engine.request_landing("SPD1")
        ac = engine.flight_manager.get_flight("SPD1")
        x0, y0 = ac.x, ac.y

        # 1x step
        engine.set_speed(1)
        engine.step(auto=True, dt=0.4)
        d1 = math.hypot(ac.x - x0, ac.y - y0)
        assert d1 > 0

        # Polling get_state() must NOT reset or mutate aircraft position/route
        rid_before = ac.route_id
        x_poll, y_poll = ac.x, ac.y
        s1 = engine.get_state()
        f_poll = next(f for f in s1["flights"] if f["flight_id"] == "SPD1")
        assert (f_poll["x"], f_poll["y"], f_poll["route_id"]) == (x_poll, y_poll, rid_before)

        # 5x speed scales distance by ~5x compared to 1x
        x1, y1 = ac.x, ac.y
        engine.set_speed(5)
        engine.step(auto=True, dt=0.4)
        d5 = math.hypot(ac.x - x1, ac.y - y1)
        assert d5 > d1 * 3.0

        # Hold freezes exact (x, y); resume continues from that exact (x, y)
        engine.hold_flight("SPD1")
        xh, yh = ac.x, ac.y
        engine.step(auto=True, dt=0.4)
        assert (ac.x, ac.y) == (xh, yh)

        engine.resume_flight("SPD1")
        assert (ac.x, ac.y) == (xh, yh)
        engine.step(auto=True, dt=0.4)
        assert (ac.x, ac.y) != (xh, yh)


class TestSection12FinalFixes:
    def test_departure_queue_overflow_more_than_6_and_fifo_shift(
        self, engine: SimulationEngine
    ) -> None:
        from config import DEP_QUEUE_SLOTS, PHASE_AT_STAND, PHASE_QUEUED_FOR_DEPARTURE

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)

        # Enqueue 9 departures (>6 slots, uses DEP-Q-1..8 and DEP-OVERFLOW-1)
        for i in range(1, 10):
            engine.register_flight(
                {
                    "flight_id": f"OVF{i}",
                    "airline": "OverflowAir",
                    "aircraft_type": "A320",
                    "direction": DIRECTION_DEPARTURE,
                    "status": STATUS_LANDED_AT_STAND,
                    "position": f"STAND-{((i - 1) % 8) + 1}",
                    "movement_phase": PHASE_AT_STAND,
                }
            )
            engine.enqueue_departure(f"OVF{i}")

        # Advance until all 9 settle in QUEUED_FOR_DEPARTURE
        for _ in range(80):
            engine.step(auto=True, dt=1.0)
            if all(
                engine.flight_manager.get_flight(f"OVF{i}").movement_phase
                == PHASE_QUEUED_FOR_DEPARTURE
                for i in range(1, 10)
            ):
                break

        slots = [
            engine.flight_manager.get_flight(f"OVF{i}").position
            for i in range(1, 10)
        ]
        assert len(set(slots)) == 9
        assert slots == DEP_QUEUE_SLOTS[:9]

        engine.process_next_departure(runway_id="RWY-09L")
        # Remaining OVF2..OVF9 shift forward to DEP-Q-1..DEP-Q-8
        shifted_slots = [
            engine.flight_manager.get_flight(f"OVF{i}").position
            for i in range(2, 10)
        ]
        assert shifted_slots == DEP_QUEUE_SLOTS[:8]

    def test_scheduled_arrival_enters_radar_at_scheduled_time(
        self, engine: SimulationEngine
    ) -> None:
        from config import PHASE_INBOUND_APPROACH, PHASE_OUTSIDE_RADAR

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)

        # Register a Scheduled arrival at 14:00 (current sim_seconds starts at 14:00:00)
        engine.register_flight(
            {
                "flight_id": "SCH1400",
                "airline": "SchedAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "scheduled_time": "14:00",
                "status": STATUS_SCHEDULED,
                "movement_phase": PHASE_OUTSIDE_RADAR,
            }
        )
        engine.step(auto=True, dt=0.4)
        ac = engine.flight_manager.get_flight("SCH1400")
        assert ac.status == STATUS_WAITING_LANDING
        assert ac.movement_phase == PHASE_INBOUND_APPROACH
        assert "SCH1400" in engine.landing_manager.pq

    def test_fuel_consumption_proportional_to_sim_time_and_single_fire_thresholds(
        self, engine: SimulationEngine
    ) -> None:
        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)

        engine.register_flight(
            {
                "flight_id": "FUELSIM",
                "airline": "FuelAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_SCHEDULED,
                "fuel_pct": 26,
            }
        )
        engine.request_landing("FUELSIM")
        ac = engine.flight_manager.get_flight("FUELSIM")
        f_start = ac.fuel_pct

        # Polling get_state() must NOT consume fuel
        engine.get_state()
        assert ac.fuel_pct == f_start

        # Step until fuel drops to/below 25% -> fuel_warned fires once
        for _ in range(300):
            engine.step(auto=True, dt=2.0)
            if ac.fuel_pct <= 25:
                break
        assert ac.fuel_pct < f_start
        assert ac.fuel_warned is True
        assert ac.priority == PRIORITY_LOW_FUEL

        # Step until fuel drops to/below 12% -> fuel_crit_warned fires once
        for _ in range(600):
            engine.step(auto=True, dt=2.0)
            if ac.fuel_pct <= 12:
                break
        assert ac.fuel_pct <= 12
        assert ac.priority == PRIORITY_EMERGENCY

    def test_bst_sync_granular_runway_states_undo_excludes_auto_step_and_pause_resume(
        self, engine: SimulationEngine
    ) -> None:
        from config import (
            PHASE_HOLDING,
            RUNWAY_AVAILABLE,
            RUNWAY_CLEARING,
            RUNWAY_LANDING_ROLL,
            RUNWAY_RESERVED,
        )

        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)

        engine.register_flight(
            {
                "flight_id": "SYNC1",
                "airline": "SyncAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "scheduled_time": "14:05",
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-NORTH",
                "movement_phase": PHASE_HOLDING,
            }
        )
        # BST matches FlightRegistry
        assert engine.schedule_bst.size() == engine.flight_manager.registry.size()
        assert engine.schedule_bst.search("14:05", "SYNC1")["status"] == STATUS_WAITING_LANDING

        # Auto-step must NOT push onto UndoStack
        undo_before = engine.undo_stack.size()
        engine.step(auto=True, dt=0.4)
        assert engine.undo_stack.size() == undo_before

        engine.start_auto()

        # Process landing -> runway becomes Reserved; BST syncs to Landing
        _, rwy = engine.process_next_landing(runway_id="RWY-09L")
        assert rwy.status == RUNWAY_RESERVED
        assert engine.schedule_bst.search("14:05", "SYNC1")["status"] == STATUS_LANDING

        # Observe Landing roll -> Clearing runway -> Available
        seen_rwy_states: list[str] = [rwy.status]
        for _ in range(100):
            engine.step(auto=True, dt=0.5)
            if rwy.status != seen_rwy_states[-1]:
                seen_rwy_states.append(rwy.status)
            if rwy.status == RUNWAY_AVAILABLE:
                break

        assert RUNWAY_RESERVED in seen_rwy_states
        assert RUNWAY_LANDING_ROLL in seen_rwy_states
        assert RUNWAY_CLEARING in seen_rwy_states
        assert seen_rwy_states[-1] == RUNWAY_AVAILABLE

        # Pause freezes exact position & resume continues from exact position
        ac = engine.flight_manager.get_flight("SYNC1")
        engine.pause()
        px, py, pwi, psp = ac.x, ac.y, ac.waypoint_index, ac.segment_progress
        engine.start_auto()
        assert (ac.x, ac.y, ac.waypoint_index, ac.segment_progress) == (px, py, pwi, psp)


class TestEnhancementRegressions:
    """Regression suite verifying all 18 SkySafe ATC enhancement requirements."""

    def test_architecture_8_stands_4_runways_and_no_double_stand(self) -> None:
        from config import PHASE_AT_STAND, PHASE_TAXI_TO_STAND, STAND_POSITIONS, TERMINAL_CAPACITY

        assert len(STAND_POSITIONS) == 8
        assert TERMINAL_CAPACITY == 8
        assert len(RUNWAY_IDS) == 4

        engine = SimulationEngine()
        _clear_queues_and_runways(engine)
        occupied = engine._occupied_stands()
        # Fill all 8 stands with 8 arrivals
        for idx, stand in enumerate(STAND_POSITIONS):
            fid = f"STND{idx}"
            if engine.flight_manager.registry.get_flight(fid) is None:
                engine.register_flight(
                    {
                        "flight_id": fid,
                        "airline": "StandAir",
                        "aircraft_type": "A320",
                        "direction": DIRECTION_ARRIVAL,
                        "status": STATUS_LANDED_AT_STAND,
                        "position": stand,
                        "movement_phase": PHASE_AT_STAND,
                    }
                )
        # Ensure _occupied_stands tracks all 8 unique stands and never exceeds 8
        assert engine._terminal_flight_count() <= 8
        # Verify no two aircraft share the same stand
        stand_holders: dict[str, list[str]] = {}
        for f in engine.flight_manager.list_all():
            if f.position in STAND_POSITIONS and f.movement_phase in (PHASE_AT_STAND, PHASE_TAXI_TO_STAND):
                stand_holders.setdefault(f.position, []).append(f.flight_id)
        for stand_id, holders in stand_holders.items():
            assert len(holders) == 1, f"Multiple aircraft at {stand_id}: {holders}"

    def test_dijkstra_from_queue_and_greedy_nearest_stand(self) -> None:
        from config import STAND_POSITIONS
        engine = SimulationEngine()
        path, dist = engine.airport_graph.dijkstra("DEP-Q-1", "HOLD-SHORT-27L")
        assert path[0] == "DEP-Q-1"
        assert path[-1] == "HOLD-SHORT-27L"
        assert dist > 0

        ov_path, ov_dist = engine.airport_graph.dijkstra("DEP-OVERFLOW-1", "HOLD-SHORT-09L")
        assert ov_path[0] == "DEP-OVERFLOW-1"
        assert ov_path[-1] == "HOLD-SHORT-09L"
        assert ov_dist > 0

        # Greedy nearest stand picks the available stand with minimum Dijkstra distance
        occupied = {"STAND-1", "STAND-2"}
        best, best_path, best_dist = engine.airport_graph.find_nearest_stand(
            "TWY-A-E", list(STAND_POSITIONS), occupied
        )
        assert best not in occupied
        assert best_path[0] == "TWY-A-E" and best_path[-1] == best
        for cand in STAND_POSITIONS:
            if cand not in occupied:
                _, d = engine.airport_graph.dijkstra("TWY-A-E", cand)
                assert best_dist <= d

    def test_emergency_speed_override_and_multi_emergency_restore(self) -> None:
        from config import EMERGENCY_TECHNICAL, PHASE_HOLDING
        engine = SimulationEngine()
        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.set_speed(5)
        assert engine.speed_multiplier == 5

        engine.register_flight(
            {
                "flight_id": "EMG1",
                "airline": "EmgAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-NORTH",
                "movement_phase": PHASE_HOLDING,
            }
        )
        engine.register_flight(
            {
                "flight_id": "EMG2",
                "airline": "EmgAir",
                "aircraft_type": "B737",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-SOUTH",
                "movement_phase": PHASE_HOLDING,
            }
        )

        engine.declare_emergency("EMG1", EMERGENCY_MEDICAL)
        assert engine.emergency_speed_override is True
        assert engine.saved_speed_multiplier == 5
        assert engine.speed_multiplier == 1

        # Second concurrent emergency must NOT overwrite saved 5x with 1x
        engine.declare_emergency("EMG2", EMERGENCY_TECHNICAL)
        assert engine.saved_speed_multiplier == 5
        assert engine.speed_multiplier == 1

        # Resolving only EMG1 keeps 1x active because EMG2 is still actionable
        engine.resolve_alert("EMG1", "DIVERT")
        assert engine.emergency_speed_override is True
        assert engine.speed_multiplier == 1

        # Resolving EMG2 restores 5x
        engine.resolve_alert("EMG2", "DIVERT")
        assert engine.emergency_speed_override is False
        assert engine.speed_multiplier == 5

        # Critical low fuel never freezes airborne aircraft
        engine.register_flight(
            {
                "flight_id": "FUEL99",
                "airline": "FuelAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-NORTH",
                "movement_phase": PHASE_HOLDING,
                "fuel_pct": 12,
            }
        )
        ac_fuel = engine.trigger_event("FUEL99", "low_fuel")
        assert ac_fuel.held_by_controller is False

    def test_supervisor_logging_and_safe_task_cancellation(self, client) -> None:
        from config import PHASE_HOLDING, PHASE_QUEUED_FOR_DEPARTURE
        engine = client.application.config["SIM_ENGINE"]
        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)

        engine.register_flight(
            {
                "flight_id": "SUPD1",
                "airline": "SupAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_DEPARTURE,
                "status": STATUS_WAITING_DEPARTURE,
                "position": "DEP-Q-1",
                "movement_phase": PHASE_QUEUED_FOR_DEPARTURE,
            }
        )
        engine.enqueue_departure("SUPD1") if "SUPD1" not in engine.departure_manager.queue else None
        engine.process_next_departure(runway_id="RWY-27L")

        # Manual activity recorded
        assert any(a["source"] == "MANUAL" and a["flight_id"] == "SUPD1" for a in engine.supervisor_activities)
        active_tasks = [t for t in engine.supervisor_tasks if t["flight_id"] == "SUPD1" and t["status"] == "ACTIVE"]
        assert len(active_tasks) == 1
        task_id = active_tasks[0]["task_id"]

        # Cancel while taxiing safely defers back to FIFO queue & releases runway
        res = client.post(f"/api/supervisor/tasks/{task_id}/cancel")
        assert res.status_code == 200
        assert engine.runway_manager.get_runway("RWY-27L").is_available() is True
        assert "SUPD1" in engine.departure_manager.queue

        # Active runway ops cannot be cancelled
        engine.register_flight(
            {
                "flight_id": "SUPA1",
                "airline": "SupAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-NORTH",
                "movement_phase": PHASE_HOLDING,
            }
        )
        engine.assign_runway("SUPA1", runway_id="RWY-09L")
        arr_task = [t for t in engine.supervisor_tasks if t["flight_id"] == "SUPA1" and t["status"] == "ACTIVE"][0]
        fail_res = client.post(f"/api/supervisor/tasks/{arr_task['task_id']}/cancel")
        assert fail_res.status_code == 400

    def test_complete_landing_and_fifo_departure_cycles(self) -> None:
        from config import PHASE_HOLDING, PHASE_QUEUED_FOR_DEPARTURE, STAND_POSITIONS
        engine = SimulationEngine()
        _clear_queues_and_runways(engine)
        engine.set_settings(event_frequency="off", auto_spawn_enabled=False)
        engine.start_auto()

        # 1. Landing-to-parking cycle
        engine.register_flight(
            {
                "flight_id": "CYCA1",
                "airline": "CycleAir",
                "aircraft_type": "A320",
                "direction": DIRECTION_ARRIVAL,
                "status": STATUS_WAITING_LANDING,
                "position": "HOLD-NORTH",
                "movement_phase": PHASE_HOLDING,
            }
        )
        engine.assign_runway("CYCA1", runway_id="RWY-09L")
        for _ in range(120):
            engine.step(auto=True, dt=0.5)
            ac = engine.flight_manager.get_flight("CYCA1")
            if ac.status == STATUS_LANDED_AT_STAND:
                break
        assert engine.flight_manager.get_flight("CYCA1").status == STATUS_LANDED_AT_STAND
        assert engine.flight_manager.get_flight("CYCA1").position in STAND_POSITIONS

        # 2. Parking -> Pushback -> FIFO Queue -> Dijkstra -> Runway -> Takeoff cycle
        ac_dep = engine.flight_manager.get_flight("CYCA1")
        ac_dep.ready_at_sec = engine.sim_seconds  # trigger turnaround pushback
        saw_fifo_queue = False
        for _ in range(220):
            engine.step(auto=True, dt=0.5)
            if ac_dep.movement_phase == PHASE_QUEUED_FOR_DEPARTURE or ac_dep.flight_id in engine.departure_manager.queue:
                saw_fifo_queue = True
            if ac_dep.status == STATUS_DEPARTED:
                break
        assert saw_fifo_queue is True
        assert ac_dep.status == STATUS_DEPARTED

    def test_dsa_demo_endpoints_and_save_load(self, client, tmp_path) -> None:
        engine = client.application.config["SIM_ENGINE"]
        live_q_before = engine.departure_manager.queue.to_list()

        # Sync + Queue + PQ + HashMap + Graph + BST + Stack demos
        assert client.post("/api/dsa/demo", json={"op": "sync"}).status_code == 200
        q_res = client.post("/api/dsa/demo", json={"dsa": "queue", "op": "enqueue", "flight_id": "DEMOQ1"})
        assert q_res.status_code == 200
        assert "DEMOQ1" in q_res.get_json()["after"]["items"]
        # Live simulation queue untouched!
        assert engine.departure_manager.queue.to_list() == live_q_before

        pq_res = client.post("/api/dsa/demo", json={"dsa": "pq", "op": "push", "flight_id": "DEMOPQ", "priority": 1})
        assert pq_res.status_code == 200

        hm_ins = client.post("/api/dsa/demo", json={"dsa": "hashmap", "op": "insert", "flight_id": "DEMOHM"})
        assert hm_ins.status_code == 200
        hm_get = client.post("/api/dsa/demo", json={"dsa": "hashmap", "op": "search", "flight_id": "DEMOHM"})
        assert hm_get.get_json()["trace"]["found"] is True

        g_res = client.post("/api/dsa/demo", json={"dsa": "graph", "op": "dijkstra", "start": "DEP-Q-1", "target": "HOLD-SHORT-27L"})
        assert g_res.status_code == 200
        assert len(g_res.get_json()["trace"]["steps"]) >= 1
        assert client.post("/api/dsa/demo", json={"dsa": "graph", "op": "bfs", "start": "DEP-Q-1", "target": "HOLD-SHORT-27L"}).status_code == 200
        assert client.post("/api/dsa/demo", json={"dsa": "graph", "op": "dfs", "start": "DEP-Q-1", "target": "HOLD-SHORT-27L"}).status_code == 200

        bst_res = client.post("/api/dsa/demo", json={"dsa": "bst", "op": "search", "scheduled_time": "14:00", "flight_id": "SK101"})
        assert bst_res.status_code == 200
        stk_res = client.post("/api/dsa/demo", json={"dsa": "stack", "op": "push", "action": "DemoOp"})
        assert stk_res.status_code == 200

        # Save & Load preserve airport state + speed override
        engine.set_speed(2)
        assert client.post("/api/sim/save").status_code == 200
        engine.set_speed(1)
        assert client.post("/api/sim/load").status_code == 200
        assert engine.speed_multiplier == 2
        assert len(engine.runway_manager.list_runways()) == 4
