"""Unit tests for custom DSA structures: Queue, PriorityQueue, FlightRegistry, Stack, Graph, BST."""

from __future__ import annotations

import pytest

from config import (
    DIRECTION_ARRIVAL,
    DIRECTION_DEPARTURE,
    POSITIONS,
    PRIORITY_EMERGENCY,
    PRIORITY_LOW_FUEL,
    PRIORITY_NORMAL,
    STATUS_LANDING,
    STATUS_SCHEDULED,
    STATUS_WAITING_LANDING,
)
from dsa.bst_ds import ScheduleBST
from dsa.flight_registry import FlightRegistry
from dsa.graph_ds import AirportGraph
from dsa.priority_queue import LandingPriorityQueue
from dsa.queue_ds import AirportQueue
from dsa.stack_ds import UndoStack
from models.aircraft import Aircraft


# ---------------------------------------------------------------------------
# AirportQueue (FIFO Queue using collections.deque)
# ---------------------------------------------------------------------------


class TestAirportQueue:
    def test_empty_queue_behavior(self) -> None:
        q = AirportQueue()
        assert q.is_empty() is True
        assert q.size() == 0
        assert len(q) == 0
        assert q.peek() is None
        assert q.dequeue() is None
        assert q.to_list() == []

    def test_fifo_ordering(self) -> None:
        q = AirportQueue()
        q.enqueue("SKY101")
        q.enqueue("SKY202")
        q.enqueue("SKY303")

        assert q.is_empty() is False
        assert q.size() == 3
        assert len(q) == 3
        assert "SKY202" in q
        assert q.peek() == "SKY101"
        assert q.to_list() == ["SKY101", "SKY202", "SKY303"]

        assert q.dequeue() == "SKY101"
        assert q.dequeue() == "SKY202"
        assert q.peek() == "SKY303"
        assert q.dequeue() == "SKY303"
        assert q.is_empty() is True
        assert q.dequeue() is None

    def test_remove_and_clear(self) -> None:
        q = AirportQueue()
        for fid in ("FL1", "FL2", "FL3", "FL4"):
            q.enqueue(fid)

        assert q.remove("FL2") is True
        assert q.remove("MISSING") is False
        assert q.to_list() == ["FL1", "FL3", "FL4"]
        assert "FL2" not in q

        q.clear()
        assert q.is_empty() is True
        assert q.size() == 0

    def test_get_viz_data(self) -> None:
        q = AirportQueue()
        empty_viz = q.get_viz_data()
        assert empty_viz["front"] is None
        assert empty_viz["rear"] is None
        assert empty_viz["is_empty"] is True
        assert empty_viz["size"] == 0

        q.enqueue("A1")
        q.enqueue("A2")
        q.enqueue("A3")
        q.dequeue()

        viz = q.get_viz_data()
        assert viz["front"] == "A2"
        assert viz["rear"] == "A3"
        assert viz["items"] == ["A2", "A3"]
        assert viz["size"] == 2
        assert viz["is_empty"] is False
        assert viz["recent_operations"][0] == "DEQUEUE A1"


# ---------------------------------------------------------------------------
# LandingPriorityQueue (Min-Heap using heapq + O(log n) lazy deletion)
# ---------------------------------------------------------------------------


