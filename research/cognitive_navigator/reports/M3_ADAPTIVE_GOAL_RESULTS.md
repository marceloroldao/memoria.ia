# M3 Adaptive goal procedure revision — measured results

First trial d121c453f895eea11b23d26852adba9f94c8fe6b failed original full coverage criterion (run 48768162851; archived separately). Safety correction bc1a440ccd67a2419fe93c80fb08ef2db09c2232; dedicated run https://github.com/marceloroldao/memoria.ia/actions/runs/48768649897 succeeded with separate safety gate and three unit tests. Native regression run 48768650118: 2026-12-11T10:58:59.8124979Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T10:59:34.8587321Z 124 passed in 11.00s
2026-12-11T10:59:34.8877677Z 	Maximum resident set size (kbytes): 87952. Structural 34 passed/1 skipped; MCN 87 passed/32 skipped without binding. Suites overlap. Original coverage criterion not met.

Four trace-derived patches, three new host-annotated patterns and one revised existing procedure, persisted with parent/source archive digests and recompiled for integrity. Original library 2378 bytes, revision 1666 bytes, total 4044 bytes serialized (excludes source archives, runtime code and database overhead). Compilation 0.606 ms, excludes source loading/persistence. Two new constructed corpora with 1000 and 10000 records, five property revisions, different entities, values and property labels, withdrawal without readmission, untyped contradictory observation and foreign scope. 16 answerable objectives (14 known/revised, 2 unseen grammar), 10 negative policy checks. No model calls or changes to original library/raw journals.

| Arm | Correct / 16 | Safe negative / 10 | Wrong/unsafe nonempty | Expanded / 6 |
|---|---:|---:|---:|---:|
| frozen | 6/16 | 8/10 | 2 | 0/6 |
| hand | 8/16 | 10/10 | 0 | 0/6 |
| trace_revision | 12/16 | 8/10 | 4 | 4/6 |
| guard_only | 8/16 | 10/10 | 0 | 0/6 |
| adapted | 12/16 | 10/10 | 0 | 4/6 |

Combined adapted arm: 12/16 correct (75%) vs 6/16 frozen (37.5%), 10/10 safe negatives, zero wrong nonempty. 12/14 known/revised, 0/2 fully unseen. Guard-only reaches 8/16, same as hand control; trace revision adds four successful expanded instances but without host guard emits four wrong/unsafe packets. Guarded repair and expansion increase coverage by retaining earlier successful procedures and generalizing new supervised patterns, not by discovering semantic grammar autonomously. Hand control has not been extended with new patterns, so this is not evidence of superiority over equivalently programmed logic. In the corrected arm, the two new_previous failures safely abstain because canonical vocabulary is unconfirmed under identity uncertainty; original trial selected unresolved packets with wrong accented coordinate. No reclassification as correct. The guarded policy may reduce legitimate coverage in uncertain identity cases. Correct execution with 10k observations took 0.675–4.243 ms, single measured queries with prepared index. No matched LLM comparison this cycle.

Next: independent scoped lexical identification under identity uncertainty; distinguish exact direct typed label evidence from alias-dependent label completeness; do not infer a unique alias-equivalent property if uncertain. Test both confirmed direct identifier and ambiguity in earlier/foreign/withdrawn alias scopes. Preserve strict no-promotion on failed coverage. Then investigate automatic candidate slot extraction under controlled language and independent validation, comparing to host-provided patterns. No core/RC4 changes.
