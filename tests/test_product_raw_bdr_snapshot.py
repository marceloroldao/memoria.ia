from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from scripts.benchmark_external_episode_bdr import episode
from memoria_resolutiva.bdr_store import BDRResolutiveMemory, native_bdr_available
from memoria_resolutiva.product_backup import create_backup, restore_backup
from memoria_resolutiva.product_persistence import (
    PersistentEnterpriseMemoryService, ProductSnapshotPersistence, _RAW_HEAD,
)
from memoria_resolutiva.product_service import EnterpriseMemoryService, _read_manifest

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux") or not native_bdr_available(),
    reason="requires Linux and the native BDR extension",
)

HEADERS = {"X-Memoria-Key": "test-key"}


def build_app():
    from memoria_resolutiva.product_server import build_app as factory

    return factory()


@pytest.fixture
def product(tmp_path, monkeypatch) -> Path:
    for key, value in {
        "MEMORIA_DATA_DIR": str(tmp_path),
        "MEMORIA_ORGANIZATION_ID": "test-org",
        "MEMORIA_API_KEY": "test-key",
        "MEMORIA_STORAGE_BACKEND": "bdr",
        "MEMORIA_STORAGE_ALLOW_FALLBACK": "false",
        "MEMORIA_PRODUCT_SNAPSHOT_MODE": "bdr-raw",
        "MEMORIA_CONVERSATION_RUNTIME": "python",
        "MEMORIA_EPISODIC_RUNTIME": "python",
    }.items():
        monkeypatch.setenv(key, value)
    return tmp_path


def write_memory(client: TestClient, value: int = 24):
    return client.post(
        "/api/v1/memories", headers=HEADERS,
        json={"knowledge_id": "power", "key": "voltage", "payload": value},
    )


def resolve(client: TestClient, *, include_revoked: bool = False, version: int | None = None):
    query = {"key": "voltage", "include_revoked": include_revoked}
    if version is not None:
        query["version"] = version
    response = client.post("/api/v1/memories/resolve", headers=HEADERS, json=query)
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize("operation", ["first-write", "update", "revoke"])
def test_reopen_recovers_atomic_head_after_process_exit(product, operation):
    if operation != "first-write":
        with TestClient(build_app()) as client:
            assert write_memory(client).status_code == 201
            if operation == "revoke":
                assert client.put(
                    "/api/v1/memories/voltage", headers=HEADERS, json={"payload": 12},
                ).status_code == 200

    command = r"""
import os
import sys
from fastapi.testclient import TestClient
from memoria_resolutiva import product_persistence
from memoria_resolutiva.product_server import app

operation = sys.argv[1]
def interrupt(root, snapshot, manifest):
    if operation == "update":
        product_persistence._atomic_write(root / "memory.snapshot", snapshot)
    os._exit(73)

headers = {"X-Memoria-Key": "test-key"}
with TestClient(app) as client:
    product_persistence._publish_raw_snapshot = interrupt
    path = "/api/v1/memories"
    if operation == "first-write":
        client.post(path, headers=headers, json={"knowledge_id": "power", "key": "voltage", "payload": 24})
    elif operation == "update":
        client.put(path + "/voltage", headers=headers, json={"payload": 12})
    else:
        client.delete(path + "/voltage", headers=headers)
"""
    child = subprocess.run(
        [sys.executable, "-c", command, operation], capture_output=True, text=True, timeout=20,
    )
    assert child.returncode == 73, child.stderr
    if operation == "first-write":
        assert not (product / "enterprise.manifest.json").exists()
    elif operation == "update":
        with pytest.raises(ValueError, match="portable product snapshot checksum"):
            EnterpriseMemoryService.load(product)
    else:
        assert not next(iter(_read_manifest(product / "enterprise.manifest.json")["entries"].values()))["revoked"]

    with TestClient(build_app()) as client:
        result = resolve(client)
        if operation == "revoke":
            assert not result["hit"]
            record = resolve(client, include_revoked=True)["record"]
            assert record["revoked"]
        else:
            record = result["record"]
        assert record["version"] == (1 if operation == "first-write" else 2)
        assert record["payload"] == (24 if operation == "first-write" else 12)
        assert resolve(client, include_revoked=True, version=1)["record"]["payload"] == 24
    portable = EnterpriseMemoryService.load(product)
    assert portable.statistics["revoked_memory_count"] == int(operation == "revoke")


