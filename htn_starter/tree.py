"""Turn a planner Trace into a search tree for the frontend.

Every task attempt and method attempt is a node. Task nodes hang under the
method that introduced them; method nodes hang under their task. Node ids grow
in exploration order, so a backtrack over method M rolls back every node
created after M up to that moment.

Node statuses:
  plan         part of the final successful plan
  skipped      method whose conditions did not hold
  failed       primitive precondition failed, cycle pruned, or no methods left
  backtracked  method that was applied but failed later and was undone
  rolledback   explored under a backtracked method, then undone
  stuck        greedy committed to this method and gave up
  abandoned    left unfinished because the whole search failed

Each node also has ``reveal`` and ``resolve``: the step at which it first
appears and the step at which its final status is known, for playback.
Nodes explored inside a backtracked method's branch carry ``undone_by``, that
method's id (failed nodes too, e.g. the collection that triggered it).
"""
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
