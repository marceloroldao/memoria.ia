"""Experimental BDR episode journal with lossless observation sharing."""
from __future__ import annotations

from hashlib import sha256
import json

from .external_episode_bdr_candidate import BdrExternalEpisodeCandidate, _id_key
from .external_episode_contract import FORMAT, canonical
from .external_episode_incremental import MAX_ENVELOPE_BYTES, IncrementalEpisodeError

_DIGEST_SIZE = 32
_RECORD_HEADER_SIZE = _DIGEST_SIZE * 2


def _body_key(digest: bytes) -> bytes:
    return b"external:shared:v1:body:" + digest


class BdrSharedExternalEpisodeCandidate(BdrExternalEpisodeCandidate):
    """Persist canonical shared bodies and exact episode metadata in one batch."""

    _format = b"memoria-v2-external-episode-bdr-shared/v1"
    _backend = "bdr-shared-candidate"

    def _record_operations(
        self, key: str, payload: bytes,
    ) -> list[tuple[str | bytes, bytes]]:
        envelope = json.loads(payload)
        observation = envelope["observation"]
        tick = observation.pop("logical_tick")
        body = canonical(observation)
        body_digest = sha256(body).digest()
        body_key = _body_key(body_digest)
        metadata = canonical([tick, envelope["source"]])
        operations: list[tuple[str | bytes, bytes]] = [
            (_id_key(key), body_digest + sha256(payload).digest() + metadata),
        ]
        previous = self._db.get(body_key)
        if previous is None:
            operations.append((body_key, body))
        elif previous != body:
            raise IncrementalEpisodeError("BDR shared observation body digest mismatch")
        return operations

    def _read_payload(self, key: str) -> bytes | None:
        record = self._db.get(_id_key(key))
        if record is None:
            return None
        if not _RECORD_HEADER_SIZE < len(record) <= MAX_ENVELOPE_BYTES:
            raise IncrementalEpisodeError("BDR shared episode metadata length invalid")
        body_digest = record[:_DIGEST_SIZE]
        original_digest = record[_DIGEST_SIZE:_RECORD_HEADER_SIZE]
        body = self._db.get(_body_key(body_digest))
        if body is None or len(body) > MAX_ENVELOPE_BYTES or sha256(body).digest() != body_digest:
            raise IncrementalEpisodeError("BDR shared observation body missing or corrupt")
        try:
            tick, source = json.loads(record[_RECORD_HEADER_SIZE:])
            observation = json.loads(body)
            payload = canonical({
                "schema": FORMAT,
                "record_key": key,
                "source": source,
                "observation": {**observation, "logical_tick": tick},
                "authority": "observed-outcome-only",
                "world_write_authority": False,
            })
        except (ValueError, TypeError) as exc:
            raise IncrementalEpisodeError("BDR shared episode encoding invalid") from exc
        if sha256(payload).digest() != original_digest:
            raise IncrementalEpisodeError("BDR shared episode digest mismatch")
        return payload
