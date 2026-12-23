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
