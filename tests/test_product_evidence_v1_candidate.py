from __future__ import annotations

import hashlib
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from memoria_resolutiva.bdr_store import native_bdr_available
from memoria_resolutiva.product_evidence import ProductEvidenceService, attach_evidence_routes


def _client(tmp_path, backend="sqlite"):
    service = ProductEvidenceService.open(
        tmp_path / "evidence",
        backend=backend,
        allow_fallback=False,
    )
    app = FastAPI()
    attach_evidence_routes(app, api_key="secret", service=service)
    return service, TestClient(app)


def test_product_evidence_http_ingest_infer_restart_is_deterministic(tmp_path):
    service, client = _client(tmp_path)
    headers = {"X-Memoria-Key": "secret"}

    first = client.post(
        "/api/v1/evidence/relations",
        headers=headers,
        json={
            "subject": "Delta",
            "predicate": "powers",
            "object": "controlador",
            "evidence_id": "e1",
            "source_text": "A fonte Delta alimenta o controlador.",
            "provenance": "sensor-a",
            "origin": "origin-a",
            "confidence": 0.9,
            "namespace": "lab",
            "epoch": 0,
        },
    )
    assert first.status_code == 201
    assert first.json()["persistence"]["backend"] == "sqlite"

    second = client.post(
        "/api/v1/evidence/relations",
        headers=headers,
        json={
            "subject": "controlador",
            "predicate": "belongs_to",
            "object": "Orion",
            "evidence_id": "e2",
            "source_text": "O controlador pertence ao Orion.",
            "provenance": "registry-b",
            "origin": "origin-b",
            "confidence": 0.8,
            "namespace": "lab",
            "epoch": 1,
        },
    )
    assert second.status_code == 201

    request = {
        "source": "Delta",
        "target": "Orion",
        "namespace": "lab",
        "max_hops": 2,
    }
    inferred = client.post("/api/v1/evidence/infer", headers=headers, json=request)
    assert inferred.status_code == 200
    body = inferred.json()
    assert body["inferred"] is True
    assert body["unsupported_claims"] == 0
    assert body["paths"][0]["predicates"] == ["powers", "belongs_to"]
    assert body["paths"][0]["synthesized_claims"] == 0
    assert body["paths"][0]["evidence_verified"] is False

    restarted = ProductEvidenceService.open(
        tmp_path / "evidence",
        backend="sqlite",
        allow_fallback=False,
    )
    restarted_app = FastAPI()
    attach_evidence_routes(restarted_app, api_key="secret", service=restarted)
    restarted_client = TestClient(restarted_app)
    after_restart = restarted_client.post(
        "/api/v1/evidence/infer",
        headers=headers,
        json=request,
    )
    assert after_restart.status_code == 200
    assert after_restart.json() == body
    assert restarted.receipt is not None
    assert restarted.backend == "sqlite"
    assert service.receipt is not None
    assert restarted.receipt.state_id == service.receipt.state_id


def test_product_evidence_routes_require_admin_key(tmp_path):
    _service, client = _client(tmp_path)
    assert client.get("/api/v1/evidence/health").status_code == 401
    assert client.post(
        "/api/v1/evidence/infer",
        json={"source": "A", "target": "B"},
    ).status_code == 401
    assert client.post(
        "/api/v1/evidence/verified",
        json={"subject": "A", "predicate": "powers", "object": "B"},
    ).status_code == 401


@pytest.mark.parametrize("backend", [
    "sqlite",
    pytest.param("bdr", marks=pytest.mark.skipif(not native_bdr_available(), reason="native BDR extension not built")),
])
def test_structured_proof_requires_support_and_relevance_after_restart(tmp_path, backend):
    _service, client = _client(tmp_path, backend)
    headers = {"X-Memoria-Key": "secret"}
    motor = {"subject": "motor", "predicate": "has_voltage", "object": "24 V"}
    light = {"subject": "lâmpada", "predicate": "has_voltage", "object": "12 V"}
    source = json.dumps(dict(light, polarity="positive"), ensure_ascii=False)

    for claim, evidence_id, source_text in (
        (motor, "unrelated", "A porta da cozinha é azul."),
        (motor, "mismatched", source),
        (light, "matching", source),
    ):
        response = client.post(
            "/api/v1/evidence/relations", headers=headers,
            json=dict(claim, evidence_id=evidence_id, source_text=source_text),
        )
        assert response.status_code == 201
        assert response.json()["persistence"]["backend"] == backend

    _reopened, restarted_client = _client(tmp_path, backend)
    assert _reopened.receipt == _service.receipt
    for current in (client, restarted_client):
        response = current.post("/api/v1/evidence/verified", headers=headers, json=motor)
        assert response.status_code == 200
        assert response.json() == []

        response = current.post("/api/v1/evidence/verified", headers=headers, json=light)
        assert response.status_code == 200
        assert response.json() == [dict(light, polarity="positive", rule="structured-assertion-v1", passages=[{
            "evidence_id": "matching", "origin": "api", "start_byte": 0,
            "end_byte": len(source.encode("utf-8")),
            "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(), "text": source,
        }])]
    assert client.post("/api/v1/evidence/verified", headers=headers, json=light).content == response.content


def test_structured_proof_rejects_polarity_conflicts_and_duplicate_fields(tmp_path):
    _service, client = _client(tmp_path)
    headers = {"X-Memoria-Key": "secret"}
    claim = {"subject": "motor", "predicate": "has_voltage", "object": "24 V"}
    ingest = "/api/v1/evidence/relations"
    verify = "/api/v1/evidence/verified"
    positive = json.dumps(dict(claim, polarity="positive"))
    negative = json.dumps(dict(claim, polarity="negative"))

    assert client.post(ingest, headers=headers, json=dict(
        claim, evidence_id="ambiguous", source_text=positive[:-1] + ', "polarity": "positive"}', epoch=0,
    )).status_code == 201
    assert client.post(verify, headers=headers, json=claim).json() == []

    assert client.post(ingest, headers=headers, json=dict(
        claim, evidence_id="negative", source_text=negative, epoch=1,
    )).status_code == 201
    assert client.post(verify, headers=headers, json=claim).json() == []
    assert client.post(verify, headers=headers, json=dict(claim, polarity="negative")).json()[0]["polarity"] == "negative"

    assert client.post(ingest, headers=headers, json=dict(
        claim, evidence_id="positive", source_text=positive, epoch=1,
    )).status_code == 201
    assert client.post(verify, headers=headers, json=claim).json() == []
    assert client.post(verify, headers=headers, json=dict(claim, polarity="negative")).json() == []
