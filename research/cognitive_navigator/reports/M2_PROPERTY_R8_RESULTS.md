# Typed property inference integrating R6/R7/R8 — measured results

Implementation d3a78c0bfd1327918b5f2098a9720a724a3e7805; actual R6 identity engine, R7 persistent native BDR journal and R8 structural and temporal inference. Dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48730236971 succeeded, 12 tests passed (10 existing R8 plus 2 adapter tests). Structural regression 34 passed/1 skipped; MCN 73 passed/16 skipped without binding. Native regression run 48730236811: 2026-12-11T06:41:25.3077231Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T06:42:06.2937039Z 94 passed in 10.64s
2026-12-11T06:42:06.3291387Z 	Maximum resident set size (kbytes): 87140. Suites overlap.

14 predeclared query instances passed (6 supported hypotheses, 2 conflicts, 6 abstentions). Historical replay is a repeated query, not independent. Typed host-admitted registry evidence, not natural-language extraction; explicit common admission sequence across independent journals. No LLM calls; both journal index bytes unchanged. Native BDR cold reopen before queries.

| Case | Core R8 | Conservative adapter | Value | ms |
|---|---|---|---|---:|
| before_first | not invoked | unresolved | — | 0.038 |
| initial_direct | resolved | hypothesis | azul | 1.684 |
| unrelated_property | resolved | hypothesis | leve | 1.126 |
| agreed_alias | resolved | hypothesis | azul | 2.557 |
| minority_conflict | resolved | conflict | — | 2.435 |
| identity_contested | not invoked | unresolved | — | 2.222 |
| identity_withdrawn | not invoked | unresolved | — | 2.713 |
| alias_only_readmitted | resolved | hypothesis | verde | 3.905 |
| same_lineage_conflict | ambiguous | conflict | — | 4.408 |
| missing_property | not invoked | unresolved | — | 3.417 |
| historic_replay | resolved | hypothesis | azul | 2.277 |
| unknown_entity | not invoked | unresolved | — | 3.555 |
| other_entity | resolved | hypothesis | preto | 3.875 |
| unknown_property | not invoked | unresolved | — | 3.514 |

Minority conflict is the key measured finding: two independent direct blue observations and one green observation under a supported alias. R8 resolved blue, with provenance a,b and no reported core conflicts; the stricter adapter preserved all eligible evidence a,b,c and returned conflict without selecting a value. Equal competing same-lineage values also conflict. Distinct property and unrelated entity no longer trigger a conflict under the typed schema. After identity divergence and withdrawal, queries abstain. Explicit readmission enables alias-only lookup. Historical query at sequence 20 gives identical result after subsequent revisions, foreign scope excluded. Missing typed evidence abstains. No truth claims; all accepted results are hypotheses.

Limitations: small constructed typed corpus, no actual raw-text witness binding or semantic property extraction, no open-ended goal reasoning, no automatic admission, no property equivalence inference. Typed property records and evidence IDs are supplied by host; their correctness and source independence are assumptions, not verified by R8. Separate journals do not demonstrate atomic cross-journal publication or real-world historical validity; query selects admitted snapshots by common sequence. Property snapshots contain at most 128 rows; retained identity history cap 32. R8 runs on derived scoped trajectories, not the full 10k text corpus. Measured 1.126–4.408 ms for supported/conflict cases includes registry loading and inference; no comparative scale claim. No core or RC4 modifications.

Next: bind typed admissions to actual raw observations and prove provenance coverage before using the typed property resolver inside natural-language MCN. Test untyped relevant evidence, wrong classifications, historical observation availability and conflicting admissions; measure conservative abstention rather than silently treating missing classification as irrelevant.

