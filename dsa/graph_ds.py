"""Weighted Graph, BFS, DFS, and Dijkstra's Shortest Path for airport taxiway routing."""

from __future__ import annotations

from collections import deque
import heapq
from typing import Any, Optional


class AirportGraph:
    """Weighted undirected graph modeling runways, taxiway junctions, holds, and stands."""

    def __init__(self, positions: dict[str, tuple[int, int]]) -> None:
        self.positions = positions
        self.adj: dict[str, list[tuple[str, int]]] = {}
        self._edges: list[dict[str, Any]] = []
        self._build_default_taxiway_network()

    def add_edge(self, u: str, v: str, weight: Optional[int] = None) -> None:
        """Add an undirected weighted edge between two airport nodes."""
        if u not in self.positions or v not in self.positions:
            return
        if weight is None:
            ux, uy = self.positions[u]
            vx, vy = self.positions[v]
            weight = max(1, int(round(((ux - vx) ** 2 + (uy - vy) ** 2) ** 0.5)))

        self.adj.setdefault(u, []).append((v, weight))
        self.adj.setdefault(v, []).append((u, weight))
        self._edges.append({"from": u, "to": v, "weight": weight})

    def _build_default_taxiway_network(self) -> None:
        """Connect taxiway spines, perimeter cross-links, stands, queue slots, hold-shorts, and exits.

        No edge crosses TERMINAL-A (y=295..337, x=265..735) or unrelated runways.
        """
        # North Taxiway-A spine (y=255)
        twy_a_nodes = [
            "TWY-A-W", "TWY-A-1", "TWY-A-2", "TWY-A-3", "TWY-A-4",
            "TWY-A-5", "TWY-A-6", "TWY-A-7", "TWY-A-8", "TWY-A-E",
        ]
        for i in range(len(twy_a_nodes) - 1):
            self.add_edge(twy_a_nodes[i], twy_a_nodes[i + 1])

        # South Taxiway-B spine (y=385)
        twy_b_nodes = [
            "TWY-B-W", "TWY-B-1", "TWY-B-2", "TWY-B-3", "TWY-B-4",
            "TWY-B-5", "TWY-B-6", "TWY-B-7", "TWY-B-8", "TWY-B-E",
        ]
        for i in range(len(twy_b_nodes) - 1):
            self.add_edge(twy_b_nodes[i], twy_b_nodes[i + 1])

        # Perimeter cross-links around Terminal A (at x=250 and x=750)
        self.add_edge("TWY-A-W", "TWY-B-W")
        self.add_edge("TWY-A-E", "TWY-B-E")

        # 8 Stands at y=328 connect straight down to South Taxiway-B (y=385),
        # and route around TERMINAL-A (y=274..298) via TWY-A-W / TWY-A-E to Taxiway-A.
        for idx in range(1, 9):
            stand = f"STAND-{idx}"
            self.add_edge(f"TWY-B-{idx}", stand)

        # 8+4 Departure Queue & Overflow Slots connected to South Taxiway-B West
        dep_slots = [
            "DEP-Q-1", "DEP-Q-2", "DEP-Q-3", "DEP-Q-4",
            "DEP-Q-5", "DEP-Q-6", "DEP-Q-7", "DEP-Q-8",
            "DEP-OVERFLOW-1", "DEP-OVERFLOW-2", "DEP-OVERFLOW-3", "DEP-OVERFLOW-4",
        ]
        self.add_edge("TWY-B-W", dep_slots[0])
        for i in range(len(dep_slots) - 1):
            self.add_edge(dep_slots[i], dep_slots[i + 1])

        # Runway 09R (North Inner): hold-short at west, exit at east
        self.add_edge("TWY-A-W", "HOLD-SHORT-09R")
        self.add_edge("HOLD-SHORT-09R", "RWY-09R-START")
        self.add_edge("RWY-09R-END", "TWY-A-E")

        # Runway 09L (North Outer): perimeter hold-short & exit (do not cross 09R)
        self.add_edge("TWY-A-W", "HOLD-SHORT-09L")
        self.add_edge("HOLD-SHORT-09L", "RWY-09L-START")
        self.add_edge("RWY-09L-END", "RWY-09L-EXIT")
        self.add_edge("RWY-09L-EXIT", "TWY-A-E")

        # Runway 27L (South Inner): hold-short at east, exit at west
        self.add_edge("TWY-B-E", "HOLD-SHORT-27L")
        self.add_edge("HOLD-SHORT-27L", "RWY-27L-START")
        self.add_edge("RWY-27L-END", "TWY-B-W")

        # Runway 27R (South Outer): perimeter hold-short & exit (do not cross 27L)
        self.add_edge("TWY-B-E", "HOLD-SHORT-27R")
        self.add_edge("HOLD-SHORT-27R", "RWY-27R-START")
        self.add_edge("RWY-27R-END", "RWY-27R-EXIT")
        self.add_edge("RWY-27R-EXIT", "TWY-B-W")

    def dijkstra(self, start: str, target: str) -> tuple[list[str], int]:
        """Compute shortest path and total distance using Dijkstra's algorithm O((V+E) log V)."""
        eff_start = "DEP-Q-8" if start.startswith("DEP-OVERFLOW-") and start not in self.adj else start
        eff_target = "DEP-Q-8" if target.startswith("DEP-OVERFLOW-") and target not in self.adj else target

        if eff_start not in self.adj or eff_target not in self.adj:
            return ([target], 0)
        if start == target:
            return ([start], 0)
        if eff_start == eff_target:
            path = [eff_start]
            dist_val = 0
            if start != eff_start:
                path = [start] + path
                dist_val += 18
            if target != eff_target:
                path = path + [target]
                dist_val += 18
            return (path, dist_val)

        dist: dict[str, float] = {node: float("inf") for node in self.adj}
        prev: dict[str, Optional[str]] = {node: None for node in self.adj}
        dist[eff_start] = 0.0
        heap: list[tuple[float, str]] = [(0.0, eff_start)]

        while heap:
            cur_d, u = heapq.heappop(heap)
            if cur_d > dist[u]:
                continue
            if u == eff_target:
                break
            for v, w in self.adj.get(u, []):
                nd = cur_d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))

        if dist[eff_target] == float("inf"):
            return ([target], 0)

        path: list[str] = []
        curr: Optional[str] = eff_target
        while curr is not None:
            path.append(curr)
            curr = prev[curr]
        path.reverse()
        total_dist = int(round(dist[eff_target]))
        if start != eff_start:
            path = [start] + path
            total_dist += 18
        if target != eff_target:
            path = path + [target]
            total_dist += 18
        return (path, total_dist)

    def dijkstra_trace(self, start: str, target: str) -> dict[str, Any]:
        """Run Dijkstra's algorithm and return step-by-step trace for DSA visualization."""
        eff_start = "DEP-Q-8" if start.startswith("DEP-OVERFLOW-") and start not in self.adj else start
        eff_target = "DEP-Q-8" if target.startswith("DEP-OVERFLOW-") and target not in self.adj else target
        if eff_start not in self.adj or eff_target not in self.adj:
            return {"algorithm": "Dijkstra", "start": start, "target": target, "steps": [], "path": [], "distance": 0}

        dist: dict[str, float] = {node: float("inf") for node in self.adj}
        prev: dict[str, Optional[str]] = {node: None for node in self.adj}
        dist[eff_start] = 0.0
        heap: list[tuple[float, str]] = [(0.0, eff_start)]
        visited: list[str] = []
        visited_set: set[str] = set()
        steps: list[dict[str, Any]] = []

        while heap:
            cur_d, u = heapq.heappop(heap)
            if u in visited_set or cur_d > dist[u]:
                continue
            visited_set.add(u)
            visited.append(u)
            relaxed: list[dict[str, Any]] = []
            for v, w in sorted(self.adj.get(u, [])):
                nd = cur_d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
                    relaxed.append({"node": v, "new_dist": int(round(nd)), "via": u})
            steps.append({
                "current": u,
                "distance": int(round(cur_d)),
                "visited": list(visited),
                "relaxed": relaxed,
                "distances": {
                    k: (int(round(v)) if v != float("inf") else None)
                    for k, v in dist.items()
                    if v != float("inf")
                },
            })
            if u == eff_target:
                break

        path, total_dist = self.dijkstra(start, target)
        return {
            "algorithm": "Dijkstra",
            "start": start,
            "target": target,
            "steps": steps,
            "visited": visited,
            "path": path,
            "distance": total_dist,
        }

    def bfs_trace(self, start: str, target: Optional[str] = None) -> dict[str, Any]:
        """Run BFS and return step-by-step level-order trace for DSA visualization."""
        if start not in self.adj:
            return {"algorithm": "BFS", "start": start, "target": target, "steps": [], "visited": [], "path": []}
        queue: deque[str] = deque([start])
        visited_set: set[str] = {start}
        parent: dict[str, Optional[str]] = {start: None}
        visited_order: list[str] = []
        steps: list[dict[str, Any]] = []
        found = False
        while queue:
            u = queue.popleft()
            visited_order.append(u)
            discovered: list[str] = []
            for nbr, _ in sorted(self.adj.get(u, [])):
                if nbr not in visited_set:
                    visited_set.add(nbr)
                    parent[nbr] = u
                    queue.append(nbr)
                    discovered.append(nbr)
            steps.append({
                "current": u,
                "discovered": discovered,
                "queue": list(queue),
                "visited": list(visited_order),
            })
            if target and u == target:
                found = True
                break
        path: list[str] = []
        if target and (found or target in parent):
            curr: Optional[str] = target
            while curr is not None:
                path.append(curr)
                curr = parent.get(curr)
            path.reverse()
        return {
            "algorithm": "BFS",
            "start": start,
            "target": target,
            "steps": steps,
            "visited": visited_order,
            "path": path,
        }

    def dfs_trace(self, start: str, target: Optional[str] = None) -> dict[str, Any]:
        """Run DFS and return step-by-step depth-first trace for DSA visualization."""
        if start not in self.adj:
            return {"algorithm": "DFS", "start": start, "target": target, "steps": [], "visited": [], "path": []}
        visited_set: set[str] = set()
        visited_order: list[str] = []
        steps: list[dict[str, Any]] = []
        parent: dict[str, Optional[str]] = {start: None}
        stop = False

        def _dfs(u: str) -> None:
            nonlocal stop
            if stop:
                return
            visited_set.add(u)
            visited_order.append(u)
            nbrs = [nbr for nbr, _ in sorted(self.adj.get(u, [])) if nbr not in visited_set]
            steps.append({
                "current": u,
                "unvisited_neighbors": nbrs,
                "visited": list(visited_order),
            })
            if target and u == target:
                stop = True
                return
            for nbr, _ in sorted(self.adj.get(u, [])):
                if nbr not in visited_set and not stop:
                    parent[nbr] = u
                    _dfs(nbr)

        _dfs(start)
        path: list[str] = []
        if target and target in parent:
            curr: Optional[str] = target
            while curr is not None:
                path.append(curr)
                curr = parent.get(curr)
            path.reverse()
        return {
            "algorithm": "DFS",
            "start": start,
            "target": target,
            "steps": steps,
            "visited": visited_order,
            "path": path,
        }

    def find_nearest_stand(
        self,
        start: str,
        stand_candidates: list[str],
        occupied_stands: set[str],
    ) -> tuple[str, list[str], int]:
        """Select the free parking stand with minimum Dijkstra taxiway distance."""
        free = [s for s in stand_candidates if s not in occupied_stands]
        pool = free if free else stand_candidates

        best_stand = pool[0]
        best_path: list[str] = [best_stand]
        best_dist = 10**9

        for stand in pool:
            path, d = self.dijkstra(start, stand)
            if d < best_dist:
                best_dist = d
                best_stand = stand
                best_path = path

        return (best_stand, best_path, best_dist if best_dist < 10**9 else 0)

    def bfs_route(self, start: str, target: str) -> list[str]:
        """Compute minimum-hop path from start to target using BFS in O(V + E) time."""
        if start not in self.adj or target not in self.adj:
            return []
        if start == target:
            return [start]

        visited: set[str] = {start}
        parent: dict[str, Optional[str]] = {start: None}
        queue: deque[str] = deque([start])

        while queue:
            u = queue.popleft()
            if u == target:
                path: list[str] = []
                curr: Optional[str] = target
                while curr is not None:
                    path.append(curr)
                    curr = parent[curr]
                path.reverse()
                return path
            for v, _ in sorted(self.adj.get(u, [])):
                if v not in visited:
                    visited.add(v)
                    parent[v] = u
                    queue.append(v)
        return []

    def dfs_reachable(self, start: str) -> list[str]:
        """Return all nodes reachable from start using DFS in O(V + E) time."""
        if start not in self.adj:
            return []

        visited: set[str] = set()
        order: list[str] = []

        def _dfs(node: str) -> None:
            visited.add(node)
            order.append(node)
            for nbr, _ in sorted(self.adj.get(node, [])):
                if nbr not in visited:
                    _dfs(nbr)

        _dfs(start)
        return order

    def get_viz_data(
        self, last_route: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        """Return graph topology, BFS sample, DFS connectivity, and latest Dijkstra route."""
        adjacency = {
            node: [{"to": nbr, "weight": w} for nbr, w in sorted(nbrs)]
            for node, nbrs in sorted(self.adj.items())
        }
        bfs_sample: list[str] = []
        if last_route and last_route.get("path"):
            path = last_route["path"]
            if len(path) >= 1:
                bfs_sample = self.bfs_route(path[0], path[-1])

        start_node = "TWY-A-W" if "TWY-A-W" in self.adj else next(iter(self.adj), "")
        reachable_count = len(self.dfs_reachable(start_node)) if start_node else 0

        nodes = sorted(self.adj.keys())
        node_index = {n: i for i, n in enumerate(nodes)}
        matrix: list[list[int]] = [[0] * len(nodes) for _ in range(len(nodes))]
        for u, nbrs in self.adj.items():
            ui = node_index[u]
            for v, w in nbrs:
                vi = node_index[v]
                matrix[ui][vi] = w

        return {
            "node_count": len(self.adj),
            "edge_count": len(self._edges),
            "edges": self._edges,
            "edge_list": self._edges,
            "positions": {n: list(self.positions[n]) for n in nodes if n in self.positions},
            "adjacency": adjacency,
            "adjacency_matrix": {"nodes": nodes, "matrix": matrix},
            "last_route": last_route,
            "bfs_sample": bfs_sample,
            "reachable_count": reachable_count,
        }
