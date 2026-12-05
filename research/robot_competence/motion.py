"""A library of learned motion effects and the crossing-and-stop competence."""

from dataclasses import dataclass, replace
from enum import IntEnum
from itertools import product

from research.robot_skill_physics.skill import correct, lateral_features, predict

from .search import Assessment


DRIVE, BRAKE, MANEUVER = 1, 2, 3
ROLL_LOSS = 0.025
SPEED_LIMIT = 1.05


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    speed: float


@dataclass(frozen=True)
class Surface:
    terrain: int
    grade: float
    curvature: float
    clearance: float


@dataclass(frozen=True)
class Course:
    sections: tuple[tuple[float, Surface], ...]

    def surface(self, x: float) -> Surface:
        for limit, surface in self.sections:
            if x < limit:
                return surface
        return self.sections[-1][1]


@dataclass(frozen=True)
class Command:
    skill: int
    effort: float
    steer: int = 0


@dataclass(frozen=True)
class SpeedSkill:
    kind: int
    efforts: tuple[float, ...]
    coefficients: tuple[tuple[float, float], ...]

    def features(self, grade: float, effort: float) -> tuple[float, float]:
        return (-effort, -grade) if self.kind == BRAKE else (effort, -grade)

    def speed_after(self, pose: Pose, surface: Surface, command: Command) -> float:
        inputs = self.features(surface.grade, command.effort)
        delta = predict(self.coefficients[surface.terrain], inputs)
        return bounded_speed(pose.speed + delta - ROLL_LOSS)

    def observe(self, before: Pose, after: Pose, surface: Surface, command: Command) -> "SpeedSkill":
        if self.kind != BRAKE or not 0 < after.speed < SPEED_LIMIT:
            return self
        inputs = self.features(surface.grade, command.effort)
        terrain = surface.terrain
        updated = correct(self.coefficients[terrain], inputs, after.speed - before.speed + ROLL_LOSS)
        coefficients = tuple(updated if i == terrain else c for i, c in enumerate(self.coefficients))
        return replace(self, coefficients=coefficients)


def bounded_speed(value: float) -> float:
    return max(0.0, min(SPEED_LIMIT, value))


@dataclass(frozen=True)
class SkillLibrary:
    speed_skills: tuple[SpeedSkill, ...]
    lateral: tuple[tuple[float, float], ...]

    def commands(self) -> tuple[Command, ...]:
        return tuple(
            Command(skill.kind, effort, steer)
            for skill in self.speed_skills
            for effort, steer in product(skill.efforts, (0, -1, 1))
        )

    def project(self, course: Course, before: Pose, command: Command) -> Pose:
        surface = course.surface(before.x)
        model = next(skill for skill in self.speed_skills if skill.kind == command.skill)
        speed = model.speed_after(before, surface, command)
        displacement = (before.speed + speed) / 2
        inputs = lateral_features(surface.curvature, command, displacement)
        lateral = predict(self.lateral[surface.terrain], inputs)
        return Pose(before.x + displacement, before.y + lateral, speed)

    def observe(self, course: Course, before: Pose, command: Command, after: Pose) -> "SkillLibrary":
        surface = course.surface(before.x)
        return replace(self, speed_skills=tuple(
            skill.observe(before, after, surface, command) if skill.kind == command.skill else skill
            for skill in self.speed_skills
        ))


class Status(IntEnum):
    MOVING = 0
    ARRIVED = 1
    CONTACT = 2
    OVERSHOT = 3
    TIMEOUT = 4


@dataclass(frozen=True)
class StopGoal:
    center: float
    tolerance: float = 0.24
    max_speed: float = 0.075

    def status(self, course: Course, pose: Pose) -> Status:
        if abs(pose.y) > course.surface(pose.x).clearance:
            return Status.CONTACT
        if pose.x > self.center + self.tolerance:
            return Status.OVERSHOT
        if pose.x >= self.center - self.tolerance and pose.speed <= self.max_speed:
            return Status.ARRIVED
        return Status.MOVING

    def assess(self, course: Course, pose: Pose) -> Assessment:
        outcome = self.status(course, pose)
        if outcome == Status.ARRIVED:
            return Assessment(8.0 - abs(self.center - pose.x), True)
        if outcome != Status.MOVING:
            return Assessment(-12.0 - abs(pose.y) - abs(self.center - pose.x), True)
        distance = max(0.0, self.center - pose.x)
        lateral_fraction = pose.y / course.surface(pose.x).clearance
        return Assessment(
            -distance - 0.65 * pose.speed**2 / (0.33 + distance) - 0.16 * lateral_fraction**2,
            False,
        )
