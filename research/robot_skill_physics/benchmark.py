"""Learn two dynamics separately, plan on unseen scenes, and verify BDR replay."""

import argparse
import hashlib
import json
import random
import struct
from dataclasses import dataclass
from math import hypot
from pathlib import Path

from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.prediction import Observation

from .skill import (
    MOVES, Move, Pose, Scene, Skills, advance, choose, fit, lateral_features,
    longitudinal_features,
)


DRIVE, MANEUVER, EVAL = 1, 2, 3
TERRAINS = range(3)
BUDGET = 11
ARMS = ("pooled", "drive_only", "maneuver_only", "composed", "adaptive", "oracle")
REGIMES = ("matched", "changed_surface")


@dataclass(frozen=True)
class Plant:
    grip: float
    drag: float
    drift: float
    steering: float

    def execute(self, scene: Scene, move: Move) -> Pose:
        advance = move.power * (self.grip - self.drag * scene.grade)
        drift = self.drift * scene.curvature * advance**2 + self.steering * move.steer * advance
        return Pose(advance, drift)


def plant(terrain: int, variation: float, changed: bool = False) -> Plant:
    return Plant(
        (0.97, 0.76, 0.62)[terrain] + variation - (0.16 if changed else 0),
        (0.32, 0.49, 0.60)[terrain],
        (0.29, 0.75, 1.34)[terrain] * (1.65 if changed else 1.0) - variation,
        (0.82, 0.62, 0.41)[terrain] * (0.92 if changed else 1.0),
    )


def bits(value: float) -> int:
    return int.from_bytes(struct.pack(">d", value), "big")


def number(address: int) -> float:
    return struct.unpack(">d", address.to_bytes(8, "big"))[0]


def record(journal: ObservationJournal, prefix: tuple[int, ...], outcome: int, episode: str):
    journal.append(Observation(journal.count, prefix, outcome, episode))


def train(journal: ObservationJournal):
    rng = random.Random(24881)
    for terrain in TERRAINS:
        for index in range(30):
            machine = plant(terrain, rng.uniform(-0.035, 0.035))
            power = (0.55, 1.0)[index % 2]
            scene = Scene(terrain, rng.uniform(0.0, 0.32), 0.0, 2.0, 10.0)
            measurement = machine.execute(scene, Move(power, 0))
            record(journal, (DRIVE, terrain, bits(scene.grade), bits(power)),
                   bits(measurement.progress), f"drive/{terrain}/{index}")
        for index in range(36):
            machine = plant(terrain, rng.uniform(-0.035, 0.035))
            move = MOVES[index % len(MOVES)]
            scene = Scene(terrain, 0.0, rng.uniform(-0.8, 0.8), 2.0, 10.0)
            measurement = machine.execute(scene, move)
            record(journal, (MANEUVER, terrain, bits(scene.curvature),
                             move.steer + 1, bits(measurement.progress)),
                   bits(measurement.offset), f"maneuver/{terrain}/{index}")


def learn(journal: ObservationJournal) -> tuple[dict[int, Skills], Skills]:
    rows = {skill: {terrain: [] for terrain in TERRAINS} for skill in (DRIVE, MANEUVER)}
    for observation in journal.observations():
        skill, terrain, *features = observation.prefix
        if skill == EVAL:
            break
        if skill == DRIVE:
            grade, power = map(number, features)
            inputs = longitudinal_features(grade, Move(power, 0))
        else:
            curve, steer, dx = features
            inputs = lateral_features(number(curve), Move(0, steer - 1), number(dx))
        rows[skill][terrain].append((*inputs, number(observation.outcome)))

    by_terrain = {
        terrain: Skills(fit(rows[DRIVE][terrain]), fit(rows[MANEUVER][terrain]))
        for terrain in TERRAINS
    }
    pooled = Skills(*(fit([sample for group in by_class.values() for sample in group])
                      for by_class in rows.values()))
    return by_terrain, pooled


def scenes():
    rng = random.Random(49230)
    for index in range(120):
        terrain = index % len(TERRAINS)
        scene = Scene(
            terrain, rng.uniform(0.12, 0.30), rng.choice((-1, 1)) * rng.uniform(0.30, 0.75),
            rng.uniform(0.20, 0.42), rng.uniform(3.6, 5.5),
        )
        yield index, scene, rng.uniform(-0.035, 0.035)


@dataclass(frozen=True)
class Run:
    goal: bool
    contact: bool
    steps: int
    alternatives: int
    errors: tuple[float, ...]


