"""Paired simulation with a durable journal for observations of executed moves."""

import argparse
import hashlib
import json
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

from research.experiential_learning.experiments.journal import ObservationJournal
from research.experiential_learning.experiments.prediction import Observation, TrajectoryCompetition

from .planner import (
    GATES, Action, Event, Layout, Outcome, State, plan, probe_rule, reported_gate,
    transition, updated_belief,
)


TRAIN = 100
EVAL = 101
REGIMES = {
    "compatible": (8, 0),
    "reversed": (2, 0),
    "uncorrelated": (5, 0),
    "sensor_drift": (8, 2),
}
ARMS = {
    "reactive": (False, 1),
    "history_only": (True, 1),
    "lookahead": (False, 3),
    "lookahead_history": (True, 3),
    "probe_rule": (False, None),
}


@dataclass(frozen=True)
class World:
    episode: str
    layout: Layout
    cue: int
    blocked: Action
    flip_sensor: bool

    def execute(self, state: State, action: Action) -> Outcome:
        gate = self.blocked
        if action == Action.LOOK and self.flip_sensor:
            gate = Action.SOUTH if gate == Action.NORTH else Action.NORTH
        return transition(self.layout, state, action, gate)


def make_worlds(label: str, seed: int, count: int, matches: int, bad_reads: int):
    rng = random.Random(seed)
    schedule = [i < matches for i in range(10)] * (count // 10)
    flips = [i < bad_reads for i in range(10)] * (count // 10)
    cues = [0, 1] * (count // 2)
    for items in (schedule, flips, cues):
        rng.shuffle(items)
    for index, (cue, match, flip) in enumerate(zip(cues, schedule, flips, strict=True)):
        layout = Layout(
            rng.randint(2, 5), rng.randint(2, 5), rng.randint(4, 8),
            rng.randint(1, 2), rng.randint(4, 8),
        )
        blocked = GATES[cue if match else 1 - cue]
        yield World(f"{label}/{index:03d}", layout, cue, blocked, flip)


def train(journal: ObservationJournal):
    for world in make_worlds("training", 5280, 40, 8, 0):
        outcome = world.execute(State(world.layout.budget), Action.LOOK)
        journal.append(Observation(
            journal.count, (TRAIN, world.cue, int(Action.LOOK)), int(outcome.event), world.episode
        ))


def recover_prior(journal: ObservationJournal) -> dict[int, float]:
    model = TrajectoryCompetition(half_life=None)
    for observation in journal.observations():
        if observation.prefix[0] != TRAIN:
            break
        model.admit(observation)
    prior = {}
    for cue in (0, 1):
        prediction = model.predict((TRAIN, cue, int(Action.LOOK)))
        masses = {
            reported_gate(Event(candidate.address)): candidate.mass
            for candidate in prediction.candidates
        }
        prior[cue] = (1 + masses.get(Action.NORTH, 0)) / (2 + sum(masses.values()))
    return prior


def run_episode(world: World, arm: str, prior: dict[int, float], journal: ObservationJournal):
    use_history, horizon = ARMS[arm]
    layout = world.layout
    state = State(layout.budget)
    belief = prior[world.cue] if use_history else 0.5
    attempts = []
    while state is not None:
        decision = (
            probe_rule(layout, state, belief)
            if horizon is None else plan(layout, state, belief, horizon)
        )
        action = decision.action
        outcome = world.execute(state, action)
        journal.append(Observation(
            journal.count,
            (EVAL, world.cue, layout.north, layout.south, layout.bypass, layout.look,
             state.remaining, int(state.looked), int(state.encountered or 0), int(action)),
            int(outcome.event),
            f"{world.episode}/{arm}",
        ))
        attempts.append({
            "action": action.name,
            "event": outcome.event.name,
            "ticks": outcome.spent,
            "loss": outcome.cost,
            "model_transitions": decision.transitions,
        })
        belief = updated_belief(action, outcome.event, belief)
        state = outcome.next_state
    return attempts


def metrics(episodes):
    actions = [step for episode in episodes for step in episode]
    return {
        "episodes": len(episodes),
        "executed_actions": len(actions),
        "reached_goal": sum(episode[-1]["event"] == "GOAL" for episode in episodes),
        "blocked_attempts": sum(step["event"] == "BLOCKED" for step in actions),
        "probes": sum(step["action"] == "LOOK" for step in actions),
        "mean_ticks": round(sum(step["ticks"] for step in actions) / len(episodes), 3),
        "mean_loss": round(sum(step["loss"] for step in actions) / len(episodes), 3),
        "model_transitions": sum(step["model_transitions"] for step in actions),
        "max_model_transitions_per_decision": max(step["model_transitions"] for step in actions),
    }


def digest_observations(journal):
    digest = hashlib.sha256()
    for observation in journal.observations():
        row = (observation.step, observation.prefix, observation.outcome, observation.lineage)
        digest.update((json.dumps(row, separators=(",", ":")) + "\n").encode())
    return digest.hexdigest()


def benchmark(root: Path, library: Path):
    if root.exists():
        raise ValueError("use a new BDR path for each benchmark")
    with ObservationJournal(root, library) as journal:
        train(journal)
    results = {}
    pairs = {}
    traces = {}
    with ObservationJournal(root, library) as journal:
        prior = recover_prior(journal)
        training_rows = journal.count
        for index, (regime, (matches, bad_reads)) in enumerate(REGIMES.items()):
            by_arm = {arm: [] for arm in ARMS}
            for world in make_worlds(regime, 7400 + index, 160, matches, bad_reads):
                for arm in ARMS:
                    episode = run_episode(world, arm, prior, journal)
                    by_arm[arm].append(episode)
                    if regime == "reversed" and arm == "lookahead_history":
                        if len(episode) > 1 and episode[0]["action"] == "LOOK":
                            traces.setdefault("probe_then_replan", {
                                "id": world.episode, "layout": vars(world.layout),
                                "cue": world.cue, "attempts": episode,
                            })
            results[regime] = {arm: metrics(episodes) for arm, episodes in by_arm.items()}
            pairs[regime] = {}
            for first, second in (
                ("reactive", "lookahead"),
                ("history_only", "lookahead_history"),
                ("lookahead", "lookahead_history"),
                ("probe_rule", "lookahead_history"),
            ):
                deltas = [
                    sum(step["loss"] for step in b) - sum(step["loss"] for step in a)
                    for a, b in zip(by_arm[first], by_arm[second], strict=True)
                ]
                pairs[regime][f"{second}_minus_{first}"] = {
                    "mean_loss_delta": round(statistics.mean(deltas), 3),
                    "wins": sum(delta < 0 for delta in deltas),
                    "ties": deltas.count(0),
                    "losses": sum(delta > 0 for delta in deltas),
                }
        count = journal.count
        expected_actions = sum(
            arm["executed_actions"] for regime in results.values() for arm in regime.values()
        )
        if count != training_rows + expected_actions:
            raise RuntimeError("journal must contain exactly one observation per executed action")
        digest = digest_observations(journal)
    with ObservationJournal(root, library) as journal:
        if (journal.count, digest_observations(journal), recover_prior(journal)) != (
            count, digest, prior,
        ):
            raise RuntimeError("durable observation replay diverged")
    return {
        "prior_north_blocked": prior,
        "training_observations": training_rows,
        "observed_actions": count - training_rows,
        "durable_observations": count,
        "reopened_observation_sha256": digest,
        "regimes": results,
        "paired_loss": pairs,
        "example": traces,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--bdr-lib", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(benchmark(args.db, args.bdr_lib), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(report)
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
