# Memoria.ia v2.0.0-rc3 — Durable Observed Episodes

Package: `2.0.0rc3`. Functional base: `a26c8d1d1fedd2aa3a9506d9879577993bde22e3`.
Previous candidate: [V2 RC2](https://doi.org/10.5281/zenodo.22949633).
Native dependency: [BDR v1.2.0-rc4](https://doi.org/10.5281/zenodo.22948288) at `317882a00f041fc1568ff986af8016b09453f21a`.

## Observed episode persistence

- The existing `/api/v1/external/episodes` contract accepts typed observations with source identity and provenance.
- The opt-in `MEMORIA_EXTERNAL_EPISODE_PERSISTENCE=sqlite-incremental` mode commits each observation to a durable WAL journal before returning a receipt. Exact retries are idempotent. Duplicate identities with conflicting content are rejected. Cold restart validates the journal and rebuilds the evidence graph.
- The experimental online mirror copies a consistent, read-only SQLite snapshot into a separate native BDR store. It validates record order, source digests, evidence relations, an optional checkpoint watermark, and cold reopen. SQLite remains authoritative for this deployment mode.

[Incremental storage](docs/V2_INCREMENTAL_EXTERNAL_EPISODES.md) · [Online mirror](docs/V2_EXTERNAL_BDR_ONLINE_MIRROR.md)

## Native resolver corrections

Direct observations and external imports are recognized as factual roots for semantic consolidation. Explicit neighborhood queries use the bounded relation graph when a concept namespace is supplied. Native host tests maintain C assertions in Release builds.

## Storage benchmark

On the documented isolated CI run with 10,000 identical observations, BDR used 10,144,525 bytes during ingestion versus 16,436,872 for SQLite, a reduction of 38.3% including the live SQLite WAL. Ingest took 4.467 s on BDR and 2.431 s on SQLite. Cold reopen and evidence reconstruction took 0.606 s and 0.394 s respectively. Envelope and graph parity, idempotence, and torn-transaction recovery passed for this workload.

[Benchmark and validation scope](docs/V2_EXTERNAL_BDR_CANDIDATE.md) · [Native parity CI](https://github.com/marceloroldao/memoria.ia/actions/runs/36587919747)

## Companion research

An offline synthetic experiment with 32 held-out seeds found that recalling previously confirmed patterns reduced the penalized mean delay to four consecutive correct predictions by 1.24 observations relative to the same local policy with historical recall disabled (95% paired bootstrap CI, 1.15 to 1.33). The run verified 192 exact BDR reopens. Novel regimes could trigger obsolete predictions under noise. The policy is available in the research branch and the reported gain is specific to the simulator and comparator.

[Immutable report, protocol and data](https://github.com/marceloroldao/memoria.ia/blob/a348a8e1879d81e4c19ace718c529d2e3db850ff/research/experiential_learning/reports/regime-recovery-final.md)

This candidate ships under the [Resolutive Research and Non-Commercial License](LICENSE).
