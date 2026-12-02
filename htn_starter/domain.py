"""Compound tasks and ordered alternative methods for the island missions.

A method receives the *simulated* state at the moment its task is reached and
returns an ordered list of subtasks, or None when its conditions do not hold.
An empty list means "applicable, nothing to do". Methods only describe how to
decompose a task; the planner simulates primitive effects and backtracks.

Task hierarchy (methods listed in preference order):

retrieve_supplies                      main mission: supplies collected, back at camp
  mission_complete      at camp, supplies collected  -> []
  return_with_supplies  supplies collected           -> return_to_camp
  full_trip             supplies not collected       -> prepare_resources, reach_island,
                                                        collect_supplies, return_to_camp
prepare_resources
  gather_from_store     at camp, store not empty     -> gather_materials
  use_inventory         always                       -> []
reach_island
  already_on_island     on island                    -> []
  cross_from_riverbank  at riverbank                 -> cross_to_island
  walk_then_cross       at camp                      -> move_to_riverbank, cross_to_island
cross_to_island                        (at riverbank)
  existing_bridge       bridge usable                -> cross_bridge
  existing_raft         raft at riverbank            -> cross_raft
  new_raft              no raft, >=1 wood, >=1 rope  -> build_raft, cross_raft
  repair_and_cross      bridge broken, >=2 wood      -> repair_bridge, cross_bridge
return_to_camp
  already_at_camp       at camp                      -> []
  walk_from_riverbank   at riverbank                 -> move_to_camp
  bridge_back           on island, bridge usable     -> cross_bridge, move_to_camp
  raft_back             on island, raft on island    -> cross_raft, move_to_camp

repair_bridge_and_return               second mission: usable bridge, at camp
  bridge_ready          bridge usable                -> return_to_camp
  repair_then_return    bridge broken                -> prepare_resources, fix_bridge,
                                                        return_to_camp
fix_bridge
  already_usable        bridge usable                -> []
  repair_at_riverbank   at riverbank, >=2 wood       -> repair_bridge
  walk_and_repair       at camp, >=2 wood            -> move_to_riverbank, repair_bridge
  raft_over_and_repair  on island, raft on island,   -> cross_raft, repair_bridge
                        >=2 wood

new_raft is deliberately tried before repair_and_cross. It is locally legal
whenever there is wood and rope, but it consumes rope that collect_supplies
needs later, so the planner must sometimes backtrack out of it (scenario 02).
"""
from typing import Callable
from .world import State

Method = Callable[[State], list[str] | None]


# retrieve_supplies -----------------------------------------------------------

def mission_complete(s: State) -> list[str] | None:
    if s.location == "camp" and s.supplies_collected:
        return []
    return None


def return_with_supplies(s: State) -> list[str] | None:
    if s.supplies_collected:
        return ["return_to_camp"]
    return None


def full_trip(s: State) -> list[str] | None:
    if not s.supplies_collected:
        return ["prepare_resources", "reach_island", "collect_supplies", "return_to_camp"]
    return None


# prepare_resources -----------------------------------------------------------

def gather_from_store(s: State) -> list[str] | None:
    if s.location == "camp" and s.store_wood + s.store_rope > 0:
        return ["gather_materials"]
    return None


def use_inventory(s: State) -> list[str] | None:
    return []


# reach_island ----------------------------------------------------------------

def already_on_island(s: State) -> list[str] | None:
    if s.location == "island":
        return []
    return None


def cross_from_riverbank(s: State) -> list[str] | None:
    if s.location == "riverbank":
        return ["cross_to_island"]
    return None


def walk_then_cross(s: State) -> list[str] | None:
    if s.location == "camp":
        return ["move_to_riverbank", "cross_to_island"]
    return None


# cross_to_island -------------------------------------------------------------

def existing_bridge(s: State) -> list[str] | None:
    if s.location == "riverbank" and s.bridge_usable:
        return ["cross_bridge"]
    return None


def existing_raft(s: State) -> list[str] | None:
    if s.location == "riverbank" and s.raft_location == "riverbank":
        return ["cross_raft"]
    return None


def new_raft(s: State) -> list[str] | None:
    if s.location == "riverbank" and s.raft_location is None and s.wood >= 1 and s.rope >= 1:
        return ["build_raft", "cross_raft"]
    return None


def repair_and_cross(s: State) -> list[str] | None:
    if s.location == "riverbank" and not s.bridge_usable and s.wood >= 2:
        return ["repair_bridge", "cross_bridge"]
    return None


# return_to_camp --------------------------------------------------------------

def already_at_camp(s: State) -> list[str] | None:
    if s.location == "camp":
        return []
    return None


def walk_from_riverbank(s: State) -> list[str] | None:
    if s.location == "riverbank":
        return ["move_to_camp"]
    return None


def bridge_back(s: State) -> list[str] | None:
    if s.location == "island" and s.bridge_usable:
        return ["cross_bridge", "move_to_camp"]
    return None


def raft_back(s: State) -> list[str] | None:
    if s.location == "island" and s.raft_location == "island":
        return ["cross_raft", "move_to_camp"]
    return None


# repair_bridge_and_return ----------------------------------------------------

def bridge_ready(s: State) -> list[str] | None:
    if s.bridge_usable:
        return ["return_to_camp"]
    return None


def repair_then_return(s: State) -> list[str] | None:
    if not s.bridge_usable:
        return ["prepare_resources", "fix_bridge", "return_to_camp"]
    return None


# fix_bridge ------------------------------------------------------------------

def already_usable(s: State) -> list[str] | None:
    if s.bridge_usable:
        return []
    return None


def repair_at_riverbank(s: State) -> list[str] | None:
    if s.location == "riverbank" and not s.bridge_usable and s.wood >= 2:
        return ["repair_bridge"]
    return None


def walk_and_repair(s: State) -> list[str] | None:
    if s.location == "camp" and not s.bridge_usable and s.wood >= 2:
        return ["move_to_riverbank", "repair_bridge"]
    return None


def raft_over_and_repair(s: State) -> list[str] | None:
    if (s.location == "island" and s.raft_location == "island"
            and not s.bridge_usable and s.wood >= 2):
        return ["cross_raft", "repair_bridge"]
    return None


METHODS: dict[str, list[Method]] = {
    "retrieve_supplies": [mission_complete, return_with_supplies, full_trip],
    "prepare_resources": [gather_from_store, use_inventory],
    "reach_island": [already_on_island, cross_from_riverbank, walk_then_cross],
    "cross_to_island": [existing_bridge, existing_raft, new_raft, repair_and_cross],
    "return_to_camp": [already_at_camp, walk_from_riverbank, bridge_back, raft_back],
    "repair_bridge_and_return": [bridge_ready, repair_then_return],
    "fix_bridge": [already_usable, repair_at_riverbank, walk_and_repair, raft_over_and_repair],
}
