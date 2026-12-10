"""Flight management service backed by FlightRegistry (HashMap)."""

from __future__ import annotations

from typing import Any, Optional

from config import (
    DEP_QUEUE_SLOTS,
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
    EMERGENCY_CATEGORIES,
    FLIGHT_DIRECTIONS,
    FLIGHT_STATUSES,
    PHASE_AT_STAND,
    PHASE_HOLDING,
    PHASE_OUTSIDE_RADAR,
    PHASE_QUEUED_FOR_DEPARTURE,
    POSITIONS,
    PRIORITY_LEVELS,
    PRIORITY_NORMAL,
    STAND_POSITIONS,
    STATUS_LANDED_AT_STAND,
    STATUS_SCHEDULED,
    STATUS_WAITING_DEPARTURE,
    STATUS_WAITING_LANDING,
)
from dsa.flight_registry import FlightRegistry
from models.aircraft import Aircraft


class FlightManager:
    """Manages aircraft registration, lookup, status updates, and removal."""

    def __init__(self, registry: Optional[FlightRegistry] = None) -> None:
        self.registry: FlightRegistry = registry or FlightRegistry()

    def register_flight(self, data: dict[str, Any]) -> Aircraft:
        """Validate and register a new arrival or departure aircraft."""
        raw_id = str(data.get("flight_id", "")).strip().upper()
        if not raw_id:
            raise ValueError("flight_id is required and cannot be empty.")

        if self.registry.get_flight(raw_id) is not None:
            raise ValueError(f"Flight {raw_id} is already registered.")

        airline = str(data.get("airline", "")).strip()
        if not airline:
            raise ValueError("airline is required.")

        aircraft_type = str(data.get("aircraft_type", "")).strip()
        if not aircraft_type:
            raise ValueError("aircraft_type is required.")

        direction = str(data.get("direction", DIRECTION_ARRIVAL)).strip()
        if direction not in FLIGHT_DIRECTIONS:
            raise ValueError(
                f"Invalid direction {direction!r}. Must be one of {FLIGHT_DIRECTIONS}."
            )

        try:
            priority = int(data.get("priority", PRIORITY_NORMAL))
        except (TypeError, ValueError) as exc:
            raise ValueError("priority must be an integer (1, 2, or 3).") from exc

        if priority not in PRIORITY_LEVELS:
            raise ValueError(
                f"Invalid priority {priority}. Must be one of {list(PRIORITY_LEVELS)}."
            )

        emergency_category = data.get("emergency_category")
        if emergency_category is not None and emergency_category != "":
            if emergency_category not in EMERGENCY_CATEGORIES:
                raise ValueError(
                    f"Invalid emergency_category {emergency_category!r}."
                )
        else:
            emergency_category = None

        status = data.get("status")
        if not status:
            status = (
                STATUS_WAITING_LANDING
                if direction == DIRECTION_ARRIVAL
                else STATUS_WAITING_DEPARTURE
            )
        if status not in FLIGHT_STATUSES:
            raise ValueError(f"Invalid status {status!r}.")

        position = data.get("position")
        if not position:
            if direction == DIRECTION_ARRIVAL:
                position = (
                    "HOLD-NORTH"
                    if status == STATUS_WAITING_LANDING
                    else "OUTSIDE-N"
                )
            else:
                position = (
                    DEP_QUEUE_SLOTS[0]
                    if status == STATUS_WAITING_DEPARTURE
                    else STAND_POSITIONS[0]
                )
        if position not in POSITIONS and not str(position).startswith("DEP-OVERFLOW-"):
            raise ValueError(f"Unknown airport position: {position!r}.")

        movement_phase = data.get("movement_phase")
        if not movement_phase:
            if status == STATUS_WAITING_LANDING:
                movement_phase = PHASE_HOLDING
            elif status == STATUS_WAITING_DEPARTURE:
                movement_phase = PHASE_QUEUED_FOR_DEPARTURE
            elif status == STATUS_LANDED_AT_STAND:
                movement_phase = PHASE_AT_STAND
            else:
                movement_phase = PHASE_OUTSIDE_RADAR

        scheduled_time = str(data.get("scheduled_time", "14:00")).strip() or "14:00"

        if "fuel_pct" in data and data["fuel_pct"] is not None:
            fuel_pct = int(data["fuel_pct"])
            fuel_warned = bool(data.get("fuel_warned", fuel_pct <= 25))
        elif emergency_category == "Low Fuel" or priority == 2:
            fuel_pct = 12 if priority == 1 else 22
            fuel_warned = True
        else:
            fuel_pct = 85 if direction == DIRECTION_ARRIVAL else 100
            fuel_warned = False

        heading = float(
            data.get(
                "heading",
                270.0 if "SOUTH" in position or position == "OUTSIDE-S" else 90.0,
            )
        )

        aircraft = Aircraft(
            flight_id=raw_id,
            airline=airline,
            aircraft_type=aircraft_type,
            direction=direction,
            scheduled_time=scheduled_time,
            status=status,
            priority=priority,
            emergency_category=emergency_category,
            assigned_runway=data.get("assigned_runway"),
            position=position,
            fuel_pct=fuel_pct,
            fuel_warned=fuel_warned,
            movement_phase=movement_phase,
            heading=heading,
        )
        self.registry.add_flight(aircraft)
        return aircraft

    def get_flight(self, flight_id: str) -> Aircraft:
        """Retrieve a flight by ID or raise KeyError if not found."""
        fid = flight_id.strip().upper()
        aircraft = self.registry.get_flight(fid)
        if aircraft is None:
            raise KeyError(f"Flight {fid} not found.")
        return aircraft

    def search_flights(self, query: str) -> list[Aircraft]:
        """Search flights by flight_id prefix (case-insensitive)."""
        return self.registry.search_by_prefix(query)

    def update_flight(
        self, flight_id: str, status: str, **kwargs: Any
    ) -> Aircraft:
        """Update an existing aircraft's status and optional fields."""
        if status not in FLIGHT_STATUSES:
            raise ValueError(f"Invalid flight status: {status!r}.")
        if "position" in kwargs and kwargs["position"] is not None:
            if kwargs["position"] not in POSITIONS:
                raise ValueError(f"Unknown airport position: {kwargs['position']!r}.")
        return self.registry.update_status(flight_id, status, **kwargs)

    def remove_flight(self, flight_id: str) -> Aircraft:
        """Remove a flight from the registry, raising KeyError if not found."""
        fid = flight_id.strip().upper()
        removed = self.registry.remove_flight(fid)
        if removed is None:
            raise KeyError(f"Flight {fid} not found.")
        return removed

    def list_all(self) -> list[Aircraft]:
        """Return all registered Aircraft objects."""
        return self.registry.list_all()

    def find_free_stand(self) -> str:
        """Return the first unoccupied stand (STAND-1..STAND-8), or TAXIWAY-A."""
        occupied = {
            ac.position
            for ac in self.registry.list_all()
            if ac.position in STAND_POSITIONS
        }
        for stand in STAND_POSITIONS:
            if stand not in occupied:
                return stand
        return "TAXIWAY-A"

    def clear(self) -> None:
        """Remove all flights from the registry."""
        self.registry.clear()
