# M6.2–M6.3: competence revalidation under structural changes

M6.1 native experimental structural regression 48919944644 and synthetic recall 48919944822 passed. M6.2 implementation fedc0f56dc736d5c9ffdd5681cf76801e46c0014, M6.3 implementation 37fdd22ed99ec616844225e0c22c51e766e109d2. Both benchmark outputs verified from local Python 3.13.5 container; M6.3 executed in this cycle. M6.2 canonical JSON SHA-256 42add134129b52dfba458bad3a14ff6d6e70589e4d1281e8611ec64e2f2e4833. M6.3 canonical JSON SHA-256 93b88bac965038cd01ccd4f6d4fc1967235b8bf78d611d5f6d3b1a61622daf1e. Local source SHA-256 M6.2 d423b9d34cada8451b056c42e0945b0b07e52c4cb4dc37c6769b7012395429ef; M6.3 02719f7e88e1b153f8a8b84cb5ee494864a250485125ab6271826f486d2215bd.

M6.2: 200 episodes, 12 blocks each, 4 initial noisy observations and 4 exact verified queries from 12 available candidates; 28 fixed disjoint holdout inputs per block. Five modes as M6.1. Common archive fitted on 24 separate observations (6 exact labels), validated on 12 other inputs, admitted after predictions. Shared eventual feedback across arms. Active score challenges recalled rule against scratch posterior. Guard requires at least two correct challenging checks with fresh disagreement probability >=.4, not a probabilistic safety guarantee. All arms reconstruct full structural posterior. 67,200 predictions per arm.

| arm | correct | wrong | abstain |
|---|---:|---:|---:|
|passive_scratch|11|0|67189|
|passive_recall|43030|87|24083|
|active_scratch|0|0|67200|
|active_recall|44646|293|22261|
|active_guard|44674|293|22233|

202 admissions, 1 incorrect, 21 rejected, 1003 duplicates. Active guard fails to reduce errors versus active recall. M6.1 and M6.2 use different seeds and verification schedules; no directly paired comparison.

M6.3: 240 episodes, 40 per mode, 2880 blocks; new independent seed family; adds local_change, where eight of 64 truth-vector outputs invert during middle phase, unchanged source regime. Uses same common archive admission and eventual feedback schedule as M6.2. Compare 4 or 8 exact queries after 4 noisy observations. Passive uses first available randomized input, active uses highest fresh-posterior disagreement with most likely surviving archived rule, mixed uses first half passive then active, mixed_strict uses same queries and posterior as mixed but confidence threshold .99 rather than .95. No separate calibration of probability thresholds. All arms retain fresh structural and unknown hypotheses; recalled rules contradicted by exact verification have zero likelihood. Unknown model independent fair outputs; not adequate to represent localized exceptions. 80,640 holdout evaluations per arm per budget. Integer scores:

| budget | arm | correct | wrong | abstain | forced correct | blocks with incompatible true rule but surviving wrong archive |
|---:|---|---:|---:|---:|---:|---:|
|4|passive|51506|419|28715|67693|144|
|4|active|53166|594|26880|67789|160|
|4|mixed|53102|616|26922|67819|168|
|4|mixed_strict|46638|329|33673|67819|168|
|8|passive|54073|248|26319|69878|66|
|8|active|54247|244|26149|70469|63|
|8|mixed|54285|252|26103|70321|62|
|8|mixed_strict|53149|222|27269|70321|62|

Last column means at least one archived truth vector differs from current true vector but survives all verified labels. It is an offline diagnostic using simulator truth, unavailable to learner. In middle local_change phase (160 blocks, 4480 holdouts), four-query mixed_strict 1409/230/2841, eight-query mixed_strict 1288/222/2970. Local changes account for 222/222 eight-query mixed_strict errors. All strategies at budget eight achieve 1120/0/0 in first return block; on first simultaneous source/structure change, mixed and mixed_strict abstain on all 1120 predictions. More verification lowers total errors and raises correct counts, but localized exceptions remain. Mixed inquiry does not dominate passive/active. 99% nominal threshold does not imply calibrated 99% accuracy, especially under distribution shift. No statistical significance, timing, mobile, BDR or production claim; external verified labels perfect, synthetic known rule families. Core untouched, no LLM calls.

Next M6.4: distinguish reusable rule from local exceptions, maintain explicit uncertainty per region and test targeted counterexamples. Compare correction/abstention, independent evaluation and matched verification budgets; persist only after admission/replay integrity gates. CI checks both canonical result digests.
