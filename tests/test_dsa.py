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
