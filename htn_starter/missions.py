"""Missions pair top-level HTN tasks with the goal predicate used for validation."""
from dataclasses import dataclass
from typing import Callable
from .world import State, bridge_mission_success, mission_success


@dataclass(frozen=True)
class Mission:
    tasks: tuple[str, ...]
    goal: Callable[[State], bool]


MISSIONS: dict[str, Mission] = {
    "retrieve_supplies": Mission(("retrieve_supplies",), mission_success),
    "repair_bridge_and_return": Mission(("repair_bridge_and_return",), bridge_mission_success),
}
