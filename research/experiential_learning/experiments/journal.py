"""Append-only observations over the qualified RC4 Atomic BDR contract."""

import json
from dataclasses import asdict
from pathlib import Path

from bdr.atomic import AtomicBDR, DurabilityMode

from .prediction import Observation

_FORMAT_KEY = "experiential:format"
_FORMAT = b"memoria.ia-experiential-observations-v1"


class ObservationJournal:
    """A dedicated, single-owner BDR directory. One durable batch per admission."""

    def __init__(self, root: Path, library: Path):
        if not library.is_file():
            raise ValueError("a native BDR Atomic library is required")
        self.db = AtomicBDR.open(root, library_path=library)
        self.failed = False
        try:
            self.count = self.db.last_sequence()
            marker = self.db.get(_FORMAT_KEY)
            if self.db.durable_sequence() != self.count:
                raise RuntimeError("BDR journal has an unacknowledged sequence")
            if marker != (_FORMAT if self.count else None):
                raise RuntimeError("unexpected observation journal format")
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_exception):
        self.db.close()

    @staticmethod
    def _key(step: int) -> str:
        return f"experiential:observed:{step:020d}"

    @staticmethod
    def _encode(observation: Observation) -> bytes:
        return json.dumps(asdict(observation), sort_keys=True, separators=(",", ":")).encode()

    def append(self, observation: Observation) -> bool:
        if self.failed:
            raise RuntimeError("observation journal requires reopen")
        step = observation.step
        key = self._key(step)
        payload = self._encode(observation)
        if step < self.count:
            if self.db.get(key) != payload:
                raise ValueError("conflicting replay of an observed slot")
            return False
        if step != self.count:
            raise ValueError("observation is outside the next admission slot")

        operations = [(key, payload)]
        if step == 0:
            operations.append((_FORMAT_KEY, _FORMAT))
        try:
            result = self.db.put_many(operations, durability=DurabilityMode.BATCH_SYNC)
            if (
                not result.durable
                or result.operations != len(operations)
                or result.sequence != step + 1
                or self.db.durable_sequence() < result.sequence
            ):
                raise RuntimeError("observation durability was not confirmed")
        except BaseException:
            self.failed = True
            raise
        self.count += 1
        return True

    def observations(self):
        if self.failed:
            raise RuntimeError("observation journal requires reopen")
        for step in range(self.count):
            payload = self.db.get(self._key(step))
            if payload is None:
                raise RuntimeError("observation missing from durable sequence")
            row = json.loads(payload)
            row["prefix"] = tuple(row["prefix"])
            observation = Observation(**row)
            if observation.step != step or self._encode(observation) != payload:
                raise RuntimeError("noncanonical durable observation")
            yield observation
