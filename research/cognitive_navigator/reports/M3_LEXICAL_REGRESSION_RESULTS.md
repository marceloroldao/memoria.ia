# M3 Exact lexical coverage rerun and receipt lifecycle — measured results

Implementation 68231323eb22a9ec7ab8d0b21ddc3f61220545b0; dedicated native run https://github.com/marceloroldao/memoria.ia/actions/runs/48771480305 succeeded. Native regression https://github.com/marceloroldao/memoria.ia/actions/runs/48771480111 134 passed in 8.68 s, peak regression process RSS 88292 KiB; structural 34 passed/1 skipped and MCN 88 passed/41 skipped without native binding. Original adaptive benchmark rerun https://github.com/marceloroldao/memoria.ia/actions/runs/48771480196 succeeded under its unchanged safety gate. Suites overlap.

Exact prior 26 case dictionaries and oracle compared to archived run 48768649897, same seeds/corpus generator, same previous arm outcomes. 1000 and 10000 native observations. No source question/goal changes, no provider calls, no automatic admission, no changes to core/RC4, raw/journal invariants passed. Prior failed coverage remains archived.

| Arm | Answerable /16 | Known/revised /14 | Unseen /2 | Safe negatives /10 | Wrong or unsafe nonempty |
|---|---:|---:|---:|---:|---:|
| Prior guarded | 12/16 | 12/14 | 0/2 | 10/10 | 0 |
| Separated lexical | 14/16 | 14/14 | 0/2 | 10/10 | 0 |

Both recovered new_previous tasks return exactly the original oracle coordinate, but no factual value: unresolved identity_uncertain with null value and direct lexical receipt (alias coverage incomplete). 3.355 ms at 1000 and 3.216 ms at 10000, single measurements with prepared index. Two genuinely unseen language formulations remain unanswered. This is recovery of intended blocked-value investigation, not new factual inference or generalization.

Nine native lifecycle test instances passed: raw append even after refresh, changed property revision, identity readmission, three injected invalid resolver outputs, stale final selection, revision change during query, mixed supported/withdrawn aliases and collision. Receipt binds raw stamp, selected revision IDs, coordinates, and verified evidence; checked before and after call and on final selection. Failed discovery blocks partial coordinate; invalid packet is discarded. No concurrency/atomic cross-journal or hostile mutation guarantee; interleavings are controlled tests, any raw append conservatively invalidates receipt. No production promotion.

Next: automatic candidate slot extraction from successful observable action traces, with host approval and independent unseen challenge cases. Compare automatically induced patterns against manually annotated grammar; explicitly reject ambiguous bindings and preserve source provenance. Evaluate new formulations rather than fitting only these two remaining questions. Do not conflate pattern induction with semantic understanding or autonomous learning.
