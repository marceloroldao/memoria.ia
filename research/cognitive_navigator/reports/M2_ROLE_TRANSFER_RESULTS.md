# Controlled lexical role transfer — measured results

Implementation d73b95edf26b5903fc57cf59e1d2a5bdecf076dc; native BDR v1.2.0 RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48723964150 succeeded, three dedicated tests passed; native regression run 48723963935: 73 passed, zero skipped. Core 34 passed/1 skipped; MCN 55 passed/13 skipped without native binding. Suites overlap.

Abstract schema derived from archived antenna family (run 48722837993), 762 serialized bytes, persisted and reopened via native BDR. Four lexical roles explicitly declared by host and three approved target vocabulary tuples. No target training examples, no provider calls. Nine independent synthetic target instances, fresh entity identifiers and shuffled observations. Identical corpus per comparison arm.

| Method | Correct / 9 |
|---|---:|
| Source-only exact router | 0/9 |
| Single source template transfer | 3/9 |
| Multi-example family transfer | 9/9 |

| Domain | Wording mask | Observations | Full-family operations | Full-family elapsed ms |
|---|---|---:|---:|---:|
| bomba | 000 | 1000 | 6 | 1.039 |
| bomba | 101 | 1000 | 6 | 1.079 |
| bomba | 111 | 1000 | 6 | 1.004 |
| câmera | 000 | 1000 | 6 | 1.093 |
| câmera | 101 | 1000 | 6 | 1.019 |
| câmera | 111 | 1000 | 6 | 1.047 |
| sonda | 000 | 1000 | 6 | 1.006 |
| sonda | 101 | 1000 | 6 | 1.065 |
| sonda | 111 | 10000 | 6 | 1.158 |

All nine family-transfer cases matched exact answer and all required witnesses; no wrong answer accepted in any arm. Single source template succeeded only on original wording pattern. Six negative cases passed: missing property, negation and unapproved/mismatched question abstained; competing known terminal patterns reported conflict. Unknown/invalid role tuples blocked before navigation. Memory invariance asserted for all evaluated corpora. Replay timings exclude ingestion, index construction, and schema reload.

Limitations: controlled lexical role substitution, not spontaneous semantic transfer. Host supplied four source role labels and approved target mappings; all targets deliberately share grammatical frame and variable topology. No target demonstrations but nonzero supervision, no unbounded transfer, no proof of universal contradiction detection or generalization to new syntax. 762 bytes excludes approval tuples and database allocation. No automatic procedure admission. Core/RC4 unchanged. Next: evaluate independent novel grammatical structures and relation direction with held-out target domains; preserve explicit role validation, compare constrained LLM planning vs deterministic transfer and count supervision separately.