"""Custom LIFO Stack implementation for Undo Last Controller Action."""

from __future__ import annotations

from collections import deque
from typing import Any, Optional


class UndoStack:
    """Bounded LIFO Stack supporting O(1) push, pop, and peek."""

    def __init__(self, max_size: int = 25, max_history: int = 12) -> None:
        self._max_size = max_size
        self._stack: deque[dict[str, Any]] = deque(maxlen=max_size)
        self._recent_operations: deque[str] = deque(maxlen=max_history)

    def push(
        self,
        action: str,
        tick: int,
        time_str: str,
        snapshot: dict[str, Any],
    ) -> None:
        """Push a state snapshot onto the top of the stack in O(1) time."""
        entry = {
            "action": action,
            "tick": tick,
            "time_str": time_str,
            "snapshot": snapshot,
        }
        self._stack.append(entry)
        self._recent_operations.appendleft(f"PUSH {action}")

    def pop(self) -> Optional[dict[str, Any]]:
        """Pop and return the most recent snapshot in O(1) time, or None if empty."""
        if not self._stack:
            return None
        entry = self._stack.pop()
        self._recent_operations.appendleft(f"POP {entry['action']}")
        return entry

    def peek(self) -> Optional[dict[str, Any]]:
        """Return the top stack entry without removing it, or None if empty."""
        return self._stack[-1] if self._stack else None

    def is_empty(self) -> bool:
        """Return True if the stack has no entries."""
        return len(self._stack) == 0

    def size(self) -> int:
        """Return the number of entries currently on the stack."""
        return len(self._stack)

    def clear(self) -> None:
        """Remove all entries from the stack."""
        self._stack.clear()
        self._recent_operations.appendleft("CLEAR")

    def get_viz_data(self) -> dict[str, Any]:
        """Return structured LIFO visualization data (top-to-bottom) for the DSA Lab."""
        top_to_bottom = [
            {
                "index": idx,
                "action": item["action"],
                "tick": item["tick"],
                "time_str": item["time_str"],
            }
            for idx, item in enumerate(reversed(self._stack))
        ]
        top_entry = self.peek()
        return {
            "top": top_entry["action"] if top_entry else None,
            "items": top_to_bottom,
            "size": len(self._stack),
            "max_size": self._max_size,
            "is_empty": len(self._stack) == 0,
            "recent_operations": list(self._recent_operations),
        }

    def __len__(self) -> int:
        return len(self._stack)
