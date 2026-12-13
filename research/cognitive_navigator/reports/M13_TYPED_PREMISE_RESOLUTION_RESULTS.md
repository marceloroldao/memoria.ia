# M13.0 — Typed premise path audit results

Verified [CI 49146155622](https://github.com/marceloroldao/memoria.ia/actions/runs/49146155622), job 151182186527 passed; isolated structural gate 49146155460 passed. Head 0cd1d17a7f6a6285120cb955f6303b111b520119. 144 cases, nine families, 16 seeds each, 4864 explicit premise occurrences, 432 outputs. Zero provider calls, raw witnesses and read-only checks passed.

| arm | correct /144 | supported | unresolved | false positive | invalid proofs |
|---|---:|---:|---:|---:|---:|
| unfiltered_core |128|48|80|16|16|
| typed_core |144|48|96|0|0|
| reference |144|48|96|0|0|

All 16 unfiltered false positives are wrong-relation shortcuts: the existing generic graph traversal does not claim typed entailment. The experimental predicate-filtered projection removes these shortcuts. Every other family has 16/16 correct in all arms. All 48 typed paths pass independent admissibility and raw witness checks. A lack of a path is unresolved under a bound, not negative truth. Core typed query 22.608ms summed, independent reference 13.026ms summed, typed build 10.983ms; no speed advantage, not indexed deployment latency. Explicit oracle premises, fixed source AND target, fixed predicate, simple bounded reachability only. No natural-language extraction, autonomous goal interpretation, answer discovery, general reasoning or persistence claim.

Decision: M13.1 removes supplied target and supports explicit heterogeneous relation sequences. Enumerate all admissible destinations, produce unique/ambiguous/unresolved results and validate each proof. Compare existing EvidenceCore active projection plus experimental typed traversal to an independently implemented relational join; use an untyped control to diagnose predicate loss. No stable core changes.
