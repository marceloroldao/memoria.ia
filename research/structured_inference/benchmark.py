"""Compare RC3 R7/R8 with indexed temporal adjacency on typed observations."""

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from bdr.atomic import AtomicBDR, DurabilityMode
from memoria_resolutiva.evolving_address_state_v2 import EvolvingAddressStateJournalV2
from memoria_resolutiva.resolutive_inference_v2 import ResolutiveInferenceEngineV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

SEEDS = range(20000, 20064)
PREDICATES = (1, 2, 3)
HOPS = (1, 2)


@dataclass(frozen=True)
class Answer:
    status: str
    values: tuple
    witnesses: tuple[str, ...]


def answer(values, witnesses):
    values = tuple(sorted(set(values)))
    status = ("unresolved", "resolved", "ambiguous")[min(len(values), 2)]
    return Answer(status, values, tuple(sorted(set(witnesses))) if values else ())


def fixture(seed):
    rng = random.Random(seed)
    ids = rng.sample(range(1000, 1000000), 80)
    a, b, c, d, e, f, g, h, i, j, k, x, y, z, p, q, r, n, m = ids[:19]
    before, now = sorted(rng.sample(range(1, 10000), 2))
    rows = []

    def put(left, predicate, right, name, tick=now):
        rows.append((left, predicate, right, tick, name))

    put(a, 1, b, "ab")
    put(b, 2, c, "bc")
    put(c, 3, d, "cd")
    put(e, 1, f, "ef")
    put(e, 1, g, "eg")
    put(f, 2, d, "fd")
    put(g, 2, d, "gd")
    put(h, 1, i, "hi")
    put(h, 1, j, "hj")
    put(i, 2, x, "ix")
    put(j, 2, y, "jy")
    for ordinal in range(4):
        put(k, 1, x, f"kx{ordinal}")
    put(k, 1, y, "ky")
    put(p, 1, x, "past", before)
    put(p, 1, y, "current")
    put(q, 1, x, "past-conflict", before)
    put(q, 1, y, "conflict-y")
    put(q, 1, z, "conflict-z")
    put(n, 1, m, "dead-end")
    for index in range(24):
        left, right = rng.sample(ids[19:], 2)
        put(left, rng.choice(PREDICATES), right, f"d{index}", rng.choice((before, now)))
    rng.shuffle(rows)

    return rows, [
        ("two_hops", a, HOPS, answer([c], ["ab", "bc"])),
        ("three_hops", a, (1, 2, 3), answer([d], ["ab", "bc", "cd"])),
        ("reconvergence", e, HOPS, answer([d], ["ef", "eg", "fd", "gd"])),
        ("chain_conflict", h, HOPS, answer([x, y], ["hi", "hj", "ix", "jy"])),
        ("unequal_conflict", k, (1,), answer([x, y], ["kx0", "kx1", "kx2", "kx3", "ky"])),
        ("missing_continuation", n, HOPS, answer([], [])),
        ("missing_identity", r, HOPS, answer([], [])),
        ("current", p, 1, answer([y], ["current"])),
        ("previous", p, 1, answer([x], ["past"])),
        ("change", p, 1, answer([(x, y)], ["past", "current"])),
        ("current_conflict", q, 1, answer([y, z], ["conflict-y", "conflict-z"])),
    ]


def revisions(rows):
    grouped = defaultdict(lambda: defaultdict(list))
    for left, rel, right, tick, witness in rows:
        grouped[left, rel][tick].append((right, witness))
    return {key: sorted(by_tick.items()) for key, by_tick in grouped.items()}


def temporal_answer(operation, observed):
    if operation == "change":
        if len(observed) != 2:
            return answer([], [])
        previous, current = observed
        return answer([(a, b) for a in previous[0] for b in current[0]],
                      (*previous[1], *current[1]))
    return answer(*observed[-1]) if observed else answer([], [])


class TemporalGraph:
    def __init__(self, state):
        self.history = state
        self.adjacency = {}
        for key, entries in state.items():
            destinations = defaultdict(set)
            for value, witness in entries[-1][1]:
                destinations[value].add(witness)
            self.adjacency[key] = destinations

    @staticmethod
    def pack(edges):
        return tuple(value for value, _ in edges), tuple(witness for _, witness in edges)

    def hop(self, left, predicate):
        return self.adjacency.get((left, predicate), {})

    def temporal(self, operation, left, predicate):
        history = self.history.get((left, predicate), ())
        selected = {"current": history[-1:], "previous": history[-2:-1],
                    "change": history[-2:]}[operation]
        return temporal_answer(operation, [self.pack(edges) for _, edges in selected])


class Memoria:
    def __init__(self, state):
        index = StructuralTrajectoryIndex()
        journal = EvolvingAddressStateJournalV2()
        self.witness_values = {}
        self.active_keys = frozenset(state)
        for (left, rel), entries in state.items():
            for tick, edges in entries:
                journal.append(left, hierarchy_id=str(rel), sequence=tick,
                               payload_addresses=sorted({value for value, _ in edges}),
                               provenance_ids=[witness for _, witness in edges])
            tick, current = entries[-1]
            for value, witness in current:
                self.witness_values[witness] = value
                index.ingest_addresses((left, rel, value), hierarchy_id=str(rel),
                                       source_id=witness, sequence=tick, observation_id=witness)
        self.engine = ResolutiveInferenceEngineV2(index, state_reader=journal)

    def hop(self, left, predicate):
        result = self.engine.infer_structural((left, predicate), hierarchy_id=str(predicate))
        if result.diagnostics.llm_calls or result.diagnostics.external_calls:
            raise RuntimeError("unexpected external inference")
        values = ((result.resolved_address,) if result.resolved_address is not None
                  else result.competing_addresses)
        by_value = {value: set() for value in values}
        for witness in result.provenance_ids:
            value = self.witness_values[witness]
            if value in by_value:
                by_value[value].add(witness)
        return by_value

    def temporal(self, operation, left, predicate):
        result = self.engine.infer_temporal_state(left, hierarchy_id=str(predicate),
                                                  operation=operation)
        if result.llm_calls or result.external_calls:
            raise RuntimeError("unexpected external temporal inference")
        observed = [(rev.payload_addresses, rev.provenance_ids) for rev in result.temporal.revisions]
        return temporal_answer(operation, observed) if result.status == "resolved" else answer([], [])


