from __future__ import annotations

from decimal import localcontext
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.evidence_core import EvidenceCore
from memoria_resolutiva.product_evidence import ProductEvidenceService, attach_evidence_routes
from memoria_resolutiva.verified_calculation import verify_calculation


def _assertion(subject, predicate, value, polarity="positive"):
    return {"subject": subject, "predicate": predicate, "object": value, "polarity": polarity}


def _observe(core, subject, predicate, value, *, polarity="positive", source_text=None, evidence_id=None, namespace="lab"):
    return core.observe_relation(
        subject, predicate, value, source_text=source_text or json.dumps(_assertion(subject, predicate, value, polarity)),
        evidence_id=evidence_id or subject, epoch=0, namespace=namespace,
    )


def _plan(operation, operands, unit="USD"):
    return json.dumps({"operation": operation, "operands": operands, "unit": unit})


@pytest.mark.parametrize(("operation", "expected"), [("sum", "31.25 USD"), ("difference", "-8.75 USD")])
@pytest.mark.parametrize("backend", [
    "sqlite",
    pytest.param("bdr", marks=pytest.mark.skipif(not native_bdr_available(), reason="native BDR extension not built")),
])
def test_calculation_replays_ordered_verified_operands_through_the_api(tmp_path, operation, expected, backend):
    def open_api():
        service = ProductEvidenceService.open(tmp_path, backend=backend, allow_fallback=False)
        app = FastAPI()
        attach_evidence_routes(app, api_key="test", service=service)
        return TestClient(app)

    api = open_api()
    headers = {"X-Memoria-Key": "test"}
    for subject, predicate, value in (
        ("invoice", "calculation_plan", _plan(operation, ["item-a", "item-b"])),
        ("item-b", "quantity", "20 USD"),
        ("item-a", "quantity", "11.25 USD"),
    ):
        assertion = _assertion(subject, predicate, value)
        ingested = api.post("/api/v1/evidence/relations", json={
            "subject": subject, "predicate": predicate, "object": value,
            "source_text": json.dumps(assertion), "evidence_id": subject, "namespace": "invoices",
        }, headers=headers)
        assert ingested.status_code == 201
        assert ingested.json()["persistence"]["backend"] == backend

    request = {"subject": "invoice", "namespace": "invoices"}
    path = "/api/v1/evidence/verified-calculation"
    assert api.post(path, json=request).status_code == 401
    assert api.post(path, json=dict(request, operands=["item-b"]), headers=headers).status_code == 422
    assert api.post(path, json=dict(request, namespace="another"), headers=headers).json() == []
    response = api.post(path, json=request, headers=headers)
    assert response.status_code == 200
    proof, = response.json()
    assert proof["object"] == expected
    assert proof["rule"] == f"quantity-{operation}-v1"
    assert [row["evidence_id"] for row in proof["passages"]] == ["invoice", "item-a", "item-b"]
    assert open_api().post(path, json=request, headers=headers).content == response.content


@pytest.mark.parametrize(("operands", "left", "right", "fault"), [
    (["x", "X"], "1 USD", "2 USD", None),
    (["x", "y"], "1 USD", "2 BRL", None),
    (["x", "y"], "1 USD", "2e2 USD", None),
    (["x", "y"], "1 USD", "2 USD", "mismatched_source"),
    (["x", "y"], "1 USD", "2 USD", "conflict"),
    (["x", "y"], "1 USD", "2 USD", "negative"),
    (["x", "y"], "1 USD", "2 USD", "reused_evidence_id"),
    (["x", "y"], "1 USD", "2 USD", "unverified_plan"),
])
def test_calculation_abstains_on_indeterminate_operands(operands, left, right, fault):
    core = EvidenceCore()
    _observe(core, "total", "calculation_plan", _plan("sum", operands),
             source_text="Insufficient plan" if fault == "unverified_plan" else None)
    _observe(core, "x", "quantity", left)
    _observe(core, operands[1], "quantity", right,
             polarity="negative" if fault == "negative" else "positive",
             source_text=json.dumps(_assertion("z", "quantity", right)) if fault == "mismatched_source" else None,
             evidence_id="x" if fault == "reused_evidence_id" else None)
    if fault == "conflict":
        _observe(core, "y", "quantity", "3 USD", evidence_id="conflicting")
    assert verify_calculation(core, "total", namespace="lab") == []


def test_calculation_uses_exact_precision_even_with_a_smaller_decimal_context():
    core = EvidenceCore()
    _observe(core, "total", "calculation_plan", _plan("sum", ["x", "y"]))
    _observe(core, "x", "quantity", "999999999999.999999 USD")
    _observe(core, "y", "quantity", "0.000002 USD")
    with localcontext() as context:
        context.prec = 4
        proof, = verify_calculation(core, "total", namespace="lab")
    assert proof.object == "1000000000000.000001 USD"
