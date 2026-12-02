# Island supplies: an HTN planning starter project

Python 3.10+ and the standard library only. Run commands from this project directory. No installation, external services, or graphics are needed.

The simulator was provided complete. The HTN planner, task hierarchy, greedy comparison, second mission, and planner tests are now implemented; see **[Solution](#solution)** at the end of this file.

## Run the starter

```sh
python3 --version
python3 -m htn_starter.demo
python3 -m unittest discover -s tests -v
python3 -m htn_starter.runner
python3 -m htn_starter.runner scenarios/03_new_raft.json
python3 -m htn_starter.runner --help
```

The demo manually executes a short action sequence and stops before completing the mission; it is not a planner. The runner exits 0 for a validated success or an expected failure, 1 for invalid input, an invalid plan, or a result that disagrees with the scenario expectation, and 3 when a search safeguard stops planning (not a proven failure).

## Already implemented

- `htn_starter/world.py`: immutable dataclass, state validation, readable display, mission check.
- `actions.py`: all eight actions and the `ACTIONS` registry.
- `scenarios.py` and `scenarios/`: strict JSON loader and seven public cases.
- `trace.py`: trace storage and formatting.
- `validation.py`: independent replay and final-goal checking.
- `demo.py`, `runner.py`, and `tests/test_simulator.py`: manual simulation, planner runner, and simulator tests.

## Complete world rules

Locations are `camp`, `riverbank`, and `island`. Camp and riverbank are directly connected. The riverbank and island can be crossed only using a usable bridge or a raft on your side. Materials are limited; there is no carrying limit and no replenishment.

State fields are `location`, inventory counts `wood` and `rope`, camp-store counts `store_wood` and `store_rope`, boolean `bridge_usable`, `raft_location` (`null`, `riverbank`, or `island` in JSON), and boolean `supplies_collected`. Counts must be nonnegative integers. The initial mission succeeds only when the character is at camp **and** supplies are collected.

| Action | Preconditions | Effects |
| --- | --- | --- |
| `gather_materials` | At camp; store contains wood or rope | Transfer all store materials to inventory; empty store |
| `move_to_riverbank` | At camp | Move to riverbank |
| `move_to_camp` | At riverbank | Move to camp |
| `repair_bridge` | At riverbank; bridge broken; at least 2 wood | Consume 2 wood; make bridge usable |
| `build_raft` | At riverbank; no raft anywhere; at least 1 wood and 1 rope | Consume 1 wood and 1 rope; put raft at riverbank |
| `cross_bridge` | At riverbank or island; bridge usable | Move to opposite side; consume nothing; raft stays where it is |
| `cross_raft` | At riverbank or island; raft on same side | Move character and raft to opposite side; consume nothing |
| `collect_supplies` | On island; at least 1 rope; supplies not collected | Mark supplies collected; keep the rope |

Every action checks all its preconditions before applying effects, returns a new `State` on success, and raises `ActionError` with a reason on failure. Input states never change, including after a failure. You may call `apply_action(state, name)` or a registry function. Unknown action names also raise `ActionError`. Invalid state construction raises `ValueError`.

## Remaining implementation and interfaces

1. **`htn_starter/domain.py`**: define the task hierarchy and methods. A task is a string. Primitive names are in `ACTIONS`; compound names are keys in `METHODS`. Each method accepts a simulated state and returns a list of subtasks or `None` if not applicable. An empty list is an applicable method that needs no work. Register alternative methods in preference order. Methods describe decomposition; the planner simulates primitive effects.
2. **`htn_starter/planner.py`**: implement `plan(state, tasks, trace) -> list[str] | None`. Return only primitive action names on success; return `None` on failure. `[]` is a successful empty plan. Use `result is None`, not truthiness, to detect failure. Do not mutate the input task list or starting state. Leave final execution to the runner's validator.
3. **`tests/test_planner.py`**: replace skipped placeholders with real assertions and remove skips. Add tests for alternative methods, later-task failure, empty tasks, unknown tasks, state preservation, and the chosen cycle/depth policy. Validate successful plans by replaying them. Do not equate a successful empty task list with achieving a mission goal.

Suggested compound tasks are `retrieve_supplies`, `reach_island`, `prepare_resources`, and `return_to_camp`. The main task should eventually reach the island, collect supplies, and return to camp. Strategies should follow the rules above; no completed methods or search implementation are provided.

Use `trace.record(event, detail, depth=0)` for `expand`, `method`, `condition_failed`, `backtrack`, and `plan`. Include task names, method names, failed reasons, and the final plan or failure. For example, `trace.record("expand", "retrieve_supplies", depth=0)`. The runner prints `trace.render()`. Explain both local failures and decisions revisited because a later task failed.

### Backtracking example

Use scenario 02: camp, broken bridge, no raft, two wood and one rope in inventory, empty store, no supplies collected. **Try the new-raft strategy before bridge repair.** Building a raft is initially legal but consumes the only rope. Collection then fails. The planner must revisit the earlier choice during planning and discover bridge repair, which preserves rope. Backtracking only when the method's initial conditions fail is insufficient. The failed branch must not consume resources in other branches or in the real starting state.

### Public scenarios

All begin at camp without collected supplies. The store is empty and no raft exists except where stated.

| File in `scenarios/` | Initial resources and infrastructure | Expected |
| --- | --- | --- |
| `01_working_bridge.json` | Usable bridge; 0 wood, 1 rope | Solvable |
| `02_bridge_repair.json` | Broken bridge; 2 wood, 1 rope | Solvable via repair |
| `03_new_raft.json` | Broken bridge; 1 wood, 2 rope | Solvable via raft |
| `04_insufficient_rope.json` | Broken bridge; 1 wood, 1 rope | Impossible |
| `05_camp_store.json` | Broken bridge; inventory 0 wood, 1 rope; store 2 wood | Solvable |
| `06_no_rope.json` | Usable bridge; no materials anywhere | Impossible |
| `07_existing_raft.json` | Broken bridge; raft at riverbank; 0 wood, 1 rope | Solvable |

To add a scenario, copy a JSON file, choose a descriptive filename and `name`, set `expected_solvable`, and edit all nine state fields. Keep exactly the three top-level keys shown in existing files. Run the runner with the new file path as its argument. The expected flag is evaluation metadata, never planner input. If you add files, update the simulator test that checks the seven-case public inventory, or keep custom cases in a separate directory.

## Remaining comparison and extension tasks

After HTN works, implement a greedy version using the **same method order** that never revisits an earlier method choice. The greedy implementation is also left unfinished. Compare outcomes and traces, especially scenario 02. Explain why local feasibility does not guarantee mission success; do not silently change strategy order to improve the greedy result.

Add a second mission, **`repair_bridge_and_return`**, using the existing actions and planner. Its goal is a usable bridge and a character at camp; collecting supplies is not required. Add or reuse domain methods, create tests, and pass a goal predicate to `validate_plan(start, plan, goal=...)`. The runner can also expose the new mission. Do not change the planning algorithm to support the mission. Consider an already usable bridge, available store materials, and insufficient wood.


## Solution

### Commands

```sh
python3 -m unittest discover -s tests -v                    # 32 tests (11 simulator, 13 planner, 8 tree/server)
python3 -m htn_starter.runner                               # scenario 02 with full trace
python3 -m htn_starter.runner scenarios/02_bridge_repair.json --greedy
python3 -m htn_starter.runner scenarios/05_camp_store.json --mission repair_bridge_and_return
python3 -m htn_starter.compare                              # HTN vs greedy on all 15 scenarios
python3 -m htn_starter.compare --traces traces              # regenerate traces/*.txt
```

### Files

- `htn_starter/domain.py`: compound tasks and ordered methods (hierarchy documented in the module docstring).
- `htn_starter/planner.py`: `plan()` (recursive HTN with backtracking) and `greedy_plan()` (same method order, no revisiting), plus `SearchLimitReached` and `UnknownTaskError`.
- `htn_starter/missions.py`: maps each mission to its top-level tasks and goal predicate.
- `htn_starter/compare.py`: side-by-side comparison table and trace export.
- `scenarios/extra/`: eight bonus scenarios (kept apart so the public seven-case inventory test still holds).
- `traces/`: HTN and greedy traces for every scenario.
- `tests/test_planner.py`: planner tests. `tests/test_tree.py`: search-tree export and server endpoint tests.
- `htn_starter/tree.py`, `htn_starter/serve.py`, `frontend/`: search-tree visualizer (see below).

### Task hierarchy

```
retrieve_supplies
  mission_complete      at camp with supplies          -> []
  return_with_supplies  supplies already collected     -> return_to_camp
  full_trip             otherwise                      -> prepare_resources, reach_island,
                                                          collect_supplies, return_to_camp
prepare_resources
  gather_from_store     at camp, store not empty       -> gather_materials
  use_inventory         always                         -> []
reach_island
  already_on_island / cross_from_riverbank / walk_then_cross (move_to_riverbank, cross_to_island)
cross_to_island         (preference order)
  existing_bridge       bridge usable                  -> cross_bridge
  existing_raft         raft on our side               -> cross_raft
  new_raft              no raft, >=1 wood, >=1 rope    -> build_raft, cross_raft
  repair_and_cross      bridge broken, >=2 wood        -> repair_bridge, cross_bridge
return_to_camp
  already_at_camp / walk_from_riverbank / bridge_back / raft_back
```

Reusing what exists comes first, then building. `new_raft` is deliberately tried before `repair_and_cross`, as required. Gathering from the store always comes first: there is no carrying limit, so having more materials never closes off an option. Each method only decides *whether* it applies and *which* subtasks to add, based on the simulated state at the moment its task is reached. Because decomposition is lazy, `cross_to_island` sees the wood gathered by `prepare_resources` earlier in the same plan. Nothing is hard-coded per scenario.

### Planner

`plan(state, tasks, trace)` keeps an ordered agenda of pending tasks and works on the first one:

- **Primitive:** it simulates `apply_action` on the current immutable state. If a precondition fails, that branch fails and `condition_failed` records the reason.
- **Compound:** it tries each method in order. When a method applies, its subtasks go in front of the *remaining agenda*, and the planner plans the rest of the mission from that point. If anything downstream fails, it returns to this choice point with the state it saved there, records `backtrack` with the downstream reason, and tries the next method. States are frozen dataclasses, so a failed branch cannot leak changes into other branches or into the caller's state.

How results are reported:

- **Success:** a list of action names.
- **No actions needed:** `[]`, which still counts as success.
- **No combination of methods works:** `None`.
- **Unknown task name:** raises `UnknownTaskError`. This is a domain bug, so it is never quietly treated as a planning failure.
- **No input is mutated.**

**Cycle and depth policy:**

- **Cycles:** if a compound task comes back with the same state while it is still its own ancestor, that branch is pruned as an ordinary failure.
- **Hard limits:** `max_depth` (50) and `max_expansions` (10,000) raise `SearchLimitReached` and add a `[plan] search limit ... not a proven failure` line to the trace. The runner exits with code 3 in that case. Hitting a limit means "not searched to the end", which is different from "proven impossible".

### Scenario 02 trace (abridged)

```
[method] cross_to_island.new_raft -> ['build_raft', 'cross_raft']
  [expand] build_raft (primitive) -> at riverbank, wood=1, rope=0, ...
  [expand] cross_raft (primitive) -> at island, wood=1, rope=0, ...
[condition_failed] primitive collect_supplies: need at least one rope to collect supplies
[backtrack] cross_to_island.new_raft failed later (...rope...); restoring [at riverbank, wood=2, rope=1, ...] and trying next method
[method] cross_to_island.repair_and_cross -> ['repair_bridge', 'cross_bridge']
...
[plan] HTN success: ['move_to_riverbank', 'repair_bridge', 'cross_bridge', 'collect_supplies', 'cross_bridge', 'move_to_camp']
```

Building the raft passes every one of its own preconditions. The failure only shows up two tasks later, in `collect_supplies`, after the raft has used the only rope. So it is not enough to backtrack only when a method's own conditions fail; the planner has to undo a choice that already succeeded. Full traces are in `traces/`.

### HTN vs greedy (`python3 -m htn_starter.compare`)

| Scenario | Expected | HTN | Greedy |
| --- | --- | --- | --- |
| 01_working_bridge | solvable | ok (5) | ok (5) |
| 02_bridge_repair | solvable | ok (6) | **fail** |
| 03_new_raft | solvable | ok (6) | ok (6) |
| 04_insufficient_rope | impossible | fail | fail |
| 05_camp_store | solvable | ok (7) | **fail** |
| 06_no_rope | impossible | fail | fail |
| 07_existing_raft | solvable | ok (5) | ok (5) |
| 08–15 (extra) | as listed below | all as expected | same as HTN |

`greedy_plan` uses the same methods in the same order. It skips methods whose conditions fail, but once it chooses a method it never reconsiders it. In 02 and 05 (2 wood and 1 rope, after gathering in 05), `new_raft` is the first applicable crossing, so greedy commits to it, crosses, and then cannot collect the supplies. Its trace ends with `greedy: committed to cross_to_island.new_raft, which failed later ... earlier choices are not revisited`. A method being *locally feasible* only means its own preconditions hold right now. It does not mean the resources it uses are not needed by a later task. Wherever greedy does succeed, its plan is identical to the HTN plan (this is tested). The method order was not changed to make greedy look better.

### Second mission: `repair_bridge_and_return`

Goal: the bridge is usable and the character is at camp (`world.bridge_mission_success`). The mission reuses `prepare_resources` and `return_to_camp` and adds `fix_bridge`, with methods `already_usable`, `repair_at_riverbank`, `walk_and_repair`, and `raft_over_and_repair`. The planner did not change. Tested cases:

- **Bridge already usable:** `[]`.
- **Bridge usable, character on the island:** returns over the bridge.
- **2 wood in inventory:** repairs the bridge.
- **2 wood only in the store:** gathers first, then repairs.
- **1 wood in inventory plus 1 in the store:** gathers first, then repairs.
- **On the island with a raft:** rafts over, repairs, and walks home.
- **Only 1 wood:** `None`.
- **Stuck on the island with no raft:** `None`.

Plans are validated with `validate_plan(start, plan, goal=bridge_mission_success)`. You can also run it with `runner --mission repair_bridge_and_return`.

### Extra scenarios (`scenarios/extra/`)

| File | Setup | Expected | Why |
| --- | --- | --- | --- |
| 08_store_rope_enables_raft | broken bridge; 1 wood, 1 rope; store 1 rope | solvable via raft | Same as 04 except for the store; gathering supplies the second rope |
| 09_raft_stuck_on_island | broken bridge; raft on island; 1 wood, 1 rope | impossible | Only one raft may exist and it is on the far side; 1 wood cannot repair |
| 10_raft_stuck_repair_instead | as 09 but 2 wood | solvable via repair | `new_raft` is blocked by the existing raft, so `repair_and_cross` is used |
| 11_rope_only_in_store | usable bridge; store 1 rope | solvable | Contrast with 06: the rope comes from the store |
| 12_stranded_with_raft | on island with supplies; raft on island | solvable (2 actions) | `return_with_supplies` skips the outbound trip |
| 13_stranded_no_crossing | on island with supplies; 5 wood, 5 rope; no raft; broken bridge | impossible | Building and repairing both need the riverbank |
| 14_raft_preferred_when_rope_spare | broken bridge; 3 wood, 2 rope | solvable via raft | Both strategies work; preference order picks the raft with no backtracking |
| 15_mission_already_complete | at camp with supplies | solvable, `[]` | Empty plan, and the goal really holds (unlike an empty task list) |

### Search-tree visualizer (prototype)

```sh
python3 -m htn_starter.serve            # then open http://127.0.0.1:8000/
python3 -m htn_starter.serve --port 8765
```

This is a local web page that draws the planner's search tree and replays it one step at a time. It uses only the standard library: `htn_starter/serve.py` runs the real `plan()` / `greedy_plan()`, and `frontend/` is plain HTML, CSS and JavaScript with no build step.

- **Tree:** compound tasks are square boxes and methods are pills, each with its alternatives; primitive actions are monospace boxes. Colours show each node's fate:
  - green: part of the final plan
  - red: failed
  - orange: a backtracked method
  - dashed tan: undone by backtracking
  - maroon: where greedy got stuck
  - dashed grey: method not applicable

  Hover a backtracked method to highlight the whole branch it undid. Click any node to jump to the step where it was explored and see its state.
- **Playback:** play/pause, step, slider and speed controls. Keyboard: ← → Home End Space. Nodes appear in exploration order, the current step's trace line is shown, and a small world view (camp, riverbank, river, island, bridge, raft, inventory) shows the simulated state at that moment.
- **Controls:** pick any of the 15 scenarios, either mission, and HTN or greedy. You can also edit the starting state to plan a custom case. The URL hash records the current view, e.g. `#scenario=02_bridge_repair&planner=greedy&step=19`.

`htn_starter/tree.py` builds the tree from structured trace events. `Trace.record` now also keeps an `events` list alongside the unchanged text lines, and the planner tags each event with a node id and parent id. The search itself is unchanged.

### Test results

```
$ python3 -m unittest discover -s tests -v
...
Ran 32 tests in 0.039s
OK
```

The planner tests cover:

- **Scenarios:** all public and extra scenarios, each success replayed through `validate_plan`, and the exact plans for the public cases.
- **Backtracking:** the order of events in the scenario 02 trace.
- **Method order:** alternative-method preference.
- **Later failures:** a task failing after an earlier task succeeded.
- **Empty results:** an empty task list versus achieving the mission goal.
- **Error cases:** unknown tasks, and that inputs are never mutated.
- **Search policy:** cycle pruning, and that depth/expansion limits are reported differently from failure.
- **Comparison and second mission:** the greedy comparison and the second mission.
