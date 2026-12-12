# M5.4 Weighted structural bitsets — synthetic pilot

Implementation 352847600ff361c3fef3d05f836bdc4dd50adb91. Local Python execution completed, 3 repeated runs with rotated arm order and identical integer results. Prior M5.3 CI 48909723741 and structural gate 48909723508 passed.

480 new seeded episodes, balanced related/unrelated, 4524 hypotheses, 4 initial + 6 selected labels, 28 disjoint holdout vectors. All arms preserve exact full-set filtering and consensus. Weighted arms calculate split variance by integer weighted popcounts on source-compatible and complementary survivors. Initial family prior mass 1/2 (equal) or 1/5 (mild), with posterior mass evolving implicitly under exact evidence filtering. No per-hypothesis enumeration during weighted query scoring. Shared precomputed masks, cached source libraries and fixtures. Source truth tables supplied, not autonomously acquired.

| Stratum | Arm | Correct | Wrong | Abstain | Unique identification |
|---|---|---:|---:|---:|---:|
| related | wide |3203|0|3517|1|
| related | sample |3304|0|3416|5|
| related | weighted_equal |6129|0|591|138|
| related | weighted_mild |5883|0|837|111|
| unrelated | wide |3181|0|3539|1|
| unrelated | sample |3112|0|3608|1|
| unrelated | weighted_equal |2909|0|3811|8|
| unrelated | weighted_mild |2987|0|3733|3|

Combined correct wide 6384, sample 6416, equal 9038, mild 8870, out of 13440. Equal +41.57% correct vs wide, but -272 correct in unrelated stratum; mild -194 unrelated. Balanced mixture artificial; no universal dominance. Equal uniquely identifies 146/480, wide 2/480. Zero errors conditional on noiseless complete grammar, not open-world safety.

Local median online times (seconds): wide .049875265, sample .212710781, equal .069128311, mild .071608711. Three samples respectively wide [.048311865,.049875265,.052622060], sample [.211064037,.212710781,.216874912], equal [.068602135,.073373300,.069128311], mild [.070325913,.071808106,.071608711]. Includes episode setup, query scoring, evidence filtering, heldout predictions and accumulation; excludes shared grammar/mask generation and fixture/library preprocessing. Equal 67.50% less time vs sample, 38.60% more vs wide. No RAM or mobile measurement, no statistical significance or portable time claim. No noisy/out-of-grammar control or BDR integration. No LLM calls; core untouched. Next: noisy labels and model misspecification, explicit abstention safety, adaptive source prior calibration on separate historical episodes.
