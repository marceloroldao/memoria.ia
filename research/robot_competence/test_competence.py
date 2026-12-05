import unittest
from dataclasses import replace

from .benchmark import reference
from .motion import BRAKE, DRIVE, Command, Course, Pose, Status, StopGoal, Surface
from .search import Assessment, choose
from .simulator import Plant


class CompetenceTest(unittest.TestCase):
    def test_generic_search_can_use_new_actions_without_knowing_their_semantics(self):
        def assess(position):
            return Assessment(3 if position == 3 else -abs(3 - position), position == 3)

        one, _ = choose(0, (2,), lambda x, delta: x + delta, assess, 2)
        both, _ = choose(0, (2, 3), lambda x, delta: x + delta, assess, 2)

        self.assertEqual(one, 2)
        self.assertEqual(both, 3)

    def test_brake_registration_adds_commands_and_corrects_prediction_from_observation(self):
        library = reference(False)
        without_brake = replace(library, speed_skills=(library.speed_skills[0],))
        self.assertEqual({command.skill for command in without_brake.commands()}, {DRIVE})
        self.assertEqual({command.skill for command in library.commands()}, {DRIVE, BRAKE})
        course = Course(((8.0, Surface(1, -0.20, 0.33, 0.45)),))
        before = Pose(0.0, 0.0, 0.65)
        command = Command(BRAKE, 1.0)
        actual = Plant(True).execute(course, before, command)
        frozen = library.project(course, before, command)
        updated = library.observe(course, before, command, actual)
        after_update = updated.project(course, before, command)

        self.assertLess(abs(after_update.speed - actual.speed), abs(frozen.speed - actual.speed))
        self.assertEqual(updated.speed_skills[0], library.speed_skills[0])
        self.assertEqual(updated.lateral, library.lateral)

    def test_crossing_target_requires_low_speed_and_clearance(self):
        course = Course(((8.0, Surface(1, 0.0, 0.0, 0.30)),))
        goal = StopGoal(4.0)
        self.assertEqual(goal.status(course, Pose(4.0, 0.0, 0.05)), Status.ARRIVED)
        self.assertEqual(goal.status(course, Pose(4.0, 0.0, 0.2)), Status.MOVING)
        self.assertEqual(goal.status(course, Pose(4.0, 0.31, 0.05)), Status.CONTACT)
        self.assertEqual(goal.status(course, Pose(4.3, 0.0, 0.05)), Status.OVERSHOT)
