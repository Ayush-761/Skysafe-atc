"""Min-Heap Priority Queue implementation using Python's heapq for landing scheduling."""

from __future__ import annotations

import heapq
from typing import Any, Optional


class LandingPriorityQueue:
    """Min-heap Priority Queue storing (priority, deadline_key, seq_counter, flight_id).

    Lower priority integer means higher urgency (1=Emergency, 2=Low Fuel, 3=Normal).
    When two emergencies share priority 1, earlier deadline_tick wins (Earliest-Deadline-First).
    seq_counter breaks remaining ties in strict FIFO arrival order.
    """

    _NO_DEADLINE = 10**9

    def __init__(self) -> None:
        self._heap: list[tuple[int, int, int, str]] = []
        self._seq_counter: int = 0
        self._active: dict[str, tuple[int, int, int]] = {}

    def push(
        self,
        flight_id: str,
        priority: int,
        deadline_tick: Optional[int] = None,
    ) -> None:
        """Insert a flight_id with priority (and optional deadline_tick), or update if present."""
        if flight_id in self._active:
            self.update_priority(flight_id, priority, deadline_tick=deadline_tick)
            return
        self._seq_counter += 1
        d_key = deadline_tick if deadline_tick is not None else self._NO_DEADLINE
        entry = (priority, d_key, self._seq_counter, flight_id)
        heapq.heappush(self._heap, entry)
        self._active[flight_id] = (priority, d_key, self._seq_counter)

    def _discard_stale(self) -> None:
        """Discard any stale entries at the top of the heap."""
        while self._heap:
            priority, d_key, seq, flight_id = self._heap[0]
            if self._active.get(flight_id) == (priority, d_key, seq):
                break
            heapq.heappop(self._heap)

    def pop(self) -> Optional[str]:
        """Pop and return the highest-priority flight_id, or None if empty."""
        self._discard_stale()
        if not self._heap:
            return None
        _, _, _, flight_id = heapq.heappop(self._heap)
        self._active.pop(flight_id, None)
        return flight_id

    def peek(self) -> Optional[str]:
        """Return the highest-priority flight_id without removing it, or None if empty."""
        self._discard_stale()
        if not self._heap:
            return None
        return self._heap[0][3]

    def _compact_if_needed(self) -> None:
        """Compact stale entries only when heap size exceeds 2 * active + 8."""
        if len(self._heap) > 2 * len(self._active) + 8:
            self._heap = [
                (prio, dk, seq, fid)
                for fid, (prio, dk, seq) in self._active.items()
            ]
            heapq.heapify(self._heap)

    def update_priority(
        self,
        flight_id: str,
        new_priority: int,
        deadline_tick: Optional[int] = None,
    ) -> bool:
        """Update priority (and optional deadline_tick) in O(log n) using lazy deletion."""
        if flight_id not in self._active:
            return False
        self._seq_counter += 1
        new_seq = self._seq_counter
        d_key = deadline_tick if deadline_tick is not None else self._NO_DEADLINE
        self._active[flight_id] = (new_priority, d_key, new_seq)
        heapq.heappush(self._heap, (new_priority, d_key, new_seq, flight_id))
        self._compact_if_needed()
        return True

    def remove(self, flight_id: str) -> bool:
        """Remove a flight_id from the priority queue using lazy deletion."""
        if flight_id not in self._active:
            return False
        del self._active[flight_id]
        self._compact_if_needed()
        return True

    def is_empty(self) -> bool:
        """Return True if there are no active flights in the queue."""
        return len(self._active) == 0

    def size(self) -> int:
        """Return the number of active flights in the priority queue."""
        return len(self._active)

    def clear(self) -> None:
        """Remove all entries from the priority queue."""
        self._heap.clear()
        self._active.clear()
        self._seq_counter = 0

    def to_sorted_list(self) -> list[dict[str, Any]]:
        """Return active entries ordered by (priority, deadline_tick, seq_counter) without mutating heap."""
        ordered = sorted(
            (prio, dk, seq, fid) for fid, (prio, dk, seq) in self._active.items()
        )
        return [
            {
                "priority": prio,
                "deadline_tick": None if dk >= self._NO_DEADLINE else dk,
                "seq": seq,
                "flight_id": fid,
            }
            for prio, dk, seq, fid in ordered
        ]

    def get_heap_snapshot(self) -> dict[str, Any]:
        """Return raw heap array (with tree indices) and sorted view for the DSA Visualization Lab."""
        active_entries = [
            (prio, dk, seq, fid)
            for prio, dk, seq, fid in self._heap
            if self._active.get(fid) == (prio, dk, seq)
        ]
        n = len(active_entries)
        raw_heap = [
            {
                "index": idx,
                "parent_index": (idx - 1) // 2 if idx > 0 else None,
                "left_child": 2 * idx + 1 if 2 * idx + 1 < n else None,
                "right_child": 2 * idx + 2 if 2 * idx + 2 < n else None,
                "priority": prio,
                "deadline_tick": None if dk >= self._NO_DEADLINE else dk,
                "seq": seq,
                "flight_id": fid,
            }
            for idx, (prio, dk, seq, fid) in enumerate(active_entries)
        ]
        return {
            "heap": raw_heap,
            "sorted": self.to_sorted_list(),
            "size": len(self._active),
            "is_empty": len(self._active) == 0,
        }

    def __len__(self) -> int:
        return len(self._active)

    def __contains__(self, flight_id: object) -> bool:
        return flight_id in self._active
