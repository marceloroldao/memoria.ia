# M5.3 Evidence-conditioned memory allocation — synthetic pilot

Implementation be898b4660884d60dcc43aaacfd5175026c3edd7. Local Python execution of benchmark source completed. M5.2 CI 48907957318 and structural gate 48907957222 passed. New seed family, 480 episodes (240 related/240 unrelated), 4524 hypotheses, four initial and six active target labels, 28 disjoint held-out vectors per episode. Full exact filtering and consensus in all arms. Same source family and target per arm. Wide uses full bitmask; uniform32 samples at most 32 survivors; fixed16 reserves up to 16 slots for prior-compatible survivors; adaptive computes posterior source-family mass from proportion surviving in each family with equal initial family prior, reserves rounded 32*p capped at 24 slots. Remaining slots sampled from all remaining survivors (may include source family, so cap is on reserved slots only, not total source representation). Source tables supplied. No true regime supplied. Target in noiseless grammar.

| stratum | arm | correct | wrong | abstain | logical votes | reserved slots | identified |
|---|---|---:|---:|---:|---:|---:|---:|
|related|wide|3201|0|3519|5089982|0|1|
|related|uniform32|3102|0|3618|1138811|0|2|
|related|fixed16|3421|0|3299|1109256|5714|5|
|related|adaptive|3376|0|3344|1110975|6025|5|
|unrelated|wide|3328|0|3392|4901872|0|7|
|unrelated|uniform32|3269|0|3451|1126056|0|4|
|unrelated|fixed16|3199|0|3521|1128602|2298|4|
|unrelated|adaptive|3221|0|3499|1127769|2388|4|

Total correct wide 6529, uniform 6371, fixed 6620, adaptive 6597 out of 13440. Adaptive votes 2238744 vs wide 9991854, ~77.59% fewer logical votes. Adaptive loses 23 correct vs fixed, gains 22 on unrelated and loses 45 on related. No dominance or significance claim. One local run accumulated online arm times (seconds): wide .055175656, uniform32 .203338254, fixed16 .209237034, adaptive .208632243. Includes filtering, sampling, scoring, holdout consensus; excludes shared mask/grammar construction and episode fixture/source-library construction. Fixed execution order, no repeated runs, RSS not measured. The broad bitmask popcount is much faster than per-hypothesis enumeration and sampling at this scale. Adaptive ~3.78x slower than wide despite lower logical votes. Negative result, no latency gain. Zero errors conditional on complete grammar and exact teacher. No noise/out-of-grammar tests, no learned source acquisition, no BDR integration. Core untouched and no LLM calls. CI reproduces integer metrics, not nonportable elapsed times. Next: adaptive weighted exact bitset scoring using two family counts rather than enumeration; benchmark paired independent seeds, timing repeats and larger spaces; test open-world/noisy feedback before production.
