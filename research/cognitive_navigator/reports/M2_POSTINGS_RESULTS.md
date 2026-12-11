# M2 address postings — measured results

Implementation 6932d1425f0fda75e782b24abd6d7491d2cacf09.
Run https://github.com/marceloroldao/memoria.ia/actions/runs/48715308416, job 149748254309.
Three tests passed, including 800 comparisons of exact results over random queries and caps. No provider calls.

| Trajectories | Probe | Original median us | Indexed median us | Speedup |
|---:|---|---:|---:|---:|
| 100 | rare | 25.241 | 15.733 | 1.60 |
| 100 | missing | 20.436 | 0.905 | 22.58 |
| 100 | broad | 209.789 | 3.210 | 65.35 |
| 100 | multi | 32.083 | 29.169 | 1.10 |
| 1000 | rare | 208.030 | 15.748 | 13.21 |
| 1000 | missing | 202.662 | 0.896 | 226.19 |
| 1000 | broad | 2265.589 | 4.606 | 491.88 |
| 1000 | multi | 221.571 | 29.987 | 7.39 |
| 10000 | rare | 2104.143 | 35.611 | 59.09 |
| 10000 | missing | 2104.573 | 3.624 | 580.73 |
| 10000 | broad | 26363.333 | 19.160 | 1375.96 |
| 10000 | multi | 2199.988 | 54.740 | 40.19 |

Posting build times: 100: 0.099 ms; 1000: 0.921 ms; 10000: 16.264 ms. Process peak RSS (cumulative, not isolated allocation): 100: 24164 KiB; 1000: 25060 KiB; 10000: 33056 KiB.

Interpretation: exact candidate union and unchanged core ranking avoid scanning irrelevant occurrences; broad query returns bounded as before, not complete retrieval. Microbenchmark uses in-memory synthetic structural objects, not persistent BDR lookup or end-to-end LLM evaluation. Construction remains linear in memberships; no proof of universal O(1), and query depends on candidate volume and cache/memory effects. Optional implementation not yet integrated into live pilot. No core or RC4 modifications.

Separate engineering regression run 48715308337: core 34 passed/1 skipped, MCN 32 passed/4 skipped; native gate was in progress when checked. Prior paid scale run 48713553467 was still in progress; no accuracy/latency results yet available. Do not confuse in-memory microbenchmark with that run. Next: verify prior live scale outputs, profile native persistence if slow, evaluate reusable postings over cold-reopened BDR and compact LLM context.