def execute_episode(scene: Scene, machine: Plant, skills: Skills,
                    adaptive: bool, journal: ObservationJournal, episode: str) -> Run:
    pose = Pose()
    alternatives = 0
    errors = []
    for step in range(BUDGET):
        decision = choose(scene, pose, skills, BUDGET - step)
        move = decision.move
        alternatives += decision.alternatives
        predicted = skills.predict(scene, move)
        measured = machine.execute(scene, move)
        after = advance(pose, measured)
        contact = abs(after.offset) > scene.clearance
        goal = not contact and after.progress >= scene.distance
        event = 1 if contact else 2 if goal else 0
        record(journal, (
            EVAL, scene.terrain, bits(scene.grade), bits(scene.curvature),
            bits(scene.clearance), bits(scene.distance), bits(pose.progress), bits(pose.offset),
            bits(move.power), move.steer + 1,
        ), (bits(measured.progress) << 66) | (bits(measured.offset) << 2) | event, episode)
        errors.append(hypot(predicted.progress - measured.progress, predicted.offset - measured.offset))
        if event:
            return Run(goal, contact, step + 1, alternatives, tuple(errors))
        if adaptive:
            skills = skills.observe(scene, move, measured)
        pose = after
    return Run(False, False, BUDGET, alternatives, tuple(errors))


def checkpoint(journal: ObservationJournal):
    digest = hashlib.sha256()
    for row in journal.observations():
        digest.update((json.dumps([row.step, row.prefix, row.outcome, row.lineage],
                                 separators=(",", ":")) + "\n").encode())
    return journal.count, digest.hexdigest()


def performance(runs: list[Run], independent_errors: list[float]):
    observed_errors = [error for run in runs for error in run.errors]
    return {
        "n": len(runs),
        "goal": sum(run.goal for run in runs),
        "contact": sum(run.contact for run in runs),
        "budget_exhausted": sum(not run.goal and not run.contact for run in runs),
        "mean_moves": round(sum(run.steps for run in runs) / len(runs), 4),
        "planned_transitions": sum(run.alternatives for run in runs),
        "mean_initial_fixed_action_prediction_error": round(
            sum(independent_errors) / len(independent_errors), 6
        ),
        "mean_executed_prediction_error": round(sum(observed_errors) / len(observed_errors), 6),
    }


def benchmark(root: Path, library: Path) -> dict:
    if root.exists():
        raise ValueError("use a new BDR database for each run")
    with ObservationJournal(root, library) as journal:
        train(journal)
    with ObservationJournal(root, library) as journal:
        trained, pooled = learn(journal)
        train_count = journal.count
        regimes = {}
        evaluated = 0
        for regime in REGIMES:
            runs = {arm: [] for arm in ARMS}
            audit = {arm: [] for arm in ARMS}
            for index, scene, variation in scenes():
                machine = plant(scene.terrain, variation, changed=(regime == "changed_surface"))
                learned = trained[scene.terrain]
                models = {
                    "pooled": pooled,
                    "drive_only": Skills(learned.longitudinal, pooled.lateral),
                    "maneuver_only": Skills(pooled.longitudinal, learned.lateral),
                    "composed": learned,
                    "adaptive": learned,
                    "oracle": Skills((machine.grip, machine.drag), (machine.drift, machine.steering)),
                }
                for arm, model in models.items():
                    for move in MOVES:
                        predicted = model.predict(scene, move)
                        observed = machine.execute(scene, move)
                        audit[arm].append(hypot(predicted.progress - observed.progress,
                                                predicted.offset - observed.offset))
                    run = execute_episode(scene, machine, model, arm == "adaptive", journal,
                                          f"{regime}/{index:03d}/{arm}")
                    evaluated += run.steps
                    runs[arm].append(run)
            regimes[regime] = {arm: performance(runs[arm], audit[arm]) for arm in ARMS}
            regimes[regime]["paired_goal"] = {
                arm: {
                    "better": sum(b.goal and not a.goal for a, b in zip(runs[base], runs[arm], strict=True)),
                    "worse": sum(a.goal and not b.goal for a, b in zip(runs[base], runs[arm], strict=True)),
                }
                for base, arm in (("pooled", "composed"), ("composed", "adaptive"))
            }
        saved = checkpoint(journal)
        if saved[0] != train_count + evaluated:
            raise RuntimeError("expected one journal entry per executed move")
    with ObservationJournal(root, library) as journal:
        if checkpoint(journal) != saved or learn(journal) != (trained, pooled):
            raise RuntimeError("BDR cold replay did not reconstruct the same skills")
    return {
        "training_moves": train_count,
        "evaluated_moves": evaluated,
        "reopened_observation_sha256": saved[1],
        "learned_by_terrain": {terrain: vars(skill) for terrain, skill in trained.items()},
        "pooled": vars(pooled),
        "regimes": regimes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--bdr-lib", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = benchmark(args.db, args.bdr_lib)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
