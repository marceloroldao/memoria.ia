"""Compare exact witnessed hops on the original cases and new held-out cases."""

import argparse
import json
import random
import sys
from pathlib import Path

from memoria_resolutiva.factual_trajectory_links_v2 import FactualTrajectoryLinksV2
from memoria_resolutiva.resolutive_inference_v2 import ResolutiveInferenceEngineV2
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex

from .benchmark import SEEDS, ExactAnchorMemoria, Memoria, TemporalGraph, answer, fixture, run


class FactualMemoria:
    def __init__(self, state, memoria):
        index = StructuralTrajectoryIndex()
        for (left, predicate), versions in state.items():
            for tick, edges in versions:
                for value, witness in edges:
                    index.ingest_addresses((left, predicate, value), hierarchy_id=str(predicate),
                                           source_id=witness, sequence=tick, observation_id=witness)
        self.engine = ResolutiveInferenceEngineV2(
            index, factual_links=FactualTrajectoryLinksV2(index.snapshot()),
        )
        self.temporal = memoria.temporal

    def hop(self, left, predicate):
        result = self.engine.infer_factual_hop(left, predicate, hierarchy_id=str(predicate))
        return {candidate.address: candidate.provenance_ids for candidate in result.candidates}


def project(state):
    memoria = Memoria(state)
    return {"memoria": memoria, "graph": TemporalGraph(state),
            "memoria_exact_anchor": ExactAnchorMemoria(memoria),
            "memoria_witnessed": FactualMemoria(state, memoria)}


def holdout(seed):
    rows, queries = fixture(seed)
    rng = random.Random(seed + 10000)
    a, b, c, d, other, e, f, g, h, i, j, k, l = rng.sample(range(2000000, 3000000), 13)
    past = rng.randrange(10000, 20000)
    now = past + rng.randrange(1, 1000)
    rows.extend([
        (a, 1, b, now, "partial-stale-arm"), (a, 1, c, now, "partial-live-arm"),
        (b, 3, other, now, "different-predicate"), (c, 2, d, now, "partial-result"),
        (e, 1, f, past, "revised-old"), (e, 1, g, now, "revised-new"),
        (f, 2, h, now, "stale-output"), (g, 2, i, now, "current-output"),
        (j, 1, k, past, "obsolete"), (j, 1, g, now, "new-g"), (j, 1, l, now, "new-l"),
        (l, 2, h, now, "new-output"),
    ])
    rng.shuffle(rows)
    queries.extend([
        ("partially_dead_path", a, (1, 2), answer([d], ["partial-live-arm", "partial-result"])),
        ("wrong_predicate", b, (2,), answer([], [])),
        ("corrected_chain", e, (1, 2), answer([i], ["revised-new", "current-output"])),
        ("conflict_after_correction", j, (1, 2),
         answer([h, i], ["new-g", "new-l", "current-output", "new-output"])),
    ])
    return rows, queries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    def block_socket(event, _args):
        if event.startswith("socket."):
            raise RuntimeError("network access is disabled during the benchmark")

    sys.addaudithook(block_socket)
    suites = {"original": (SEEDS, fixture), "heldout": (range(20100, 20164), holdout)}
    results = {
        name: run(args.library.resolve(), worlds={seed: generate(seed) for seed in seeds},
                  project=project)
        for name, (seeds, generate) in suites.items()
    }
    args.output.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