class ExactAnchorMemoria:
    """Post-hoc diagnostic: decline an absent subject–predicate anchor."""

    def __init__(self, memoria):
        self.memoria = memoria

    def hop(self, left, predicate):
        if (left, predicate) not in self.memoria.active_keys:
            return {}
        return self.memoria.hop(left, predicate)

    def temporal(self, operation, left, predicate):
        return self.memoria.temporal(operation, left, predicate)


def projections(state):
    memoria = Memoria(state)
    return {"memoria": memoria, "graph": TemporalGraph(state),
            "memoria_exact_anchor": ExactAnchorMemoria(memoria)}


def query(engine, operation, left, selector):
    if isinstance(selector, int):
        return engine.temporal("current" if operation == "current_conflict" else operation,
                               left, selector)
    frontier = {left: set()}
    for predicate in selector:
        following = defaultdict(set)
        for node, path in frontier.items():
            for value, witnesses in engine.hop(node, predicate).items():
                following[value].update(path)
                following[value].update(witnesses)
        frontier = following
    return answer(frontier, (witness for path in frontier.values() for witness in path))


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def percentile(samples, quantile):
    return sorted(samples)[(len(samples) * quantile + 99) // 100 - 1]


def run(library, *, worlds=None, project=projections):
    if worlds is None:
        worlds = {seed: fixture(seed) for seed in SEEDS}
    raw = {str(seed): json.dumps(rows, separators=(",", ":")).encode()
           for seed, (rows, _) in worlds.items()}
    inputs_sha256 = digest(b"\n".join(raw.values()))
    baseline_results = {}
    scores = defaultdict(lambda: defaultdict(list))
    timings = defaultdict(list)
    examples = defaultdict(list)

    with TemporaryDirectory() as directory:
        db = AtomicBDR.open(Path(directory), library_path=library)
        try:
            receipt = db.put_many(raw, durability=DurabilityMode.BATCH_SYNC)
            if not receipt.durable:
                raise RuntimeError("failed to commit benchmark inputs")
            for seed, (rows, questions) in worlds.items():
                state = revisions(rows)
                engines = project(state)
                for i, (kind, left, selector, gold) in enumerate(questions):
                    pair = {name: query(engine, kind, left, selector)
                            for name, engine in engines.items()}
                    baseline_results[seed, i] = pair
                    order = list(engines)
                    for repetition in range(3):
                        offset = (seed + i + repetition) % len(order)
                        for name in order[offset:] + order[:offset]:
                            start = perf_counter_ns()
                            measured = query(engines[name], kind, left, selector)
                            timings[name].append(perf_counter_ns() - start)
                            if measured != pair[name]:
                                raise RuntimeError("query results changed on repetition")
                    for name, actual in pair.items():
                        scores[name][kind].append((
                            int(actual == gold),
                            int((actual.status, actual.values) == (gold.status, gold.values)),
                            int(actual.status == "resolved"),
                        ))
                        if actual != gold and len(examples[name, kind]) < 2:
                            examples[name, kind].append({
                                "seed": seed, "expected": gold.__dict__, "actual": actual.__dict__,
                            })
        finally:
            db.close()

        reopen_start = perf_counter_ns()
        db = AtomicBDR.open(Path(directory), library_path=library)
        try:
            for seed, (_, questions) in worlds.items():
                key = str(seed)
                payload = db.get(key)
                if payload != raw[key]:
                    raise RuntimeError("cold reopen changed durable bytes")
                state = revisions(json.loads(payload))
                engines = project(state)
                for i, (kind, left, selector, _) in enumerate(questions):
                    if {name: query(engine, kind, left, selector) for name, engine in engines.items()} != baseline_results[seed, i]:
                        raise RuntimeError("cold reopen changed a decision")
        finally:
            db.close()
        replay_ns = perf_counter_ns() - reopen_start

    return {
        "inputs_sha256": inputs_sha256,
        "metrics": ["exact_with_witnesses", "content_exact", "unique_answer"],
        "questions": len(baseline_results),
        "events": sum(len(rows) for rows, _ in worlds.values()),
        "scores": {engine: {kind: list(map(sum, zip(*items))) for kind, items in cases.items()}
                   for engine, cases in scores.items()},
        "query_ns": {name: {"p50": percentile(samples, 50), "p95": percentile(samples, 95)}
                     for name, samples in timings.items()},
        "reopen_verified": len(baseline_results),
        "reopen_and_verify_ns": replay_ns,
        "examples": {f"{engine}:{kind}": disagreements
                     for (engine, kind), disagreements in examples.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    def block_socket(event, _args):
        if event.startswith("socket."):
            raise RuntimeError("network access is disabled during the benchmark")

    sys.addaudithook(block_socket)
    args.output.write_text(json.dumps(run(args.library.resolve()), indent=2) + "\n")


if __name__ == "__main__":
    main()