def test_migrate_legacy_bdr_and_restore_portable_backup(product, monkeypatch):
    monkeypatch.setenv("MEMORIA_PRODUCT_SNAPSHOT_MODE", "indexed")
    with TestClient(build_app()) as client:
        assert write_memory(client).status_code == 201
    legacy = product / "persistence" / "atomic.bdw4"
    original = legacy.read_bytes()

    monkeypatch.setenv("MEMORIA_PRODUCT_SNAPSHOT_MODE", "bdr-raw")
    with TestClient(build_app()) as client:
        assert resolve(client)["record"]["payload"] == 24
        assert client.put(
            "/api/v1/memories/voltage", headers=HEADERS, json={"payload": 12},
        ).status_code == 200
    assert legacy.read_bytes() == original
    archive = create_backup(product, product / "backup.zip")
    target = product / "restored"
    restore_backup(archive, target, expected_organization_id="test-org")
    monkeypatch.setenv("MEMORIA_DATA_DIR", str(target))
    with TestClient(build_app()) as client:
        assert resolve(client)["record"]["payload"] == 12
        assert resolve(client, version=1)["record"]["payload"] == 24
    monkeypatch.setenv("MEMORIA_DATA_DIR", str(product))
    monkeypatch.setenv("MEMORIA_PRODUCT_SNAPSHOT_MODE", "indexed")
    with pytest.raises(ValueError, match="raw product snapshot store exists"):
        build_app()


def test_stale_snapshot_writer_cannot_overwrite_head(product):
    def load():
        return PersistentEnterpriseMemoryService.load(
            product, persistence=ProductSnapshotPersistence(
                product / "persistence", backend="bdr", raw_bdr=True,
            ),
        )

    with TestClient(build_app()) as client:
        assert write_memory(client).status_code == 201
        old_writer = load()
        assert client.put(
            "/api/v1/memories/voltage", headers=HEADERS, json={"payload": 12},
        ).status_code == 200
        with pytest.raises(RuntimeError, match="head changed"):
            old_writer.save(product)
        assert resolve(client)["record"]["payload"] == 12


@pytest.mark.parametrize("runtime", ["python", "native"])
def test_raw_snapshots_coexist_with_sqlite_incremental_episodes(product, monkeypatch, runtime):
    if runtime == "native" and not os.environ.get("MEMORIA_NATIVE_LIB"):
        pytest.skip("requires the native server runtime library")
    monkeypatch.setenv("MEMORIA_CONVERSATION_RUNTIME", runtime)
    monkeypatch.setenv("MEMORIA_EPISODIC_RUNTIME", runtime)
    monkeypatch.setenv("MEMORIA_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("MEMORIA_EXTERNAL_EPISODE_PERSISTENCE", "sqlite-incremental")
    observation = episode(1).model_dump(mode="json")
    with TestClient(build_app()) as client:
        assert write_memory(client).status_code == 201
        result = client.post("/api/v1/external/episodes", headers=HEADERS, json=observation)
        assert result.status_code == 201
        assert result.json()["persistence"]["backend"] == "sqlite-incremental"
        health = client.get("/api/v1/external/episodes/health", headers=HEADERS)
        assert health.status_code == 200
        assert health.json()["mode"] == "sqlite-incremental" and health.json()["observations"] == 1
    assert (product / "persistence" / "raw-snapshots" / "atomic.bdw4").is_file()
    with TestClient(build_app()) as client:
        assert resolve(client)["record"]["payload"] == 24
        retry = client.post("/api/v1/external/episodes", headers=HEADERS, json=observation)
        assert retry.status_code == 201 and not retry.json()["stored"]


def test_corrupt_bdr_snapshot_does_not_load_portable_copy(product):
    with TestClient(build_app()) as client:
        assert write_memory(client).status_code == 201
    manifest = _read_manifest(product / "enterprise.manifest.json")
    key = "product-snapshot:" + manifest["snapshot_sha256"]
    with closing(BDRResolutiveMemory(product / "persistence" / "raw-snapshots")) as store:
        assert store.db.get(_RAW_HEAD) is not None
        store.db.put_many([(key, b"invalid")], durable=True)
    with pytest.raises(ValueError, match="raw product snapshot checksum mismatch"):
        build_app()
