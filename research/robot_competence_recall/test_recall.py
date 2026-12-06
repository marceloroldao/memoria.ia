import unittest

from research.experiential_learning.experiments.prediction import Observation
from research.robot_competence.benchmark import reference
from research.robot_competence.motion import BRAKE, DRIVE, Command, Course, Pose, Status, StopGoal, Surface
from research.robot_skill_physics.benchmark import bits

from .benchmark import brake_confirms, deviates, project_candidate
from .catalog import HISTORY, Context, Pattern, learn_catalog, retrieve


def episode(name, orientation=1, outcome=Status.ARRIVED):
    actions = (Command(DRIVE, 0.5, orientation), Command(BRAKE, 0.5), Command(BRAKE, 1.0))
    for place, action in enumerate(actions):
        yield Observation(place, (
            10, 1, bits(0.1), bits(orientation * 0.4), bits(0.4),
            bits(4.0), bits(3.0), bits(orientation * 0.1), bits(0.6),
            action.skill, bits(action.effort), action.steer + 1,
        ), int(outcome if place == len(actions) - 1 else Status.MOVING), name)


class RecallTest(unittest.TestCase):
    def test_competence_requires_distinct_successful_training_witnesses(self):
        a = list(episode(f"{HISTORY}a"))
        b = list(episode(f"{HISTORY}b", orientation=-1))
        failed = list(episode(f"{HISTORY}failed", outcome=Status.CONTACT))
        evaluation = list(episode("eval/reserved"))
        none, _ = learn_catalog(a + a + b + failed + evaluation)
        self.assertEqual(none, ())

        c = list(episode(f"{HISTORY}c"))
        patterns, index = learn_catalog(a + b + c + failed + evaluation)
        self.assertEqual(len(patterns), 1)
        self.assertEqual(patterns[0].support, 3)
        context = Context(1, 0.1, -0.4, 0.4, 1.0, 0.6, -0.1)
        selected, _ = retrieve(index, context)
        self.assertEqual(selected, list(patterns))
        self.assertEqual(patterns[0].actions[0].steer, 1)
        incompatible, _ = retrieve(index, Context(2, 0.1, -0.4, 0.4, 1.0, 0.6, -0.1))
        self.assertEqual(incompatible, [])

    def test_projection_requires_stop_in_current_scene(self):
        course = Course(((10.0, Surface(0, 0.0, 0.0, 0.5)),))
        library = reference(False)
        pose = Pose(3.75, 0.0, 0.5)
        pattern = Pattern((Command(BRAKE, 1.0),) * 3, 3)
        accepted, checked = project_candidate(course, pose, StopGoal(4.0), library, pattern, 1, 3)
        self.assertEqual(checked, 1)
        self.assertEqual(accepted[-1][1], Pose(4.0, 0.0, 0.0))
        rejected, _ = project_candidate(course, pose, StopGoal(5.5), library, pattern, 1, 3)
        self.assertEqual(rejected, [])
        self.assertTrue(deviates(Pose(4.04, 0.0, 0.2), accepted[-1][1]))

    def test_confirmation_rejects_unmeasured_or_incompatible_braking(self):
        expected = Pose(0.4, 0.0, 0.25)
        self.assertTrue(brake_confirms(expected, Pose(0.4, 0.0, 0.27)))
        self.assertFalse(brake_confirms(expected, Pose(0.4, 0.0, 0.33)))
        self.assertFalse(brake_confirms(Pose(0.4, 0.0, 0), Pose(0.4, 0.0, 0)))
        course = Course(((10.0, Surface(0, 0.0, 0.0, 0.5)),))
        pattern = Pattern((Command(BRAKE, 1.0),) * 3, 3)
        path, work = project_candidate(
            course, Pose(3.75, 0.0, 0.5), StopGoal(4.0), reference(False), pattern, 1, 3, set(),
        )
        self.assertEqual((path, work), ([], 0))
