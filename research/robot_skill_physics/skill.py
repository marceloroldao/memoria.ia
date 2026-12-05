"""Composable local transition models for an observed navigation scene."""

from dataclasses import dataclass
from itertools import product
from math import fsum


@dataclass(frozen=True)
class Scene:
    terrain: int
    grade: float
    curvature: float
    clearance: float  # Maximum absolute lateral offset of the robot center.
    distance: float


@dataclass(frozen=True)
class Pose:
    progress: float = 0.0
    offset: float = 0.0


@dataclass(frozen=True)
class Move:
    power: float
    steer: int


MOVES = tuple(Move(power, steer) for power, steer in product((0.55, 1.0), (0, -1, 1)))


def fit(samples: list[tuple[float, float, float]]) -> tuple[float, float]:
    """Two-feature least-squares fit from measured transitions."""
    uu = fsum(u * u for u, _, _ in samples)
    uv = fsum(u * v for u, v, _ in samples)
    vv = fsum(v * v for _, v, _ in samples)
    uy = fsum(u * y for u, _, y in samples)
    vy = fsum(v * y for _, v, y in samples)
    det = uu * vv - uv * uv
    if det <= 1e-12:
        raise ValueError("training movements do not identify both coefficients")
    return (uy * vv - vy * uv) / det, (vy * uu - uy * uv) / det


def longitudinal_features(grade: float, move: Move) -> tuple[float, float]:
    return move.power, -grade * move.power


def lateral_features(curvature: float, move: Move, displacement: float) -> tuple[float, float]:
    return curvature * displacement**2, move.steer * displacement


def predict(weights: tuple[float, float], features: tuple[float, float]) -> float:
    return weights[0] * features[0] + weights[1] * features[1]


def correct(weights: tuple[float, float], features: tuple[float, float], measurement: float):
    residual = measurement - predict(weights, features)
    scale = 0.65 * residual / (0.02 + sum(value**2 for value in features))
    return weights[0] + scale * features[0], weights[1] + scale * features[1]


@dataclass(frozen=True)
class Skills:
    longitudinal: tuple[float, float]
    lateral: tuple[float, float]

    def predict(self, scene: Scene, move: Move) -> Pose:
        displacement = max(0.0, predict(self.longitudinal, longitudinal_features(scene.grade, move)))
        drift = predict(self.lateral, lateral_features(scene.curvature, move, displacement))
        return Pose(displacement, drift)

    def observe(self, scene: Scene, move: Move, measurement: Pose) -> "Skills":
        return Skills(
            correct(self.longitudinal, longitudinal_features(scene.grade, move), measurement.progress),
            correct(
                self.lateral, lateral_features(scene.curvature, move, measurement.progress),
                measurement.offset,
            ),
        )


def advance(pose: Pose, delta: Pose) -> Pose:
    return Pose(pose.progress + delta.progress, pose.offset + delta.offset)


@dataclass(frozen=True)
class Decision:
    move: Move
    alternatives: int


def choose(scene: Scene, pose: Pose, skills: Skills, remaining: int) -> Decision:
    """Expand trajectories on a local copy with a horizon of at most three moves."""
    alternatives = 0
    predictions = [(move, skills.predict(scene, move)) for move in MOVES]

    def search(current: Pose, depth: int) -> tuple[float, Move]:
        nonlocal alternatives
        best = None
        for move, delta in predictions:
            after = advance(current, delta)
            alternatives += 1
            margin_penalty = 0.25 * (after.offset / scene.clearance)**2
            if abs(after.offset) > scene.clearance:
                score = -20.0 - margin_penalty
            elif after.progress >= scene.distance:
                score = scene.distance + 2.0 - margin_penalty
            elif depth > 1:
                next_score, _ = search(after, depth - 1)
                score = next_score - 0.08 - 0.15 * margin_penalty
            else:
                score = after.progress - margin_penalty
            if best is None or score > best[0]:
                best = score, move
        return best

    _, move = search(pose, min(3, remaining))
    return Decision(move, alternatives)
