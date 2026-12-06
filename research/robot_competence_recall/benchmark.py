"""Paired comparison of planning from primitive skills and learned competence recall."""

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from research.experiential_learning.experiments.journal import ObservationJournal
from research.robot_competence.benchmark import BUDGET, EVALUATION, Policy, crossing, learn, train
from research.robot_competence.motion import BRAKE, SPEED_LIMIT, Pose, Status, StopGoal
from research.robot_competence.search import choose
from research.robot_competence.simulator import Plant, courses
from research.robot_skill_physics.benchmark import bits, checkpoint, record

from .catalog import HISTORY, Context, learn_catalog, mirror, retrieve


CREDITS = 270
TRAIN_SCENES = 240
TEST_SCENES = 120
TOLERANCE = Pose(0.08, 0.08, 0.10)
BRAKE_ERROR_LIMIT = 0.05


@dataclass
class Counts:
    executed: int = 0
    projections: int = 0
    comparisons: int = 0
    admitted: int = 0
    discarded: int = 0
    recalled_moves: int = 0


def project_candidate(course, pose, goal, library, pattern, orientation, budget, confirmed=None):
    """Validate a whole candidate on today's copy, without committing any event."""
    projected = pose
    path = []
    for action in pattern.actions[:budget]:
        command = mirror(action, orientation)
        if confirmed is not None and command.skill == BRAKE:
            if course.surface(projected.x).terrain not in confirmed:
                break
        projected = library.project(course, projected, command)
        path.append((command, projected))
        outcome = goal.status(course, projected)
        if outcome == Status.ARRIVED:
            return path, len(path)
        if outcome != Status.MOVING or abs(projected.y) > 0.93 * course.surface(projected.x).clearance:
            break
    return [], len(path)


def deviates(actual: Pose, predicted: Pose) -> bool:
    return (
        abs(actual.x - predicted.x) > TOLERANCE.x
        or abs(actual.y - predicted.y) > TOLERANCE.y
        or abs(actual.speed - predicted.speed) > TOLERANCE.speed
    )


def brake_confirms(predicted: Pose, actual: Pose):
    return (
        0 < predicted.speed < SPEED_LIMIT and 0 < actual.speed < SPEED_LIMIT
        and abs(predicted.speed - actual.speed) <= BRAKE_ERROR_LIMIT
    )


def attempt(course, target, machine, library, journal, lineage, index=None, confirm_brake=False):
    goal = StopGoal(target)
    pose = Pose(0.0, 0.0, 0.0)
    commands = library.commands()
    recall_active = index is not None
    pending = []
    counts = Counts()
    confirmed = set() if confirm_brake else None
    for step in range(BUDGET):
        remaining = BUDGET - step
        credits = CREDITS - counts.projections
        surface = course.surface(pose.x)
        if credits < len(commands) and not pending:
            return "SEARCH_LIMIT", counts
        if recall_active and not pending and (confirmed is None or surface.terrain in confirmed):
            context = Context(surface.terrain, surface.grade, surface.curvature,
                              surface.clearance, target - pose.x, pose.speed, pose.y)
            candidates, comparisons = retrieve(index, context)
            counts.comparisons += comparisons
            for candidate in candidates:
                brain_budget = CREDITS - counts.projections - len(commands)
                if len(candidate.actions) > min(brain_budget, remaining):
                    continue
                plan, transitions = project_candidate(
                    course, pose, goal, library, candidate, context.orientation, brain_budget, confirmed,
                )
                counts.projections += transitions
                if plan:
                    pending = plan
                    counts.admitted += 1
                    break
        if pending:
            command, predicted = pending.pop(0)
            counts.recalled_moves += 1
        else:
            projections = {}

            def predict(state, action):
                projections[action] = library.project(course, state, action)
                return projections[action]

            command, transitions = choose(
                pose, commands, predict,
                lambda state: goal.assess(course, state), horizon=1,
            )
            counts.projections += transitions
            predicted = None

        actual = machine.execute(course, pose, command)
        status = goal.status(course, actual)
        record(journal, (
            EVALUATION, surface.terrain, bits(surface.grade), bits(surface.curvature),
            bits(surface.clearance), bits(target), bits(pose.x), bits(pose.y), bits(pose.speed),
            command.skill, bits(command.effort), command.steer + 1,
        ), (bits(actual.x) << 131) | (bits(actual.y) << 67) | (bits(actual.speed) << 3) | int(status),
            lineage)
        counts.executed += 1
        if status != Status.MOVING:
            return status.name, counts
        if confirmed is not None and command.skill == BRAKE:
            one_step_prediction = predicted if predicted is not None else projections[command]
            if brake_confirms(one_step_prediction, actual):
                confirmed.add(surface.terrain)
            else:
                confirmed.discard(surface.terrain)
                pending = []
        if predicted is not None and (deviates(actual, predicted) or not pending):
            counts.discarded += 1
            pending = []
            recall_active = False
        pose = actual
    return "TIMEOUT", counts


