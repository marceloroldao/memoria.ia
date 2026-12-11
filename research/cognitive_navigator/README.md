# Memoria.ia Cognitive Navigator (MCN) — M0

Experimental branch; same RRNCL license as repository. Baseline main commit:
030099256b4e7e42c878e79d99ae7f79e813215b (package 2.0.0rc3).
RC4 PR #385 is independent. No release or changes to core.

## Audit and mapping

- R1: StructuralTrajectoryIndex.resolve_addresses, snapshot, restore; occurrence-local cursor uses immutable trajectory ID + offset, not global address.
- R2: PersistentStructuralTrajectoryRuntimeV2 and EvolvingAddressStateJournalV2; trusted host can supply already-open state reader. No writes or sync invoked by navigator.
- R3–R5: DynamicStructuralBranchResolverV2 and ResolutiveInferenceEngineV2 reuse multiscale, rollout and attractor machinery. Branches are possibilities, not observations or truth.
- R6: equivalence via R8 inference; no transitive assumptions added.
- R7: infer_temporal_state; explicit scope and anchor validation.
- R8/R10: infer_structural and ContextCompilerV2; provenance and ambiguity preserved.
- R9/R14: existing no-LLM and retrieval-control tests, not full natural language/RAG evidence.
- R11: validator and learning admission exist, deliberately not exposed in M0.
- R12/R13: cognitive ABI and multimodal convergence exist; integration not yet tested here.

## Reproduce

From repository root, install the project's dependencies and run:
```sh
python -m pip install -e '.[test]'
python -m pytest -q tests/test_structural_trajectory_v2.py tests/test_resolutive_inference_v2.py tests/test_r9_no_llm_benchmark.py tests/test_context_compiler_v2.py tests/test_evolving_address_state_v2.py
python -m pytest -q research/cognitive_navigator/tests
```

The new tests use the real imported core with explicit synthetic addresses, not simulated core responses.
Fixture writes are setup, not navigator operations.

## Limitations and next gates

M0 is an in-process, trusted-host prototype, NOT a security boundary or MCP endpoint.
Hierarchy must come from trusted authorization, never model input. The host must supply a consistent already-open snapshot; temporal reader is live and must be externally pinned for cross-query consistency.
The ephemeral scoped index copies trajectories at session creation; it is O(N) in stored occurrences, not a scalable production access path. No new persistent store or embedding.
Call/depth/candidate bounds are enforced; time is checked between calls, not a hard timeout. Token/output byte caps, full structured audit, isolation across network sessions, BDR reopen and association-field parity remain pending. Source strings are untrusted data, not instructions. No LLM integration, natural-language accuracy, procedural learning, speedup or commercial claim yet.
Next: verify CI; add real BDR cold reopen gate and canonical text-to-address discovery; then provider-independent tool dispatcher and bounded LLM/MCP tests. No learning admission until separately authorized.
