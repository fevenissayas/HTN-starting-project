"""Recursive HTN planning with backtracking, plus a greedy variant for comparison.

The planner works on an ordered agenda of pending tasks. It repeatedly takes
the first task:

* primitive: check preconditions by simulating the action on the current
  (immutable) state; on success continue with the new state, else fail.
* compound: try its methods in order. An applicable method's subtasks are
  placed in front of the remaining agenda, and the *whole rest of the mission*
  is planned from there. If anything later fails, the planner returns to this
  choice point with the state it had before (states are never mutated) and
  tries the next method. That is what lets a choice that was locally legal
  (building a raft) be undone when a later task (collecting supplies) fails.

Search policy:

* Cycles: a compound task reached again with the same state while it is still
  being decomposed (it is its own ancestor) is pruned as an ordinary failure.
* Limits: exceeding ``max_depth`` (decomposition depth) or ``max_expansions``
  (task expansions in total) raises ``SearchLimitReached``. That is not a proof
  that no plan exists, so it is kept separate from the ``None`` result.
"""
from collections.abc import Mapping
from dataclasses import dataclass

from .actions import ACTIONS, ActionError, apply_action
from .domain import METHODS, Method
from .trace import Trace
from .world import State

DEFAULT_MAX_DEPTH = 50
DEFAULT_MAX_EXPANSIONS = 10_000


class SearchLimitReached(RuntimeError):
    """The search safeguard stopped planning before the search space was exhausted."""


class UnknownTaskError(ValueError):
    """A task is neither a primitive action nor a compound task with methods."""


@dataclass(frozen=True)
class _Entry:
    task: str
    depth: int
    ancestors: frozenset[tuple[str, State]] = frozenset()
    parent: int | None = None  # search-tree id of the method that introduced this task


def _brief(s: State) -> str:
    raft = s.raft_location or "none"
    return (f"at {s.location}, wood={s.wood}, rope={s.rope}, store={s.store_wood}w/{s.store_rope}r, "
            f"bridge={'usable' if s.bridge_usable else 'broken'}, raft={raft}, "
            f"supplies={'yes' if s.supplies_collected else 'no'}")


