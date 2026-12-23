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
    def _make_aircraft(
        self,
        flight_id: str = "SKY101",
        direction: str = DIRECTION_ARRIVAL,
        status: str = STATUS_SCHEDULED,
    ) -> Aircraft:
        return Aircraft(
            flight_id=flight_id,
            airline="SkySafe Air",
            aircraft_type="A320",
            direction=direction,
            scheduled_time="10:00",
            status=status,
        )

    def test_add_get_and_normalization(self) -> None:
        reg = FlightRegistry()
        ac = self._make_aircraft("  sky101 ")
        reg.add_flight(ac)

        assert reg.size() == 1
        assert len(reg) == 1
        assert "sky101" in reg
        assert 123 not in reg  # type: ignore[operator]

        fetched = reg.get_flight("SKY101")
        assert fetched is not None
        assert fetched.flight_id == "SKY101"
        assert reg.get_flight("sky101") is fetched
        assert reg.get_flight("MISSING") is None

    def test_duplicate_or_empty_flight_id_raises(self) -> None:
        reg = FlightRegistry()
        reg.add_flight(self._make_aircraft("SKY101"))

        with pytest.raises(ValueError, match="already registered"):
            reg.add_flight(self._make_aircraft("sky101"))

        with pytest.raises(ValueError, match="cannot be empty"):
            reg.add_flight(self._make_aircraft("   "))

    def test_update_status_and_position(self) -> None:
        reg = FlightRegistry()
        reg.add_flight(self._make_aircraft("SKY202"))

        updated = reg.update_status(
            "sky202",
            STATUS_LANDING,
            position="RWY-09L-START",
            assigned_runway="RWY-09L",
            priority=PRIORITY_EMERGENCY,
        )
        assert updated.status == STATUS_LANDING
        assert updated.position == "RWY-09L-START"
        assert (updated.x, updated.y) == tuple(float(c) for c in POSITIONS["RWY-09L-START"])
        assert updated.assigned_runway == "RWY-09L"
        assert updated.priority == PRIORITY_EMERGENCY

        with pytest.raises(KeyError):
            reg.update_status("UNKNOWN", STATUS_WAITING_LANDING)

    def test_remove_search_and_viz_data(self) -> None:
        reg = FlightRegistry()
        reg.add_flight(self._make_aircraft("SKY101", DIRECTION_ARRIVAL))
        reg.add_flight(self._make_aircraft("SKY202", DIRECTION_DEPARTURE))
        reg.add_flight(self._make_aircraft("UAL404", DIRECTION_ARRIVAL))

        matches = reg.search_by_prefix("sky")
        assert [ac.flight_id for ac in matches] == ["SKY101", "SKY202"]
        assert len(reg.search_by_prefix("")) == 3
        assert reg.search_by_prefix("ZZZ") == []

        viz = reg.get_viz_data(num_buckets=16)
        assert viz["size"] == 3
        assert viz["num_buckets"] == 16
        assert set(viz["keys"]) == {"SKY101", "SKY202", "UAL404"}
        assert len(viz["buckets"]) == 16
        assert len(viz["entries"]) == 3
        for entry in viz["entries"]:
            assert 0 <= entry["bucket"] < 16
        assert "educational_chaining_demo" in viz
        assert viz["educational_chaining_demo"]["num_buckets"] == 8

        removed = reg.remove_flight("SKY202")
        assert removed is not None and removed.flight_id == "SKY202"
        assert reg.remove_flight("SKY202") is None
        assert reg.size() == 2

        reg.clear()
        assert reg.size() == 0
        assert reg.list_all() == []


# ---------------------------------------------------------------------------
# UndoStack (LIFO Stack)
# ---------------------------------------------------------------------------


class TestUndoStack:
    def test_push_pop_peek_and_capacity(self) -> None:
        st = UndoStack(max_size=3)
        assert st.is_empty() is True
        assert st.pop() is None
        assert st.peek() is None

        st.push("A1", 1, "14:00:10", {"tick": 1})
        st.push("A2", 2, "14:00:20", {"tick": 2})
        st.push("A3", 3, "14:00:30", {"tick": 3})
        st.push("A4", 4, "14:00:40", {"tick": 4})

        # Bounded deque(maxlen=3) evicted A1
        assert st.size() == 3
        assert len(st) == 3
        assert st.peek()["action"] == "A4"

        viz = st.get_viz_data()
        assert viz["top"] == "A4"
        assert [item["action"] for item in viz["items"]] == ["A4", "A3", "A2"]

        assert st.pop()["action"] == "A4"
        assert st.pop()["action"] == "A3"
        assert st.pop()["action"] == "A2"
        assert st.is_empty() is True

        st.push("A5", 5, "14:00:50", {"tick": 5})
        st.clear()
        assert st.is_empty() is True


# ---------------------------------------------------------------------------
# AirportGraph (BFS, DFS, Dijkstra)
# ---------------------------------------------------------------------------


