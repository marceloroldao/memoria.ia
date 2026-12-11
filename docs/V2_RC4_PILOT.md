# Memoria.ia RC4 pilot audit

The 407-question manifest and frozen annotations come from the research
baseline at commit `d8f2ad57aa8677b7ee369b5e9dce76257f5de1d3`. The dataset,
private annotations, and per-question results live with the research
artifacts. This repository contains the aggregate audit and release criteria.

## Reproduction

Run `python scripts/audit_rc4_pilot.py --lab-directory PATH` against the
frozen `experiments/teste2` directory to validate manifest coverage, reconcile
the evidence ceiling, compare serialized runs, and summarize the recorded
counter-tests. Running the research fixture runner twice checks matcher
replay independently of the stored report. Counter-test JSONL comparison and
full-context replay are recorded separately.

The structured API verifier uses a separate rule and can be checked with
`python -m pytest -q tests/test_product_evidence_v1_candidate.py`.

## Protocol v1.2 decisions for follow-up experiments

- An exclusion-based negative answer requires evidence for explicit identity,
  the same event and roles, and uniqueness of the disputed role for that
  event. Keep this rule experimental while the two proposed label changes
  are adjudicated. The production structured verifier supports an explicit
  negative assertion under `structured-assertion-v1`.
- Classify an absent date as an incomplete proof when other premises are
  observed. A metadata timestamp can qualify only under a defined, auditable
  rule binding it to the same event, with the authorized source and its
  provenance identified. Keep the original v1.1 annotation immutable.
- Require support for every element of a list. Record the existence of a
  complete proof separately from the limit on how many passages this verifier
  can combine. Confirm these fields case by case before adopting v1.2 totals.

Missing rules include session date resolution, numeric addition and
subtraction, composition beyond two sentences, temporal proximity and time
differences, domain-specific causal rules, cross-session coreference,
appositive identity, counterfactuals, and cross-session plan identity. Each
requires a versioned definition and supported operands before it can enter a
proof. The research inventory retains dates subtraction, buy/sell inversion,
and counting.

## Release criteria

Use the pre-registered thresholds, including exact G2 denominators, and
report raw G1 separately from audited label disagreements. G1 permits at
most 8 of the 85 unanswerable cases. The presence of a plausible source
passage in an unanswerable case is a label-audit outcome. The observed raw
output rate is a separate measurement.

The Passo 0 diagnostics give the verifier prepared premises (P0-V) and the
extractor the annotated passages (P0-E) in separate runs. Both are diagnostic
controls. In a direct-triple diagnostic on the 236 representable full-history
cases, the extractor produced at least one triple in 235 cases when given
only annotated passages. The original automatic request matched a triple in
5/28 LME and 2/208 LoCoMo cases. These counts establish extraction activity,
with no claim that an extracted triple expresses the correct premise. P0-V
requires a normalized premise export with typed roles and polarity. The frozen
file stores passages and a small set of rule links rather than a compatible
premise set.

The four-arm experiment requires a fixed verifier, the same 60
stratified questions in all arms, requests captured before premises, and an
identified human annotator. Keep automated annotations identified as such.
Measure selective activation with a pre-registered criterion in an isolated
experiment on the 407-question cohort. A publication describing this pilot
as accepted requires its release gates and proof soundness to pass.