class _Search:
    def __init__(self, trace: Trace, methods: Mapping[str, list[Method]], backtracking: bool,
                 max_depth: int, max_expansions: int):
        self.trace = trace
        self.methods = methods
        self.backtracking = backtracking
        self.max_depth = max_depth
        self.max_expansions = max_expansions
        self.expansions = 0
        self.last_failure = "no failure recorded"
        self.greedy_stop_reported = False
        self.next_node = 0

    def new_node(self) -> int:
        """Search-tree ids increase in exploration order (used by tree.py)."""
        self.next_node += 1
        return self.next_node

    def check_known(self, task: object) -> None:
        if not isinstance(task, str) or (task not in ACTIONS and task not in self.methods):
            raise UnknownTaskError(f"unknown task: {task!r}")

    def fail(self, reason: str, depth: int, **data) -> None:
        self.last_failure = reason
        self.trace.record("condition_failed", reason, depth, **data)

    def count(self, task: str, depth: int) -> None:
        self.expansions += 1
        if self.expansions > self.max_expansions:
            reason = f"expansion limit {self.max_expansions} reached at {task}"
        elif depth > self.max_depth:
            reason = f"depth limit {self.max_depth} reached at {task}"
        else:
            return
        self.trace.record("plan", f"search limit: {reason}; result unknown, not a proven failure")
        raise SearchLimitReached(reason)

    def solve(self, state: State, agenda: tuple[_Entry, ...]) -> list[str] | None:
        if not agenda:
            return []
        entry, rest = agenda[0], agenda[1:]
        task, depth = entry.task, entry.depth
        self.check_known(task)
        self.count(task, depth)
        node = self.new_node()
        info = dict(node=node, parent=entry.parent, task=task)

        if task in ACTIONS:
            try:
                after = apply_action(state, task)
            except ActionError as exc:
                self.fail(f"primitive {exc}", depth, kind="primitive", state=state, **info)
                return None
            self.trace.record("expand", f"{task} (primitive) -> {_brief(after)}", depth,
                              kind="primitive", state=after, **info)
            tail = self.solve(after, rest)
            return None if tail is None else [task, *tail]

        key = (task, state)
        if key in entry.ancestors:
            self.fail(f"{task}: cycle (same task and state already being decomposed); pruned", depth,
                      kind="compound", state=state, **info)
            return None
        self.trace.record("expand", f"{task} [{_brief(state)}]", depth,
                          kind="compound", state=state, **info)
        for method in self.methods[task]:
            name = method.__name__
            subtasks = method(state)
            minfo = dict(node=self.new_node(), parent=node, task=task, method=name,
                         kind="method", state=state)
            if subtasks is None:
                self.fail(f"{task}.{name}: conditions not met", depth, **minfo)
                continue
            subtasks = list(subtasks)
            for sub in subtasks:
                self.check_known(sub)
            self.trace.record("method", f"{task}.{name} -> {subtasks or '[] (nothing to do)'}", depth,
                              subtasks=subtasks, **minfo)
            children = tuple(_Entry(sub, depth + 1, entry.ancestors | {key}, minfo["node"])
                             for sub in subtasks)
            result = self.solve(state, children + rest)
            if result is not None:
                return result
            if not self.backtracking:
                if not self.greedy_stop_reported:
                    self.greedy_stop_reported = True
                    self.trace.record("condition_failed",
                                      f"greedy: committed to {task}.{name}, which failed later "
                                      f"({self.last_failure}); earlier choices are not revisited", depth,
                                      greedy_stop=True, **minfo)
                return None
            self.trace.record("backtrack", f"{task}.{name} failed later ({self.last_failure}); "
                                           f"restoring [{_brief(state)}] and trying next method", depth,
                              rolled_back_to=self.next_node, **minfo)
        self.last_failure = f"{task}: no remaining methods"
        self.trace.record("backtrack", f"{task}: no remaining methods", depth,
                          exhausted=True, kind="compound", state=state, **info)
        return None


def _run(state: State, tasks: list[str], trace: Trace, *, backtracking: bool,
         methods: Mapping[str, list[Method]], max_depth: int, max_expansions: int) -> list[str] | None:
    if not isinstance(state, State):
        raise TypeError("state must be a State")
    if not isinstance(tasks, (list, tuple)):
        raise TypeError("tasks must be a list of task names")
    search = _Search(trace, methods, backtracking, max_depth, max_expansions)
    for task in tasks:
        search.check_known(task)
    result = search.solve(state, tuple(_Entry(t, 0) for t in tasks))
    label = "HTN" if backtracking else "greedy"
    if result is None:
        trace.record("plan", f"{label} failure: no plan found ({search.last_failure})")
    elif not result:
        trace.record("plan", f"{label} success: [] (no actions needed)")
    else:
        trace.record("plan", f"{label} success: {result}")
    return result


def plan(state: State, tasks: list[str], trace: Trace, *,
         methods: Mapping[str, list[Method]] = METHODS,
         max_depth: int = DEFAULT_MAX_DEPTH,
         max_expansions: int = DEFAULT_MAX_EXPANSIONS) -> list[str] | None:
    """Return primitive action names, [] if nothing is needed, or None on failure.

    Raises SearchLimitReached if a search safeguard stops planning, and
    UnknownTaskError for a task name the domain does not define.
    """
    return _run(state, tasks, trace, backtracking=True, methods=methods,
                max_depth=max_depth, max_expansions=max_expansions)


def greedy_plan(state: State, tasks: list[str], trace: Trace, *,
                methods: Mapping[str, list[Method]] = METHODS,
                max_depth: int = DEFAULT_MAX_DEPTH,
                max_expansions: int = DEFAULT_MAX_EXPANSIONS) -> list[str] | None:
    """Same method order as plan(), but commits to the first applicable method.

    A method whose conditions fail is still skipped, but once a method is
    chosen it is never reconsidered, even when a later task fails.
    """
    return _run(state, tasks, trace, backtracking=False, methods=methods,
                max_depth=max_depth, max_expansions=max_expansions)
