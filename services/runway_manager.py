"""Runway management service for SKYSAFE ATC."""

from __future__ import annotations

from typing import Optional

from config import RUNWAY_AVAILABLE, RUNWAY_CLOSED, RUNWAY_IDS, RUNWAY_OCCUPIED
from models.runway import Runway


class RunwayManager:
    """Manages airport runways, preventing double occupancy and unsafe closures."""

    def __init__(self, runways: Optional[list[Runway]] = None) -> None:
        self._runways: dict[str, Runway] = {}
        if runways:
            for rwy in runways:
                self._runways[rwy.runway_id] = rwy
        else:
            for rid in RUNWAY_IDS:
                self._runways[rid] = Runway(runway_id=rid, name=rid)

    def get_runway(self, runway_id: str) -> Runway:
        """Return a Runway by ID, or raise KeyError if unknown."""
        rid = runway_id.strip().upper()
        if rid not in self._runways:
            raise KeyError(f"Runway {rid} not found.")
        return self._runways[rid]

    def list_runways(self) -> list[Runway]:
        """Return all managed Runway instances in order."""
        return list(self._runways.values())

    def get_available_runway(
        self, preferred_id: Optional[str] = None
    ) -> Optional[Runway]:
        """Return the preferred runway if available, or the first available runway."""
        if preferred_id is not None:
            rwy = self.get_runway(preferred_id)
            return rwy if rwy.is_available() else None
        for rwy in self._runways.values():
            if rwy.is_available():
                return rwy
        return None

    def assign_runway(
        self,
        flight_id: str,
        operation: str,
        runway_id: Optional[str] = None,
    ) -> Runway:
        """Assign an aircraft to a specific or first available runway."""
        fid = flight_id.strip().upper()
        for existing in self._runways.values():
            if existing.assigned_flight_id == fid:
                raise ValueError(
                    f"Flight {fid} is already assigned to runway {existing.runway_id}."
                )

        if runway_id is not None:
            target = self.get_runway(runway_id)
        else:
            target = self.get_available_runway()
            if target is None:
                raise ValueError("No available runways. All runways are occupied or closed.")

        target.assign(fid, operation)
        return target

    def release_runway(self, runway_id: str) -> Optional[str]:
        """Release an occupied runway and return the previously assigned flight_id."""
        rwy = self.get_runway(runway_id)
        if rwy.status == RUNWAY_CLOSED:
            raise ValueError(f"Runway {rwy.runway_id} is temporarily closed.")
        if rwy.assigned_flight_id is None:
            raise ValueError(f"Runway {rwy.runway_id} is not currently occupied.")
        return rwy.release()

    def toggle_close(self, runway_id: str) -> Runway:
        """Toggle a runway between Available and Temporarily Closed."""
        rwy = self.get_runway(runway_id)
        if rwy.assigned_flight_id is not None or rwy.status not in (
            RUNWAY_AVAILABLE,
            RUNWAY_CLOSED,
        ):
            raise ValueError(
                f"Cannot close runway {rwy.runway_id} while occupied or reserved by {rwy.assigned_flight_id}."
            )
        if rwy.status == RUNWAY_CLOSED:
            rwy.status = RUNWAY_AVAILABLE
        else:
            rwy.status = RUNWAY_CLOSED
        return rwy
