# Memoria.ia — etapa 1: LongMemEval

Status: pilot instrumented, no official accuracy result yet.

Base: RC4 development snapshot `50d1f8c2002d703f881bdb9a924d04fd88edb517`.
This branch does not change the core, its storage contract, or the release.

## Reproduce the initial diagnostic

Use Python 3.10+ and a checkout of this branch with the native runtime built
against the BDR pin specified by the checkout. See the repository's native
workflows for the library build. Download the cleaned official S dataset from
https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned
and the official evaluation code from https://github.com/xiaowu0162/LongMemEval.

```sh
python benchmarks/longmemeval/longmemeval.py --self-test
python benchmarks/longmemeval/longmemeval.py \
  --dataset /path/to/longmemeval_s_cleaned.json \
  --native-lib /path/to/libmemoria_mobile.so \
  --ids /path/to/frozen-pilot-ids.txt \
  --output ./lme-native-pilot
```

Omit --ids for the complete dataset. The ID file must be selected before
evaluating, not from successes/failures. Keep pilot and evaluation holdout
separate; questions in the public benchmark have known answers, so a distinct
unseen replication will be necessary. Record dataset SHA-256, native library
SHA-256, code revision, runtime and exact IDs. Do not commit dataset or traces.

The adapter streams each question's dialogue history into an independent native
state with original session identifiers, global turn order, timestamps, and
roles. The question is issued once with no session restriction. No gold answers,
question types, evidence labels or gold session IDs enter the memory. The
question date is recorded but the current raw native API does not receive it;
a future query compiler must handle it without leaking labels. No synthetic
answer or score is created. The fixture tests the harness, not the memory.

Outputs:
- retrieval.jsonl: context, returned/provenance ID trace, timings, evidence
  coverage, unresolved status, relations materialization count and state size.
- summary.json: per-type and overall evidence recall and retrieval latency,
  including counts of execution errors. Error rows are excluded from recall
  denominators and explicitly counted; do not compare incomplete runs.

Gold session/turn coverage is an ID-based diagnostic and NOT official answer
accuracy; a selected raw turn can be returned without actually containing the
answer span. Unmapped IDs are separately reported. Assistant turns must remain
dialogue observations with their own provenance, not user-truth promotion.
An abstention case without gold labels has no evidence-recall denominator;
unresolved is not automatically a correct abstention.

## Comparative protocol (to be implemented and frozen before scoring)

1. Roll out the clean release's LongMemEval-S 500 questions; start a
   deterministic stratified diagnostic pilot, then locked holdout and full run.
   Build adapters for Mem0, Letta/MemGPT, Zep/Graphiti, Microsoft GraphRAG (state
   the exact conversational adaptation), BM25, dense RAG and full context.
   Pin commits/configs, data revision and evaluation harness.
2. Primary common-reader track: same evidence context budget (e.g. 4k/8k
   measured with a frozen tokenizer), answer-model snapshot, question date,
   prompt, sampling settings, official judge and exact question set. Each
   memory ingests the same ordered data. No gold evidence for real retrieval.
   For systems that need LLMs per write or retrieval, meter those additional
   tokens/costs separately; never represent LLM reasoning as deterministic.
3. Native-system track: report vendor-native settings separately. Include
   core-only Memoria.ia and MCN edge-proposal ablations. An oracle track using
   evidence sessions/turns establishes a diagnostic ceiling (never leaderboard).
4. Official answer files contain question_id and hypothesis; use the official
   evaluate_qa.py and official per-type reporting with pinned judge. Record all
   failures as errors or incorrect according to the predeclared policy. Review
   a blinded sample of judge decisions and report paired confidence intervals
   and paired significance tests rather than relying on nominal differences.
5. Measure accuracy and evidence recall per type, abstention precision/recall,
   evidence compression/token counts, ingestion and retrieval p50/p95,
   durable bytes, peak RAM, ingest/query tokens and cost. Compare at matched
   budgets; avoid unsupported complexity or latency claims. Extend to M and
   LongMemEval-V2 only after S validation.
6. Diagnose failures independently: original text unmaterialized, incorrect
   relation/role/polarity, poor query proposal, missing alias, route unreachable,
   temporal conflict, incomplete multi-session evidence, unsupported inference,
   wrong abstention, or common-reader error. Use gold only in post-run diagnosis.
   Prioritize addressing the dominant measured error, not adding special-case
   question templates. Add non-benchmark regression fixtures and rerun locked
   holdout only at declared milestones. Preserve core determinism, read-only
   queries, provenance/temporal orders and BDR persistence.

Suggested milestone: exceed each comparator under the controlled protocol,
with a stretch goal of 96% (480/500) official answer accuracy. Independent
vendor reports (not comparable directly): Mem0 94.4% and Zep 90.2%.
No claim of superiority until completed comparable runs and uncertainty
assessment. A higher result achieved only with a more capable LLM is not proof
of a superior memory. Do not publish a release/DOI automatically.
