"""Aircraft domain model for SKYSAFE ATC."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from config import (
    DIRECTION_ARRIVAL,
    PHASE_OUTSIDE_RADAR,
    POSITIONS,
    PRIORITY_LEVELS,
    PRIORITY_NORMAL,
    STATUS_SCHEDULED,
)


@dataclass
class Aircraft:
    """Represents an aircraft tracked by SkySafe International (KSKY)."""

    flight_id: str
    airline: str
    aircraft_type: str
    direction: str = DIRECTION_ARRIVAL
    scheduled_time: str = "00:00"
    status: str = STATUS_SCHEDULED
    priority: int = PRIORITY_NORMAL
    emergency_category: Optional[str] = None
    emergency_deadline_tick: Optional[int] = None
    ready_at_sec: Optional[int] = None
    assigned_runway: Optional[str] = None
    position: str = "APPROACH-N"
    x: float = 0.0
    y: float = 0.0
    fuel_pct: int = 100
    fault_type: Optional[str] = None
    fault_severity: Optional[str] = None
    alert_pending: bool = False
    held_by_controller: bool = False
    fuel_warned: bool = False
    taxi_coords: Optional[list[list[float]]] = None
    movement_phase: str = PHASE_OUTSIDE_RADAR
    route_waypoints: list[list[float]] = field(default_factory=list)
    waypoint_index: int = 0
    segment_progress: float = 0.0
    speed_px_per_sec: float = 0.0
    heading: float = 90.0
    route_id: int = 0

    def __post_init__(self) -> None:
        self.flight_id = self.flight_id.strip().upper()
        if self.x == 0.0 and self.y == 0.0 and self.position in POSITIONS:
            px, py = POSITIONS[self.position]
            self.x = float(px)
            self.y = float(py)

    def set_position(self, position: str) -> None:
        """Update named position and sync SVG (x, y) coordinates if known."""
        self.position = position
        if position in POSITIONS:
            px, py = POSITIONS[position]
            self.x = float(px)
            self.y = float(py)

    def to_dict(self) -> dict[str, Any]:
        """Serialize aircraft state to a JSON-friendly dictionary."""
        return {
            "flight_id": self.flight_id,
            "airline": self.airline,
            "aircraft_type": self.aircraft_type,
            "direction": self.direction,
            "scheduled_time": self.scheduled_time,
            "status": self.status,
            "priority": self.priority,
            "priority_label": PRIORITY_LEVELS.get(self.priority, "Normal"),
            "emergency_category": self.emergency_category,
            "emergency_deadline_tick": self.emergency_deadline_tick,
            "ready_at_sec": self.ready_at_sec,
            "assigned_runway": self.assigned_runway,
            "position": self.position,
            "x": self.x,
            "y": self.y,
            "fuel_pct": self.fuel_pct,
            "fault_type": self.fault_type,
            "fault_severity": self.fault_severity,
            "alert_pending": self.alert_pending,
            "held_by_controller": self.held_by_controller,
            "fuel_warned": self.fuel_warned,
            "taxi_coords": self.taxi_coords or [],
            "movement_phase": self.movement_phase,
            "route_waypoints": self.route_waypoints,
            "waypoint_index": self.waypoint_index,
            "segment_progress": self.segment_progress,
            "speed_px_per_sec": self.speed_px_per_sec,
            "heading": self.heading,
            "route_id": self.route_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Aircraft:
        """Construct an Aircraft instance from a dictionary."""
        position = data.get("position")
        if not position:
            position = "APPROACH-N" if data.get("direction", DIRECTION_ARRIVAL) == DIRECTION_ARRIVAL else "STAND-1"
        return cls(
            flight_id=data["flight_id"],
            airline=data.get("airline", "Unknown"),
            aircraft_type=data.get("aircraft_type", "A320"),
            direction=data.get("direction", DIRECTION_ARRIVAL),
            scheduled_time=data.get("scheduled_time", "00:00"),
            status=data.get("status", STATUS_SCHEDULED),
            priority=int(data.get("priority", PRIORITY_NORMAL)),
            emergency_category=data.get("emergency_category"),
            emergency_deadline_tick=data.get("emergency_deadline_tick"),
            ready_at_sec=data.get("ready_at_sec"),
            assigned_runway=data.get("assigned_runway"),
            position=position,
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            fuel_pct=int(data.get("fuel_pct", 100)),
            fault_type=data.get("fault_type"),
            fault_severity=data.get("fault_severity"),
            alert_pending=bool(data.get("alert_pending", False)),
            held_by_controller=bool(data.get("held_by_controller", False)),
            fuel_warned=bool(data.get("fuel_warned", False)),
            taxi_coords=data.get("taxi_coords"),
            movement_phase=data.get("movement_phase", PHASE_OUTSIDE_RADAR),
            route_waypoints=list(data.get("route_waypoints") or []),
            waypoint_index=int(data.get("waypoint_index", 0)),
            segment_progress=float(data.get("segment_progress", 0.0)),
            speed_px_per_sec=float(data.get("speed_px_per_sec", 0.0)),
            heading=float(data.get("heading", 90.0)),
            route_id=int(data.get("route_id", 0)),
        )
