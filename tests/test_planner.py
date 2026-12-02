"""Planner acceptance tests. Successful plans are always replayed with validate_plan."""
from dataclasses import asdict, replace
from pathlib import Path
import unittest

from htn_starter.domain import METHODS
from htn_starter.missions import MISSIONS
from htn_starter.planner import (SearchLimitReached, UnknownTaskError, greedy_plan, plan)
from htn_starter.scenarios import load_scenario
from htn_starter.trace import Trace
from htn_starter.validation import PlanValidationError, validate_plan
from htn_starter.world import State, bridge_mission_success, mission_success

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'
ROPE_TRAP = State(wood=2, rope=1)  # scenario 02


def solve(state, tasks=('retrieve_supplies',), planner=plan, **kwargs):
    trace = Trace()
    return planner(state, list(tasks), trace, **kwargs), trace


def index_of(lines, *fragments):
    """Index of the first trace line containing every fragment."""
    for i, line in enumerate(lines):
        if all(f in line for f in fragments):
            return i
    raise AssertionError(f'no trace line contains {fragments}:\n' + '\n'.join(lines))


class PlannerTests(unittest.TestCase):
    def assert_scenarios(self, directory, count):
        paths = sorted(directory.glob('*.json'))
        self.assertEqual(len(paths), count)
        for path in paths:
            scenario = load_scenario(path)
            with self.subTest(scenario=scenario.name):
                snapshot = asdict(scenario.state)
                result, trace = solve(scenario.state)
                self.assertEqual(asdict(scenario.state), snapshot)
                self.assertIn('[plan]', trace.lines[-1])
                if scenario.expected_solvable:
                    self.assertIsNotNone(result)
                    self.assertTrue(mission_success(validate_plan(scenario.state, result)))
                else:
                    self.assertIsNone(result)

    def test_public_scenarios(self):
        self.assert_scenarios(SCENARIOS, 7)

    def test_extra_scenarios(self):
        self.assert_scenarios(SCENARIOS / 'extra', 8)

    def test_expected_public_plans(self):
        expected = {
            '01_working_bridge': ['move_to_riverbank', 'cross_bridge', 'collect_supplies',
                                  'cross_bridge', 'move_to_camp'],
            '02_bridge_repair': ['move_to_riverbank', 'repair_bridge', 'cross_bridge',
                                 'collect_supplies', 'cross_bridge', 'move_to_camp'],
            '03_new_raft': ['move_to_riverbank', 'build_raft', 'cross_raft', 'collect_supplies',
                            'cross_raft', 'move_to_camp'],
            '05_camp_store': ['gather_materials', 'move_to_riverbank', 'repair_bridge',
                              'cross_bridge', 'collect_supplies', 'cross_bridge', 'move_to_camp'],
            '07_existing_raft': ['move_to_riverbank', 'cross_raft', 'collect_supplies',
                                 'cross_raft', 'move_to_camp'],
        }
        for name, actions in expected.items():
            with self.subTest(scenario=name):
                self.assertEqual(solve(load_scenario(SCENARIOS / f'{name}.json').state)[0], actions)

    def test_backtracking_trace(self):
        result, trace = solve(ROPE_TRAP)
        lines = trace.lines
        raft = index_of(lines, '[method]', 'cross_to_island.new_raft')
        built = index_of(lines, 'build_raft (primitive)')
        failed = index_of(lines, '[condition_failed]', 'collect_supplies', 'rope')
        backtrack = index_of(lines, '[backtrack]', 'cross_to_island.new_raft', 'failed later')
        repair = index_of(lines, '[method]', 'cross_to_island.repair_and_cross')
        self.assertLess(raft, built)
        self.assertLess(built, failed)
        self.assertLess(failed, backtrack)
        self.assertLess(backtrack, repair)
        # The failure happened in a later task, not in new_raft's own conditions.
        self.assertIn('restoring', lines[backtrack])
        self.assertIn('rope=1', lines[backtrack])
        self.assertIn("HTN success", lines[-1])
        final = validate_plan(ROPE_TRAP, result)
        self.assertNotIn('build_raft', result)
        self.assertEqual((final.wood, final.rope), (0, 1))
        self.assertEqual(ROPE_TRAP, State(wood=2, rope=1))

    def test_alternative_methods_follow_preference_order(self):
        # Both strategies work with spare rope: new_raft is preferred, no backtracking.
        result, trace = solve(State(wood=3, rope=2))
        self.assertIn('build_raft', result)
        self.assertFalse(any('[backtrack]' in line for line in trace.lines))
        # Existing infrastructure beats building anything.
        result, _ = solve(State(wood=3, rope=2, bridge_usable=True))
        self.assertEqual(result[:2], ['move_to_riverbank', 'cross_bridge'])
        result, _ = solve(State(wood=3, rope=2, raft_location='riverbank'))
        self.assertEqual(result[:2], ['move_to_riverbank', 'cross_raft'])
        # A raft stuck on the island blocks new_raft; repair is the only option.
        result, trace = solve(State(wood=2, rope=1, raft_location='island'))
        self.assertIn('repair_bridge', result)
        index_of(trace.lines, '[condition_failed]', 'cross_to_island.new_raft')

    def test_later_task_failure_is_reported(self):
        # Reaching the island succeeds, but there is no rope to collect with.
        result, trace = solve(State(bridge_usable=True))
        self.assertIsNone(result)
        index_of(trace.lines, '[expand]', 'cross_bridge (primitive)')
        index_of(trace.lines, '[condition_failed]', 'collect_supplies', 'rope')
        index_of(trace.lines, '[plan]', 'failure')
        # Scenario 04: the raft is legal, then collection fails, and repair needs 2 wood.
        result, trace = solve(State(wood=1, rope=1))
        self.assertIsNone(result)
        index_of(trace.lines, '[backtrack]', 'new_raft', 'failed later')
        index_of(trace.lines, '[condition_failed]', 'repair_and_cross')

    def test_planner_contract(self):
        # Empty task list: a successful empty plan, which is not the same as the mission goal.
        result, trace = solve(State(), tasks=())
        self.assertEqual(result, [])
        self.assertIsNotNone(result)
        self.assertFalse(mission_success(validate_plan(State(), result, goal=lambda s: True)))
        with self.assertRaises(PlanValidationError):
            validate_plan(State(), result)
        index_of(trace.lines, '[plan]', 'no actions needed')
        # A compound task already satisfied also yields [].
        done = State(supplies_collected=True)
        self.assertEqual(solve(done)[0], [])
        self.assertTrue(mission_success(validate_plan(done, [])))
        # Primitive tasks may be planned directly.
        self.assertEqual(solve(State(), tasks=['move_to_riverbank', 'move_to_camp'])[0],
                         ['move_to_riverbank', 'move_to_camp'])
        self.assertIsNone(solve(State(), tasks=['move_to_camp'])[0])
        # Impossible mission -> None, compared explicitly.
        self.assertIs(solve(State())[0], None)

    def test_inputs_are_not_mutated(self):
        start = replace(ROPE_TRAP, store_wood=1, store_rope=1)
        snapshot = asdict(start)
        tasks = ['retrieve_supplies']
        for planner in (plan, greedy_plan):
            result = planner(start, tasks, Trace())
            self.assertEqual(asdict(start), snapshot)
            self.assertEqual(tasks, ['retrieve_supplies'])
            self.assertIsNotNone(result)

    def test_unknown_tasks(self):
        for tasks in (['fly_to_island'], ['retrieve_supplies', 'missing'], [None]):
            with self.subTest(tasks=tasks), self.assertRaises(UnknownTaskError):
                solve(State(wood=2, rope=1), tasks=tasks)
        bad_domain = {'outer': [lambda s: ['nonexistent']]}
        with self.assertRaisesRegex(UnknownTaskError, 'nonexistent'):
            solve(State(), tasks=['outer'], methods=bad_domain)
        with self.assertRaises(TypeError):
            plan(State(), 'retrieve_supplies', Trace())

    def test_cycle_policy(self):
        # A method that re-adds its own task without changing the state is pruned.
        def again(s):
            return ['loop']

        def give_up(s):
            return None
        result, trace = solve(State(), tasks=['loop'], methods={'loop': [again, give_up]})
        self.assertIsNone(result)
        index_of(trace.lines, '[condition_failed]', 'loop: cycle')
        # Pruning a cycle lets the planner fall through to a working alternative.
        def done(s):
            return []
        result, _ = solve(State(), tasks=['loop'], methods={'loop': [again, done]})
        self.assertEqual(result, [])
        # The same task with a different state is not a cycle.
        def step(s):
            return ['move_to_riverbank', 'loop'] if s.location == 'camp' else []
        result, _ = solve(State(), tasks=['loop'], methods={'loop': [step]})
        self.assertEqual(result, ['move_to_riverbank'])

    def test_search_limits_are_not_ordinary_failure(self):
        with self.assertRaisesRegex(SearchLimitReached, 'depth limit'):
            solve(ROPE_TRAP, max_depth=1)
        with self.assertRaisesRegex(SearchLimitReached, 'expansion limit'):
            solve(ROPE_TRAP, max_expansions=5)
        trace = Trace()
        with self.assertRaises(SearchLimitReached):
            plan(ROPE_TRAP, ['retrieve_supplies'], trace, max_expansions=5)
        self.assertIn('not a proven failure', trace.lines[-1])
        # Generous limits still find the plan; the default limits are not tight.
        self.assertIsNotNone(solve(ROPE_TRAP, max_depth=3, max_expansions=100)[0])

    def test_greedy_comparison(self):
        htn, htn_trace = solve(ROPE_TRAP)
        greedy, greedy_trace = solve(ROPE_TRAP, planner=greedy_plan)
        self.assertIsNotNone(htn)
        validate_plan(ROPE_TRAP, htn)
        # Greedy takes new_raft (same method order), is legal locally, then cannot collect.
        self.assertIsNone(greedy)
        index_of(greedy_trace.lines, '[method]', 'cross_to_island.new_raft')
        index_of(greedy_trace.lines, 'greedy: committed to cross_to_island.new_raft')
        self.assertFalse(any('[backtrack]' in line for line in greedy_trace.lines))
        self.assertFalse(any('repair_and_cross ->' in line for line in greedy_trace.lines))
        index_of(htn_trace.lines, '[backtrack]', 'new_raft')
        # Wherever greedy succeeds it agrees with HTN, since both share method order.
        for path in sorted(SCENARIOS.glob('*.json')) + sorted((SCENARIOS / 'extra').glob('*.json')):
            state = load_scenario(path).state
            g, h = solve(state, planner=greedy_plan)[0], solve(state)[0]
            with self.subTest(scenario=path.stem):
                if g is not None:
                    self.assertEqual(g, h)
        # Scenario 05 hits the same trap after gathering the store's wood.
        store = load_scenario(SCENARIOS / '05_camp_store.json').state
        self.assertIsNone(solve(store, planner=greedy_plan)[0])
        self.assertIsNotNone(solve(store)[0])

    def test_second_mission(self):
        mission = MISSIONS['repair_bridge_and_return']
        self.assertIn('repair_bridge_and_return', METHODS)
        cases = [
            # (start, expected plan or None)
            (State(bridge_usable=True), []),
            (State(location='island', bridge_usable=True), ['cross_bridge', 'move_to_camp']),
            (State(wood=2), ['move_to_riverbank', 'repair_bridge', 'move_to_camp']),
            (State(store_wood=2), ['gather_materials', 'move_to_riverbank', 'repair_bridge',
                                   'move_to_camp']),
            (State(wood=1, store_wood=1), ['gather_materials', 'move_to_riverbank',
                                           'repair_bridge', 'move_to_camp']),
            (State(location='island', wood=2, raft_location='island'),
             ['cross_raft', 'repair_bridge', 'move_to_camp']),
            (State(wood=1, rope=5), None),
            (State(location='island', wood=2), None),
        ]
        for start, expected in cases:
            with self.subTest(start=start):
                result, _ = solve(start, tasks=mission.tasks)
                self.assertEqual(result, expected)
                if result is not None:
                    final = validate_plan(start, result, goal=bridge_mission_success)
                    self.assertTrue(final.bridge_usable and final.location == 'camp')
        # The second mission's goal differs from the supply mission's.
        result, _ = solve(State(wood=2), tasks=mission.tasks)
        with self.assertRaises(PlanValidationError):
            validate_plan(State(wood=2), result)


if __name__ == '__main__':
    unittest.main()
