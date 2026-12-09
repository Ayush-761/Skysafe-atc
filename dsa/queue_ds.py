"""Custom FIFO Queue implementation using collections.deque for departure scheduling."""

from __future__ import annotations

from collections import deque
from typing import Any, Optional


class AirportQueue:
    """FIFO Queue backed by collections.deque for O(1) enqueue and dequeue."""

    def __init__(self, max_history: int = 12) -> None:
        self._queue: deque[str] = deque()
        self._recent_operations: deque[str] = deque(maxlen=max_history)

    def enqueue(self, item: str) -> None:
        """Add an item to the rear of the queue in O(1) time."""
        self._queue.append(item)
        self._recent_operations.appendleft(f"ENQUEUE {item}")

    def dequeue(self) -> Optional[str]:
        """Remove and return the front item in O(1) time, or None if empty."""
        if not self._queue:
            return None
        item = self._queue.popleft()
        self._recent_operations.appendleft(f"DEQUEUE {item}")
        return item

    def peek(self) -> Optional[str]:
        """Return the front item without removing it, or None if empty."""
        return self._queue[0] if self._queue else None

    def remove(self, flight_id: str) -> bool:
        """Remove a specific flight_id from the queue if present."""
        try:
            self._queue.remove(flight_id)
            self._recent_operations.appendleft(f"REMOVE {flight_id}")
            return True
        except ValueError:
            return False

    def is_empty(self) -> bool:
        """Return True if the queue has no items."""
        return len(self._queue) == 0

    def size(self) -> int:
        """Return the number of items currently in the queue."""
        return len(self._queue)

    def clear(self) -> None:
        """Remove all items from the queue."""
        self._queue.clear()
        self._recent_operations.appendleft("CLEAR")

    def to_list(self) -> list[str]:
        """Return a snapshot list of items from front to rear."""
        return list(self._queue)

    def get_viz_data(self) -> dict[str, Any]:
        """Return structured visualization data for the DSA Visualization Lab."""
        items = list(self._queue)
        return {
            "front": items[0] if items else None,
            "rear": items[-1] if items else None,
            "items": items,
            "size": len(items),
            "is_empty": len(items) == 0,
            "recent_operations": list(self._recent_operations),
        }

    def __len__(self) -> int:
        return len(self._queue)

    def __contains__(self, item: object) -> bool:
        return item in self._queue
