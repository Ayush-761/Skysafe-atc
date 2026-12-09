"""HashMap-based FlightRegistry wrapping a Python dict for O(1) average lookup."""

from __future__ import annotations

from typing import Any, Optional

from models.aircraft import Aircraft


class FlightRegistry:
    """HashMap (dict) registry mapping normalized flight_id -> Aircraft."""

    def __init__(self) -> None:
        self._flights: dict[str, Aircraft] = {}

    @staticmethod
    def _normalize_id(flight_id: str) -> str:
        return flight_id.strip().upper()

    def add_flight(self, aircraft: Aircraft) -> None:
        """Register a new Aircraft. Raises ValueError if flight_id already exists."""
        fid = self._normalize_id(aircraft.flight_id)
        if not fid:
            raise ValueError("flight_id cannot be empty.")
        if fid in self._flights:
            raise ValueError(f"Flight {fid} is already registered.")
        aircraft.flight_id = fid
        self._flights[fid] = aircraft

    def get_flight(self, flight_id: str) -> Optional[Aircraft]:
        """Return Aircraft for flight_id in O(1) average time, or None if not found."""
        return self._flights.get(self._normalize_id(flight_id))

    def update_status(self, flight_id: str, status: str, **kwargs: Any) -> Aircraft:
        """Update an aircraft's status and optional attributes (position, assigned_runway, etc.)."""
        fid = self._normalize_id(flight_id)
        aircraft = self._flights.get(fid)
        if aircraft is None:
            raise KeyError(f"Flight {fid} not found.")
        aircraft.status = status
        if "position" in kwargs and kwargs["position"] is not None:
            aircraft.set_position(kwargs.pop("position"))
        for key, value in kwargs.items():
            if hasattr(aircraft, key):
                setattr(aircraft, key, value)
        return aircraft

    def remove_flight(self, flight_id: str) -> Optional[Aircraft]:
        """Remove and return Aircraft for flight_id, or None if not present."""
        return self._flights.pop(self._normalize_id(flight_id), None)

    def search_by_prefix(self, query: str) -> list[Aircraft]:
        """Return all flights whose flight_id starts with the given query (case-insensitive)."""
        q = self._normalize_id(query)
        if not q:
            return self.list_all()
        return [
            ac
            for fid, ac in sorted(self._flights.items())
            if fid.startswith(q)
        ]

    def list_all(self) -> list[Aircraft]:
        """Return all registered Aircraft objects."""
        return list(self._flights.values())

    def size(self) -> int:
        """Return the number of registered flights."""
        return len(self._flights)

    def clear(self) -> None:
        """Remove all flights from the registry."""
        self._flights.clear()

    def get_viz_data(self, num_buckets: int = 16) -> dict[str, Any]:
        """Return HashMap keys and sample bucket indices (hash(key) % 16) for visualization."""
        buckets: list[dict[str, Any]] = [
            {"bucket": i, "entries": []} for i in range(num_buckets)
        ]
        entries: list[dict[str, Any]] = []
        for fid, ac in self._flights.items():
            slot = hash(fid) % num_buckets
            entry = {
                "key": fid,
                "bucket": slot,
                "status": ac.status,
                "priority": ac.priority,
                "direction": ac.direction,
            }
            buckets[slot]["entries"].append(entry)
            entries.append(entry)

        chaining_buckets: list[dict[str, Any]] = [
            {"bucket": i, "chain": []} for i in range(8)
        ]
        for fid, ac in self._flights.items():
            demo_slot = sum(ord(ch) for ch in fid) % 8
            chaining_buckets[demo_slot]["chain"].append(
                {
                    "key": fid,
                    "status": ac.status,
                    "priority": ac.priority,
                    "direction": ac.direction,
                }
            )

        return {
            "keys": list(self._flights.keys()),
            "size": len(self._flights),
            "num_buckets": num_buckets,
            "buckets": buckets,
            "entries": entries,
            "educational_chaining_demo": {
                "note": "Educational 8-bucket separate chaining demo (separate from Python dict)",
                "num_buckets": 8,
                "buckets": chaining_buckets,
            },
        }

    def __len__(self) -> int:
        return len(self._flights)

    def __contains__(self, flight_id: object) -> bool:
        if not isinstance(flight_id, str):
            return False
        return self._normalize_id(flight_id) in self._flights
