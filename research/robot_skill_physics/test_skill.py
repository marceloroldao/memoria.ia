import unittest
from math import hypot

from .skill import Move, Pose, Scene, Skills, choose, fit


class SkillModelTest(unittest.TestCase):
    def test_training_recovers_separate_effects_from_measurements(self):
        self.assertEqual(fit([(1, 0, 0.75), (1, -0.5, 0.5)]), (0.75, 0.5))
        self.assertEqual(fit([(0.25, 0, 0.125), (0.25, 1, 0.875)]), (0.5, 0.75))
        with self.assertRaises(ValueError):
            fit([(1, 0, 0.75), (1, 0, 0.5)])

    def test_forward_skill_changes_input_to_maneuver_skill(self):
        scene = Scene(0, 0.0, 0.5, 0.25, 4.0)
        move = Move(1.0, 0)
        slow = Skills((0.5, 0.5), (1.0, 0.5))
        fast = Skills((1.0, 0.5), slow.lateral)
        self.assertEqual(slow.predict(scene, move), Pose(0.5, 0.125))
        self.assertEqual(fast.predict(scene, move), Pose(1.0, 0.5))
        self.assertNotEqual(
            choose(scene, Pose(), slow, 3).move,
            choose(scene, Pose(), fast, 3).move,
        )

    def test_only_executed_measurement_corrects_estimate(self):
        scene = Scene(0, 0.2, -0.5, 0.25, 4.0)
        move = Move(1.0, 1)
        model = Skills((0.9, 0.5), (0.5, 0.75))
        measured = Pose(0.6, 0.22)
        before = model.predict(scene, move)
        choose(scene, Pose(), model, 3)
        self.assertEqual(model.predict(scene, move), before)
        after = model.observe(scene, move, measured).predict(scene, move)
        self.assertLess(
            hypot(after.progress - measured.progress, after.offset - measured.offset),
            hypot(before.progress - measured.progress, before.offset - measured.offset),
        )
