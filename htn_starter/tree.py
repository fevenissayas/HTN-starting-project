"""Turn a planner Trace into a search tree for the frontend."""
from dataclasses import asdict
from .trace import Trace


def build_tree(trace: Trace, result: list[str] | None) -> dict:
    nodes: dict[int, dict] = {}
    steps = []

    def settle(node: dict, status: str, step: int, note: str) -> None:
        if node["status"] is None:
            node.update(status=status, resolve=step, note=note)

    for step, (event, line) in enumerate(zip(trace.events, trace.lines)):
        state = event.get("state")
        nid = event.get("node")
        steps.append({"event": event["event"], "line": line.strip(), "node": nid,
                      "state": asdict(state) if state is not None else None})
        if nid is None:
            continue
        node = nodes.get(nid)
        if node is None:
            node = nodes[nid] = {
                "id": nid, "parent": event.get("parent"), "kind": event["kind"],
                "name": event["method"] if event["kind"] == "method" else event["task"],
                "task": event["task"], "subtasks": event.get("subtasks"),
                "state": asdict(state), "reveal": step, "resolve": None,
                "status": None, "note": "",
            }
        kind = event["event"]
        if kind == "condition_failed":
            if event.get("greedy_stop"):
                settle(node, "stuck", step, event["detail"])
            elif node["kind"] == "method" and node["reveal"] == step:
                settle(node, "skipped", step, event["detail"])
            else:
                settle(node, "failed", step, event["detail"])
        elif kind == "backtrack":
            if event.get("exhausted"):
                settle(node, "failed", step, event["detail"])
            else:
                settle(node, "backtracked", step, event["detail"])
                for other in nodes.values():
                    if nid < other["id"] <= event["rolled_back_to"]:
                        other.setdefault("undone_by", nid)
                        settle(other, "rolledback", step,
                               f"undone when {node['task']}.{node['name']} was backtracked")

    last = len(steps) - 1
    final = "plan" if result is not None else "abandoned"
    for node in nodes.values():
        settle(node, final, last, "")
    return {"nodes": sorted(nodes.values(), key=lambda n: n["id"]), "steps": steps}
