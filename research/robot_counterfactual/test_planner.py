import unittest

from .planner import Action, Event, Layout, State, plan, transition, updated_belief


class CounterfactualPlanningTest(unittest.TestCase):
    def test_probe_leads_to_different_actions_after_each_possible_reading(self):
        layout = Layout(north=2, south=2, bypass=6, look=1, budget=4)
        state = State(layout.budget)

        self.assertEqual(plan(layout, state, 0.5, 3).action, Action.LOOK)
        self.assertNotEqual(plan(layout, state, 0.5, 1).action, Action.LOOK)
        for blocked, open_gate in ((Action.NORTH, Action.SOUTH), (Action.SOUTH, Action.NORTH)):
            outcome = transition(layout, state, Action.LOOK, blocked)
            belief = updated_belief(Action.LOOK, outcome.event, 0.5)
            self.assertEqual(outcome.next_state.remaining, 3)
            self.assertEqual(plan(layout, outcome.next_state, belief, 3).action, open_gate)

    def test_direct_recovery_from_a_misleading_sensor_reading(self):
        layout = Layout(north=2, south=2, bypass=6, look=1, budget=5)
        post_probe = State(4, looked=True)
        false_belief = updated_belief(Action.LOOK, Event.SAW_NORTH_BLOCKED, 0.5)
        action = plan(layout, post_probe, false_belief, 3).action
        outcome = transition(layout, post_probe, action, Action.SOUTH)

        self.assertEqual(action, Action.SOUTH)
        self.assertEqual(outcome.event, Event.BLOCKED)
        corrected_belief = updated_belief(action, outcome.event, false_belief)
        self.assertEqual(plan(layout, outcome.next_state, corrected_belief, 3).action, Action.NORTH)

    def test_planner_uses_safe_bypass_when_probe_consumes_necessary_time(self):
        layout = Layout(north=5, south=5, bypass=4, look=1, budget=4)
        self.assertEqual(plan(layout, State(4), 0.5, 3).action, Action.BYPASS)


if __name__ == "__main__":
    unittest.main()