def summary(rows):
    statuses = [status for status, _ in rows]
    result = {status: statuses.count(status) for status in sorted(set(statuses))}
    totals = {name: sum(getattr(counts, name) for _, counts in rows) for name in asdict(Counts())}
    return {"missions": len(rows), "outcomes": result, **totals}


def paired_arrivals(fresh, recall):
    only_fresh = only_recall = 0
    for a, b in zip(fresh, recall, strict=True):
        only_fresh += a[0] == "ARRIVED" and b[0] != "ARRIVED"
        only_recall += a[0] != "ARRIVED" and b[0] == "ARRIVED"
    return {"only_fresh": only_fresh, "only_recall": only_recall}


def evaluate(journal, library, index, seeds: tuple[int, int]):
    results = {}
    for label, drift in (("matched", False), ("weakened_brake", True)):
        machine = Plant(drift)
        for seed, policies in (
            (seeds[0], ("fresh", "recall")),
            (seeds[1], ("fresh", "recall", "confirmed_recall")),
        ):
            group = label if seed == seeds[0] else f"confirmation/{label}"
            runs = {arm: [] for arm in policies}
            for i, (course, targets) in enumerate(courses(TEST_SCENES, seed=seed)):
                for arm in policies:
                    runs[arm].append(attempt(
                        course, targets[0], machine, library, journal,
                        f"eval/{group}/{i:03d}/{arm}", None if arm == "fresh" else index,
                        confirm_brake=arm == "confirmed_recall",
                    ))
            results[group] = {
                "strategies": {arm: summary(rows) for arm, rows in runs.items()},
                "paired_arrivals": {
                    arm: paired_arrivals(runs["fresh"], runs[arm])
                    for arm in policies if arm != "fresh"
                },
            }
    return results


def benchmark(root: Path, bdr_library: Path):
    if root.exists():
        raise ValueError("use a new BDR database for each run")
    with ObservationJournal(root, bdr_library) as journal:
        train(journal)
        learned, _ = learn(journal)
        training_successes = 0
        for i, (course, targets) in enumerate(courses(TRAIN_SCENES, seed=37120)):
            leg = crossing(course, StopGoal(targets[0]), Pose(0.0, 0.0, 0.0),
                           Policy("experience", learned, horizon=1), Plant(False),
                           journal, f"{HISTORY}{i:03d}")
            training_successes += leg.outcome == Status.ARRIVED
        before = journal.count

    with ObservationJournal(root, bdr_library) as journal:
        library, _ = learn(journal)
        patterns, index = learn_catalog(journal.observations())
        if not patterns or library != learned:
            raise RuntimeError("no reproducible competence library")
        results = evaluate(journal, library, index, (73199, 83620))
        final = checkpoint(journal)
        executed = sum(arm["executed"] for group in results.values()
                       for arm in group["strategies"].values())
        if final[0] != before + executed:
            raise RuntimeError("journal size diverged from executed transitions")
    with ObservationJournal(root, bdr_library) as journal:
        if checkpoint(journal) != final or learn_catalog(journal.observations()) != (patterns, index):
            raise RuntimeError("cold reopening changed observations or competences")
    return {
        "training_missions": TRAIN_SCENES, "training_successes": training_successes,
        "entries_before_evaluation": before,
        "entries_after_evaluation": final[0], "observation_sha256": final[1],
        "competences": len(patterns),
        "top_patterns": [asdict(pattern) for pattern in sorted(
            patterns, key=lambda pattern: -pattern.support
        )[:5]],
        "results": results,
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
