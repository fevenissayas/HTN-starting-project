"""Local web server for the search-tree visualizer (standard library only).

    python3 -m htn_starter.serve [--port 8000]

GET  /                 frontend/index.html and its static files
GET  /api/scenarios    every scenario in scenarios/ and scenarios/extra/
POST /api/plan         {"state": {...}, "mission": "...", "planner": "htn"|"greedy"}
"""
import argparse
from dataclasses import asdict
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from .missions import MISSIONS
from .planner import SearchLimitReached, greedy_plan, plan
from .scenarios import load_scenario
from .trace import Trace
from .tree import build_tree
from .validation import PlanValidationError, validate_plan
from .world import State

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
SCENARIO_DIRS = (ROOT / "scenarios", ROOT / "scenarios/extra")
PLANNERS = {"htn": plan, "greedy": greedy_plan}


def list_scenarios() -> list[dict]:
    scenarios = []
    for directory in SCENARIO_DIRS:
        for path in sorted(directory.glob("*.json")):
            s = load_scenario(path)
            scenarios.append({"name": s.name, "group": directory.name,
                              "expected_solvable": s.expected_solvable, "state": asdict(s.state)})
    return scenarios


def plan_request(payload: dict) -> dict:
    """Run one planner on one state; raises ValueError/TypeError for bad input."""
    if not isinstance(payload, dict):
        raise ValueError("request body must be a JSON object")
    mission = MISSIONS.get(payload.get("mission", "retrieve_supplies"))
    planner = PLANNERS.get(payload.get("planner", "htn"))
    if mission is None or planner is None:
        raise ValueError("unknown mission or planner")
    start = State(**payload.get("state", {}))
    trace = Trace()
    response = {"limit": None, "result": None, "valid": None, "validation_error": None,
                "final_state": None}
    try:
        result = planner(start, list(mission.tasks), trace)
    except SearchLimitReached as exc:
        result = None
        response["limit"] = str(exc)
    response["result"] = result
    if result is not None:
        try:
            response["final_state"] = asdict(validate_plan(start, result, goal=mission.goal))
            response["valid"] = True
        except PlanValidationError as exc:
            response.update(valid=False, validation_error=str(exc))
    response.update(build_tree(trace, result))
    return response


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND), **kwargs)

    def send_json(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/scenarios":
            self.send_json(200, {"scenarios": list_scenarios(), "missions": sorted(MISSIONS)})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/api/plan":
            self.send_json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            self.send_json(200, plan_request(json.loads(self.rfile.read(length) or b"{}")))
        except (ValueError, TypeError) as exc:
            self.send_json(400, {"error": str(exc)})


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"HTN tree visualizer: http://127.0.0.1:{args.port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
