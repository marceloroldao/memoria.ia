# M12.2 — Planner wire format results

Verified [CI 49123182291](https://github.com/marceloroldao/memoria.ia/actions/runs/49123182291), both model jobs and aggregate 151111299121 passed; isolated structural gate 49123182298 passed. Head 14e0a00e578fdcb409ed71ea1b2360535f0c0d4d. Same 24 question IDs per model; 96 local generations, zero paid inference calls. No retrieval or memory mutation.

| model | strict JSON | JSON after outer fence removal | strict two numbered lines |
|---|---:|---:|---:|
| 0.5B |5/24|6/24|16/24|
| 1.5B |1/24|1/24|24/24|

Strict JSON counts and generated token totals reproduce M12.0 and M12.1 (608 and 902 tokens). Both models: all 48 generations terminated with EOS, none hit 96-token cap. Small JSON: one complete outer fence, recoverable by unwrapping; 19 strict parse rejections, 18 after unwrapping. Large JSON: 23 parse rejections, no fences, only two outputs contained both array bracket indicators; one accepted. Numbered lines: small 8 format rejections, large none. All numbered outputs had exactly two lines, so small failures involve the required prefixes/format, not necessarily semantics. No generated text saved. Small line generation 95.779s total (765 tokens); large 172.645s (775 tokens); JSON 76.715s and 196.007s respectively. Timing descriptive, across workers.

Acceptance improvement is a protocol effect on these questions, not evidence of semantic plan quality. Different prompts can also alter content, so do not attribute every difference exclusively to syntax. No proof of reasoning or retrieval gains. M12.3 should use the now-validated two-line protocol in paired retrieval evaluation on the same 24 cases, preserving original controls, with both model sizes and per-case gains/losses; exact model revisions and original dense parity required. Compare final top12 and original top48 candidate ceiling; do not introduce domain rules. No core/BDR change.
