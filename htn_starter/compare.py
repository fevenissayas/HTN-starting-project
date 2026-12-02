"""Compare the backtracking HTN planner with the greedy planner on every scenario."""
import argparse
from pathlib import Path
from .planner import SearchLimitReached, greedy_plan, plan
from .scenarios import load_scenario
from .trace import Trace
from .validation import PlanValidationError, validate_plan

ROOT = Path(__file__).resolve().parent.parent
SCENARIO_DIRS = (ROOT / "scenarios", ROOT / "scenarios/extra")


def run(planner, scenario) -> tuple[str, Trace]:
    trace = Trace()
    try:
        result = planner(scenario.state, ["retrieve_supplies"], trace)
    except SearchLimitReached:
        return "limit", trace
    if result is None:
        return "fail", trace
    try:
        validate_plan(scenario.state, result)
    except PlanValidationError:
        return "INVALID", trace
    return f"ok ({len(result)} actions)", trace


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", type=Path, metavar="DIR",
                        help="write each scenario's HTN and greedy traces into DIR")
    args = parser.parse_args(argv)
    paths = [p for d in SCENARIO_DIRS for p in sorted(d.glob("*.json"))]
    print(f"{'scenario':36} {'expected':10} {'HTN':16} {'greedy':16}")
    mismatches = 0
    for path in paths:
        scenario = load_scenario(path)
        htn, htn_trace = run(plan, scenario)
        greedy, greedy_trace = run(greedy_plan, scenario)
        expected = "solvable" if scenario.expected_solvable else "impossible"
        if htn.startswith("ok") != scenario.expected_solvable:
            mismatches += 1
        note = "  <- greedy misses a plan" if htn.startswith("ok") and not greedy.startswith("ok") else ""
        print(f"{scenario.name:36} {expected:10} {htn:16} {greedy:16}{note}")
        if args.traces:
            args.traces.mkdir(parents=True, exist_ok=True)
            for label, trace in (("htn", htn_trace), ("greedy", greedy_trace)):
                (args.traces / f"{scenario.name}.{label}.txt").write_text(trace.render() + "\n")
    print(f"\nHTN disagreements with expectations: {mismatches}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
