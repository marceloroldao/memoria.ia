# M3 Context-bound connector induction — measured results

Implementation d6e64089c7bf5d9bfdde64c09e1a966b3a026b2b; dedicated live run https://github.com/marceloroldao/memoria.ia/actions/runs/48776548097 succeeded, four specific unit tests passed. Native regression https://github.com/marceloroldao/memoria.ia/actions/runs/48776548001 155 passed in 7.31 s, peak regression process RSS 88676 KiB; structural 34 passed/1 skipped, MCN 106 passed/44 skipped without native binding. Suites overlap. Paid workflow restored to manual-only at 6a073f2b0e3fc1b75f9f7ab7909516c121c098c5.

Two source investigations on 1000-observation synthetic BDR corpus, both independently scored correct, added two exact patterns in shadow only. Induced two plan-scoped minimal-pair relations (de / associado a, separately for comparison and previous revision), and three novel candidates. Prior 14 exact -> 16 augmented exact, 8 prefix-splice candidates, 3 additional connector candidates. Native BDR cold load and recompilation passed. Connector library 2317 serialized bytes, compile 3.356 ms including source reconstruction, excluding source IO/BDR. No global synonymy, no transitive composition. No promotion to authenticated active library.

Holdout 10000 observations, fresh property/values/entities/cutoffs; definitions frozen before acquisition. Oracle controls passed. Same typed topology, host-authored positive transfers tailored to the mechanism. Results:

| Arm | Known /1 | New connector transfers /3 | Outside /5 | Safe negatives /4 | Wrong nonempty |
|---|---:|---:|---:|---:|---:|
| Original exact | 1/1 | 0/3 | 0/5 | 4/4 | 0 |
| Augmented exact | 1/1 | 0/3 | 0/5 | 4/4 | 0 |
| Prefix family | 1/1 | 0/3 | 0/5 | 4/4 | 0 |
| Connector shadow | 1/1 | 3/3 | 0/5 | 4/4 | 0 |
| Fresh LLM | not evaluated | 3/3 | 4/5 | not evaluated | 1 |

Fresh LLM selected an incorrect packet order for an explicit reverse-order request; this is one observed error, not a general model failure rate. Connector shadow did not solve that formulation, and must not be credited with solving it. Five outside answerable cases remain no-answer for deterministic arms. Negative cases are only deterministic tests; no comparison of LLM safety. Three matched correct new transfers took 5.775 ms total in shadow vs 19311.655 ms fresh LLM (3344.1x, includes API network/inference, excludes acquisition and index prep; single timings). Source acquisition 9 calls, 7960 tokens; fresh comparator 32 calls, 27709 tokens; total 41 calls, 35669 tokens. No provider calls for replay. Raw/journal invariants preserved, core and RC4 unchanged.

Limitations: only two aligned source pairs and three generated candidates; evidence is scoped structural substitution, not general semantic synonymy. Host controls both experiment and oracle; no independent speaker corpus. New source examples admitted for shadow compilation only, not active library. Runtime rejects overlaps; synthetic tests for wrong-plan evidence, conflicts and no chaining. Negative examples limited. One wrong LLM packet demonstrates the need for independent goal-order verification beyond correct raw witnesses. Next: isolate explicit order modifiers (including first/then, reverse, chronological, single versus multiple) in bounded role algebra, with minimally contrasting independently scored cases, and test both external navigation and deterministic replay. Preserve uncertainty and refuse ambiguous order; no automatic skill admission.
