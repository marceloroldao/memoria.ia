from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import sys

from .api_v90 import ResolutiveMemoryAPI
from .bdr_store import BDRResolutiveMemory, native_bdr_available
from .product_identity import OrganizationIdentity
from .product_service import (
    EnterpriseMemoryService, _LogicalEntry, _atomic_write, _decode_manifest, _manifest_bytes, _read_manifest,
    _read_portable_snapshot,
)
from .sqlite_store import SQLiteResolutiveMemory
from .storage_backend import open_resolutive_memory


_RAW_HEAD = "product-snapshot:head:v1"


def _publish_raw_snapshot(root: Path, snapshot: bytes, manifest: bytes) -> None:
    for name, data in (("memory.snapshot", snapshot), ("enterprise.manifest.json", manifest)):
        path = root / name
        if not path.is_file() or path.read_bytes() != data:
            _atomic_write(path, data)


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass(frozen=True, slots=True)
class SnapshotReceipt:
    backend: str
    snapshot_id: str
    sha256: str

    def as_dict(self) -> dict[str, str]:
        return {
            "backend": self.backend,
            "snapshot_id": self.snapshot_id,
            "sha256": self.sha256,
        }


class ProductSnapshotPersistence:
    """Durable blob boundary for Product Alpha snapshots.

    The resolutive engine remains the in-memory authority while running. On each
    product save, the already validated engine snapshot is mirrored into the
    selected BDR/SQLite backend. The filesystem snapshot remains as a portable
    backup/export copy. Normal restart prefers the durable backend copy.
    """

    def __init__(
        self,
        root: str | Path,
        *,
        backend: str | None = None,
        allow_fallback: bool = True,
        raw_bdr: bool = False,
    ) -> None:
        self.root = Path(root)
        self.backend = backend
        self.allow_fallback = allow_fallback
        self.raw_bdr = raw_bdr
        self._raw_root = self.root / "raw-snapshots"
        self._raw_head: bytes | None = None
        if raw_bdr and (not sys.platform.startswith("linux") or not native_bdr_available()):
            raise RuntimeError("raw product snapshots require Linux and the native BDR extension")
        if self.raw_store_exists and not raw_bdr:
            raise ValueError("raw product snapshot store exists; MEMORIA_PRODUCT_SNAPSHOT_MODE=bdr-raw is required")
        self.last_backend: str | None = None
        self.portable_fallback_used = False

    @property
    def raw_store_exists(self) -> bool:
        return self._raw_root.exists()

    @contextmanager
    def _open_raw(self):
        # Serialize native handles across processes. A stale writer also has
        # to prove it loaded the current head before it can advance it.
        import fcntl

        self._raw_root.mkdir(parents=True, exist_ok=True)
        with (self._raw_root / "writer.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with BDRResolutiveMemory(self._raw_root) as store:
                yield store.db

    def save_raw(self, root: Path, snapshot: bytes, data: dict) -> None:
        digest = hashlib.sha256(snapshot).hexdigest()
        key = f"product-snapshot:{digest}"
        manifest = _manifest_bytes({**data, "snapshot_sha256": digest})
        with self._open_raw() as db:
            previous = db.get(_RAW_HEAD)
            if previous != self._raw_head:
                raise RuntimeError("raw product snapshot head changed; reload before saving")
            existing = db.get(key)
            if existing is not None and existing != snapshot:
                raise ValueError("raw product snapshot checksum mismatch")
            if previous is not None and existing is None:
                if _decode_manifest(previous)["snapshot_sha256"] == digest:
                    raise ValueError("raw product snapshot referenced by head is missing")
            if previous != manifest or existing is None:
                batch = [(_RAW_HEAD, manifest)]
                if existing is None:
                    batch.append((key, snapshot))
                sequence = db.put_many(batch, durable=True)
                if db.durable_sequence < sequence:
                    raise RuntimeError("raw product snapshot durability not confirmed")
                if previous is None:
                    for directory in (self._raw_root, self.root, self.root.parent, self.root.parent.parent):
                        _sync_directory(directory)
            self._raw_head = manifest
            self.last_backend = "bdr"
            _publish_raw_snapshot(root, snapshot, manifest)

    def load_raw(self, root: Path) -> tuple[dict, ResolutiveMemoryAPI] | None:
        if not self.raw_store_exists:
            return None
        with self._open_raw() as db:
            manifest = db.get(_RAW_HEAD)
            if manifest is None:
                if db.last_sequence:
                    raise ValueError("raw product snapshot head is missing")
                return None
            if db.durable_sequence != db.last_sequence:
                raise ValueError("raw product snapshot head is not durable")
            data = _decode_manifest(manifest)
            digest = data["snapshot_sha256"]
            snapshot = db.get(f"product-snapshot:{digest}")
            if snapshot is None or hashlib.sha256(snapshot).hexdigest() != digest:
                raise ValueError("raw product snapshot checksum mismatch")
            memory = ResolutiveMemoryAPI.from_snapshot_bytes(snapshot)
            _publish_raw_snapshot(root, snapshot, manifest)
            self._raw_head = manifest
            self.last_backend = "bdr"
            return data, memory

    @staticmethod
    def _backend_name(store: object) -> str:
        if isinstance(store, BDRResolutiveMemory):
            return "bdr"
        if isinstance(store, SQLiteResolutiveMemory):
            return "sqlite"
        return type(store).__name__.lower()

    def _open(self, *, backend: str | None = None, allow_fallback: bool | None = None):
        store = open_resolutive_memory(
            self.root,
            backend=backend if backend is not None else self.backend,
            allow_fallback=self.allow_fallback if allow_fallback is None else allow_fallback,
        )
        self.last_backend = self._backend_name(store)
        return store

    def store_bytes(self, payload: bytes) -> SnapshotReceipt:
        digest = hashlib.sha256(payload).hexdigest()
        snapshot_id = f"product-snapshot:{digest}"
        store = self._open()
        backend_name = self._backend_name(store)
        try:
            try:
                existing = store.reconstruct(snapshot_id)
            except KeyError:
                existing = None
            if existing is None:
                store.add(snapshot_id, payload)
            elif existing != payload:
                raise ValueError("snapshot id collision in product persistence backend")
        finally:
            store.close()
        return SnapshotReceipt(backend_name, snapshot_id, digest)

    def load_bytes(self, receipt: dict[str, str]) -> bytes:
        backend = str(receipt["backend"]).lower()
        snapshot_id = str(receipt["snapshot_id"])
        expected = str(receipt["sha256"])
        store = self._open(backend=backend, allow_fallback=False)
        try:
            payload = store.reconstruct(snapshot_id)
        finally:
            store.close()
        actual = hashlib.sha256(payload).hexdigest()
        if actual != expected:
            raise ValueError("product snapshot persistence checksum mismatch")
        return payload

    def restore_or_portable_fallback(self, receipt: dict[str, str], portable_path: Path) -> bytes:
        try:
            self.portable_fallback_used = False
            return self.load_bytes(receipt)
        except (KeyError, RuntimeError, OSError):
            if not portable_path.is_file():
                raise
            payload = portable_path.read_bytes()
            expected = str(receipt.get("sha256", ""))
            if hashlib.sha256(payload).hexdigest() != expected:
                raise ValueError("portable snapshot does not match durable persistence receipt")
            self.portable_fallback_used = True
            return payload


class PersistentEnterpriseMemoryService(EnterpriseMemoryService):
    """Product facade with selectable BDR/SQLite snapshot durability."""

    def __init__(
        self,
        organization: OrganizationIdentity,
        memory=None,
        entries=None,
        *,
        persistence: ProductSnapshotPersistence,
    ) -> None:
        super().__init__(organization, memory, entries)
        self.persistence = persistence

    @property
    def statistics(self) -> dict[str, int | float | str | bool | None]:
        stats = dict(super().statistics)
        stats["persistence_backend"] = self.persistence.last_backend or self.persistence.backend or "auto"
        stats["portable_snapshot_fallback"] = self.persistence.portable_fallback_used
        return stats

    def save(self, directory: str | Path) -> None:
        root = Path(directory)
        if self.persistence.raw_bdr:
            self.persistence.save_raw(root, self._memory.snapshot_bytes(), self._manifest_data())
            return

        super().save(directory)
        snapshot = root / "memory.snapshot"
        receipt = self.persistence.store_bytes(snapshot.read_bytes())
        data = _read_manifest(root / "enterprise.manifest.json")
        data["persistence"] = receipt.as_dict()
        _atomic_write(root / "enterprise.manifest.json", _manifest_bytes(data))

    @classmethod
    def load(
        cls,
        directory: str | Path,
        *,
        persistence: ProductSnapshotPersistence,
        organization_if_empty: OrganizationIdentity | None = None,
    ) -> "PersistentEnterpriseMemoryService":
        root = Path(directory)
        raw = persistence.load_raw(root) if persistence.raw_bdr else None
        if raw is not None:
            data, memory = raw
        else:
            manifest_path = root / "enterprise.manifest.json"
            if organization_if_empty is not None and not manifest_path.exists():
                return cls(organization_if_empty, persistence=persistence)
            data = _read_manifest(manifest_path)
            snapshot_path = root / data["snapshot"]
            receipt = data.get("persistence")
            if isinstance(receipt, dict):
                payload = persistence.restore_or_portable_fallback(receipt, snapshot_path)
            else:
                payload = _read_portable_snapshot(root, data)
            memory = ResolutiveMemoryAPI.from_snapshot_bytes(payload)

        org_data = data["organization"]
        organization = OrganizationIdentity(
            organization_id=org_data["organization_id"],
            display_name=org_data.get("display_name"),
        )
        entries = {
            key: _LogicalEntry(
                knowledge_id=row["knowledge_id"],
                latest_version=int(row["latest_version"]),
                revoked=bool(row.get("revoked", False)),
            )
            for key, row in data.get("entries", {}).items()
        }
        return cls(organization, memory, entries, persistence=persistence)
