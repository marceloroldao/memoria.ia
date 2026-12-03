"""Measure reuse of a learned action across unseen graph layouts."""

import argparse
import json
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from memoria_resolutiva.analogical_transfer import AnalogicalTransfer

from .journal import ObservationJournal
from .prediction import Observation

TRIALS = range(18000, 18128)
RELATION = "rewarded_action_rank"
POLICIES = ("transfer", "empty", "shuffled")


@dataclass(frozen=True)
class World:
    options: tuple[int, ...]
    edges: tuple[tuple[int, int], ...]

    def roles(self) -> dict[int, int]:
        counts = Counter(vertex for edge in self.edges for vertex in edge)
        degrees = sorted({counts[vertex] for vertex in self.options})
        if len(degrees) != len(self.options):
            return {}
        return {vertex: degrees.index(counts[vertex]) for vertex in self.options}

    def remap(self, labels: dict[int, int]):
        return World(tuple(labels[v] for v in self.options),
                     tuple((labels[a], labels[b]) for a, b in self.edges))


def world(rng: random.Random, namespace: int, degrees: tuple[int, ...], triangle=False):
    labels = iter(rng.sample(range(namespace * 1000, (namespace + 1) * 1000), 128))
    ranked_options = tuple(next(labels) for _ in degrees)
    edges = [(vertex, next(labels)) for vertex, degree in zip(ranked_options, degrees)
             for _ in range(degree - 2 * triangle)]
    if triangle:
        a, b, c = ranked_options
        edges.extend(((a, b), (a, c), (b, c)))
    options = list(ranked_options)
    rng.shuffle(options)
    rng.shuffle(edges)
    return World(tuple(options), tuple(edges)), ranked_options


def candidate(observations: tuple[Observation, ...], reward_rotation: int = 0):
    supports: dict[int, set[str]] = {}
    memory = AnalogicalTransfer()
    for observation in observations:
        if observation.outcome == 1:
            role = (observation.prefix[0] + reward_rotation) % 3
            supports.setdefault(role, set()).add(observation.lineage)
            memory.observe("source", RELATION, role)
    proposals = [
        proposal for role, lineages in supports.items()
        for proposal in memory.propose("source", "target", RELATION, 1.0, len(lineages))
        if proposal.value == role and proposal.status == "candidate"
    ]
    return proposals[0].value if len(proposals) == 1 else None


def action_order(role: int | None, target: World, exploration: tuple[int, ...]):
    proposal = next((vertex for vertex, rank in target.roles().items() if rank == role), None)
    if proposal is None:
        return False, exploration
    return True, (proposal,) + tuple(a for a in exploration if a != proposal)


def learn_source(rng: random.Random, answer_role: int, library: Path):
    observations = []
    with TemporaryDirectory(prefix="memoria-skill-") as folder:
        path = Path(folder)
        with ObservationJournal(path, library) as journal:
            for source_no in range(2):
                degrees = tuple(sorted(rng.sample(range(1, 7), 3)))
                source, answer_key = world(rng, source_no, degrees)
                for vertex in source.options:
                    reward = int(vertex == answer_key[answer_role])
                    observed = Observation(len(observations), (source.roles()[vertex],),
                                           reward, f"demonstration-{source_no}")
                    journal.append(observed)
                    observations.append(observed)
        hypothesis = candidate(tuple(observations))
        with ObservationJournal(path, library) as reopened:
            replay = tuple(reopened.observations())
            transferred = candidate(replay)
        if replay != tuple(observations) or transferred != hypothesis:
            raise RuntimeError("source replay changed the learned candidate")

    return replay, transferred


def run_trial(seed: int, library: Path):
    rng = random.Random(seed)
    answer_role = rng.randrange(3)
    replay, transferred = learn_source(rng, answer_role, library)
    outcomes = {}
    roles = (transferred, None, candidate(replay, rng.randrange(3)))
    for index, scenario in enumerate(("compatible", "incompatible", "ambiguous"), 2):
        degrees = tuple(sorted(rng.sample(range(7, 15), 3)))
        if scenario == "ambiguous":
            degrees = (8, 8, 8)
        target, answer_key = world(rng, index, degrees, triangle=True)
        reward_role = answer_role
        if scenario == "incompatible":
            reward_role = (answer_role + rng.randrange(1, 3)) % 3
        elif scenario == "ambiguous":
            reward_role = rng.randrange(3)
        reward_vertex = answer_key[reward_role]
        exploration = tuple(rng.sample(target.options, len(target.options)))
        vertices = sorted({v for edge in target.edges for v in edge})
        labels = dict(zip(vertices, rng.sample(range(5000, 6000), len(vertices)), strict=True))
        renamed = target.remap(labels)
        outcome = {}
        for policy, role in zip(POLICIES, roles, strict=True):
            proposed, actions = action_order(role, target, exploration)
            remapped = action_order(role, renamed, tuple(labels[a] for a in exploration))
            if remapped != (proposed, tuple(labels[a] for a in actions)):
                raise RuntimeError("identifier permutation changed the policy")
            if scenario == "ambiguous" and proposed:
                raise RuntimeError("ambiguous target received a transfer proposal")
            outcome[policy] = (int(proposed), int(actions[0] == reward_vertex),
                               int(reward_vertex in actions[:2]))
        outcomes[scenario] = outcome
    return outcomes


def summarize(rows: list[dict]):
    rng = random.Random(41203)
    summary = {}
    for scenario in rows[0]:
        scenario_rows = [row[scenario] for row in rows]
        counts = {policy: [sum(row[policy][i] for row in scenario_rows) for i in range(3)]
                  for policy in POLICIES}
        effects = {}
        for control in POLICIES[1:]:
            differences = [row["transfer"][1] - row[control][1] for row in scenario_rows]
            reps = sorted(sum(rng.choices(differences, k=len(rows))) / len(rows)
                          for _ in range(10000))
            effects[control] = {"difference": sum(differences) / len(rows),
                                "ci95": [reps[250], reps[9749]]}
        summary[scenario] = {"counts": counts, "first_action_effects": effects}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [run_trial(seed, args.library.resolve()) for seed in TRIALS]
    summary = summarize(rows)
    result = {
        "trials": len(rows), "seeds": list(TRIALS), "source_reopens": len(rows),
        "permutation_checks": len(rows) * 3 * len(POLICIES),
        "count_order": ["proposal", "success_first", "success_within_two"],
        "primary_pass": all(effect["difference"] >= 0.20 and effect["ci95"][0] > 0
                            for effect in summary["compatible"]["first_action_effects"].values()),
        "summary": summary, "per_seed": rows,
    }
    args.output.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in {"seeds", "per_seed"}}))


if __name__ == "__main__":
    main()
