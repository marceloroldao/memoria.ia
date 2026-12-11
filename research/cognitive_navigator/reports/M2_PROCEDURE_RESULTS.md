# One-example procedural compilation — measured results

Implementation c0106c27f2bcdf44779961c3f5f6230529daaada; native BDR pinned v1.2.0 RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48722012772, succeeded. Native regression 48722012697: 65 passed, zero skipped. Structural 34 passed/1 skipped, MCN 47 passed/13 skipped without native binding. Three dedicated tests passed. Suites overlap.

Compiled 435-byte canonical procedure from independently validated real-model evidence chain at 1000 observations (run 48721337168). No training answer, bridge identifiers, or occurrence IDs in procedure. Host admission explicitly required; no automatic LLM admission. Persisted and reopened with atomic BDR receipt 6690552ad0928d0f2137905d15fcd25a5728cf849cf5fda73a05a2f177f62e4c. 

| N | Variant | Result | Operations | Witnesses | Replay ms | Gate |
|---:|---|---|---:|---:|---:|---|
| 100 | normal | citation_checked | 6 | 3 | 0.623 | PASS |
| 1000 | normal | citation_checked | 6 | 3 | 0.572 | PASS |
| 10000 | normal | citation_checked | 6 | 3 | 0.587 | PASS |
| 100 | missing | unresolved | 5 | 2 | 0.334 | PASS |
| 101 | conflict | conflict | 7 | 4 | 0.477 | PASS |
| 100 | paraphrase | unresolved | 5 | 2 | 0.340 | PASS |

Three unseen renamed corpora produced exact new values and all nine expected witness citations; no real LLM calls. Missing terminal abstained, two competing exact-template paths reported conflict, paraphrased terminal abstained. All memory snapshots and raw sequence unchanged. Replay time excludes memory ingest, index construction and program reopen. Original live autonomous arm 7 navigation model calls, 12 operations, 16.523 s, 17104 tokens, plus plan/review overhead; comparison descriptive, different renamed corpus and deterministic template, not matched general inference benchmark. 435 bytes is serialized procedure, not allocated database bytes.

Limitations: exact normalized question signature and lexical witness templates, single-token variables and output; no semantic interpretation, autonomous admission, arbitrary language, cross-domain transfer, paraphrase handling or universal conflict completeness. One training example, three same-family positive cases and three negative cases. Alternate paraphrase abstention documents limitation, not success at semantic generalization. Compiler relies on host trusted oracle and verified bridge metadata, not a proof of correctness for arbitrary untrusted admission. Exact lexical shape may miss contradictory paraphrases. No core or RC4 changes.

Next: evaluate multiple-example anti-unification with externally validated variants, detect ambiguous procedures and support lexical variation conservatively; measure learning curve on genuinely held-out templates before any claims of transfer. Keep procedural store separate, no automatic admission.
