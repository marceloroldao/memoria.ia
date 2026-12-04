# Experimental raw BDR storage for the product snapshot

On Linux with the Memoria.ia BDR extension installed,
`MEMORIA_PRODUCT_SNAPSHOT_MODE=bdr-raw` enables this mode. The default
`indexed` mode uses the existing snapshot path. The raw store lives under
`persistence/raw-snapshots`. Its BDR transaction contains the manifest head
and, when new, the complete snapshot under its SHA-256 key. The manifest
includes the organization, latest versions, revocations and snapshot digest.
The write verifies the native durable sequence before it returns.

The BDR head is authoritative. The portable snapshot and manifest are
exported after commit and can be repaired from the same head at startup.
Portable readers validate the snapshot against the manifest digest.
With an existing indexed store, the service reads its last valid state and
begins a separate raw store on the first save. Keep one serving process per
data directory. Concurrent raw handles are serialized, and a writer whose
head moved must reload. Switching the original directory back to indexed
mode is rejected once it has a raw store. A portable backup can be restored
to a separate data directory for indexed startup.

This option applies to the product snapshot. The other stores continue to
use `MEMORIA_STORAGE_BACKEND`. The Live configuration with SQLite incremental
external episodes can use `MEMORIA_STORAGE_BACKEND=sqlite`,
`MEMORIA_STORAGE_ALLOW_FALLBACK=false` and
`MEMORIA_EXTERNAL_EPISODE_PERSISTENCE=sqlite-incremental` alongside it.

## Product acceptance

Each run started in a fresh temporary directory and issued the same 24
product writes through the HTTP API. The Linux x86-64 runner used Python
3.12.16 and BDR v1.2.0-rc4 at
`317882a00f041fc1568ff986af8016b09453f21a`. The whole-directory size includes
the snapshot store, evidence store and portable files.

| Snapshot mode | Other stores | Snapshot store bytes | Directory bytes | Acceptance |
| --- | --- | ---: | ---: | ---: |
| Indexed SQLite | SQLite | 157,069,312 | 157,938,303 | 8/8 |
| Indexed BDR | BDR | 72,358,262 | 72,758,257 | 8/8 |
| Raw BDR | BDR | 330,304 | 730,168 | 8/8 |
| Raw BDR | SQLite | 330,304 | 1,199,161 | 8/8 |

All portable snapshots were 23,298 bytes and had the same SHA-256 digest,
`860ed48e0aaaedcd186e021ee3c9a29f5aacc1944cdf8b231110358a45e9c602`.
Process-exit tests interrupt the first save, an update and a revocation
after the BDR commit. The API reopens with the committed value, version and
revocation. Separate tests exercise legacy migration, portable backup and
restore, a stale writer, a damaged BDR snapshot and coexistence with SQLite
external episodes.

The measurements describe fresh experimental runs. Migration retains the
previous files. The raw mode stores distinct full snapshots and its WAL
still grows with time. Long sessions and power-loss recovery have yet to
be measured.

## Reproduce on Linux

With the Memoria.ia native BDR extension and product/test extras installed,
run from the repository root. The optional environment variable
`MEMORIA_NATIVE_LIB` points to the Memoria.ia mobile host library and
enables the native server coexistence test.

```sh
PYTHONPATH=src python experiments/v1_product_acceptance.py --backend bdr --turns 24 --fail-on-fail
PYTHONPATH=src python experiments/v1_product_acceptance.py --backend bdr --raw-bdr --turns 24 --fail-on-fail
PYTHONPATH=src python experiments/v1_product_acceptance.py --backend sqlite --turns 24 --fail-on-fail
PYTHONPATH=src python experiments/v1_product_acceptance.py --backend sqlite --raw-bdr --turns 24 --fail-on-fail
PYTHONPATH=src python -m pytest -q tests/test_product_raw_bdr_snapshot.py
```
