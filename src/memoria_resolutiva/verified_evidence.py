from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import hashlib
import json
from typing import Literal

from .evidence_core import EvidenceCore, EvidenceEdge


STRUCTURED_ASSERTION_RULE = "structured-assertion-v1"
_ASSERTION_FIELDS = {"subject", "predicate", "object", "polarity"}
Polarity = Literal["positive", "negative"]


@dataclass(frozen=True, slots=True)
class EvidencePassage:
    evidence_id: str
    origin: str
    start_byte: int
    end_byte: int
    source_sha256: str
    text: str


@dataclass(frozen=True, slots=True)
class VerifiedEvidence:
    subject: str
    predicate: str
    object: str
    polarity: Polarity
    rule: str
    passages: tuple[EvidencePassage, ...]


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate assertion fields")
    return fields


def _asserted_polarity(edge: EvidenceEdge) -> Polarity | None:
    try:
        assertion = json.loads(edge.source_text, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return None
    if not isinstance(assertion, dict) or assertion.keys() != _ASSERTION_FIELDS:
        return None
    if (assertion["subject"], assertion["predicate"], assertion["object"]) != (
        edge.subject,
        edge.predicate,
        edge.object,
    ):
        return None
    polarity = assertion["polarity"]
    if polarity == "positive":
        return "positive"
    if polarity == "negative":
        return "negative"
    return None


def verify_relation(
    core: EvidenceCore,
    subject: str,
    predicate: str,
    object: str,
    *,
    polarity: Polarity = "positive",
    namespace: str | None = None,
    epoch: int | None = None,
) -> list[VerifiedEvidence]:
    """Resolve an exact structured request against explicitly asserted evidence.

    The source asserts the result within the requested scope. The verifier
    checks that assertion, without adjudicating the source's real-world truth.
    """
    claim = (subject.strip(), predicate.strip(), object.strip())
    return _verify_assertion(core.active_edges(namespace=namespace, epoch=epoch), claim, polarity)


def _verify_assertion(
    edges: Iterable[EvidenceEdge],
    claim: tuple[str, str, str],
    polarity: Polarity,
) -> list[VerifiedEvidence]:
    witnesses: list[tuple[EvidenceEdge, bytes]] = []
    for edge in edges:
        if (edge.subject, edge.predicate, edge.object) != claim:
            continue
        asserted = _asserted_polarity(edge)
        if asserted is None:
            continue
        try:
            source_bytes = edge.source_text.encode("utf-8")
        except UnicodeEncodeError:
            continue
        if asserted != polarity:
            return []
        witnesses.append((edge, source_bytes))

    if not witnesses:
        return []
    edge, source_bytes = min(
        witnesses, key=lambda item: (item[0].evidence_id, item[0].origin, item[1])
    )
    passage = EvidencePassage(
        evidence_id=edge.evidence_id,
        origin=edge.origin,
        start_byte=0,
        end_byte=len(source_bytes),
        source_sha256=hashlib.sha256(source_bytes).hexdigest(),
        text=edge.source_text,
    )
    return [VerifiedEvidence(*claim, polarity, STRUCTURED_ASSERTION_RULE, (passage,))]
