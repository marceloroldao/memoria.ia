# M10.4 — Coherent region selection results

Verified [CI 49042849452](https://github.com/marceloroldao/memoria.ia/actions/runs/49042849452), 16 corpus jobs and aggregate job 150856774204 succeeded. Structural gate 49042849446 passed. Head 22e3cc27bf0eeb7e7b524c3c1b1a9a84cffca248. 336 queries, nine arms, 3024 evaluations, zero provider calls. Read-only and raw witness checks passed.

| arm | synthetic complete /288 | synthetic gold /864 | authored complete /48 | authored gold /144 |
|---|---:|---:|---:|---:|
| bm25 | 48 | 408 | 12 | 94 |
| anchor | 48 | 480 | 12 | 93 |
| anchor_temporal | 144 | 648 | 24 | 104 |
| anchor_bridge | 0 | 504 | 28 | 107 |
| anchor_combined | 81 | 657 | 26 | 106 |
| old_combined | 0 | 144 | 31 | 119 |
| direct_region | 72 | 648 | 23 | 107 |
| bridge_region | 72 | 576 | 16 | 96 |
| combined_region | 137 | 713 | 20 | 98 |
| exposed pool (oracle ceiling) | 288 | 864 | 40 | 132 |

Combined_region increases individual gold recall over the best fixed synthetic complete-set arm (713 vs 648), but complete sets fall by seven. Authored performance is worse than old_combined by eleven complete sets. All connected synthetic selections had predecessors checked; 2304 linked selected per region arm, no unreachable output. Authored combined 404 linked, zero unreachable, but coherence not semantic relevance. Combined synthetic selection+witness 6.489s vs anchor_temporal .887s, authored .879s vs old_combined .205s; excludes ingestion and shared graph/index construction. No production speed claim. The pre-output candidate pool still leaves 8 authored queries incomplete even with gold selection. No universal improvement, no independent test or answer generation.

Decision: freeze M10.1–M10.4, stop optimizing on same authored/synthetic fixtures. External retrieval pilot on LongMemEval cleaned small split, MIT dataset metadata, official version pinned, no text/answer redistribution and no provider calls. Evaluate retrieval with official turn and session annotations, not answer accuracy. Preserve LLM outside core. 

Correction: M10.2 old_combined report transcribed lost/new counts incorrectly. M10.2 actual category log sums lost 4 (temporal 4), new 29 (indirect 4, temporal 6, collection 8, conflict 11); M10.3 and M10.4 independently reproduce 4/29. The earlier reported 8/33 was a reporting error, not an established nondeterminism discrepancy. No conclusions or total recall change.
