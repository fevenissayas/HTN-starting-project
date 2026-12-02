"""CLI for the HTN planner (or its greedy variant) with independent plan validation."""
import argparse
from pathlib import Path
from .missions import MISSIONS
from .planner import SearchLimitReached, greedy_plan, plan
from .scenarios import load_scenario
from .trace import Trace
from .validation import PlanValidationError, validate_plan
from .world import display

DEFAULT = Path(__file__).resolve().parent.parent / "scenarios/02_bridge_repair.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--mission", choices=sorted(MISSIONS), default="retrieve_supplies",
                        help="top-level mission to plan (default: retrieve_supplies)")
    parser.add_argument("--greedy", action="store_true",
                        help="use the greedy planner (same method order, no backtracking)")
    args = parser.parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
    except (OSError, ValueError, TypeError) as exc:
        print(f"Scenario error: {exc}")
        return 1
    mission = MISSIONS[args.mission]
    # The scenario's expected flag describes the supply mission only.
    expected = scenario.expected_solvable if args.mission == "retrieve_supplies" else None
    planner = greedy_plan if args.greedy else plan
    print(f"Scenario: {scenario.name} (expected solvable: "
          f"{'n/a for this mission' if expected is None else expected})")
    print(f"Mission: {args.mission} | Planner: {'greedy' if args.greedy else 'HTN with backtracking'}")
    print(display(scenario.state))
    trace = Trace()
    try:
        result = planner(scenario.state, list(mission.tasks), trace)
    except SearchLimitReached as exc:
        print(f"\nPlanning trace:\n{trace.render()}")
        print(f"Search limit reached ({exc}); this is not a proven failure.")
        return 3
    print(f"\nPlanning trace:\n{trace.render()}")
    if result is None:
        print("Planner reported failure (None).")
        if expected:
            print("Unexpected failure: the scenario is expected to be solvable.")
        return 1 if expected else 0
    try:
        final = validate_plan(scenario.state, result, goal=mission.goal)
    except PlanValidationError as exc:
        print(f"Invalid plan: {exc}")
        return 1
    print(f"Validated plan: {result}\n{display(final)}")
    if expected is False:
        print("Unexpected success: inspect the scenario's expected result.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
