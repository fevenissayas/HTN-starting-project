"""Small trace API; the planner controls when each event is emitted."""
from dataclasses import dataclass, field

EVENTS = {"expand", "method", "condition_failed", "backtrack", "plan"}


@dataclass
class Trace:
    lines: list[str] = field(default_factory=list)
    # Structured copy of each record, in the same order as lines (used by tree.py).
    events: list[dict] = field(default_factory=list)

    def record(self, event: str, detail: str, depth: int = 0, **data) -> None:
        if event not in EVENTS:
            raise ValueError(f"unknown trace event: {event}")
        if type(depth) is not int or depth < 0:
            raise ValueError("depth must be a nonnegative integer")
        self.lines.append(f"{'  ' * depth}[{event}] {detail}")
        self.events.append({"event": event, "detail": detail, "depth": depth, **data})

    def render(self) -> str:
        return "\n".join(self.lines) or "(no trace events yet)"
