"""Simulation engine coordinating continuous movement, runways, queues, clock, and logs."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Optional

from config import (
    AIRPORT_CODE,
    AIRPORT_NAME,
    CLIMB_OUT_ROUTES,
    DEP_QUEUE_SLOTS,
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
    EMERGENCY_DEADLINE_TICKS,
    INBOUND_CORRIDORS,
    PHASE_AT_STAND,
    PHASE_CLIMB_OUT,
    PHASE_FINAL_APPROACH,
    PHASE_HOLDING,
    PHASE_HOLDING_SHORT,
    PHASE_INBOUND_APPROACH,
    PHASE_LANDING_ROLL,
    PHASE_LINE_UP,
    PHASE_OUTSIDE_RADAR,
    PHASE_PUSHBACK,
    PHASE_QUEUED_FOR_DEPARTURE,
    PHASE_RUNWAY_EXIT,
    PHASE_TAKEOFF_ROLL,
    PHASE_TAXI_TO_QUEUE,
    PHASE_TAXI_TO_RUNWAY,
    PHASE_TAXI_TO_STAND,
    POSITIONS,
    PRIORITY_EMERGENCY,
    PRIORITY_LOW_FUEL,
    PRIORITY_NORMAL,
    RUNWAY_AVAILABLE,
    RUNWAY_CLEARING,
    RUNWAY_CLOSED,
    RUNWAY_EXIT_NODE,
    RUNWAY_HEADINGS,
    RUNWAY_HOLD_SHORT,
    RUNWAY_HOLDING_SHORT,
    RUNWAY_LANDING_ROLL,
    RUNWAY_LINE_UP,
    RUNWAY_OCCUPIED,
    RUNWAY_PHYSICALLY_OCCUPIED_STATUSES,
    RUNWAY_RESERVED,
    RUNWAY_RESERVED_STATUSES,
    RUNWAY_TAKEOFF_ROLL,
    RUNWAY_TAXIING,
    STAND_POSITIONS,
    STATUS_CRASHED,
    STATUS_DEPARTED,
    STATUS_DIVERTED,
    STATUS_LANDED_AT_STAND,
    STATUS_LANDING,
    STATUS_SCHEDULED,
    STATUS_TAKING_OFF,
    STATUS_WAITING_DEPARTURE,
    STATUS_WAITING_LANDING,
    TECHNICAL_FAULTS,
    TERMINAL_CAPACITY,
    get_departure_slot_coords,
    get_final_approach_route,
)
from dsa.bst_ds import ScheduleBST
from dsa.graph_ds import AirportGraph
from dsa.stack_ds import UndoStack
from models.aircraft import Aircraft
from models.runway import Runway
from services.departure_manager import DepartureManager
from services.flight_manager import FlightManager
from services.landing_manager import LandingManager
from services.runway_manager import RunwayManager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_AIRPORT_PATH = os.path.join(BASE_DIR, "data", "airport.json")
DEFAULT_FLIGHTS_PATH = os.path.join(BASE_DIR, "data", "flights.json")
DEFAULT_SAVE_PATH = os.path.join(BASE_DIR, "data", "state_save.json")

_RETURN_DELAYS_SEC: tuple[int, ...] = (120, 180, 240, 300, 360, 420)

_TAXI_PHASES = frozenset(
    {PHASE_TAXI_TO_STAND, PHASE_TAXI_TO_QUEUE, PHASE_TAXI_TO_RUNWAY}
)

_PARKED_OR_OFF_PHASES = frozenset(
    {PHASE_OUTSIDE_RADAR, PHASE_AT_STAND, PHASE_QUEUED_FOR_DEPARTURE}
)

MAX_MOVING_FLIGHTS: int = 8


def _calc_heading(p1: list[float] | tuple[float, float], p2: list[float] | tuple[float, float]) -> float:
    """Return aviation heading in degrees (0=North, 90=East, 180=South, 270=West)."""
    dx = float(p2[0]) - float(p1[0])
    dy = float(p2[1]) - float(p1[1])
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return 90.0
    return (math.degrees(math.atan2(dx, -dy)) + 360.0) % 360.0


class SimulationEngine:
    """Central coordinator for SKYSAFE ATC state, continuous motion, clock, and operations."""

    def __init__(
        self,
        airport_path: str = DEFAULT_AIRPORT_PATH,
        flights_path: str = DEFAULT_FLIGHTS_PATH,
    ) -> None:
        self.airport_path = airport_path
        self.flights_path = flights_path

        self.flight_manager = FlightManager()
        self.runway_manager = RunwayManager()
        self.landing_manager = LandingManager(
            self.flight_manager, self.runway_manager
        )
        self.departure_manager = DepartureManager(
            self.flight_manager, self.runway_manager
        )

        self.airport_data: dict[str, Any] = {}
        self.tick: int = 0
        self.sim_seconds: int = 14 * 3600
        self.display_seconds: int = 14 * 3600
        self.running: bool = False
        self.auto_mode: bool = False
        self.speed_multiplier: int = 1
        self.event_frequency: str = "NORMAL"
        self.auto_spawn_enabled: bool = True
        self.completed_landings: int = 0
        self.completed_departures: int = 0
        self.crashed_count: int = 0
        self.resolved_emergencies: int = 0
        self.score: int = 0
        self.game_over: bool = False
        self.event_log: list[dict[str, Any]] = []
        self._event_seq: int = 0
        self.undo_stack = UndoStack(max_size=25)
        self.airport_graph = AirportGraph(POSITIONS)
        self.schedule_bst = ScheduleBST()
        self.last_taxi_route: Optional[dict[str, Any]] = None
        self._fuel_accum: dict[str, float] = {}
        self._fuel_crit_warned: set[str] = set()
        self.emergency_speed_override: bool = False
        self.saved_speed_multiplier: Optional[int] = None
        self.supervisor_activities: list[dict[str, Any]] = []
        self._supervisor_seq: int = 0
        self.supervisor_tasks: list[dict[str, Any]] = []
        self._supervisor_task_seq: int = 0
        self._holding_short_ticks: dict[str, int] = {}
        self._rwy_exit_hold_ticks: dict[str, int] = {}

        self.reset()

    @property
    def time_str(self) -> str:
        """Return formatted display clock string (HH:MM:SS) synchronized with realistic ATC timeline."""
        total_seconds = self.display_seconds
        hours = (total_seconds // 3600) % 24
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def _log_event(
        self,
        event_type: str,
        message: str,
        flight_id: Optional[str] = None,
    ) -> None:
        """Append a chronological event entry to the simulation event log."""
        self._event_seq += 1
        self.event_log.append(
            {
                "seq": self._event_seq,
                "tick": self.tick,
                "timestamp": self.time_str,
                "type": event_type,
                "message": message,
                "flight_id": flight_id,
            }
        )
        if len(self.event_log) > 200:
            self.event_log = self.event_log[-200:]

    def _set_route(
        self,
        ac: Aircraft,
        phase: str,
        waypoints: list[tuple[int | float, int | float]] | list[list[float]],
        speed_px_per_sec: float,
    ) -> None:
        """Assign a continuous waypoint route without teleporting the aircraft."""
        wps = [[float(p[0]), float(p[1])] for p in waypoints]
        if (
            wps
            and ac.movement_phase != PHASE_OUTSIDE_RADAR
            and (abs(ac.x) > 1e-3 or abs(ac.y) > 1e-3)
            and math.hypot(wps[0][0] - ac.x, wps[0][1] - ac.y) > 1.0
        ):
            wps.insert(0, [float(ac.x), float(ac.y)])

        if len(wps) == 1:
            wps = [wps[0], list(wps[0])]

        ac.movement_phase = phase
        ac.route_waypoints = wps
        ac.waypoint_index = 0
        ac.segment_progress = 0.0
        ac.speed_px_per_sec = float(speed_px_per_sec)
        ac.route_id += 1
        ac.taxi_coords = wps if phase in _TAXI_PHASES else None
        if len(wps) >= 2:
            ac.heading = _calc_heading(wps[0], wps[1])

    def _stop_motion(self, ac: Aircraft, phase: str) -> None:
        """Stop an aircraft at its current coordinates in a stationary phase."""
        ac.movement_phase = phase
        ac.route_waypoints = []
        ac.waypoint_index = 0
        ac.segment_progress = 0.0
        ac.speed_px_per_sec = 0.0
        ac.taxi_coords = []

    def _record_supervisor_activity(
        self,
        source: str,
        flight_id: Optional[str],
        action: str,
        reason: str,
        outcome: str,
    ) -> None:
        """Record an automatic or manual supervisor decision for the unified activity feed."""
        self._supervisor_seq += 1
        self.supervisor_activities.append(
            {
                "seq": self._supervisor_seq,
                "tick": self.tick,
                "timestamp": self.time_str,
                "source": source.upper(),
                "flight_id": flight_id,
                "action": action,
                "reason": reason,
                "outcome": outcome,
            }
        )
        if len(self.supervisor_activities) > 120:
            self.supervisor_activities = self.supervisor_activities[-120:]

    def _add_supervisor_task(
        self,
        task_type: str,
        flight_id: str,
        target: Optional[str],
        reason: str,
        status: str = "ACTIVE",
    ) -> dict[str, Any]:
        """Track a supervisor task so it can be monitored or safely cancelled."""
        for t in self.supervisor_tasks:
            if t["flight_id"] == flight_id and t["status"] in ("ACTIVE", "PENDING"):
                t["task_type"] = task_type
                t["target"] = target
                t["reason"] = reason
                t["status"] = status
                return t
        self._supervisor_task_seq += 1
        task = {
            "task_id": f"TSK-{self._supervisor_task_seq:04d}",
            "task_type": task_type,
            "flight_id": flight_id,
            "target": target,
            "reason": reason,
            "status": status,
            "created_tick": self.tick,
            "created_time": self.time_str,
        }
        self.supervisor_tasks.append(task)
        if len(self.supervisor_tasks) > 80:
            self.supervisor_tasks = self.supervisor_tasks[-80:]
        return task

    def _complete_supervisor_tasks(self, flight_id: str, status: str = "COMPLETED") -> None:
        """Mark active supervisor tasks for a flight as completed."""
        for t in self.supervisor_tasks:
            if t["flight_id"] == flight_id and t["status"] in ("ACTIVE", "PENDING"):
                t["status"] = status

    def cancel_supervisor_task(self, task_id: str) -> dict[str, Any]:
        """Safely cancel a pending/active supervisor task without interrupting active runway ops."""
        target_task = None
        for t in self.supervisor_tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
        if target_task is None:
            raise KeyError(f"Supervisor task {task_id} not found.")
        if target_task["status"] not in ("ACTIVE", "PENDING"):
            raise ValueError(f"Task {task_id} is already {target_task['status']}.")

        ac = self.flight_manager.registry.get_flight(target_task["flight_id"])
        active_runway_phases = (
            PHASE_FINAL_APPROACH,
            PHASE_LANDING_ROLL,
            PHASE_RUNWAY_EXIT,
            PHASE_LINE_UP,
            PHASE_TAKEOFF_ROLL,
        )
        if ac is not None and ac.movement_phase in active_runway_phases:
            raise ValueError(
                f"Cannot cancel active runway operation for {ac.flight_id} ({ac.movement_phase})."
            )

        if ac is not None:
            if ac.movement_phase in (PHASE_TAXI_TO_RUNWAY, PHASE_HOLDING_SHORT):
                if ac.assigned_runway:
                    rwy = self.runway_manager.get_runway(ac.assigned_runway)
                    if rwy.assigned_flight_id == ac.flight_id:
                        rwy.release()
                    ac.assigned_runway = None
                self.departure_manager.remove_from_queue(ac.flight_id)
                slot_idx = self.departure_manager.queue.size()
                self.departure_manager.queue.enqueue(ac.flight_id)
                slot_node = (
                    DEP_QUEUE_SLOTS[slot_idx]
                    if slot_idx < len(DEP_QUEUE_SLOTS)
                    else f"DEP-OVERFLOW-{slot_idx - 7}"
                )
                sx, sy = get_departure_slot_coords(slot_idx)
                ac.status = STATUS_WAITING_DEPARTURE
                ac.position = slot_node
                ac.held_by_controller = False
                self._sync_bst(ac)
                self._set_route(
                    ac,
                    PHASE_TAXI_TO_QUEUE,
                    [[ac.x, ac.y], [float(sx), float(sy)]],
                    26.0,
                )
            elif ac.movement_phase == PHASE_HOLDING:
                ac.held_by_controller = True

        target_task["status"] = "CANCELLED"
        self._log_event(
            "SUPERVISOR",
            f"Cancelled supervisor task {task_id} for {target_task['flight_id']}.",
            flight_id=target_task["flight_id"],
        )
        self._record_supervisor_activity(
            "MANUAL",
            target_task["flight_id"],
            "CANCEL_TASK",
            f"Controller cancelled {task_id} ({target_task['task_type']})",
            "Safely deferred without corrupting queue/runway",
        )
        return self.get_state()

    def _is_actionable_emergency(self, ac: Aircraft) -> bool:
        """Return True while an emergency aircraft still requires active priority clearance."""
        return (
            ac.priority == PRIORITY_EMERGENCY
            and ac.status not in (STATUS_LANDED_AT_STAND, STATUS_DEPARTED, STATUS_CRASHED, STATUS_DIVERTED)
            and ac.movement_phase not in (
                PHASE_LANDING_ROLL,
                PHASE_RUNWAY_EXIT,
                PHASE_TAXI_TO_STAND,
                PHASE_AT_STAND,
            )
        )

    def _sync_emergency_speed_override(self) -> None:
        """Force 1x speed when an actionable emergency exists; restore only when all resolve."""
        has_actionable = any(
            self._is_actionable_emergency(f) for f in self.flight_manager.list_all()
        )
        if has_actionable and not self.emergency_speed_override:
            self.saved_speed_multiplier = self.speed_multiplier
            self.emergency_speed_override = True
            if self.speed_multiplier != 1:
                self.speed_multiplier = 1
            self._log_event(
                "EMERGENCY",
                f"EMERGENCY SPEED OVERRIDE: Simulation locked to 1x (saved {self.saved_speed_multiplier}x).",
            )
            self._record_supervisor_activity(
                "AUTO",
                None,
                "SPEED_OVERRIDE",
                "Actionable emergency active",
                f"1x (saved {self.saved_speed_multiplier}x)",
            )
        elif not has_actionable and self.emergency_speed_override:
            restored = self.saved_speed_multiplier if self.saved_speed_multiplier in (1, 2, 5) else 1
            self.speed_multiplier = restored
            self.emergency_speed_override = False
            self.saved_speed_multiplier = None
            self._log_event(
                "SYSTEM",
                f"Emergency speed override cleared; restored simulation speed to {restored}x.",
            )
            self._record_supervisor_activity(
                "AUTO",
                None,
                "SPEED_RESTORE",
                "All actionable emergencies resolved",
                f"Restored {restored}x",
            )

    def reset(self) -> dict[str, Any]:
        """Reset simulation state and reload airport and initial flight data."""
        self.tick = 0
        self.sim_seconds = 14 * 3600
        self.display_seconds = 14 * 3600
        self.running = False
        self.completed_landings = 0
        self.completed_departures = 0
        self.crashed_count = 0
        self.resolved_emergencies = 0
        self.score = 0
        self.game_over = False
        self.event_log.clear()
        self._event_seq = 0

        self.flight_manager.clear()
        self.landing_manager.clear()
        self.departure_manager.clear()
        self.undo_stack.clear()
        self.schedule_bst.clear()
        self.last_taxi_route = None
        self._fuel_accum.clear()
        self._fuel_crit_warned.clear()
        self.emergency_speed_override = False
        self.saved_speed_multiplier = None
        self.supervisor_activities.clear()
        self._supervisor_seq = 0
        self.supervisor_tasks.clear()
        self._supervisor_task_seq = 0
        self._holding_short_ticks.clear()
        self._rwy_exit_hold_ticks.clear()

        with open(self.airport_path, "r", encoding="utf-8") as f:
            self.airport_data = json.load(f)

        runways = [
            Runway(
                runway_id=r["runway_id"],
                name=r.get("name", r["runway_id"]),
                status=r.get("status", RUNWAY_AVAILABLE),
            )
            for r in self.airport_data.get("runways", [])
        ]
        self.runway_manager = RunwayManager(runways=runways)
        self.landing_manager.runway_manager = self.runway_manager
        self.departure_manager.runway_manager = self.runway_manager

        with open(self.flights_path, "r", encoding="utf-8") as f:
            flights_data = json.load(f)

        for item in flights_data:
            ac = self.flight_manager.register_flight(item)
            self.schedule_bst.insert(
                ac.scheduled_time,
                ac.flight_id,
                ac.airline,
                ac.direction,
                ac.status,
            )
            if ac.priority == PRIORITY_EMERGENCY and ac.emergency_deadline_tick is None:
                ac.emergency_deadline_tick = EMERGENCY_DEADLINE_TICKS
            if ac.status == STATUS_WAITING_LANDING:
                self.landing_manager.pq.push(
                    ac.flight_id,
                    ac.priority,
                    deadline_tick=ac.emergency_deadline_tick,
                )
            elif ac.status == STATUS_WAITING_DEPARTURE:
                self.departure_manager.queue.enqueue(ac.flight_id)

        self._log_event(
            "SYSTEM",
            f"Simulation initialized with {self.flight_manager.registry.size()} flights and {len(runways)} runways.",
        )
        return self.get_state()

    def start(self) -> dict[str, Any]:
        """Start the simulation clock in manual tower mode (without enabling Auto Simulation)."""
        if self.game_over:
            raise ValueError("Cannot start after crash. Reset simulation first.")
        self.auto_mode = False
        self.running = True
        self._log_event("SYSTEM", "Simulation started (manual timing mode).")
        return self.get_state()

    def start_auto(self) -> dict[str, Any]:
        """Start simulation in auto-ATC mode."""
        self.running = True
        self.auto_mode = True
        self._log_event("SYSTEM", "Auto-ATC simulation started.")
        return self.get_state()

    def pause(self) -> dict[str, Any]:
        """Pause the simulation clock."""
        self.running = False
        self._log_event("SYSTEM", "Simulation paused.")
        return self.get_state()

    def resume(self) -> dict[str, Any]:
        """Resume a paused simulation."""
        self.running = True
        self._log_event("SYSTEM", "Simulation resumed.")
        return self.get_state()

    def stop(self) -> dict[str, Any]:
        """Stop the simulation and disable auto mode."""
        self.running = False
        self.auto_mode = False
        if self.emergency_speed_override:
            self.speed_multiplier = self.saved_speed_multiplier or 1
            self.emergency_speed_override = False
            self.saved_speed_multiplier = None
        self._log_event("SYSTEM", "Simulation stopped.")
        return self.get_state()

    def set_settings(
        self,
        event_frequency: Optional[str] = None,
        auto_spawn_enabled: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Update simulation settings."""
        if event_frequency is not None:
            self.event_frequency = str(event_frequency).upper()
        if auto_spawn_enabled is not None:
            self.auto_spawn_enabled = bool(auto_spawn_enabled)
        return self.get_state()

    def trigger_event(
        self,
        flight_id: str,
        event_type: str,
        category: Optional[str] = None,
        severity: str = "CRITICAL",
    ) -> Aircraft:
        """Trigger an emergency/fault event on a flight and hold it if critical."""
        from config import (
            EMERGENCY_CATEGORIES,
            EMERGENCY_LOW_FUEL,
            EMERGENCY_MEDICAL,
            EMERGENCY_TECHNICAL,
            PRIORITY_LOW_FUEL,
        )

        etype = event_type.lower()
        cat_map = {
            "medical": EMERGENCY_MEDICAL,
            "technical": EMERGENCY_TECHNICAL,
            "low_fuel": EMERGENCY_LOW_FUEL,
            "fuel_warning": EMERGENCY_LOW_FUEL,
        }
        mapped_cat = cat_map.get(etype, EMERGENCY_MEDICAL)
        ac = self.flight_manager.get_flight(flight_id)
        if etype in ("fuel_warning", "low_fuel"):
            ac.priority = PRIORITY_LOW_FUEL
            ac.emergency_category = EMERGENCY_LOW_FUEL
            ac.fuel_warned = True
            ac.fuel_pct = min(ac.fuel_pct, 18)
            if ac.flight_id in self.landing_manager.pq:
                self.landing_manager.pq.update_priority(
                    ac.flight_id,
                    PRIORITY_LOW_FUEL,
                    deadline_tick=ac.emergency_deadline_tick,
                )
            self._log_event(
                "EMERGENCY",
                f"LOW FUEL: {ac.flight_id} fuel at {ac.fuel_pct}% (Priority 2).",
                flight_id=ac.flight_id,
            )
        elif ac.direction == DIRECTION_ARRIVAL:
            ac = self.declare_emergency(flight_id, mapped_cat)
        else:
            ac.priority = PRIORITY_EMERGENCY
            ac.emergency_category = mapped_cat
            self._log_event(
                "EMERGENCY",
                f"GROUND/TECH ALERT: {ac.flight_id} reported {category or mapped_cat}.",
                flight_id=ac.flight_id,
            )
        ac.alert_pending = True
        ac.fault_type = category if (category and category not in EMERGENCY_CATEGORIES) else (category or event_type)
        ac.fault_severity = severity
        if etype not in ("fuel_warning", "low_fuel"):
            ac.held_by_controller = True
        else:
            ac.held_by_controller = False
        self._sync_emergency_speed_override()
        self._record_supervisor_activity(
            "AUTO",
            ac.flight_id,
            "EMERGENCY_ALERT",
            f"{ac.emergency_category or event_type} ({severity})",
            "Escalated priority & alerted controller",
        )
        return ac

    def resolve_alert(self, flight_id: str, decision: str) -> dict[str, Any]:
        """Resolve a pending emergency alert and resume or divert aircraft."""
        from config import STATUS_DIVERTED

        ac = self.flight_manager.get_flight(flight_id)
        ac.alert_pending = False
        ac.held_by_controller = False
        self.resolved_emergencies += 1
        dec = decision.strip().upper()
        if dec == "DIVERT":
            self.landing_manager.remove_from_queue(ac.flight_id)
            self.departure_manager.remove_from_queue(ac.flight_id)
            if ac.assigned_runway:
                rwy = self.runway_manager.get_runway(ac.assigned_runway)
                if rwy.assigned_flight_id == ac.flight_id:
                    rwy.release()
                ac.assigned_runway = None
            self._stop_motion(ac, PHASE_OUTSIDE_RADAR)
            ac.status = STATUS_DIVERTED
        elif dec == "ABORT_TAKEOFF":
            self.departure_manager.remove_from_queue(ac.flight_id)
            if ac.assigned_runway:
                rwy = self.runway_manager.get_runway(ac.assigned_runway)
                if rwy.assigned_flight_id == ac.flight_id:
                    rwy.release()
                ac.assigned_runway = None
            self._stop_motion(ac, PHASE_AT_STAND)
            ac.status = STATUS_LANDED_AT_STAND
        self._sync_bst(ac)
        self._complete_supervisor_tasks(ac.flight_id)
        self._sync_emergency_speed_override()
        self._log_event(
            "EMERGENCY",
            f"Controller decision for {ac.flight_id}: {decision}.",
            flight_id=ac.flight_id,
        )
        self._record_supervisor_activity(
            "MANUAL",
            ac.flight_id,
            "EMERGENCY_DECISION",
            f"Controller resolved alert ({decision})",
            f"Status: {ac.status}",
        )
        return self.get_state()

    def set_speed(self, multiplier: int) -> dict[str, Any]:
        """Set simulation speed multiplier (1, 2, or 5)."""
        if multiplier not in (1, 2, 5):
            raise ValueError("Speed multiplier must be 1, 2, or 5.")
        if self.emergency_speed_override and multiplier != 1:
            self.saved_speed_multiplier = multiplier
            self._log_event(
                "SYSTEM",
                f"Emergency speed override active (1x); {multiplier}x queued for restore.",
            )
            return self.get_state()
        self.speed_multiplier = multiplier
        self._log_event("SYSTEM", f"Simulation speed set to {multiplier}x.")
        return self.get_state()

    def _occupied_stands(self, exclude_flight_id: Optional[str] = None) -> set[str]:
        """Return the set of stand IDs currently occupied or claimed for parking."""
        return {
            f.position
            for f in self.flight_manager.list_all()
            if f.flight_id != exclude_flight_id
            and f.position in STAND_POSITIONS
            and f.status not in (STATUS_DEPARTED, STATUS_CRASHED, STATUS_DIVERTED)
            and f.movement_phase in (PHASE_AT_STAND, PHASE_TAXI_TO_STAND, PHASE_PUSHBACK)
        }

    def _terminal_flight_count(self) -> int:
        """Return count of stands currently occupied (strictly <= 8)."""
        return len(self._occupied_stands())

    def _ensure_terminal_capacity_for_landing(self, ac: Aircraft) -> None:
        """Raise ValueError if a landing flight cannot enter a full terminal."""
        if (
            ac.status == STATUS_LANDING
            and self._terminal_flight_count() >= TERMINAL_CAPACITY
        ):
            raise ValueError(
                f"Terminal full ({TERMINAL_CAPACITY}/{TERMINAL_CAPACITY} flights)! {ac.flight_id} must hold on {ac.assigned_runway} until a departure leaves."
            )

    def _create_snapshot(self) -> dict[str, Any]:
        """Capture a full copy of simulation state for the LIFO Undo Stack and JSON save."""
        return {
            "tick": self.tick,
            "sim_seconds": self.sim_seconds,
            "display_seconds": self.display_seconds,
            "speed_multiplier": self.speed_multiplier,
            "emergency_speed_override": self.emergency_speed_override,
            "saved_speed_multiplier": self.saved_speed_multiplier,
            "completed_landings": self.completed_landings,
            "completed_departures": self.completed_departures,
            "crashed_count": self.crashed_count,
            "resolved_emergencies": self.resolved_emergencies,
            "score": self.score,
            "game_over": self.game_over,
            "last_taxi_route": self.last_taxi_route,
            "event_seq": self._event_seq,
            "event_log": [dict(e) for e in self.event_log],
            "flights": [f.to_dict() for f in self.flight_manager.list_all()],
            "runways": [r.to_dict() for r in self.runway_manager.list_runways()],
            "landing_pq": self.landing_manager.pq.to_sorted_list(),
            "departure_q": self.departure_manager.queue.to_list(),
        }

    def _restore_snapshot(self, snapshot: dict[str, Any]) -> None:
        """Restore simulation state from a previously captured snapshot."""
        self.tick = snapshot["tick"]
        self.sim_seconds = snapshot.get("sim_seconds", 14 * 3600)
        self.display_seconds = snapshot.get("display_seconds", self.sim_seconds)
        self.speed_multiplier = int(snapshot.get("speed_multiplier", 1))
        self.emergency_speed_override = bool(snapshot.get("emergency_speed_override", False))
        self.saved_speed_multiplier = snapshot.get("saved_speed_multiplier")
        self.completed_landings = snapshot["completed_landings"]
        self.completed_departures = snapshot["completed_departures"]
        self.crashed_count = snapshot.get("crashed_count", 0)
        self.resolved_emergencies = snapshot.get("resolved_emergencies", 0)
        self.score = snapshot.get("score", 0)
        self.game_over = snapshot.get("game_over", False)
        self.last_taxi_route = snapshot.get("last_taxi_route")
        self._event_seq = snapshot["event_seq"]
        self.event_log = [dict(e) for e in snapshot["event_log"]]

        self.flight_manager.clear()
        self.schedule_bst.clear()
        for fdata in snapshot["flights"]:
            ac = Aircraft.from_dict(fdata)
            self.flight_manager.registry.add_flight(ac)
            self.schedule_bst.insert(
                ac.scheduled_time,
                ac.flight_id,
                ac.airline,
                ac.direction,
                ac.status,
            )

        runways = [Runway.from_dict(rdata) for rdata in snapshot["runways"]]
        self.runway_manager = RunwayManager(runways=runways)
        self.landing_manager.runway_manager = self.runway_manager
        self.departure_manager.runway_manager = self.runway_manager

        self.landing_manager.clear()
        for entry in snapshot["landing_pq"]:
            self.landing_manager.pq.push(
                entry["flight_id"],
                entry["priority"],
                deadline_tick=entry.get("deadline_tick"),
            )

        self.departure_manager.clear()
        for fid in snapshot["departure_q"]:
            self.departure_manager.queue.enqueue(fid)

    def undo(self) -> dict[str, Any]:
        """Pop the most recent snapshot from the LIFO Undo Stack and restore it."""
        entry = self.undo_stack.pop()
        if entry is None:
            raise ValueError("Nothing to undo: the Undo Stack is empty.")
        self._restore_snapshot(entry["snapshot"])
        self._log_event("SYSTEM", f"UNDO: Reverted '{entry['action']}'.")
        return self.get_state()

    def _sync_bst(self, ac: Aircraft, old_time: Optional[str] = None) -> None:
        """Synchronize an aircraft's record in ScheduleBST."""
        self.schedule_bst.update_record(
            old_time,
            ac.scheduled_time,
            ac.flight_id,
            ac.airline,
            ac.direction,
            ac.status,
        )

    @staticmethod
    def _parse_hhmm_to_seconds(hhmm: str) -> int:
        """Parse 'HH:MM' into seconds since midnight."""
        try:
            parts = hhmm.strip().split(":")
            return int(parts[0]) * 3600 + int(parts[1]) * 60
        except (ValueError, IndexError):
            return 0

    def _reposition_departure_queue(self) -> None:
        """Shift queued departure aircraft smoothly forward slot-by-slot along the FIFO taxiway."""
        for idx, fid in enumerate(self.departure_manager.queue.to_list()):
            ac = self.flight_manager.registry.get_flight(fid)
            if ac is None:
                continue
            target_slot = (
                DEP_QUEUE_SLOTS[idx]
                if idx < len(DEP_QUEUE_SLOTS)
                else f"DEP-OVERFLOW-{idx - 7}"
            )
            target_xy = get_departure_slot_coords(idx)
            if ac.position != target_slot and ac.movement_phase in (
                PHASE_QUEUED_FOR_DEPARTURE,
                PHASE_TAXI_TO_QUEUE,
            ):
                old_slot = ac.position
                ac.position = target_slot
                waypoints: list[tuple[float, float]] = [(ac.x, ac.y)]
                if old_slot != target_slot:
                    path, _ = self.airport_graph.dijkstra(old_slot, target_slot)
                    for node in path[1:-1]:
                        if node in POSITIONS:
                            waypoints.append(POSITIONS[node])
                waypoints.append((float(target_xy[0]), float(target_xy[1])))
                self._set_route(
                    ac,
                    PHASE_TAXI_TO_QUEUE,
                    waypoints,
                    14.0,
                )

    def _start_runway_exit_or_hold(self, ac: Aircraft) -> None:
        """Exit the runway if terminal has capacity, otherwise hold at runway exit."""
        rwy_id = ac.assigned_runway
        if not rwy_id:
            return
        if self._terminal_flight_count() >= TERMINAL_CAPACITY:
            self._stop_motion(ac, PHASE_RUNWAY_EXIT)
            self._log_event(
                "RUNWAY",
                f"Terminal full ({TERMINAL_CAPACITY}/{TERMINAL_CAPACITY})! {ac.flight_id} holding at {rwy_id} exit.",
                flight_id=ac.flight_id,
            )
            return

        end_node = f"{rwy_id}-END"
        exit_node = RUNWAY_EXIT_NODE.get(rwy_id, end_node)
        rwy = self.runway_manager.get_runway(rwy_id)
        rwy.set_operational_state(RUNWAY_CLEARING)
        if exit_node != end_node and exit_node in POSITIONS:
            self._set_route(
                ac,
                PHASE_RUNWAY_EXIT,
                [POSITIONS[end_node], POSITIONS[exit_node]],
                32.0,
            )
        else:
            self._begin_taxi_to_stand(ac, exit_node)

    def _begin_taxi_to_stand(self, ac: Aircraft, start_node: str) -> None:
        """Release the landing runway and start Dijkstra taxi to nearest free stand."""
        occupied_stands = self._occupied_stands(exclude_flight_id=ac.flight_id)
        if len(occupied_stands) >= TERMINAL_CAPACITY:
            self._stop_motion(ac, PHASE_RUNWAY_EXIT)
            return

        if ac.assigned_runway:
            rwy = self.runway_manager.get_runway(ac.assigned_runway)
            if rwy.assigned_flight_id == ac.flight_id:
                rwy.release()
                self._log_event(
                    "RUNWAY",
                    f"Runway {rwy.runway_id} cleared by {ac.flight_id}.",
                    flight_id=ac.flight_id,
                )
        ac.assigned_runway = None
        self._rwy_exit_hold_ticks.pop(ac.flight_id, None)

        stand, path, dist = self.airport_graph.find_nearest_stand(
            start_node, STAND_POSITIONS, occupied_stands
        )
        coords = [list(POSITIONS[n]) for n in path if n in POSITIONS]
        self.last_taxi_route = {
            "flight_id": ac.flight_id,
            "from": start_node,
            "to": stand,
            "path": path,
            "distance": dist,
            "coords": coords,
        }
        ac.position = stand
        self._set_route(ac, PHASE_TAXI_TO_STAND, coords, 26.0)

    def _begin_line_up(self, ac: Aircraft) -> None:
        """Transition a holding-short departure aircraft to line up on its runway."""
        rwy_id = ac.assigned_runway
        if not rwy_id:
            return
        self.runway_manager.get_runway(rwy_id).set_operational_state(RUNWAY_LINE_UP)
        hold_short_node = RUNWAY_HOLD_SHORT[rwy_id]
        start_node = f"{rwy_id}-START"
        self._set_route(
            ac,
            PHASE_LINE_UP,
            [POSITIONS[hold_short_node], POSITIONS[start_node]],
            20.0,
        )

    def _on_route_complete(self, ac: Aircraft) -> None:
        """Advance an aircraft to the next phase when its current waypoint route ends."""
        phase = ac.movement_phase

        if phase == PHASE_INBOUND_APPROACH:
            self._stop_motion(ac, PHASE_HOLDING)
            ac.heading = 270.0 if "SOUTH" in ac.position else 90.0
            self._log_event(
                "LANDING",
                f"{ac.flight_id} entered holding pattern at {ac.position}.",
                flight_id=ac.flight_id,
            )
            return

        if phase == PHASE_FINAL_APPROACH and ac.assigned_runway:
            rwy_id = ac.assigned_runway
            self.runway_manager.get_runway(rwy_id).set_operational_state(
                RUNWAY_LANDING_ROLL
            )
            ac.alert_pending = False
            ac.emergency_deadline_tick = None
            ac.position = f"{rwy_id}-MID"
            self._set_route(
                ac,
                PHASE_LANDING_ROLL,
                [POSITIONS[f"{rwy_id}-START"], POSITIONS[f"{rwy_id}-END"]],
                95.0,
            )
            self._sync_emergency_speed_override()
            return

        if phase == PHASE_LANDING_ROLL and ac.assigned_runway:
            ac.position = f"{ac.assigned_runway}-END"
            self._start_runway_exit_or_hold(ac)
            return

        if phase == PHASE_RUNWAY_EXIT:
            exit_node = RUNWAY_EXIT_NODE.get(
                ac.assigned_runway or "", "TWY-A-E"
            )
            self._begin_taxi_to_stand(ac, exit_node)
            return

        if phase == PHASE_TAXI_TO_STAND:
            self._finalize_runway_flight(ac)
            return

        if phase == PHASE_PUSHBACK:
            stand_num = ac.position.split("-")[-1] if "-" in ac.position else "1"
            twy_node = f"TWY-B-{stand_num}" if f"TWY-B-{stand_num}" in POSITIONS else "TWY-B-1"
            q_list = self.departure_manager.queue.to_list()
            if ac.flight_id in q_list:
                slot_idx = q_list.index(ac.flight_id)
            else:
                slot_idx = self.departure_manager.queue.size()
                self.departure_manager.queue.enqueue(ac.flight_id)
            if slot_idx < len(DEP_QUEUE_SLOTS):
                slot_node = DEP_QUEUE_SLOTS[slot_idx]
                path, _ = self.airport_graph.dijkstra(twy_node, slot_node)
                coords = [list(POSITIONS[n]) for n in path if n in POSITIONS]
            else:
                slot_node = f"DEP-OVERFLOW-{slot_idx - 7}"
                path, _ = self.airport_graph.dijkstra(twy_node, "DEP-OVERFLOW-4")
                coords = [list(POSITIONS[n]) for n in path if n in POSITIONS]
                ox, oy = get_departure_slot_coords(slot_idx)
                coords.append([float(ox), float(oy)])
            ac.status = STATUS_WAITING_DEPARTURE
            ac.position = slot_node
            self._sync_bst(ac)
            self._set_route(ac, PHASE_TAXI_TO_QUEUE, coords, 26.0)
            self._log_event(
                "DEPARTURE",
                f"{ac.flight_id} pushed back and taxiing to {slot_node}.",
                flight_id=ac.flight_id,
            )
            return

        if phase == PHASE_TAXI_TO_QUEUE:
            self._stop_motion(ac, PHASE_QUEUED_FOR_DEPARTURE)
            ac.heading = 90.0
            return

        if phase == PHASE_TAXI_TO_RUNWAY:
            if ac.assigned_runway:
                self.runway_manager.get_runway(
                    ac.assigned_runway
                ).set_operational_state(RUNWAY_HOLDING_SHORT)
            self._stop_motion(ac, PHASE_HOLDING_SHORT)
            return

        if phase == PHASE_LINE_UP and ac.assigned_runway:
            rwy_id = ac.assigned_runway
            self.runway_manager.get_runway(rwy_id).set_operational_state(RUNWAY_TAKEOFF_ROLL)
            ac.heading = RUNWAY_HEADINGS.get(rwy_id, 90.0)
            ac.position = f"{rwy_id}-START"
            self._set_route(
                ac,
                PHASE_TAKEOFF_ROLL,
                [POSITIONS[f"{rwy_id}-START"], POSITIONS[f"{rwy_id}-END"]],
                22.0,
            )
            return

        if phase == PHASE_TAKEOFF_ROLL and ac.assigned_runway:
            rwy_id = ac.assigned_runway
            rwy = self.runway_manager.get_runway(rwy_id)
            if rwy.assigned_flight_id == ac.flight_id:
                rwy.release()
                self._log_event(
                    "RUNWAY",
                    f"{ac.flight_id} airborne; runway {rwy_id} released.",
                    flight_id=ac.flight_id,
                )
            ac.assigned_runway = None
            ac.position = "AIRBORNE-OUT"
            self._set_route(
                ac,
                PHASE_CLIMB_OUT,
                CLIMB_OUT_ROUTES[rwy_id],
                95.0,
            )
            return

        if phase == PHASE_CLIMB_OUT:
            self._finalize_runway_flight(ac)
            return

    def _advance_aircraft_motion(self, ac: Aircraft, effective_dt: float) -> None:
        """Advance a single aircraft along its route_waypoints by effective_dt seconds."""
        if ac.held_by_controller:
            return

        if ac.movement_phase == PHASE_HOLDING_SHORT:
            wait = self._holding_short_ticks.get(ac.flight_id, 0) + 1
            if wait < 2:
                self._holding_short_ticks[ac.flight_id] = wait
                return
            self._holding_short_ticks.pop(ac.flight_id, None)
            self._begin_line_up(ac)
            return

        if (
            ac.movement_phase == PHASE_RUNWAY_EXIT
            and not ac.route_waypoints
            and ac.assigned_runway
        ):
            self._start_runway_exit_or_hold(ac)
            return

        if not ac.route_waypoints or ac.speed_px_per_sec <= 0.0:
            return

        distance_left = ac.speed_px_per_sec * effective_dt
        wps = ac.route_waypoints
        carry_phases = {
            PHASE_FINAL_APPROACH,
            PHASE_LANDING_ROLL,
            PHASE_RUNWAY_EXIT,
            PHASE_PUSHBACK,
            PHASE_LINE_UP,
            PHASE_TAKEOFF_ROLL,
        }

        while distance_left > 1e-6 and ac.waypoint_index < len(wps) - 1:
            p1 = wps[ac.waypoint_index]
            p2 = wps[ac.waypoint_index + 1]
            seg_len = math.hypot(p2[0] - p1[0], p2[1] - p1[1])

            if seg_len < 1e-6:
                ac.waypoint_index += 1
                ac.segment_progress = 0.0
                continue

            rem = seg_len * (1.0 - ac.segment_progress)
            if distance_left < rem:
                ac.segment_progress += distance_left / seg_len
                ac.x = p1[0] + (p2[0] - p1[0]) * ac.segment_progress
                ac.y = p1[1] + (p2[1] - p1[1]) * ac.segment_progress
                ac.heading = _calc_heading(p1, p2)

                if ac.movement_phase == PHASE_LANDING_ROLL:
                    ac.speed_px_per_sec = max(28.0, 95.0 - 67.0 * ac.segment_progress)
                elif ac.movement_phase == PHASE_TAKEOFF_ROLL:
                    ac.speed_px_per_sec = min(115.0, 22.0 + 93.0 * ac.segment_progress)
                distance_left = 0.0
            else:
                prev_phase = ac.movement_phase
                prev_speed = max(1.0, ac.speed_px_per_sec)
                distance_left -= rem
                ac.waypoint_index += 1
                ac.segment_progress = 0.0
                ac.x, ac.y = p2[0], p2[1]
                ac.heading = _calc_heading(p1, p2)

                if ac.waypoint_index >= len(wps) - 1:
                    self._on_route_complete(ac)
                    if (
                        prev_phase in carry_phases
                        and ac.route_waypoints
                        and ac.speed_px_per_sec > 0.0
                        and ac.movement_phase != prev_phase
                    ):
                        dt_rem = distance_left / prev_speed
                        distance_left = ac.speed_px_per_sec * dt_rem
                        wps = ac.route_waypoints
                        continue
                    break

    def _moving_flight_count(self) -> int:
        """Return count of flights currently in movement (hold, approach, runway, or taxi)."""
        return sum(
            1
            for f in self.flight_manager.list_all()
            if f.status not in (STATUS_DEPARTED, STATUS_CRASHED, STATUS_DIVERTED)
            and f.movement_phase not in _PARKED_OR_OFF_PHASES
        )

    def _auto_spawn_flight(self) -> None:
        """Spawn a new arrival or stand-originating departure while keeping traffic uniform."""
        if self._moving_flight_count() >= MAX_MOVING_FLIGHTS:
            return
        active_count = sum(
            1
            for f in self.flight_manager.list_all()
            if f.status not in (STATUS_DEPARTED, STATUS_CRASHED, STATUS_DIVERTED)
        )
        if active_count >= 16 or self.flight_manager.registry.size() >= 36:
            return
        idx = 100 + self.tick + self.flight_manager.registry.size()
        airlines = ("SkySafe Air", "AeroZenith", "NovaJet", "CloudPulse", "VeloAir")
        types = ("A320neo", "B737-800", "E195-E2", "B787-9", "A220-300")
        fid = f"AS{idx}"
        while self.flight_manager.registry.get_flight(fid) is not None:
            idx += 1
            fid = f"AS{idx}"

        free_stands = [s for s in STAND_POSITIONS if s not in self._occupied_stands()]
        is_arrival = (self.tick % 2 == 0) or not free_stands
        if is_arrival:
            corridor = "NORTH" if (idx % 2 == 0) else "SOUTH"
            hold_pos = "HOLD-NORTH" if corridor == "NORTH" else "HOLD-SOUTH"
            ac = self.flight_manager.register_flight(
                {
                    "flight_id": fid,
                    "airline": airlines[idx % len(airlines)],
                    "aircraft_type": types[idx % len(types)],
                    "direction": DIRECTION_ARRIVAL,
                    "status": STATUS_WAITING_LANDING,
                    "position": hold_pos,
                    "movement_phase": PHASE_INBOUND_APPROACH,
                }
            )
            wps = [[float(x), float(y)] for x, y in INBOUND_CORRIDORS[corridor]]
            ac.x, ac.y = wps[0][0], wps[0][1]
            self._set_route(ac, PHASE_INBOUND_APPROACH, wps, 55.0)
            self.landing_manager.pq.push(ac.flight_id, ac.priority)
        else:
            stand = free_stands[0]
            ac = self.flight_manager.register_flight(
                {
                    "flight_id": fid,
                    "airline": airlines[idx % len(airlines)],
                    "aircraft_type": types[idx % len(types)],
                    "direction": DIRECTION_DEPARTURE,
                    "status": STATUS_LANDED_AT_STAND,
                    "position": stand,
                    "movement_phase": PHASE_AT_STAND,
                    "ready_at_sec": self.sim_seconds + 150,
                    "heading": 0.0,
                }
            )
            sx, sy = POSITIONS[stand]
            ac.x, ac.y = float(sx), float(sy)
            ac.direction = DIRECTION_ARRIVAL  # triggers natural stand turnaround -> pushback -> FIFO queue

        self.schedule_bst.insert(
            ac.scheduled_time, ac.flight_id, ac.airline, ac.direction, ac.status
        )
        self._log_event(
            "INFO",
            f"Auto-spawned {ac.direction} flight {ac.flight_id}.",
            flight_id=ac.flight_id,
        )

    def _auto_process_operations(self) -> None:
        """Automatically clear non-held holding arrivals and queued departures onto free runways."""
        avail_count = sum(
            1 for r in self.runway_manager.list_runways() if r.is_available()
        )
        terminal_full = self._terminal_flight_count() >= TERMINAL_CAPACITY

        # Process highest-priority non-held holding arrival
        # Reserve at least 1 runway for departures when terminal stands (8/8) are full
        if avail_count > 0:
            for entry in self.landing_manager.pq.to_sorted_list():
                cand = self.flight_manager.registry.get_flight(entry["flight_id"])
                if (
                    cand is not None
                    and not cand.held_by_controller
                    and cand.movement_phase == PHASE_HOLDING
                ):
                    if terminal_full and cand.priority != PRIORITY_EMERGENCY and avail_count <= 1:
                        break
                    try:
                        _, rwy = self.assign_runway(cand.flight_id, _auto=True)
                        self._add_supervisor_task(
                            "LANDING",
                            cand.flight_id,
                            rwy.runway_id,
                            f"Priority {cand.priority} holding arrival",
                        )
                        self._record_supervisor_activity(
                            "AUTO",
                            cand.flight_id,
                            "AUTO_LAND",
                            f"Priority {cand.priority} cleared from {cand.position}",
                            f"Assigned {rwy.runway_id}",
                        )
                        avail_count -= 1
                    except ValueError:
                        pass
                    break

        # Process front non-held queued departure (strict FIFO order)
        if (
            self._moving_flight_count() < MAX_MOVING_FLIGHTS
            and self.runway_manager.get_available_runway() is not None
        ):
            front_fid = self.departure_manager.queue.peek()
            if front_fid is not None:
                cand = self.flight_manager.registry.get_flight(front_fid)
                if (
                    cand is not None
                    and not cand.held_by_controller
                    and cand.movement_phase == PHASE_QUEUED_FOR_DEPARTURE
                ):
                    try:
                        _, rwy = self.process_next_departure(_auto=True)
                        self._add_supervisor_task(
                            "DEPARTURE",
                            cand.flight_id,
                            rwy.runway_id,
                            "First eligible FIFO departure",
                        )
                        self._record_supervisor_activity(
                            "AUTO",
                            cand.flight_id,
                            "AUTO_DEPART",
                            "FIFO queue front cleared via Dijkstra",
                            f"Taxiing to {rwy.runway_id}",
                        )
                    except ValueError:
                        pass

    def _consume_fuel(self, dt_sim_sec: float) -> None:
        """Consume fuel proportionally to simulated time and fire 25%/12% thresholds once."""
        for ac in list(self.flight_manager.list_all()):
            if ac.direction != DIRECTION_ARRIVAL:
                continue
            if ac.movement_phase in (PHASE_INBOUND_APPROACH, PHASE_FINAL_APPROACH):
                rate = 0.025
            elif ac.movement_phase == PHASE_HOLDING:
                rate = 0.015
            else:
                continue

            acc = self._fuel_accum.get(ac.flight_id, 0.0) + rate * dt_sim_sec
            drop = int(acc)
            self._fuel_accum[ac.flight_id] = acc - drop
            if drop > 0:
                ac.fuel_pct = max(0, ac.fuel_pct - drop)

            if ac.fuel_pct <= 25 and not ac.fuel_warned:
                ac.fuel_warned = True
                if ac.priority > PRIORITY_LOW_FUEL:
                    ac.priority = PRIORITY_LOW_FUEL
                    ac.emergency_category = "Low Fuel"
                    if ac.flight_id in self.landing_manager.pq:
                        self.landing_manager.pq.update_priority(
                            ac.flight_id,
                            PRIORITY_LOW_FUEL,
                            deadline_tick=ac.emergency_deadline_tick,
                        )
                self._log_event(
                    "EMERGENCY",
                    f"FUEL WARNING (25%): {ac.flight_id} at {ac.fuel_pct}% fuel (Priority 2).",
                    flight_id=ac.flight_id,
                )

            if ac.fuel_pct <= 12 and ac.flight_id not in self._fuel_crit_warned:
                self._fuel_crit_warned.add(ac.flight_id)
                ac.alert_pending = True
                ac.fault_type = "fuel_critical"
                ac.fault_severity = "CRITICAL"
                self.declare_emergency(ac.flight_id, "Low Fuel")

    def _enter_scheduled_arrivals(self) -> None:
        """Move Scheduled arrivals into INBOUND_APPROACH when scheduled_time <= sim_seconds."""
        for ac in list(self.flight_manager.list_all()):
            if (
                ac.status == STATUS_SCHEDULED
                and ac.direction == DIRECTION_ARRIVAL
                and ac.movement_phase == PHASE_OUTSIDE_RADAR
            ):
                if self._moving_flight_count() >= MAX_MOVING_FLIGHTS:
                    break
                sched_sec = self._parse_hhmm_to_seconds(ac.scheduled_time)
                if self.sim_seconds >= sched_sec:
                    self.landing_manager.request_landing(ac.flight_id)
                    self._sync_bst(ac)
                    self._log_event(
                        "LANDING",
                        f"Scheduled arrival {ac.flight_id} entered radar ({ac.scheduled_time}).",
                        flight_id=ac.flight_id,
                    )

    def _maybe_trigger_random_event(self) -> None:
        """Trigger periodic medical/technical events based on event_frequency setting."""
        intervals = {"OFF": 0, "LOW": 25, "MEDIUM": 12, "HIGH": 6}
        interval = intervals.get(self.event_frequency.upper(), 0)
        if interval <= 0 or self.tick < interval or self.tick % interval != 0:
            return
        candidates = [
            ac
            for ac in self.flight_manager.list_all()
            if (
                ac.status in (STATUS_WAITING_LANDING, STATUS_WAITING_DEPARTURE)
                or ac.movement_phase
                in (
                    PHASE_INBOUND_APPROACH,
                    PHASE_HOLDING,
                    PHASE_FINAL_APPROACH,
                    PHASE_TAXI_TO_QUEUE,
                    PHASE_QUEUED_FOR_DEPARTURE,
                )
            )
            and not ac.alert_pending
            and ac.priority != PRIORITY_EMERGENCY
        ]
        if not candidates:
            return
        target = candidates[self.tick % len(candidates)]
        if target.direction == DIRECTION_ARRIVAL:
            self.trigger_event(target.flight_id, "medical", severity="HIGH")
        else:
            fault = TECHNICAL_FAULTS[self.tick % len(TECHNICAL_FAULTS)]
            self.trigger_event(target.flight_id, "technical", category=fault, severity="HIGH")

    def step(self, auto: bool = False, dt: Optional[float] = None) -> dict[str, Any]:
        """Advance simulation by one tick and step continuous aircraft movement."""
        snap = None if auto else self._create_snapshot()
        snap_tick = self.tick
        snap_time = self.time_str

        step_dt = float(dt) if dt is not None else (0.4 if auto else 4.0)
        effective_dt = step_dt * self.speed_multiplier
        dt_sim_sec = 10 if auto else 1800

        self.tick += 1
        self.sim_seconds += dt_sim_sec
        self.display_seconds += (120 * self.speed_multiplier) if auto else 1800

        self._enter_scheduled_arrivals()
        self._consume_fuel(float(dt_sim_sec))

        if auto and self.auto_mode:
            if self.auto_spawn_enabled and self.tick % 8 == 0:
                self._auto_spawn_flight()
            self._maybe_trigger_random_event()
            self._auto_process_operations()

        for ac in list(self.flight_manager.list_all()):
            self._advance_aircraft_motion(ac, effective_dt)

        # Check emergency countdown deadlines
        for ac in list(self.flight_manager.list_all()):
            if ac.priority != PRIORITY_EMERGENCY:
                continue
            if ac.status in (STATUS_LANDED_AT_STAND, STATUS_DEPARTED, STATUS_CRASHED):
                continue
            if (
                ac.emergency_deadline_tick is not None
                and self.tick >= ac.emergency_deadline_tick
            ):
                self.landing_manager.remove_from_queue(ac.flight_id)
                if ac.assigned_runway:
                    rwy = self.runway_manager.get_runway(ac.assigned_runway)
                    if rwy.assigned_flight_id == ac.flight_id:
                        rwy.release()
                self._stop_motion(ac, ac.movement_phase)
                self.flight_manager.update_flight(
                    ac.flight_id,
                    STATUS_CRASHED,
                    assigned_runway=None,
                    emergency_deadline_tick=None,
                )
                self._sync_bst(ac)
                self.crashed_count += 1
                self.game_over = True
                self.running = False
                self._log_event(
                    "EMERGENCY",
                    f"CRASH: {ac.flight_id} ran out of emergency time before landing!",
                    flight_id=ac.flight_id,
                )

        # Cyclic turnaround & return-flight transitions
        for ac in list(self.flight_manager.list_all()):
            if ac.ready_at_sec is None or self.sim_seconds < ac.ready_at_sec:
                continue
            if (
                ac.status == STATUS_LANDED_AT_STAND
                and ac.direction == DIRECTION_ARRIVAL
                and ac.movement_phase == PHASE_AT_STAND
            ):
                if self._moving_flight_count() >= MAX_MOVING_FLIGHTS:
                    continue
                stand_num = ac.position.split("-")[-1] if "-" in ac.position else "1"
                twy_node = f"TWY-B-{stand_num}" if f"TWY-B-{stand_num}" in POSITIONS else "TWY-B-1"
                ac.direction = DIRECTION_DEPARTURE
                ac.ready_at_sec = None
                self._set_route(
                    ac,
                    PHASE_PUSHBACK,
                    [POSITIONS.get(ac.position, (ac.x, ac.y)), POSITIONS[twy_node]],
                    14.0,
                )
                self._log_event(
                    "DEPARTURE",
                    f"{ac.flight_id} turnaround complete at {ac.position} — pushing back.",
                    flight_id=ac.flight_id,
                )
            elif ac.status == STATUS_DEPARTED:
                self.schedule_bst.delete(ac.scheduled_time, ac.flight_id)
                ret_h = (self.sim_seconds // 3600) % 24
                ret_m = (self.sim_seconds % 3600) // 60
                new_sched = f"{ret_h:02d}:{ret_m:02d}"
                new_pos = "OUTSIDE-N" if (self.tick % 2 == 0) else "OUTSIDE-S"
                self._stop_motion(ac, PHASE_OUTSIDE_RADAR)
                self.flight_manager.update_flight(
                    ac.flight_id,
                    STATUS_SCHEDULED,
                    direction=DIRECTION_ARRIVAL,
                    scheduled_time=new_sched,
                    priority=PRIORITY_NORMAL,
                    emergency_category=None,
                    emergency_deadline_tick=None,
                    ready_at_sec=None,
                    position=new_pos,
                    heading=90.0 if new_pos == "OUTSIDE-N" else 270.0,
                )
                self.schedule_bst.insert(
                    new_sched,
                    ac.flight_id,
                    ac.airline,
                    DIRECTION_ARRIVAL,
                    STATUS_SCHEDULED,
                )
                self._log_event(
                    "INFO",
                    f"{ac.flight_id} returned to sector — ready for inbound approach.",
                    flight_id=ac.flight_id,
                )

        self._sync_emergency_speed_override()

        if not auto and snap is not None:
            self.undo_stack.push(f"Step (T+{snap_tick + 1})", snap_tick, snap_time, snap)
        return self.get_state()

    def register_flight(self, data: dict[str, Any]) -> Aircraft:
        """Register a new flight and place it into the appropriate queue if waiting."""
        snap = self._create_snapshot()
        ac = self.flight_manager.register_flight(data)
        self.schedule_bst.insert(
            ac.scheduled_time,
            ac.flight_id,
            ac.airline,
            ac.direction,
            ac.status,
        )
        if ac.priority == PRIORITY_EMERGENCY and ac.emergency_deadline_tick is None:
            ac.emergency_deadline_tick = self.tick + EMERGENCY_DEADLINE_TICKS
        if ac.status == STATUS_WAITING_LANDING:
            self.landing_manager.pq.push(
                ac.flight_id,
                ac.priority,
                deadline_tick=ac.emergency_deadline_tick,
            )
        elif ac.status == STATUS_WAITING_DEPARTURE:
            self.departure_manager.queue.enqueue(ac.flight_id)
        self.undo_stack.push(f"Register {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "INFO",
            f"Registered {ac.direction} flight {ac.flight_id} ({ac.airline} {ac.aircraft_type}).",
            flight_id=ac.flight_id,
        )
        return ac

    def request_landing(self, flight_id: str) -> Aircraft:
        """Start inbound approach for an arrival flight and add to LandingPriorityQueue."""
        snap = self._create_snapshot()
        ac = self.landing_manager.request_landing(flight_id)
        self._sync_bst(ac)
        self.undo_stack.push(f"Request Landing {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "LANDING",
            f"{ac.flight_id} cleared for inbound approach to {ac.position} (Priority {ac.priority}).",
            flight_id=ac.flight_id,
        )
        return ac

    def enqueue_departure(self, flight_id: str) -> Aircraft:
        """Add a departure flight to the FIFO departure queue (with pushback if at stand)."""
        snap = self._create_snapshot()
        ac = self.flight_manager.get_flight(flight_id)
        was_at_stand = ac.position in STAND_POSITIONS and ac.movement_phase == PHASE_AT_STAND
        stand_pos = ac.position
        ac = self.departure_manager.enqueue_departure(flight_id)
        if was_at_stand:
            stand_num = stand_pos.split("-")[-1] if "-" in stand_pos else "1"
            twy_node = f"TWY-B-{stand_num}" if f"TWY-B-{stand_num}" in POSITIONS else "TWY-B-1"
            ac.position = stand_pos
            ac.x, ac.y = float(POSITIONS[stand_pos][0]), float(POSITIONS[stand_pos][1])
            self._set_route(
                ac,
                PHASE_PUSHBACK,
                [POSITIONS[stand_pos], POSITIONS[twy_node]],
                14.0,
            )
            ac.taxi_coords = []
        self._sync_bst(ac)
        self.undo_stack.push(f"Queue Departure {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "DEPARTURE",
            f"{ac.flight_id} joined departure FIFO queue at {ac.position}.",
            flight_id=ac.flight_id,
        )
        return ac

    def declare_emergency(self, flight_id: str, category: str) -> Aircraft:
        """Declare an emergency on a flight and escalate its priority with a countdown deadline."""
        snap = self._create_snapshot()
        deadline = self.tick + EMERGENCY_DEADLINE_TICKS
        ac = self.landing_manager.declare_emergency(
            flight_id, category, deadline_tick=deadline
        )
        self.undo_stack.push(f"Emergency {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "EMERGENCY",
            f"MAYDAY: {ac.flight_id} declared {category} emergency (Priority 1 · {EMERGENCY_DEADLINE_TICKS} ticks to land!).",
            flight_id=ac.flight_id,
        )
        self._record_supervisor_activity(
            "MANUAL",
            ac.flight_id,
            "DECLARE_EMERGENCY",
            f"{category} emergency declared",
            f"Priority 1 ({EMERGENCY_DEADLINE_TICKS}t deadline)",
        )
        self._sync_emergency_speed_override()
        return ac

    def hold_flight(self, flight_id: str) -> Aircraft:
        """Pause an aircraft at its exact current coordinates."""
        ac = self.flight_manager.get_flight(flight_id)
        ac.held_by_controller = True
        self._log_event("INFO", f"{ac.flight_id} held at current position.", flight_id=ac.flight_id)
        self._record_supervisor_activity(
            "MANUAL",
            ac.flight_id,
            "HOLD_FLIGHT",
            "Controller placed aircraft on hold",
            f"Held at {ac.position}",
        )
        return ac

    def resume_flight(self, flight_id: str) -> Aircraft:
        """Resume a controller-held aircraft from its exact current coordinates."""
        ac = self.flight_manager.get_flight(flight_id)
        ac.held_by_controller = False
        self._log_event("INFO", f"{ac.flight_id} resumed movement.", flight_id=ac.flight_id)
        self._record_supervisor_activity(
            "MANUAL",
            ac.flight_id,
            "RESUME_FLIGHT",
            "Controller cleared hold",
            f"Resumed from {ac.position}",
        )
        return ac

    def _pick_corridor_runway(self, ac: Aircraft) -> Optional[str]:
        """Select the nearest available runway aligned with the aircraft's corridor."""
        if ac.direction == DIRECTION_ARRIVAL:
            is_south = "SOUTH" in ac.position or ac.x > 500
            order = (
                ("RWY-27R", "RWY-27L", "RWY-09R", "RWY-09L")
                if is_south
                else ("RWY-09L", "RWY-09R", "RWY-27R", "RWY-27L")
            )
        else:
            order = ("RWY-27L", "RWY-27R", "RWY-09R", "RWY-09L")
        for rid in order:
            try:
                rwy = self.runway_manager.get_available_runway(preferred_id=rid)
                if rwy is not None:
                    return rwy.runway_id
            except KeyError:
                continue
        return None

    def assign_runway(
        self, flight_id: str, runway_id: Optional[str] = None, _auto: bool = False
    ) -> tuple[Aircraft, Runway]:
        """Directly assign a queued flight to an available runway and start its approach/taxi."""
        snap = self._create_snapshot()
        ac = self.flight_manager.get_flight(flight_id)
        chosen_rwy_id = runway_id if runway_id is not None else self._pick_corridor_runway(ac)

        if ac.direction == DIRECTION_ARRIVAL:
            if (
                ac.status != STATUS_WAITING_LANDING
                or ac.flight_id not in self.landing_manager.pq
            ):
                raise ValueError(
                    f"Arrival {ac.flight_id} must be in {STATUS_WAITING_LANDING!r} (in LandingPriorityQueue) before runway assignment."
                )
            runway = self.runway_manager.assign_runway(
                ac.flight_id, "Landing", runway_id=chosen_rwy_id
            )
            runway.set_operational_state(RUNWAY_RESERVED)
            self.landing_manager.remove_from_queue(ac.flight_id)
            hold_pos = (
                "HOLD-SOUTH"
                if ("SOUTH" in ac.position or ac.x > 500)
                else "HOLD-NORTH"
            )
            waypoints = get_final_approach_route(hold_pos, runway.runway_id)
            ac.status = STATUS_LANDING
            ac.assigned_runway = runway.runway_id
            ac.position = f"{runway.runway_id}-START"
            self._sync_bst(ac)
            self._set_route(ac, PHASE_FINAL_APPROACH, waypoints, 65.0)
            self.undo_stack.push(f"Assign {ac.flight_id} -> {runway.runway_id}", self.tick, self.time_str, snap)
            self._log_event(
                "LANDING",
                f"{ac.flight_id} cleared for final approach on {runway.runway_id}.",
                flight_id=ac.flight_id,
            )
            if not _auto:
                self._add_supervisor_task("LANDING", ac.flight_id, runway.runway_id, "Manual landing clearance")
                self._record_supervisor_activity(
                    "MANUAL",
                    ac.flight_id,
                    "ASSIGN_RUNWAY",
                    "Controller cleared arrival for landing",
                    f"Assigned {runway.runway_id}",
                )
            return ac, runway

        if ac.direction == DIRECTION_DEPARTURE:
            if (
                ac.status != STATUS_WAITING_DEPARTURE
                or ac.flight_id not in self.departure_manager.queue
            ):
                raise ValueError(
                    f"Departure {ac.flight_id} must be in {STATUS_WAITING_DEPARTURE!r} (in AirportQueue) before runway assignment."
                )
            runway = self.runway_manager.assign_runway(
                ac.flight_id, "Takeoff", runway_id=chosen_rwy_id
            )
            self.departure_manager.remove_from_queue(ac.flight_id)
            self._reposition_departure_queue()
            self._start_departure_taxi(ac, runway)
            self.undo_stack.push(f"Assign {ac.flight_id} -> {runway.runway_id}", self.tick, self.time_str, snap)
            self._log_event(
                "DEPARTURE",
                f"{ac.flight_id} cleared to taxi to {runway.runway_id} for takeoff.",
                flight_id=ac.flight_id,
            )
            if not _auto:
                self._add_supervisor_task("DEPARTURE", ac.flight_id, runway.runway_id, "Manual takeoff clearance")
                self._record_supervisor_activity(
                    "MANUAL",
                    ac.flight_id,
                    "ASSIGN_RUNWAY",
                    "Controller cleared departure for takeoff",
                    f"Taxiing to {runway.runway_id}",
                )
            return ac, runway

        raise ValueError(f"Unsupported flight direction: {ac.direction!r}.")

    def _start_departure_taxi(self, ac: Aircraft, runway: Runway) -> None:
        """Compute fresh Dijkstra taxiway route from queue slot to runway hold-short."""
        ac.taxi_coords = None
        start_node = ac.position if ac.position in self.airport_graph.adj else "DEP-Q-1"
        hold_short = RUNWAY_HOLD_SHORT[runway.runway_id]
        path, dist = self.airport_graph.dijkstra(start_node, hold_short)
        coords = [list(POSITIONS[n]) for n in path if n in POSITIONS]
        self.last_taxi_route = {
            "flight_id": ac.flight_id,
            "from": start_node,
            "to": hold_short,
            "path": path,
            "distance": dist,
            "coords": coords,
        }
        ac.status = STATUS_TAKING_OFF
        ac.assigned_runway = runway.runway_id
        ac.position = hold_short
        runway.set_operational_state(RUNWAY_TAXIING)
        self._sync_bst(ac)
        self._set_route(ac, PHASE_TAXI_TO_RUNWAY, coords, 28.0)

    def process_next_landing(
        self, runway_id: Optional[str] = None
    ) -> tuple[Aircraft, Runway]:
        """Process the highest-priority holding arrival onto an available runway."""
        snap = self._create_snapshot()
        ac, runway = self.landing_manager.process_next_landing(runway_id=runway_id)
        self._sync_bst(ac)
        self.undo_stack.push(f"Process Landing {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "LANDING",
            f"Priority landing cleared: {ac.flight_id} (P{ac.priority}) -> {runway.runway_id}.",
            flight_id=ac.flight_id,
        )
        self._add_supervisor_task("LANDING", ac.flight_id, runway.runway_id, "Manual PQ pop landing")
        self._record_supervisor_activity(
            "MANUAL",
            ac.flight_id,
            "PROCESS_LANDING",
            f"Highest priority (P{ac.priority}) popped from PQ",
            f"Assigned {runway.runway_id}",
        )
        return ac, runway

    def process_next_departure(
        self, runway_id: Optional[str] = None, _auto: bool = False
    ) -> tuple[Aircraft, Runway]:
        """Dequeue the next FIFO departure and taxi it to an available runway."""
        snap = self._create_snapshot()
        if self.departure_manager.queue.is_empty():
            raise ValueError("No aircraft waiting in the departure queue.")
        preferred = runway_id
        if preferred is None:
            for rid in ("RWY-27L", "RWY-27R", "RWY-09R", "RWY-09L"):
                try:
                    if self.runway_manager.get_available_runway(preferred_id=rid) is not None:
                        preferred = rid
                        break
                except KeyError:
                    continue
        available = self.runway_manager.get_available_runway(preferred_id=preferred)
        if available is None:
            if runway_id is not None:
                rwy = self.runway_manager.get_runway(runway_id)
                raise ValueError(
                    f"Runway {rwy.runway_id} is not available (status: {rwy.status})."
                )
            raise ValueError("No available runways for takeoff.")

        next_fid = self.departure_manager.queue.dequeue()
        if next_fid is None:
            raise ValueError("No aircraft waiting in the departure queue.")

        runway = self.runway_manager.assign_runway(
            next_fid, "Takeoff", runway_id=available.runway_id
        )
        ac = self.flight_manager.get_flight(next_fid)
        self._reposition_departure_queue()
        self._start_departure_taxi(ac, runway)
        self.undo_stack.push(f"Process Departure {ac.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "DEPARTURE",
            f"FIFO takeoff cleared: {ac.flight_id} taxiing to {runway.runway_id}.",
            flight_id=ac.flight_id,
        )
        if not _auto:
            self._add_supervisor_task("DEPARTURE", ac.flight_id, runway.runway_id, "Manual FIFO departure")
            self._record_supervisor_activity(
                "MANUAL",
                ac.flight_id,
                "PROCESS_DEPARTURE",
                "FIFO queue front cleared via Dijkstra",
                f"Taxiing to {runway.runway_id}",
            )
        return ac, runway

    def _finalize_runway_flight(self, ac: Aircraft) -> Aircraft:
        """Transition a Landing or Taking Off aircraft to its completed state."""
        if ac.status == STATUS_LANDING:
            was_emergency = ac.priority == PRIORITY_EMERGENCY
            stand = (
                ac.position
                if ac.position in STAND_POSITIONS
                else self.flight_manager.find_free_stand()
            )
            self._stop_motion(ac, PHASE_AT_STAND)
            self.flight_manager.update_flight(
                ac.flight_id,
                STATUS_LANDED_AT_STAND,
                assigned_runway=None,
                emergency_category=None,
                emergency_deadline_tick=None,
                ready_at_sec=self.sim_seconds + 150,
                priority=PRIORITY_NORMAL,
                position=stand,
                heading=0.0,
            )
            self.completed_landings += 1
            self._sync_bst(ac)
            self._complete_supervisor_tasks(ac.flight_id)
            self._sync_emergency_speed_override()
            pts = 250 if was_emergency else 100
            self.score += pts
            self._log_event(
                "LANDING",
                f"{ac.flight_id} arrived at {stand} (+{pts} pts).",
                flight_id=ac.flight_id,
            )
            return ac

        if ac.status == STATUS_TAKING_OFF:
            delay_sec = _RETURN_DELAYS_SEC[
                self.completed_departures % len(_RETURN_DELAYS_SEC)
            ]
            self._stop_motion(ac, PHASE_OUTSIDE_RADAR)
            self.flight_manager.update_flight(
                ac.flight_id,
                STATUS_DEPARTED,
                assigned_runway=None,
                emergency_deadline_tick=None,
                ready_at_sec=self.sim_seconds + delay_sec,
                position="AIRBORNE-OUT",
            )
            self.completed_departures += 1
            self._sync_bst(ac)
            self._complete_supervisor_tasks(ac.flight_id)
            self.score += 50
            hrs = delay_sec / 3600
            eta_label = f"{int(hrs)}h" if delay_sec >= 3600 else f"{delay_sec // 60}m"
            self._log_event(
                "DEPARTURE",
                f"{ac.flight_id} airborne and departed sector (returns in {eta_label}) (+50 pts).",
                flight_id=ac.flight_id,
            )
            return ac

        raise ValueError(
            f"Flight {ac.flight_id} is not currently landing or taking off."
        )

    def complete_operation(
        self, flight_id: str, _record_undo: bool = True
    ) -> Aircraft:
        """Complete an active Landing or Taking Off operation and release its runway."""
        snap = self._create_snapshot() if _record_undo else None
        ac = self.flight_manager.get_flight(flight_id)
        if ac.status not in (STATUS_LANDING, STATUS_TAKING_OFF):
            raise ValueError(
                f"Flight {ac.flight_id} is not currently landing or taking off."
            )
        self._ensure_terminal_capacity_for_landing(ac)
        if ac.assigned_runway:
            rwy = self.runway_manager.get_runway(ac.assigned_runway)
            if rwy.assigned_flight_id == ac.flight_id:
                rwy.release()
        result = self._finalize_runway_flight(ac)
        if _record_undo and snap is not None:
            self.undo_stack.push(f"Complete {ac.flight_id}", self.tick, self.time_str, snap)
        return result

    def release_runway(self, runway_id: str) -> Runway:
        """Release an occupied runway and complete the occupying aircraft's operation."""
        snap = self._create_snapshot()
        rwy = self.runway_manager.get_runway(runway_id)
        if rwy.assigned_flight_id:
            occupant = self.flight_manager.registry.get_flight(rwy.assigned_flight_id)
            if occupant is not None:
                self._ensure_terminal_capacity_for_landing(occupant)
        prev_fid = self.runway_manager.release_runway(runway_id)
        if prev_fid:
            ac = self.flight_manager.registry.get_flight(prev_fid)
            if ac is not None and ac.status in (STATUS_LANDING, STATUS_TAKING_OFF):
                self._finalize_runway_flight(ac)
        self.undo_stack.push(f"Release {rwy.runway_id}", self.tick, self.time_str, snap)
        self._log_event(
            "RUNWAY",
            f"Runway {rwy.runway_id} released and now Available.",
            flight_id=prev_fid,
        )
        return rwy

    def save_state(self, path: str = DEFAULT_SAVE_PATH) -> dict[str, Any]:
        """Persist the current simulation snapshot to a JSON file."""
        snapshot = self._create_snapshot()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, indent=2)
        self._log_event("SYSTEM", "Saved simulation state to JSON.")
        return self.get_state()

    def load_state(self, path: str = DEFAULT_SAVE_PATH) -> dict[str, Any]:
        """Load simulation state from a previously saved JSON file."""
        if not os.path.exists(path):
            raise ValueError(f"No saved state file found at {path}.")
        with open(path, "r", encoding="utf-8") as f:
            snapshot = json.load(f)
        self._restore_snapshot(snapshot)
        self.running = False
        self._log_event("SYSTEM", "Loaded saved simulation state from JSON.")
        return self.get_state()

    def toggle_runway_close(self, runway_id: str) -> Runway:
        """Toggle Temporarily Closed status on a runway."""
        snap = self._create_snapshot()
        rwy = self.runway_manager.toggle_close(runway_id)
        self.undo_stack.push(f"Toggle {rwy.runway_id} ({rwy.status})", self.tick, self.time_str, snap)
        self._log_event(
            "RUNWAY",
            f"Runway {rwy.runway_id} status changed to {rwy.status}.",
        )
        return rwy

    def remove_flight(self, flight_id: str) -> Aircraft:
        """Remove a flight from registry, queues, and any assigned runway."""
        snap = self._create_snapshot()
        ac = self.flight_manager.get_flight(flight_id)
        if ac.assigned_runway:
            rwy = self.runway_manager.get_runway(ac.assigned_runway)
            if rwy.assigned_flight_id == ac.flight_id:
                rwy.release()
        self.landing_manager.remove_from_queue(ac.flight_id)
        was_queued_dep = self.departure_manager.remove_from_queue(ac.flight_id)
        if was_queued_dep:
            self._reposition_departure_queue()
        self.schedule_bst.delete(ac.scheduled_time, ac.flight_id)
        removed = self.flight_manager.remove_flight(ac.flight_id)
        self.undo_stack.push(f"Remove {removed.flight_id}", self.tick, self.time_str, snap)
        self._log_event(
            "INFO",
            f"Removed flight {removed.flight_id} from radar.",
            flight_id=removed.flight_id,
        )
        return removed

    def search_flights(self, query: str) -> list[Aircraft]:
        """Search flights by prefix using HashMap FlightRegistry."""
        return self.flight_manager.search_flights(query)

    def search_schedule_range(
        self, start_time: str, end_time: str
    ) -> list[dict[str, Any]]:
        """Query flights within [start_time, end_time] using ScheduleBST."""
        return self.schedule_bst.range_query(start_time, end_time)

    def get_state(self) -> dict[str, Any]:
        """Return full simulation snapshot for the frontend dashboard and API."""
        all_flights = self.flight_manager.list_all()
        runways = self.runway_manager.list_runways()

        incoming = sum(
            1
            for f in all_flights
            if f.direction == DIRECTION_ARRIVAL
            and f.status not in (STATUS_LANDED_AT_STAND, STATUS_DEPARTED, STATUS_CRASHED)
        )
        outgoing = sum(
            1
            for f in all_flights
            if f.direction == DIRECTION_DEPARTURE
            and f.status not in (STATUS_DEPARTED, STATUS_CRASHED)
        )
        active_emergencies = [
            f
            for f in all_flights
            if f.priority == PRIORITY_EMERGENCY
            and f.status not in (STATUS_LANDED_AT_STAND, STATUS_DEPARTED, STATUS_CRASHED)
        ]

        avail_rwys = sum(1 for r in runways if r.status == RUNWAY_AVAILABLE)
        closed_rwys = sum(1 for r in runways if r.status == RUNWAY_CLOSED)
        reserved_rwys = sum(
            1 for r in runways if r.status in RUNWAY_RESERVED_STATUSES
        )
        occ_rwys = sum(
            1 for r in runways if r.status in RUNWAY_PHYSICALLY_OCCUPIED_STATUSES
        )

        if self.game_over:
            op_status = "CRASH ALERT"
        elif active_emergencies:
            op_status = "EMERGENCY"
        elif closed_rwys == len(runways) and runways:
            op_status = "RESTRICTED"
        else:
            op_status = "OPERATIONAL"

        return {
            "airport": {
                "name": AIRPORT_NAME,
                "code": AIRPORT_CODE,
                "operational_status": op_status,
                "layout": self.airport_data,
            },
            "simulation": {
                "tick": self.tick,
                "time_str": self.time_str,
                "running": self.running,
                "auto_mode": self.auto_mode,
                "speed_multiplier": self.speed_multiplier,
                "emergency_speed_override": self.emergency_speed_override,
                "saved_speed_multiplier": self.saved_speed_multiplier,
                "game_over": self.game_over,
                "score": self.score,
                "crashed_count": self.crashed_count,
                "resolved_emergencies": self.resolved_emergencies,
            },
            "stats": {
                "total_active": sum(
                    1
                    for f in all_flights
                    if f.status not in (STATUS_DEPARTED, STATUS_CRASHED)
                ),
                "incoming": incoming,
                "outgoing": outgoing,
                "waiting_landing": self.landing_manager.pq.size(),
                "waiting_departure": self.departure_manager.queue.size(),
                "available_runways": avail_rwys,
                "reserved_runways": reserved_rwys,
                "occupied_runways": occ_rwys,
                "closed_runways": closed_rwys,
                "emergency_count": len(active_emergencies),
                "completed_landings": self.completed_landings,
                "completed_departures": self.completed_departures,
                "crashed_count": self.crashed_count,
                "score": self.score,
                "terminal_count": self._terminal_flight_count(),
                "terminal_capacity": TERMINAL_CAPACITY,
            },
            "flights": [f.to_dict() for f in all_flights],
            "runways": [r.to_dict() for r in runways],
            "landing_queue": self.landing_manager.get_waiting_queue(),
            "departure_queue": self.departure_manager.get_waiting_queue(),
            "emergencies": [f.to_dict() for f in active_emergencies],
            "event_log": list(self.event_log),
            "supervisor_activities": list(self.supervisor_activities),
            "supervisor_tasks": list(self.supervisor_tasks),
            "last_taxi_route": self.last_taxi_route,
            "dsa_viz": {
                "departure_queue": self.departure_manager.queue.get_viz_data(),
                "landing_priority_queue": self.landing_manager.pq.get_heap_snapshot(),
                "flight_registry": self.flight_manager.registry.get_viz_data(),
                "undo_stack": self.undo_stack.get_viz_data(),
                "airport_graph": self.airport_graph.get_viz_data(self.last_taxi_route),
                "schedule_bst": self.schedule_bst.get_viz_data(),
            },
        }
