# M2 R7 native live — measured results, 2026-12-11

Implementation 1f3066f00c13c77398449d9a42131816157c50a7.
Live run https://github.com/marceloroldao/memoria.ia/actions/runs/48712896117, job 149740309189.
Model gpt-6.1-terra; actual native BDR v1.2.0-rc4, pinned dependency 317882a00f041fc1568ff986af8016b09453f21a; no SQLite fallback in live experiment. Persistent journal and trajectory runtime reopened before use.

| Operation | Exact answer | Actual R7 operation and revision verified | Required citations | Calls model/tools |
|---|---|---|---|---|
| current | PASS | PASS | PASS | 4/3 |
| previous | PASS | PASS | PASS | 4/3 |
| change | PASS | PASS | PASS | 4/4 |

All 3 cases passed all predeclared criteria. Four required textual witnesses cited; no unauthorized revision or witness detected in these cases. Logical raw/trajectory snapshots, journal histories, and revision index bytes unchanged. Fixture source text lacks temporal wording and raw observation insertion order differs from admitted revision order. The LLM selected current/previous/change exactly once per respective case and read only supporting witnesses. R7 returned structural result and temporal packet with llm_calls=0 and external_calls=0; the outer agent did make real external calls. Fixture host explicitly admitted states and defined entity-token address convention; automatic state extraction/admission and learning were not tested. Not a general security guarantee, disk byte invariance, model independence, or inference of actual world truth.

Resource use: 12 real model calls, 10 tool calls, 18009 input and 659 output tokens (18668 total), 21029.288 ms combined per-case agent elapsed, 1.658 ms combined tool time; timings exclude setup/cold reopen. No monetary charge available. No fair baseline in this pilot, since text alone intentionally omits revision order; no efficiency advantage established. Three independent synthetic cases, no broad accuracy claim.

Engineering regression https://github.com/marceloroldao/memoria.ia/actions/runs/48712896065: selected core 34 passed/1 skipped; MCN 25 passed/4 skipped; native BDR 34 passed/0 skipped (8.09 s, peak RSS 85420 KiB). Dedicated R7 gate in live run: 11 passed, zero skipped (1.46 s). Overlapping suites. Forward/reverse and scope rejection are deterministic test results, not autonomous live results.

Next: scale and matched context controls; compact temporal results, study procedural trace reuse with external admission and evaluation; avoid presenting engineered instructions as learned skills. Manual-only live workflow restored in bfeffaba6a40e0c751f2f05e4197cf41b86dcccf. Core, RC4 branch, and existing automations unchanged.
