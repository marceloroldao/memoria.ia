"""Evaluate a learned three-skill competence and its reuse in a two-stop mission."""

import argparse
import json
import random
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from research.experiential_learning.experiments.journal import ObservationJournal
from research.robot_skill_physics.benchmark import bits, checkpoint, number, record
from research.robot_skill_physics.skill import fit, lateral_features

from .motion import (
    BRAKE, DRIVE, MANEUVER, ROLL_LOSS, SPEED_LIMIT, Command, Course, Pose, SkillLibrary,
    SpeedSkill, Status, StopGoal, Surface,
)
from .search import choose
from .simulator import Plant, coefficients, courses


EVALUATION = 10
BUDGET = 15
N_TERRAINS = 3


@dataclass(frozen=True)
class Policy:
    name: str
    library: SkillLibrary
    horizon: int = 3
    adaptive: bool = False


def templates():
    return SpeedSkill(DRIVE, (0.0, 0.5, 1.0), ()), SpeedSkill(BRAKE, (0.5, 1.0), ())


def train(journal: ObservationJournal):
    rng = random.Random(36210)
    machine = Plant(False)
    for terrain in range(N_TERRAINS):
        for skill in (DRIVE, BRAKE, MANEUVER):
            for index in range(45):
                grade = rng.uniform(-0.35, 0.35) if skill != MANEUVER else 0.0
                curvature = rng.uniform(-0.85, 0.85) if skill == MANEUVER else 0.0
                surface = Surface(terrain, grade, curvature, 3.0)
                course = Course(((20.0, surface),))
                speed = rng.uniform(0.48, 0.88) if skill == BRAKE else rng.uniform(0.1, 0.75)
                steer = (0, 1, -1)[index % 3] if skill == MANEUVER else 0
                effort = (0.5, 1.0)[index % 2]
                command = Command(BRAKE if skill == BRAKE else DRIVE, effort, steer)
                after = machine.execute(course, Pose(0.0, 0.0, speed), command)
                episode = f"train/{terrain}/{skill}/{index:02d}"
                if skill == MANEUVER:
                    record(journal, (skill, terrain, bits(curvature), steer + 1, bits(after.x)),
                           bits(after.y + rng.uniform(-0.004, 0.004)), episode)
                else:
                    measured = after.speed
                    if 0.0 < measured < SPEED_LIMIT:
                        measured += rng.uniform(-0.004, 0.004)
                    record(journal, (skill, terrain, bits(grade), bits(effort), bits(speed)),
                           bits(measured), episode)


def learn(journal: ObservationJournal) -> tuple[SkillLibrary, SpeedSkill]:
    drive, brake = templates()
    rows = {kind: [[] for _ in range(N_TERRAINS)] for kind in (DRIVE, BRAKE, MANEUVER)}
    for observation in journal.observations():
        kind, terrain, *encoded = observation.prefix
        if kind == EVALUATION:
            break
        measured = number(observation.outcome)
        if kind == MANEUVER:
            curvature, steer, displacement = encoded
            features = lateral_features(number(curvature), Command(DRIVE, 0.0, steer - 1),
                                       number(displacement))
        else:
            if not 0.0 < measured < SPEED_LIMIT:
                continue
            grade, effort, before = map(number, encoded)
            model = drive if kind == DRIVE else brake
            features = model.features(grade, effort)
            measured += ROLL_LOSS - before
        rows[kind][terrain].append((*features, measured))
    models = SkillLibrary(
        tuple(replace(model, coefficients=tuple(fit(samples) for samples in rows[model.kind]))
              for model in (drive, brake)),
        tuple(fit(samples) for samples in rows[MANEUVER]),
    )
    pooled_brake = fit([row for group in rows[BRAKE] for row in group])
    return models, replace(brake, coefficients=(pooled_brake,) * N_TERRAINS)


def reference(drift: bool) -> SkillLibrary:
    drive, brake = templates()
    truth = tuple(coefficients(terrain, drift) for terrain in range(N_TERRAINS))
    return SkillLibrary(
        (replace(drive, coefficients=tuple(row[:2] for row in truth)),
         replace(brake, coefficients=tuple(row[2:4] for row in truth))),
        tuple(row[4:] for row in truth),
    )


@dataclass(frozen=True)
class Leg:
    final: Pose
    outcome: Status
    library: SkillLibrary
    moves: int
    brake_moves: int
    simulated: int
    trace: tuple[dict, ...]


def crossing(
    course: Course, goal: StopGoal, pose: Pose, policy: Policy, plant: Plant,
    journal: ObservationJournal, identifier: str,
) -> Leg:
    """Run the same crossing-and-stop competence for any target and course."""
    library = policy.library
    commands = library.commands()
    simulated = 0
    trace = []
    brake_moves = 0
    outcome = Status.MOVING
    for turn in range(BUDGET):
        command, expansions = choose(
            pose, commands, lambda state, cmd: library.project(course, state, cmd),
            lambda state: goal.assess(course, state), min(policy.horizon, BUDGET - turn),
        )
        simulated += expansions
        prediction = library.project(course, pose, command)
        actual = plant.execute(course, pose, command)
        outcome = goal.status(course, actual)
        surface = course.surface(pose.x)
        record(journal, (
            EVALUATION, surface.terrain, bits(surface.grade), bits(surface.curvature),
            bits(surface.clearance), bits(goal.center), bits(pose.x), bits(pose.y), bits(pose.speed),
            command.skill, bits(command.effort), command.steer + 1,
        ), (bits(actual.x) << 131) | (bits(actual.y) << 67) | (bits(actual.speed) << 3) | int(outcome),
            identifier)
        brake_moves += command.skill == BRAKE
        trace.append({
            "skill": "brake" if command.skill == BRAKE else "drive",
            "effort": command.effort,
            "steer": command.steer,
            "predicted_speed": round(prediction.speed, 4),
            "measured_speed": round(actual.speed, 4),
            "x": round(actual.x, 4),
            "outcome": outcome.name,
        })
        if policy.adaptive:
            library = library.observe(course, pose, command, actual)
        pose = actual
        if outcome != Status.MOVING:
            break
    if outcome == Status.MOVING:
        outcome = Status.TIMEOUT
    return Leg(pose, outcome, library, len(trace), brake_moves, simulated, tuple(trace))


