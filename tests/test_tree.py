"""Search-tree export used by the visualizer, and the server's plan endpoint."""
import unittest

from htn_starter.planner import greedy_plan, plan
from htn_starter.serve import list_scenarios, plan_request
from htn_starter.trace import Trace
from htn_starter.tree import build_tree
from htn_starter.world import State

ROPE_TRAP = State(wood=2, rope=1)


def tree_for(state, planner=plan, tasks=('retrieve_supplies',)):
    trace = Trace()
    result = planner(state, list(tasks), trace)
    return result, build_tree(trace, result)


def find(tree, name, status=None):
    return [n for n in tree['nodes'] if n['name'] == name and (status is None or n['status'] == status)]


class TreeTests(unittest.TestCase):
    def test_trace_text_is_unchanged_by_structured_events(self):
        trace = Trace()
        plan(ROPE_TRAP, ['retrieve_supplies'], trace)
        self.assertEqual(len(trace.events), len(trace.lines))
        self.assertTrue(all('[' + e['event'] + ']' in line for e, line in zip(trace.events, trace.lines)))

    def test_backtracking_tree(self):
        result, tree = tree_for(ROPE_TRAP)
        nodes = {n['id']: n for n in tree['nodes']}
        [raft] = find(tree, 'new_raft')
        self.assertEqual(raft['status'], 'backtracked')
        for name in ('build_raft', 'cross_raft'):
            [n] = find(tree, name)
            self.assertEqual(n['status'], 'rolledback')
            self.assertEqual(n['undone_by'], raft['id'])
            self.assertEqual(nodes[n['parent']]['name'], 'new_raft')
        [failed] = find(tree, 'collect_supplies', 'failed')
        self.assertEqual(failed['undone_by'], raft['id'])
        self.assertEqual(find(tree, 'repair_and_cross')[0]['status'], 'plan')
        # The final-plan primitives, in exploration order, are exactly the plan.
        actions = [n['name'] for n in tree['nodes'] if n['kind'] == 'primitive' and n['status'] == 'plan']
        self.assertEqual(actions, result)

    def test_every_node_has_a_valid_parent_and_playback_window(self):
        _, tree = tree_for(State(store_wood=2, rope=1))
        ids = {n['id'] for n in tree['nodes']}
        last = len(tree['steps']) - 1
        roots = [n for n in tree['nodes'] if n['parent'] is None]
        self.assertEqual([r['name'] for r in roots], ['retrieve_supplies'])
        for n in tree['nodes']:
            with self.subTest(node=n['name']):
                self.assertTrue(n['parent'] is None or n['parent'] in ids)
                self.assertLessEqual(0, n['reveal'])
                self.assertLessEqual(n['reveal'], n['resolve'])
                self.assertLessEqual(n['resolve'], last)
                self.assertIsNotNone(n['status'])
                self.assertEqual(tree['steps'][n['reveal']]['node'], n['id'])

    def test_greedy_tree_marks_where_it_gave_up(self):
        result, tree = tree_for(ROPE_TRAP, planner=greedy_plan)
        self.assertIsNone(result)
        self.assertEqual(find(tree, 'new_raft')[0]['status'], 'stuck')
        self.assertEqual(find(tree, 'collect_supplies')[0]['status'], 'failed')
        self.assertFalse(find(tree, 'repair_and_cross', 'plan'))
        self.assertFalse(any(n['status'] == 'backtracked' for n in tree['nodes']))

    def test_impossible_mission_has_no_plan_nodes(self):
        result, tree = tree_for(State(wood=1, rope=1))
        self.assertIsNone(result)
        self.assertFalse(any(n['status'] == 'plan' for n in tree['nodes']))
        self.assertEqual(find(tree, 'repair_and_cross')[0]['status'], 'skipped')


class ServerTests(unittest.TestCase):
    def test_lists_every_scenario(self):
        scenarios = list_scenarios()
        self.assertEqual(len(scenarios), 15)
        self.assertEqual({s['group'] for s in scenarios}, {'scenarios', 'extra'})

    def test_plan_request(self):
        body = plan_request({'state': {'wood': 2, 'rope': 1}})
        self.assertEqual(body['result'][1], 'repair_bridge')
        self.assertTrue(body['valid'])
        self.assertTrue(body['final_state']['supplies_collected'])
        greedy = plan_request({'state': {'wood': 2, 'rope': 1}, 'planner': 'greedy'})
        self.assertIsNone(greedy['result'])
        bridge = plan_request({'state': {'wood': 2}, 'mission': 'repair_bridge_and_return'})
        self.assertEqual(bridge['result'], ['move_to_riverbank', 'repair_bridge', 'move_to_camp'])
        self.assertTrue(bridge['valid'])

    def test_plan_request_rejects_bad_input(self):
        for payload in ({'state': {'wood': -1}}, {'state': {'colour': 'red'}},
                        {'planner': 'magic'}, {'mission': 'fly'}, []):
            with self.subTest(payload=payload), self.assertRaises((ValueError, TypeError)):
                plan_request(payload)


if __name__ == '__main__':
    unittest.main()
