#!/usr/bin/env python3
"""Measure three episode journals and an optional RAG storage control."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
from hashlib import blake2b, sha256
import json
from math import sqrt
from pathlib import Path
import re
import sqlite3
from struct import Struct
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmark_external_episode_bdr import episode, size
from memoria_resolutiva.external_episode_bdr_candidate import BdrExternalEpisodeCandidate
from memoria_resolutiva.external_episode_bdr_shared_candidate import BdrSharedExternalEpisodeCandidate
from memoria_resolutiva.external_episode_contract import ExternalEpisodeRequest, canonical
from memoria_resolutiva.external_episode_incremental import (
    IncrementalEpisodeError, IncrementalExternalEpisodeStore, validated_payload,
)

NAMESPACE = "live:benchmark-not-production"
SCENARIOS = ("repeated", "mixed", "unique")


def workload(i: int, scenario: str) -> ExternalEpisodeRequest:
    request = episode(i)
    if scenario == "repeated":
        return request
    payload = request.model_dump(mode="json", exclude={"content_sha256"})
    context = payload["observation"]["context"]
    if scenario == "unique" or i % 10 == 0:
        context["region_id"] = f"região-{i}"
    else:
        context["region_id"] = f"zona-{i % 16}"
    return make_request(payload)


def make_request(payload: dict) -> ExternalEpisodeRequest:
    return ExternalEpisodeRequest.model_validate({
        **payload, "content_sha256": sha256(canonical(payload)).hexdigest(),
    })


def projection(core, scale: int) -> tuple:
    last = scale - 1
    start = core.evidence_history(namespace=NAMESPACE, epoch=0)[0]
    return (
        core.evidence_history(namespace=NAMESPACE),
        core.active_edges(namespace=NAMESPACE),
        core.active_edges(namespace=NAMESPACE, epoch=last // 2),
        core.conflicts(namespace=NAMESPACE),
        core.infer_path(start.subject, start.object, namespace=NAMESPACE, epoch=last),
    )


class VectorRetrievalControl:
    """One source chunk and one dense lexical feature vector per episode."""

    def __init__(self, root: Path, dimensions: int):
        root.mkdir(exist_ok=True)
        self._format = Struct(f"<{dimensions}f")
        self._dimensions = dimensions
        self._db = sqlite3.connect(root / "retrieval.sqlite3")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS chunks (id TEXT PRIMARY KEY, source BLOB, vector BLOB)"
        )

    def _vector(self, text: str) -> tuple[float, ...]:
        counts = [0.0] * self._dimensions
        for token in re.findall(r"\w+", text.casefold()):
            digest = blake2b(token.encode("utf-8"), digest_size=8).digest()
            counts[int.from_bytes(digest, "little") % len(counts)] += 1
        norm = sqrt(sum(value * value for value in counts))
        return tuple(value / norm for value in counts) if norm else tuple(counts)

    def observe(self, request: ExternalEpisodeRequest) -> None:
        key, payload, _, _ = validated_payload(request)
        vector = self._format.pack(*self._vector(payload.decode("utf-8")))
        with self._db:
            self._db.execute("INSERT INTO chunks VALUES (?, ?, ?)", (key, payload, vector))

    def nearest(self, query: str) -> tuple[str, bytes]:
        vector = self._vector(query)
        rows = self._db.execute("SELECT id, source, vector FROM chunks ORDER BY rowid")
        key, payload, _ = max(
            rows, key=lambda row: sum(a * b for a, b in zip(vector, self._format.unpack(row[2]))),
        )
        return key, payload

    def sources(self) -> list[tuple[str, bytes]]:
        return self._db.execute("SELECT id, source FROM chunks ORDER BY rowid").fetchall()

    def close(self) -> None:
        self._db.close()


def run(scale: int, native: Path, scenario: str, rag_dimensions: int | None) -> dict:
    rows = [workload(i, scenario) for i in range(scale)]
    expected_sources = [(row.record_key, validated_payload(row)[1]) for row in rows]
    conflict = rows[0].model_dump(mode="json", exclude={"content_sha256"})
    conflict["observation"]["outcome"]["satisfaction"] = 0.95
    conflict_request = make_request(conflict)

    with TemporaryDirectory(prefix="memoria-external-episode-storage-") as directory:
        root = Path(directory)
        factories = {
            "sqlite": IncrementalExternalEpisodeStore,
            "bdr": lambda path: BdrExternalEpisodeCandidate(path, library_path=native),
            "bdr_shared": lambda path: BdrSharedExternalEpisodeCandidate(path, library_path=native),
        }
        journals = set(factories)
        if rag_dimensions:
            factories["rag_control"] = lambda path: VectorRetrievalControl(path, rag_dimensions)

        results = {name: {"peak_bytes": 0, "ingest_seconds": 0.0} for name in factories}
        with ExitStack() as stack:
            stores = {name: stack.enter_context(closing(create(root / name)))
                      for name, create in factories.items()}
            for row in rows:
                for name, store in stores.items():
                    start = perf_counter()
                    receipt = store.observe(row)
                    result = results[name]
                    result["ingest_seconds"] += perf_counter() - start
                    if name in journals:
                        assert receipt["ack"] and receipt["stored"]
                        assert receipt["record_key"] == row.record_key
                        assert receipt["content_sha256"] == row.content_sha256
                    result["peak_bytes"] = max(result["peak_bytes"], size(root / name))
            expected = projection(stores["sqlite"].core, scale)
            assert expected[-1].inferred and len(expected[0]) == scale
            for name in journals:
                assert stores[name].count == scale
                assert projection(stores[name].core, scale) == expected

        for name, create in factories.items():
            result = results[name]
            result["closed_bytes"] = size(root / name)
            start = perf_counter()
            with closing(create(root / name)) as restored:
                result["reopen_seconds"] = perf_counter() - start
                if name in journals:
                    if name != "sqlite":
                        assert restored._db.last_sequence() == restored._db.durable_sequence() == scale
                    start = perf_counter()
                    actual = projection(restored.core, scale)
                    result["query_suite_seconds"] = perf_counter() - start
                    assert restored.count == scale and actual == expected
                    assert restored.observe(rows[-1])["stored"] is False
                    try:
                        restored.observe(conflict_request)
                    except IncrementalEpisodeError:
                        pass
                    else:
                        raise AssertionError(f"{name} accepted a changed episode as a retry")
                    assert restored.count == scale
                    if name != "sqlite":
                        assert restored._db.last_sequence() == scale
                else:
                    assert restored.sources() == expected_sources
                    start = perf_counter()
                    match = restored.nearest(expected_sources[0][1].decode("utf-8"))
                    result["top1_seconds"] = perf_counter() - start
                    assert match == expected_sources[0]
            result["bytes_per_episode"] = round(result["closed_bytes"] / scale, 2)
        return {
            "schema": "memoria-external-episode-storage/v1",
            "episodes": scale,
            "scenario": scenario,
            "rag_dimensions": rag_dimensions,
            "source_bytes": sum(len(source) for _, source in expected_sources),
            "distinct_observation_bodies": len({
                canonical(row.observation.model_dump(mode="json", exclude={"logical_tick"})) for row in rows
            }),
            "core_parity_after_reopen": True,
            "idempotence_and_conflicting_retry": True,
            "stores": results,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bdr-library", type=Path, required=True)
    parser.add_argument("--scale", type=int, default=1000, choices=(100, 1000, 10000))
    parser.add_argument("--scenario", default="all", choices=(*SCENARIOS, "all"))
    parser.add_argument("--rag-dimensions", type=int, choices=(128, 384, 768))
    args = parser.parse_args()
    if not args.bdr_library.is_file():
        parser.error("exact native BDR shared library not found")
    scenarios = SCENARIOS if args.scenario == "all" else (args.scenario,)
    for scenario in scenarios:
        result = run(args.scale, args.bdr_library.resolve(), scenario, args.rag_dimensions)
        print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