def mission(course: Course, targets: tuple[float, ...], policy: Policy, plant: Plant,
            journal: ObservationJournal, label: str):
    pose = Pose(0.0, 0.0, 0.0)
    legs = []
    for index, target in enumerate(targets):
        leg = crossing(course, StopGoal(target), pose, policy, plant, journal,
                       f"{label}/stop-{index + 1}")
        legs.append(leg)
        if leg.outcome != Status.ARRIVED:
            break
        pose = leg.final
        policy = replace(policy, library=leg.library)
    return legs


def summarize(runs, stops: int):
    legs = [leg for run in runs for leg in run]
    braking_errors = [
        abs(step["predicted_speed"] - step["measured_speed"])
        for leg in legs for step in leg.trace if step["skill"] == "brake"
    ]
    return {
        "missions": len(runs),
        "completed": sum(len(run) == stops and run[-1].outcome == Status.ARRIVED for run in runs),
        "first_stop": sum(run[0].outcome == Status.ARRIVED for run in runs),
        "contacts": sum(run[-1].outcome == Status.CONTACT for run in runs),
        "overshoots": sum(run[-1].outcome == Status.OVERSHOT for run in runs),
        "timeouts": sum(run[-1].outcome == Status.TIMEOUT for run in runs),
        "executed_actions": sum(leg.moves for leg in legs),
        "brake_actions": sum(leg.brake_moves for leg in legs),
        "mean_brake_speed_error": round(sum(braking_errors) / len(braking_errors), 5)
        if braking_errors else None,
        "simulated_transitions": sum(leg.simulated for leg in legs),
    }


def evaluate(journal, library, pooled, two_stops: bool, drift: bool):
    plant = Plant(drift)
    drive = library.speed_skills[0]
    policies = [
        Policy("without_brake", replace(library, speed_skills=(drive,))),
        Policy("pooled_brake", replace(library, speed_skills=(drive, pooled))),
        Policy("one_step", library, horizon=1),
        Policy("one_step_adaptive", library, horizon=1, adaptive=True),
        Policy("three_skills", library),
        Policy("adaptive", library, adaptive=True),
        Policy("oracle", reference(drift)),
    ]
    if two_stops:
        policies = [policy for policy in policies if policy.name != "pooled_brake"]
    label = f"{'two_stops' if two_stops else 'single_stop'}/{'weakened_brake' if drift else 'matched'}"
    runs = {policy.name: [] for policy in policies}
    example = None
    for index, (course, targets) in enumerate(courses(36 if two_stops else 72, two_stops)):
        for policy in policies:
            run = mission(course, targets, policy, plant, journal, f"{label}/{index:02d}/{policy.name}")
            runs[policy.name].append(run)
        if example is None and drift and not two_stops:
            adaptive = runs["adaptive"][-1][0]
            frozen = runs["three_skills"][-1][0]
            if adaptive.outcome == Status.ARRIVED and frozen.outcome == Status.OVERSHOT:
                example = {"case": index, "target": targets[0], "frozen": frozen.trace,
                           "adaptive": adaptive.trace}
    results = {name: summarize(run, len(targets)) for name, run in runs.items()}
    return label, results, example


def benchmark(root: Path, library_path: Path):
    if root.exists():
        raise ValueError("use a fresh BDR directory")
    with ObservationJournal(root, library_path) as journal:
        train(journal)
        training_rows = journal.count
    with ObservationJournal(root, library_path) as journal:
        learned, pooled_brake = learn(journal)
        results = {}
        example = None
        for two_stops in (False, True):
            for drift in (False, True):
                label, summary, trace = evaluate(journal, learned, pooled_brake, two_stops, drift)
                results[label] = summary
                if trace is not None:
                    example = trace
        documented = sum(row["executed_actions"] for group in results.values() for row in group.values())
        saved = checkpoint(journal)
        if saved[0] != training_rows + documented:
            raise RuntimeError("journal contains a row count different from executed actions")
    with ObservationJournal(root, library_path) as journal:
        if checkpoint(journal) != saved or learn(journal) != (learned, pooled_brake):
            raise RuntimeError("BDR reopened with a different history or learned library")
    return {"observations": saved[0], "training": training_rows, "observation_sha256": saved[1],
            "models": asdict(learned), "pooled_brake": asdict(pooled_brake),
            "results": results, "illustrative_case": example}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--bdr-lib", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = benchmark(args.db, args.bdr_lib)
    args.output.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
