"""Synthetic plant and reserved course layouts. Hidden parameters stay in the evaluator."""

import random

from .motion import BRAKE, ROLL_LOSS, Course, Pose, Surface, bounded_speed


def coefficients(terrain: int, drift: bool = False):
    return (
        (0.44, 0.35, 0.29)[terrain], (0.20, 0.26, 0.33)[terrain],
        (0.53, 0.39, 0.30)[terrain] - (0.16 if drift else 0),
        (0.18, 0.25, 0.30)[terrain],
        (0.38, 0.55, 0.87)[terrain], (0.84, 0.69, 0.54)[terrain],
    )


class Plant:
    def __init__(self, drift: bool):
        self.drift = drift

    def execute(self, course: Course, pose: Pose, command) -> Pose:
        surface = course.surface(pose.x)
        engine, uphill, brake, grade_help, slip, steering = coefficients(surface.terrain, self.drift)
        if command.skill == BRAKE:
            delta = -brake * command.effort - grade_help * surface.grade
        else:
            delta = engine * command.effort - uphill * surface.grade
        speed = bounded_speed(pose.speed + delta - ROLL_LOSS)
        distance = (pose.speed + speed) * 0.5
        lateral = slip * surface.curvature * distance**2 + steering * command.steer * distance
        return Pose(pose.x + distance, pose.y + lateral, speed)


def courses(count: int, two_stops: bool = False, *, seed: int | None = None):
    if seed is None:
        seed = 28600 if two_stops else 28610
    rng = random.Random(seed)
    for index in range(count):
        distance = rng.uniform(3.8, 6.0)
        grade = rng.uniform(-0.26, 0.24)
        curve = rng.choice((-1, 1)) * rng.uniform(0.23, 0.63)
        entry = Surface(index % 3, grade, curve, rng.uniform(0.24, 0.43))
        exit = Surface((index + 1) % 3, -grade * 0.7, -curve, rng.uniform(0.25, 0.46))
        targets = (distance, distance + rng.uniform(3.6, 5.2)) if two_stops else (distance,)
        limits = (distance + 0.5, targets[-1] + 0.8) if two_stops else (distance * 0.52, distance + 0.8)
        yield Course(tuple(zip(limits, (entry, exit), strict=True))), targets