class TestLandingPriorityQueue:
    def test_empty_priority_queue(self) -> None:
        pq = LandingPriorityQueue()
        assert pq.is_empty() is True
        assert pq.size() == 0
        assert len(pq) == 0
        assert pq.peek() is None
        assert pq.pop() is None
        assert pq.to_sorted_list() == []

    def test_heapq_priority_ordering_and_fifo_tie_break(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("NORM-1", PRIORITY_NORMAL)
        pq.push("LOW-1", PRIORITY_LOW_FUEL)
        pq.push("NORM-2", PRIORITY_NORMAL)
        pq.push("EMERG-1", PRIORITY_EMERGENCY)
        pq.push("LOW-2", PRIORITY_LOW_FUEL)
        pq.push("EMERG-2", PRIORITY_EMERGENCY)

        assert pq.size() == 6
        assert "EMERG-1" in pq
        assert pq.peek() == "EMERG-1"

        popped = [pq.pop() for _ in range(6)]
        assert popped == [
            "EMERG-1",
            "EMERG-2",
            "LOW-1",
            "LOW-2",
            "NORM-1",
            "NORM-2",
        ]
        assert pq.is_empty() is True
        assert pq.pop() is None

    def test_emergency_deadline_tie_breaking(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("EMERG-LATE", PRIORITY_EMERGENCY, deadline_tick=10)
        pq.push("EMERG-URGENT", PRIORITY_EMERGENCY, deadline_tick=4)
        pq.push("EMERG-MID", PRIORITY_EMERGENCY, deadline_tick=7)

        assert [pq.pop() for _ in range(3)] == [
            "EMERG-URGENT",
            "EMERG-MID",
            "EMERG-LATE",
        ]

    def test_update_priority_lazy_deletion_o_log_n(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("SKY100", PRIORITY_NORMAL)
        pq.push("SKY200", PRIORITY_LOW_FUEL)
        pq.push("SKY300", PRIORITY_NORMAL)

        assert pq.peek() == "SKY200"

        # Upgrade SKY300 to Emergency -> lazy deletion pushes new tuple onto heap
        assert pq.update_priority("SKY300", PRIORITY_EMERGENCY, deadline_tick=5) is True
        assert pq.update_priority("UNKNOWN", PRIORITY_EMERGENCY) is False
        assert pq.peek() == "SKY300"
        assert pq.size() == 3

        # Snapshot must filter out stale entries
        snap = pq.get_heap_snapshot()
        assert len(snap["heap"]) == 3
        assert snap["sorted"][0]["flight_id"] == "SKY300"
        assert snap["sorted"][0]["deadline_tick"] == 5

        assert pq.pop() == "SKY300"
        assert pq.pop() == "SKY200"
        assert pq.pop() == "SKY100"
        assert pq.pop() is None

    def test_lazy_compaction_threshold(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("F1", PRIORITY_NORMAL)
        pq.push("F2", PRIORITY_NORMAL)
        # Repeated updates create stale entries until len(_heap) > 2*len(_active)+8 (=12)
        for i in range(15):
            pq.update_priority("F1", PRIORITY_LOW_FUEL if i % 2 == 0 else PRIORITY_NORMAL)
        assert len(pq._heap) <= 2 * pq.size() + 8
        assert pq.size() == 2

    def test_push_existing_updates_without_duplicate(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("SKY100", PRIORITY_NORMAL)
        pq.push("SKY200", PRIORITY_LOW_FUEL)
        pq.push("SKY100", PRIORITY_EMERGENCY)

        assert pq.size() == 2
        assert pq.pop() == "SKY100"
        assert pq.pop() == "SKY200"

    def test_remove_snapshot_and_clear(self) -> None:
        pq = LandingPriorityQueue()
        pq.push("A", PRIORITY_NORMAL)
        pq.push("B", PRIORITY_EMERGENCY)
        pq.push("C", PRIORITY_LOW_FUEL)

        snapshot = pq.get_heap_snapshot()
        assert snapshot["size"] == 3
        assert snapshot["is_empty"] is False
        assert [item["flight_id"] for item in snapshot["sorted"]] == ["B", "C", "A"]
        assert len(snapshot["heap"]) == 3
        root_node = snapshot["heap"][0]
        assert root_node["parent_index"] is None
        assert root_node["left_child"] == 1
        assert root_node["right_child"] == 2

        assert pq.remove("B") is True
        assert pq.remove("NOPE") is False
        assert pq.peek() == "C"

        pq.clear()
        assert pq.is_empty() is True
        assert pq.size() == 0


# ---------------------------------------------------------------------------
# FlightRegistry (HashMap wrapping Python dict)
# ---------------------------------------------------------------------------


class TestFlightRegistry:
