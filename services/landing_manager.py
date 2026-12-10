"""Landing management service backed by LandingPriorityQueue (min-heap)."""

from __future__ import annotations

from typing import Any, Optional

from config import (
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
    EMERGENCY_CATEGORIES,
    INBOUND_CORRIDORS,
    PHASE_FINAL_APPROACH,
    PHASE_HOLDING,
    PHASE_INBOUND_APPROACH,
    PHASE_OUTSIDE_RADAR,
    PRIORITY_EMERGENCY,
    PRIORITY_LEVELS,
    STATUS_CRASHED,
    STATUS_DEPARTED,
    STATUS_LANDED_AT_STAND,
    STATUS_LANDING,
    STATUS_SCHEDULED,
    STATUS_TAKING_OFF,
    STATUS_WAITING_LANDING,
    get_final_approach_route,
)
from dsa.priority_queue import LandingPriorityQueue
from models.aircraft import Aircraft
from models.runway import Runway
from services.flight_manager import FlightManager
from services.runway_manager import RunwayManager


class LandingManager:
    """Coordinates landing requests, emergency priority escalation, and runway assignment."""

    def __init__(
        self,
        flight_manager: FlightManager,
        runway_manager: RunwayManager,
        pq: Optional[LandingPriorityQueue] = None,
    ) -> None:
        self.flight_manager = flight_manager
        self.runway_manager = runway_manager
        self.pq: LandingPriorityQueue = pq or LandingPriorityQueue()

    def request_landing(self, flight_id: str) -> Aircraft:
        """Place an arrival aircraft into the LandingPriorityQueue."""
        aircraft = self.flight_manager.get_flight(flight_id)
        if aircraft.direction != DIRECTION_ARRIVAL:
            raise ValueError(
                f"Flight {aircraft.flight_id} is a Departure and cannot request landing."
            )
        if aircraft.status in (STATUS_LANDING, STATUS_LANDED_AT_STAND, STATUS_DEPARTED):
            raise ValueError(
                f"Flight {aircraft.flight_id} cannot request landing in status {aircraft.status!r}."
            )
        if aircraft.flight_id in self.pq:
            raise ValueError(
                f"Flight {aircraft.flight_id} is already in the landing queue."
            )

        corridor = (
            "SOUTH"
            if aircraft.position in ("OUTSIDE-S", "APPROACH-S", "HOLD-SOUTH")
            else "NORTH"
        )
        hold_pos = "HOLD-SOUTH" if corridor == "SOUTH" else "HOLD-NORTH"
        waypoints = [[float(x), float(y)] for x, y in INBOUND_CORRIDORS[corridor]]
        aircraft.status = STATUS_WAITING_LANDING
        aircraft.position = hold_pos
        aircraft.movement_phase = PHASE_INBOUND_APPROACH
        aircraft.route_waypoints = waypoints
        aircraft.waypoint_index = 0
        aircraft.segment_progress = 0.0
        aircraft.speed_px_per_sec = 55.0
        aircraft.heading = 270.0 if corridor == "SOUTH" else 90.0
        aircraft.route_id += 1
        aircraft.x, aircraft.y = waypoints[0][0], waypoints[0][1]
        self.pq.push(
            aircraft.flight_id,
            aircraft.priority,
            deadline_tick=aircraft.emergency_deadline_tick,
        )
        return aircraft

    def declare_emergency(
        self,
        flight_id: str,
        category: str,
        deadline_tick: Optional[int] = None,
    ) -> Aircraft:
        """Escalate an aircraft to Priority 1 (Emergency) and update the priority queue."""
        if category not in EMERGENCY_CATEGORIES:
            raise ValueError(
                f"Invalid emergency category {category!r}. Must be one of {EMERGENCY_CATEGORIES}."
            )
        aircraft = self.flight_manager.get_flight(flight_id)
        if aircraft.direction == DIRECTION_DEPARTURE:
            raise ValueError(
                f"Cannot declare landing emergency for Departure flight {aircraft.flight_id}."
            )
        if aircraft.status in (
            STATUS_TAKING_OFF,
            STATUS_LANDED_AT_STAND,
            STATUS_DEPARTED,
            STATUS_CRASHED,
        ):
            raise ValueError(
                f"Cannot declare emergency for flight {aircraft.flight_id} in status {aircraft.status!r}."
            )

        aircraft.priority = PRIORITY_EMERGENCY
        aircraft.emergency_category = category
        if category == "Low Fuel" and aircraft.fuel_pct > 25:
            aircraft.fuel_pct = 15
            aircraft.fuel_warned = True
        if deadline_tick is not None:
            aircraft.emergency_deadline_tick = deadline_tick

        if aircraft.direction == DIRECTION_ARRIVAL:
            if aircraft.flight_id in self.pq:
                self.pq.update_priority(
                    aircraft.flight_id,
                    PRIORITY_EMERGENCY,
                    deadline_tick=aircraft.emergency_deadline_tick,
                )
            elif aircraft.status == STATUS_SCHEDULED:
                corridor = (
                    "SOUTH"
                    if aircraft.position in ("OUTSIDE-S", "APPROACH-S", "HOLD-SOUTH")
                    else "NORTH"
                )
                hold_pos = "HOLD-SOUTH" if corridor == "SOUTH" else "HOLD-NORTH"
                waypoints = [
                    [float(x), float(y)] for x, y in INBOUND_CORRIDORS[corridor]
                ]
                aircraft.status = STATUS_WAITING_LANDING
                aircraft.position = hold_pos
                aircraft.movement_phase = PHASE_INBOUND_APPROACH
                aircraft.route_waypoints = waypoints
                aircraft.waypoint_index = 0
                aircraft.segment_progress = 0.0
                aircraft.speed_px_per_sec = 55.0
                aircraft.heading = 270.0 if corridor == "SOUTH" else 90.0
                aircraft.route_id += 1
                aircraft.x, aircraft.y = waypoints[0][0], waypoints[0][1]
                self.pq.push(
                    aircraft.flight_id,
                    PRIORITY_EMERGENCY,
                    deadline_tick=aircraft.emergency_deadline_tick,
                )

        return aircraft

    def process_next_landing(
        self, runway_id: Optional[str] = None
    ) -> tuple[Aircraft, Runway]:
        """Pop the highest-priority arrival and assign it to an available runway."""
        if self.pq.is_empty():
            raise ValueError("No aircraft waiting in the landing priority queue.")

        next_fid: Optional[str] = None
        next_ac: Optional[Aircraft] = None
        for entry in self.pq.to_sorted_list():
            cand = self.flight_manager.registry.get_flight(entry["flight_id"])
            if cand is not None and cand.movement_phase == PHASE_HOLDING:
                next_fid = cand.flight_id
                next_ac = cand
                break
        if next_fid is None or next_ac is None:
            raise ValueError(
                "Waiting arrival aircraft are still on inbound approach to holding pattern."
            )

        available = None
        if runway_id is not None:
            available = self.runway_manager.get_available_runway(preferred_id=runway_id)
            if available is None:
                rwy = self.runway_manager.get_runway(runway_id)
                raise ValueError(
                    f"Runway {rwy.runway_id} is not available (status: {rwy.status})."
                )
        else:
            is_south = "SOUTH" in next_ac.position or next_ac.x > 500
            preferred_order = (
                ("RWY-27R", "RWY-27L", "RWY-09R", "RWY-09L")
                if is_south
                else ("RWY-09L", "RWY-09R", "RWY-27R", "RWY-27L")
            )
            for rid in preferred_order:
                try:
                    cand_rwy = self.runway_manager.get_available_runway(preferred_id=rid)
                    if cand_rwy is not None:
                        available = cand_rwy
                        break
                except KeyError:
                    continue
            if available is None:
                available = self.runway_manager.get_available_runway()
            if available is None:
                raise ValueError("No available runways for landing.")

        self.pq.remove(next_fid)
        runway = self.runway_manager.assign_runway(
            next_fid, "Landing", runway_id=available.runway_id
        )
        from config import RUNWAY_RESERVED

        runway.set_operational_state(RUNWAY_RESERVED)
        ac_obj = self.flight_manager.get_flight(next_fid)
        hold_pos = (
            "HOLD-SOUTH"
            if ("SOUTH" in ac_obj.position or ac_obj.x > 500)
            else "HOLD-NORTH"
        )
        waypoints = [
            [float(x), float(y)]
            for x, y in get_final_approach_route(hold_pos, runway.runway_id)
        ]
        ac_obj.status = STATUS_LANDING
        ac_obj.assigned_runway = runway.runway_id
        ac_obj.position = f"{runway.runway_id}-START"
        ac_obj.movement_phase = PHASE_FINAL_APPROACH
        ac_obj.route_waypoints = waypoints
        ac_obj.waypoint_index = 0
        ac_obj.segment_progress = 0.0
        ac_obj.speed_px_per_sec = 65.0
        ac_obj.taxi_coords = None
        ac_obj.route_id += 1
        return ac_obj, runway

    def get_waiting_queue(self) -> list[dict[str, Any]]:
        """Return waiting arrivals ordered by priority with aircraft metadata."""
        items: list[dict[str, Any]] = []
        for idx, entry in enumerate(self.pq.to_sorted_list(), start=1):
            fid = entry["flight_id"]
            ac = self.flight_manager.registry.get_flight(fid)
            if ac is None:
                continue
            items.append(
                {
                    "order": idx,
                    "flight_id": ac.flight_id,
                    "airline": ac.airline,
                    "aircraft_type": ac.aircraft_type,
                    "priority": ac.priority,
                    "priority_label": PRIORITY_LEVELS.get(ac.priority, "Normal"),
                    "emergency_category": ac.emergency_category,
                    "emergency_deadline_tick": ac.emergency_deadline_tick,
                    "position": ac.position,
                    "status": ac.status,
                    "scheduled_time": ac.scheduled_time,
                }
            )
        return items

    def remove_from_queue(self, flight_id: str) -> bool:
        """Remove a flight from the priority queue if present."""
        return self.pq.remove(flight_id.strip().upper())

    def clear(self) -> None:
        """Clear the landing priority queue."""
        self.pq.clear()
