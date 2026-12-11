"""Replay bounded arithmetic over a source-declared list of operands."""

from __future__ import annotations

from decimal import Decimal, localcontext
import json
import re

from .evidence_core import EvidenceCore, EvidenceEdge
from .verified_evidence import VerifiedEvidence, _unique_fields, _verify_assertion


PLAN_PREDICATE = "calculation_plan"
QUANTITY_PREDICATE = "quantity"
RESULT_PREDICATE = "calculated_quantity"
_QUANTITY = re.compile(r"(-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,6})?) ([A-Za-z][A-Za-z0-9]{0,15})")
_UNIT = re.compile(r"[A-Za-z][A-Za-z0-9]{0,15}")
_PLAN_FIELDS = {"operation", "operands", "unit"}
_MAX_OPERANDS = 32


def _plan(value: str) -> tuple[str, list[str], str] | None:
    try:
        plan = json.loads(value, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return None
    if not isinstance(plan, dict) or plan.keys() != _PLAN_FIELDS:
        return None
    operation, operands, unit = plan["operation"], plan["operands"], plan["unit"]
    if operation not in ("sum", "difference") or not isinstance(operands, list):
        return None
    if not 2 <= len(operands) <= _MAX_OPERANDS or (operation == "difference" and len(operands) != 2):
        return None
    if not isinstance(unit, str) or _UNIT.fullmatch(unit) is None:
        return None
    if any(not isinstance(item, str) or not item or item != item.strip() for item in operands):
        return None
    identities = {EvidenceCore._key(item) for item in operands}
    if len(identities) != len(operands):
        return None
    return operation, operands, unit


def _single_assertion(
    edges: list[EvidenceEdge], subject: str, predicate: str,
) -> VerifiedEvidence | None:
    objects = {edge.object for edge in edges}
    if len(objects) != 1 or any(edge.subject != subject for edge in edges):
        return None
    result = _verify_assertion(edges, (subject, predicate, next(iter(objects))), "positive")
    return result[0] if result else None


def verify_calculation(
    core: EvidenceCore,
    subject: str,
    *,
    namespace: str | None = None,
    epoch: int | None = None,
) -> list[VerifiedEvidence]:
    """Evaluate the active plan of a named calculation and return its proof.

    The recorded plan declares which quantities to combine and their order.
    The result describes that expression, with no implied claim that a plan
    covers every real-world event associated with its subject.
    """
    subject = subject.strip()
    active = core.active_edges(namespace=namespace, epoch=epoch)
    plan_proof = _single_assertion(
        [edge for edge in active if edge.predicate == PLAN_PREDICATE
         and EvidenceCore._key(edge.subject) == EvidenceCore._key(subject)],
        subject,
        PLAN_PREDICATE,
    )
    if plan_proof is None or (plan := _plan(plan_proof.object)) is None:
        return []
    operation, operands, unit = plan

    quantity_edges: dict[str, list[EvidenceEdge]] = {EvidenceCore._key(item): [] for item in operands}
    for edge in active:
        if edge.predicate == QUANTITY_PREDICATE:
            bucket = quantity_edges.get(EvidenceCore._key(edge.subject))
            if bucket is not None:
                bucket.append(edge)

    values: list[Decimal] = []
    passages = list(plan_proof.passages)
    for item in operands:
        proof = _single_assertion(quantity_edges[EvidenceCore._key(item)], item, QUANTITY_PREDICATE)
        if proof is None:
            return []
        match = _QUANTITY.fullmatch(proof.object)
        if match is None or match[2] != unit:
            return []
        values.append(Decimal(match[1]))
        passages.extend(proof.passages)

    if len({passage.evidence_id for passage in passages}) != len(passages):
        return []

    # At most 32 inputs of twelve integer and six fractional digits fit exactly.
    with localcontext() as context:
        context.prec = 24
        value = sum(values) if operation == "sum" else values[0] - values[1]
    formatted = format(value, "f") if value else "0"
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return [VerifiedEvidence(
        subject, RESULT_PREDICATE, f"{formatted} {unit}", "positive",
        f"quantity-{operation}-v1", tuple(passages),
    )]
