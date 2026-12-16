# Memory-first benchmark line — pilot

**Goal:** exceed the competing memory systems on a frozen common evaluation
protocol, before returning to the AGI-oriented research agenda. Not a score yet.

Forked from the actual MCN M17.1 snapshot
`12c13a834daefbfa87f9164685f90a7e48c4e786` (2026-12-16), NOT the older
RC4-only benchmark branch. Keep all historical M0–M17.1 code, reports and
negative results unchanged. The AGI research branch remains untouched.
The previous M11/M12 LongMemEval experiments are the observed baseline.

## Evidence already recorded

M11.1: BM25 recovered 581/846 annotated turns on 446 non-abstention cases;
structural anchor recovered 571/846. With the 24 pilot cases, BM25 recovered
611/886 turns and complete turn evidence for 310/470 questions.
M12.5: 48 disjoint semantic-evaluation questions (not independent of M11
lexical study), dense top48 pool 85/87 annotated turns, dense top12 73/87
and complete sets 39/48; cross ranker 68/87 and complete sets 35/48.
Address diversity did not improve per-case evidence metrics. These are
evidence metrics, not QA accuracy. The final-selection bottleneck is a
specific measured opportunity, not a general claim of superiority.

## New pilot (predeclared)

Eight real cleaned LongMemEval-S cases: one non-abstention per type sorted
by fixed hash excluding the 120 prior semantic evaluation questions; two
abstention questions by the same hash. Not an independent dataset, not a
statistical superiority claim, not a leaderboard. No gold answer, evidence
labels, question type or abstention flag in proposal/reader prompts. No
paid calls. Do not tune this pilot and report it as held-out.

Both arms reuse the frozen BGE encoder and its top48 per question. Dense
uses top12. MCN starts with the same top four; uses the existing
`run_agent`, real MCN `RefinedNavigator` and `Dispatcher` over canonical
raw observations in the authorized pool. Prioritize actual delivered
witnesses; deduplicate and backfill dense candidates. Never deliver the
navigator's free-text/proposed answer to the common reader. Any tool or
model format problem has a logged status and anchor/backfill behavior;
do not count a fallback as proof of an MCN gain.

Both arms verify selected witnesses by observation identity and exact
stored source text, preserving role and date. Final reader is the same
pinned Qwen2.5-1.5B-Instruct local model, same prompt, chronological layout,
4096 full prompt token budget, 96 tokens output, greedy decoding. Whole
turns only; skip an oversized turn and try the next ranked one. Record
actual context length for each arm; do not represent equal caps as
identical usage. MCN selection spends additional model/tool tokens/time
and that must be accounted for. Check raw memory/index unchanged.
This is the existing MCN navigation loop adapted to a restricted pool,
not a production persisted BDR benchmark and not semantic entailment.

Return exact question_id/hypothesis JSONL files for the official judge.
Do not call an unofficial lexical score official accuracy. Report
evidence hits/completeness, gain/loss/tie, budget, tool calls and measured
cost, and keep abstention cases separate (no automatic correct credit
for empty evidence). Judge both hypothesis files later under the official
same pinned judge and record reliability. Any error producing incomplete
outputs blocks the pilot, rather than hiding the row.

## Progression gates

1. Run all existing structural/native regression suites before this pilot.
2. Verify adapter boundaries, complete data, and no memory mutation.
3. Diagnose evidence missing inside pool vs not selected vs reader/judge
   errors. If MCN fails JSON/witness use, log this and test protocol
   separately; do not loosen proof or treat text proposals as facts.
4. Expand to 500 cleaned S cases including abstentions and matched
   budget/reader/judge against Letta/MemGPT, Mem0, Zep/Graphiti, and a
   specified Microsoft GraphRAG conversational adapter; add full-history,
   BM25 and dense controls. Compare QA accuracy, evidence recall,
   latency, tokens, and ingestion/storage costs; paired uncertainty.
5. Keep current capabilities and all negative results. Only merge when
   regression and matched benchmark gates pass. No automatic release/DOI.

First criterion is measurable evidence-selection gain with no safety
regression; we will not promise 96% before actual official scoring.
