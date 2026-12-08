"""Runway domain model for SKYSAFE ATC."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from config import (
    RUNWAY_AVAILABLE,
    RUNWAY_CLOSED,
    RUNWAY_OCCUPIED,
    RUNWAY_RESERVED,
    RUNWAY_STATUSES,
)


@dataclass
class Runway:
    """Represents a physical runway at SkySafe International (KSKY)."""

    runway_id: str
    name: str
    status: str = RUNWAY_AVAILABLE
    assigned_flight_id: Optional[str] = None
    operation: Optional[str] = None  # None | "Landing" | "Takeoff"

    def is_available(self) -> bool:
        """Return True if the runway is free for assignment."""
        return self.status == RUNWAY_AVAILABLE and self.assigned_flight_id is None

    def reserve(self, flight_id: str, operation: str) -> None:
        """Reserve an available runway for an incoming or taxiing aircraft."""
        if self.status == RUNWAY_CLOSED:
            raise ValueError(f"Runway {self.runway_id} is temporarily closed.")
        if not self.is_available():
            raise ValueError(
                f"Runway {self.runway_id} is already occupied by {self.assigned_flight_id}."
            )
        if operation not in ("Landing", "Takeoff"):
            raise ValueError(f"Invalid runway operation: {operation!r}")
        self.status = RUNWAY_RESERVED
        self.assigned_flight_id = flight_id
        self.operation = operation

    def set_operational_state(self, status: str) -> None:
        """Transition runway operational state through its granular lifecycle."""
        if status not in RUNWAY_STATUSES:
            raise ValueError(f"Invalid runway status: {status!r}")
        self.status = status

    def assign(self, flight_id: str, operation: str) -> None:
        """Assign an aircraft to this runway for Landing or Takeoff."""
        if self.status == RUNWAY_CLOSED:
            raise ValueError(f"Runway {self.runway_id} is temporarily closed.")
        if not (
            self.is_available()
            or (self.assigned_flight_id == flight_id)
        ):
            raise ValueError(
                f"Runway {self.runway_id} is already occupied by {self.assigned_flight_id}."
            )
        if operation not in ("Landing", "Takeoff"):
            raise ValueError(f"Invalid runway operation: {operation!r}")
        self.status = RUNWAY_OCCUPIED
        self.assigned_flight_id = flight_id
        self.operation = operation

    def release(self) -> Optional[str]:
        """Clear the runway and mark it Available, returning the previous flight_id."""
        prev_flight = self.assigned_flight_id
        self.assigned_flight_id = None
        self.operation = None
        if self.status != RUNWAY_CLOSED:
            self.status = RUNWAY_AVAILABLE
        return prev_flight

    def to_dict(self) -> dict[str, Any]:
        """Serialize runway state to a JSON-friendly dictionary."""
        return {
            "runway_id": self.runway_id,
            "name": self.name,
            "status": self.status,
            "assigned_flight_id": self.assigned_flight_id,
            "operation": self.operation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Runway:
        """Construct a Runway instance from a dictionary."""
        return cls(
            runway_id=data["runway_id"],
            name=data.get("name", data["runway_id"]),
            status=data.get("status", RUNWAY_AVAILABLE),
            assigned_flight_id=data.get("assigned_flight_id"),
            operation=data.get("operation"),
        )
