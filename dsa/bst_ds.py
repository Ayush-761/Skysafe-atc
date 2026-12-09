"""Binary Search Tree (BST) for chronological flight schedule and range queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class BSTNode:
    """Node in the ScheduleBST ordered by (scheduled_time, flight_id)."""

    key: tuple[str, str]
    scheduled_time: str
    flight_id: str
    airline: str
    direction: str
    status: str
    left: Optional[BSTNode] = None
    right: Optional[BSTNode] = None


class ScheduleBST:
    """Binary Search Tree supporting O(log n) avg insert, search, inorder, and range queries."""

    def __init__(self) -> None:
        self.root: Optional[BSTNode] = None
        self._size: int = 0

    def insert(
        self,
        scheduled_time: str,
        flight_id: str,
        airline: str,
        direction: str,
        status: str,
    ) -> None:
        """Insert or update a flight in the BST ordered by (scheduled_time, flight_id)."""
        key = (scheduled_time, flight_id.strip().upper())

        def _insert(node: Optional[BSTNode]) -> BSTNode:
            if node is None:
                self._size += 1
                return BSTNode(
                    key=key,
                    scheduled_time=scheduled_time,
                    flight_id=key[1],
                    airline=airline,
                    direction=direction,
                    status=status,
                )
            if key < node.key:
                node.left = _insert(node.left)
            elif key > node.key:
                node.right = _insert(node.right)
            else:
                node.airline = airline
                node.direction = direction
                node.status = status
            return node

        self.root = _insert(self.root)

    def update_flight(
        self,
        scheduled_time: str,
        flight_id: str,
        airline: str,
        direction: str,
        status: str,
    ) -> None:
        """Synchronize an existing flight's metadata in the BST."""
        self.insert(scheduled_time, flight_id, airline, direction, status)

    def delete(self, scheduled_time: str, flight_id: str) -> bool:
        """Delete a flight from the BST if present."""
        key = (scheduled_time, flight_id.strip().upper())
        removed = False

        def _min_node(n: BSTNode) -> BSTNode:
            while n.left is not None:
                n = n.left
            return n

        def _delete(node: Optional[BSTNode], target: tuple[str, str]) -> Optional[BSTNode]:
            nonlocal removed
            if node is None:
                return None
            if target < node.key:
                node.left = _delete(node.left, target)
            elif target > node.key:
                node.right = _delete(node.right, target)
            else:
                removed = True
                if node.left is None:
                    return node.right
                if node.right is None:
                    return node.left
                succ = _min_node(node.right)
                node.key = succ.key
                node.scheduled_time = succ.scheduled_time
                node.flight_id = succ.flight_id
                node.airline = succ.airline
                node.direction = succ.direction
                node.status = succ.status
                node.right = _delete(node.right, succ.key)
            return node

        self.root = _delete(self.root, key)
        if removed:
            self._size -= 1
        return removed

    def inorder(self) -> list[dict[str, Any]]:
        """Return all flights in sorted chronological order via In-Order Traversal."""
        result: list[dict[str, Any]] = []

        def _traverse(node: Optional[BSTNode]) -> None:
            if node is None:
                return
            _traverse(node.left)
            result.append(
                {
                    "scheduled_time": node.scheduled_time,
                    "flight_id": node.flight_id,
                    "airline": node.airline,
                    "direction": node.direction,
                    "status": node.status,
                }
            )
            _traverse(node.right)

        _traverse(self.root)
        return result

    def preorder(self) -> list[dict[str, Any]]:
        """Return all flights via Pre-Order Traversal (Root -> Left -> Right)."""
        result: list[dict[str, Any]] = []

        def _traverse(node: Optional[BSTNode]) -> None:
            if node is None:
                return
            result.append(
                {
                    "scheduled_time": node.scheduled_time,
                    "flight_id": node.flight_id,
                    "airline": node.airline,
                    "direction": node.direction,
                    "status": node.status,
                }
            )
            _traverse(node.left)
            _traverse(node.right)

        _traverse(self.root)
        return result

    def postorder(self) -> list[dict[str, Any]]:
        """Return all flights via Post-Order Traversal (Left -> Right -> Root)."""
        result: list[dict[str, Any]] = []

        def _traverse(node: Optional[BSTNode]) -> None:
            if node is None:
                return
            _traverse(node.left)
            _traverse(node.right)
            result.append(
                {
                    "scheduled_time": node.scheduled_time,
                    "flight_id": node.flight_id,
                    "airline": node.airline,
                    "direction": node.direction,
                    "status": node.status,
                }
            )

        _traverse(self.root)
        return result

    def update_record(
        self,
        old_time: Optional[str],
        new_time: str,
        flight_id: str,
        airline: str,
        direction: str,
        status: str,
    ) -> None:
        """Update a flight record cleanly, deleting the old key if scheduled_time changed."""
        if old_time and old_time != new_time:
            self.delete(old_time, flight_id)
        self.insert(new_time, flight_id, airline, direction, status)

    update_flight = update_record

    def range_query(self, start_time: str, end_time: str) -> list[dict[str, Any]]:
        """Return flights with start_time <= scheduled_time <= end_time using BST pruning."""
        result: list[dict[str, Any]] = []

        def _range(node: Optional[BSTNode]) -> None:
            if node is None:
                return
            if node.scheduled_time >= start_time:
                _range(node.left)
            if start_time <= node.scheduled_time <= end_time:
                result.append(
                    {
                        "scheduled_time": node.scheduled_time,
                        "flight_id": node.flight_id,
                        "airline": node.airline,
                        "direction": node.direction,
                        "status": node.status,
                    }
                )
            if node.scheduled_time <= end_time:
                _range(node.right)

        _range(self.root)
        return result

    def search(self, scheduled_time: str, flight_id: str) -> Optional[dict[str, Any]]:
        """Search for an exact (scheduled_time, flight_id) entry in O(log n) avg time."""
        key = (scheduled_time, flight_id.strip().upper())
        curr = self.root
        while curr is not None:
            if key < curr.key:
                curr = curr.left
            elif key > curr.key:
                curr = curr.right
            else:
                return {
                    "scheduled_time": curr.scheduled_time,
                    "flight_id": curr.flight_id,
                    "airline": curr.airline,
                    "direction": curr.direction,
                    "status": curr.status,
                }
        return None

    def search_by_time(self, scheduled_time: str) -> list[dict[str, Any]]:
        """Return all flights scheduled at the exact scheduled_time using BST pruning."""
        return self.range_query(scheduled_time, scheduled_time)

    def search_with_path(self, scheduled_time: str, flight_id: str) -> dict[str, Any]:
        """Search for (scheduled_time, flight_id) and return visited nodes + match."""
        key = (scheduled_time, flight_id.strip().upper())
        curr = self.root
        visited: list[dict[str, Any]] = []
        while curr is not None:
            direction = "MATCH" if key == curr.key else ("LEFT" if key < curr.key else "RIGHT")
            visited.append({
                "flight_id": curr.flight_id,
                "scheduled_time": curr.scheduled_time,
                "comparison": direction,
            })
            if key < curr.key:
                curr = curr.left
            elif key > curr.key:
                curr = curr.right
            else:
                return {
                    "found": True,
                    "visited": visited,
                    "match": {
                        "scheduled_time": curr.scheduled_time,
                        "flight_id": curr.flight_id,
                        "airline": curr.airline,
                        "direction": curr.direction,
                        "status": curr.status,
                    },
                }
        return {"found": False, "visited": visited, "match": None}

    def range_query_with_path(self, start_time: str, end_time: str) -> dict[str, Any]:
        """Run range query and record all visited nodes for BST visualization."""
        def _norm(t: str) -> str:
            t = t.strip()
            if ":" in t:
                p = t.split(":", 1)
                return f"{p[0].zfill(2)}:{p[1].zfill(2)}"
            return t

        start_time = _norm(start_time)
        end_time = _norm(end_time)
        if start_time > end_time:
            start_time, end_time = end_time, start_time

        visited: list[dict[str, Any]] = []
        matches: list[dict[str, Any]] = []

        def _range(node: Optional[BSTNode]) -> None:
            if node is None:
                return
            in_range = start_time <= node.scheduled_time <= end_time
            visited.append({
                "flight_id": node.flight_id,
                "scheduled_time": node.scheduled_time,
                "in_range": in_range,
            })
            if node.scheduled_time >= start_time:
                _range(node.left)
            if in_range:
                matches.append({
                    "scheduled_time": node.scheduled_time,
                    "flight_id": node.flight_id,
                    "airline": node.airline,
                    "direction": node.direction,
                    "status": node.status,
                })
            if node.scheduled_time <= end_time:
                _range(node.right)

        _range(self.root)
        return {"visited": visited, "matches": matches}

    def clear(self) -> None:
        """Clear all nodes from the BST."""
        self.root = None
        self._size = 0

    def size(self) -> int:
        """Return total number of nodes in the BST."""
        return self._size

    def get_viz_data(self) -> dict[str, Any]:
        """Return BST structure and sorted in-order traversal for the DSA Lab."""
        nodes: list[dict[str, Any]] = []

        def _collect(node: Optional[BSTNode], depth: int, side: str) -> None:
            if node is None:
                return
            nodes.append(
                {
                    "flight_id": node.flight_id,
                    "scheduled_time": node.scheduled_time,
                    "depth": depth,
                    "side": side,
                    "left": node.left.flight_id if node.left else None,
                    "right": node.right.flight_id if node.right else None,
                }
            )
            _collect(node.left, depth + 1, "L")
            _collect(node.right, depth + 1, "R")

        _collect(self.root, 0, "ROOT")
        return {
            "size": self._size,
            "root": self.root.flight_id if self.root else None,
            "nodes": nodes,
            "inorder": self.inorder(),
            "preorder": self.preorder(),
            "postorder": self.postorder(),
        }
