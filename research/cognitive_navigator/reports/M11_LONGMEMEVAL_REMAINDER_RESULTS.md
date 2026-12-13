# M11.1 — Frozen LongMemEval remainder results

Verified [CI 49045148653](https://github.com/marceloroldao/memoria.ia/actions/runs/49045148653), all six shards and aggregate job 150861134699 passed. Structural gate 49045148480 passed. Head b7f9124bd38d28ce32c3f6248116575081770f62. Exact dataset SHA256 d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442; 500 questions minus 30 abstention minus 24 pilot = 446. 219817 turn occurrences, 21255 session occurrences, 4460 retrieval evaluations, 846 annotated turns, 850 annotated sessions. All questions labeled at both levels. Zero provider calls. No core changes.

| arm | turns /846 | all turns /446 | sessions /850 | all sessions /446 | words | operations |
|---|---:|---:|---:|---:|---:|---:|
| bm25 |581|294|719|353|898264|5352|
| anchor |571|290|718|354|1008715|6983|
| plain_temporal |517|248|621|298|1050031|5352|
| anchor_temporal |516|253|659|321|1010584|6983|
| anchor_bridge |492|238|684|334|1435860|19040|
| anchor_combined |508|247|673|328|1267726|19040|
| old_combined |517|249|655|317|1240794|12411|
| direct_region |355|165|587|274|1613033|43049|
| bridge_region |371|178|597|282|1605773|43049|
| combined_region |372|179|596|281|1604274|43049|
| exposed pool (oracle) |650|332|815|419|—|—|

BM25 turn recall 68.68%, complete 65.92%; pool ceiling 76.83%, complete 74.44%. Anchor minus BM25 paired stratified descriptive intervals: turn recall [-.0234192,0], complete [-.0246637,.0089686], session complete [-.0156951,.0224215]. All other arms' intervals for turn recall strictly negative. No equivalence or universal conclusion, no multiplicity correction. Full eligible split including separate pilot: BM25 611/886 turns and 310/470 complete; anchor 601/886,306/470; exposed pool 683/886,350/470. Not official QA accuracy. BM25 remainder by type turns: user 58/62, assistant 47/52, update 117/136, temporal 175/244, multi-session 171/315, preference 13/37. Anchor 59/62,47/52,116/136,176/244,161/315,12/37. Combined region selects substantially more words (1.604M vs .898M), same 12 turns, not same compute/token cost. BM25 selection+witness 1.796s total vs combined region 19.404s, shared initialization 116.16s excluded, not production latency. Volatile observations, no native BDR persistence evaluated.

Decision: freeze M11.1. Next M11.2 compare local BGE-small-en-v1.5 dense retrieval and lexical+dense hybrid on same pilot IDs, then assess structural expansion under matched retrieval candidates. No LLM inside core; dense encoder is experimental external retrieval baseline/proposer only. No claim of independent holdout for pilot reused after development.
