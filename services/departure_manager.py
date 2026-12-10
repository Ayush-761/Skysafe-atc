"""Departure management service backed by AirportQueue (FIFO)."""

from __future__ import annotations

from typing import Any, Optional

from config import (
    DEP_QUEUE_SLOTS,
    DIRECTION_DEPARTURE,
    PHASE_QUEUED_FOR_DEPARTURE,
    PRIORITY_LEVELS,
    STATUS_DEPARTED,
    STATUS_TAKING_OFF,
    STATUS_WAITING_DEPARTURE,
    get_departure_slot_coords,
)
from dsa.queue_ds import AirportQueue
from models.aircraft import Aircraft
from models.runway import Runway
from services.flight_manager import FlightManager
from services.runway_manager import RunwayManager


class DepartureManager:
    """Coordinates FIFO departure queuing and takeoff runway assignment."""

    def __init__(
        self,
        flight_manager: FlightManager,
        runway_manager: RunwayManager,
        queue: Optional[AirportQueue] = None,
    ) -> None:
        self.flight_manager = flight_manager
        self.runway_manager = runway_manager
        self.queue: AirportQueue = queue or AirportQueue()

    def enqueue_departure(self, flight_id: str) -> Aircraft:
        """Add a departure aircraft to the FIFO departure queue."""
        aircraft = self.flight_manager.get_flight(flight_id)
        if aircraft.direction != DIRECTION_DEPARTURE:
            raise ValueError(
                f"Flight {aircraft.flight_id} is an Arrival and cannot join departure queue."
            )
        if aircraft.status in (STATUS_TAKING_OFF, STATUS_DEPARTED):
            raise ValueError(
                f"Flight {aircraft.flight_id} cannot queue for departure in status {aircraft.status!r}."
            )
        if aircraft.flight_id in self.queue:
            raise ValueError(
                f"Flight {aircraft.flight_id} is already in the departure queue."
            )

        slot_idx = self.queue.size()
        if slot_idx < len(DEP_QUEUE_SLOTS):
            hold_pos = DEP_QUEUE_SLOTS[slot_idx]
            sx, sy = get_departure_slot_coords(slot_idx)
        else:
            hold_pos = f"DEP-OVERFLOW-{slot_idx - 7}"
            sx, sy = get_departure_slot_coords(slot_idx)
        aircraft.status = STATUS_WAITING_DEPARTURE
        aircraft.position = hold_pos
        aircraft.x = float(sx)
        aircraft.y = float(sy)
        aircraft.movement_phase = PHASE_QUEUED_FOR_DEPARTURE
        aircraft.route_waypoints = []
        aircraft.waypoint_index = 0
        aircraft.segment_progress = 0.0
        aircraft.speed_px_per_sec = 0.0
        aircraft.heading = 90.0
        aircraft.taxi_coords = []
        self.queue.enqueue(aircraft.flight_id)
        return aircraft

    def process_next_departure(
        self, runway_id: Optional[str] = None
    ) -> tuple[Aircraft, Runway]:
        """Dequeue the next FIFO departure and assign it to an available runway."""
        if self.queue.is_empty():
            raise ValueError("No aircraft waiting in the departure queue.")

        available = self.runway_manager.get_available_runway(preferred_id=runway_id)
        if available is None:
            if runway_id is not None:
                rwy = self.runway_manager.get_runway(runway_id)
                raise ValueError(
                    f"Runway {rwy.runway_id} is not available (status: {rwy.status})."
                )
            raise ValueError("No available runways for takeoff.")

        next_fid = self.queue.dequeue()
        if next_fid is None:
            raise ValueError("No aircraft waiting in the departure queue.")

        runway = self.runway_manager.assign_runway(
            next_fid, "Takeoff", runway_id=available.runway_id
        )
        aircraft = self.flight_manager.update_flight(
            next_fid,
            STATUS_TAKING_OFF,
            assigned_runway=runway.runway_id,
            position=f"{runway.runway_id}-START",
        )
        return aircraft, runway

    def get_waiting_queue(self) -> list[dict[str, Any]]:
        """Return waiting departures in FIFO order with aircraft metadata."""
        items: list[dict[str, Any]] = []
        for idx, fid in enumerate(self.queue.to_list(), start=1):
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
                    "position": ac.position,
                    "status": ac.status,
                    "scheduled_time": ac.scheduled_time,
                }
            )
        return items

    def remove_from_queue(self, flight_id: str) -> bool:
        """Remove a flight from the departure queue if present."""
        return self.queue.remove(flight_id.strip().upper())

    def clear(self) -> None:
        """Clear the departure queue."""
        self.queue.clear()