class TestAirportGraph:
    def test_dijkstra_bfs_and_dfs(self) -> None:
        g = AirportGraph(POSITIONS)

        path, dist = g.dijkstra("RWY-09L-END", "STAND-6")
        assert path[0] == "RWY-09L-END"
        assert path[-1] == "STAND-6"
        assert dist > 0

        bfs_path = g.bfs_route("RWY-09L-END", "STAND-6")
        assert bfs_path[0] == "RWY-09L-END"
        assert bfs_path[-1] == "STAND-6"
        assert len(bfs_path) == 8

        assert g.bfs_route("RWY-09L-END", "RWY-09L-END") == ["RWY-09L-END"]
        assert g.bfs_route("MISSING", "STAND-6") == []

        reachable = g.dfs_reachable("TWY-A1") if "TWY-A1" in g.adj else g.dfs_reachable("TWY-A-1")
        assert "STAND-1" in reachable
        assert "STAND-8" in reachable
        assert "TWY-B-8" in reachable
        assert g.dfs_reachable("MISSING") == []

        viz = g.get_viz_data(last_route={"path": path, "distance": dist})
        assert viz["bfs_sample"] == bfs_path
        assert viz["reachable_count"] == len(reachable)
        assert "adjacency_matrix" in viz
        assert len(viz["adjacency_matrix"]["nodes"]) == viz["node_count"]
        assert "edge_list" in viz and len(viz["edge_list"]) == viz["edge_count"]

    def test_dijkstra_all_stands_and_queue_slots_to_all_runways(self) -> None:
        from config import DEP_QUEUE_SLOTS, RUNWAY_EXIT_NODE, RUNWAY_HOLD_SHORT, RUNWAY_IDS, STAND_POSITIONS

        g = AirportGraph(POSITIONS)

        for origin in [*STAND_POSITIONS, *DEP_QUEUE_SLOTS]:
            for rid in RUNWAY_IDS:
                hold_node = RUNWAY_HOLD_SHORT[rid]
                p_hold, d_hold = g.dijkstra(origin, hold_node)
                assert p_hold[0] == origin and p_hold[-1] == hold_node and d_hold > 0

                start_node = f"{rid}-START"
                p_start, d_start = g.dijkstra(origin, start_node)
                assert p_start[0] == origin and p_start[-1] == start_node and d_start > 0

        for rid in RUNWAY_IDS:
            for exit_node in (f"{rid}-END", RUNWAY_EXIT_NODE[rid]):
                for stand in STAND_POSITIONS:
                    p_stand, d_stand = g.dijkstra(exit_node, stand)
                    assert p_stand[0] == exit_node and p_stand[-1] == stand and d_stand > 0


# ---------------------------------------------------------------------------
# ScheduleBST (Binary Search Tree)
# ---------------------------------------------------------------------------


class TestScheduleBST:
    def test_insert_search_inorder_range_and_delete(self) -> None:
        bst = ScheduleBST()
        bst.insert("14:20", "SKY200", "SkySafe", "Arrival", "Scheduled")
        bst.insert("14:05", "SKY100", "SkySafe", "Arrival", "Waiting Landing")
        bst.insert("14:20", "SKY201", "SkySafe", "Departure", "Scheduled")
        bst.insert("14:45", "SKY300", "SkySafe", "Departure", "Waiting Departure")

        assert bst.size() == 4
        inorder = bst.inorder()
        assert [(n["scheduled_time"], n["flight_id"]) for n in inorder] == [
            ("14:05", "SKY100"),
            ("14:20", "SKY200"),
            ("14:20", "SKY201"),
            ("14:45", "SKY300"),
        ]

        # Exact search and search_by_time
        hit = bst.search("14:20", "sky200")
        assert hit is not None and hit["flight_id"] == "SKY200"
        assert bst.search("14:20", "NOPE") is None

        at_1420 = bst.search_by_time("14:20")
        assert [n["flight_id"] for n in at_1420] == ["SKY200", "SKY201"]

        # Range query
        ranged = bst.range_query("14:05", "14:20")
        assert [n["flight_id"] for n in ranged] == ["SKY100", "SKY200", "SKY201"]

        # Pre-order, Post-order, and get_viz_data
        preorder = bst.preorder()
        postorder = bst.postorder()
        assert preorder[0]["flight_id"] == "SKY200"
        assert postorder[-1]["flight_id"] == "SKY200"
        viz = bst.get_viz_data()
        assert viz["preorder"] == preorder
        assert viz["postorder"] == postorder

        # update_record deletes old key when scheduled_time changes
        bst.update_record("14:05", "14:55", "SKY100", "SkySafe", "Arrival", "Landing")
        assert bst.search("14:05", "SKY100") is None
        updated = bst.search("14:55", "SKY100")
        assert updated is not None and updated["status"] == "Landing"

        # Delete root / two-children node
        assert bst.delete("14:20", "SKY200") is True
        assert bst.delete("14:20", "NOPE") is False
        assert bst.size() == 3
        assert bst.search("14:20", "SKY200") is None
