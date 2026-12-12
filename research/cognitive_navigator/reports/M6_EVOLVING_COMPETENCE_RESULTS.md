# M6.5 Evolving competence archive

Implementation 9f4e01245565adeb5fd2844ceb6b5b01055dac08. Actual local Python 3.13.5 execution, canonical result SHA-256 2dd85a57eeb1fd9113dbd1e7edeb7391b229cad1a58fe2fba62c13c8156c2fb7. Prior Portuguese RAG comparison workflow 48922980222 and structural gate 48922980121 completed successfully; no new RAG comparison in this milestone.

280 episodes (40 per mode), five blocks each, 33,600 holdout evaluations per arm/budget. Six binary inputs, complete historical parity competence provided, unchanged base. Residual regimes A=zero, B/C=distinct 8-cell conjunction regions, D=B XOR two random cells, R=random 8 cells, O=random 24 cells, G=global inversion. Sequences AAAAA, ABABA, ABCBA, ARARA, ABDBA, ABOBA, AGAGA. Each block randomizes 40 probe candidates and 24 held-out inputs. 8 or 16 verified exact queries, passive random order or active maximum posterior marginal variance, same candidates/holdouts for all arms. Fresh models use M6.4 stable/region/random8/global/unknown priors .2/.4/.2/.1/.1; recall mixes .45 prior mass across archive snapshots and .55 across fresh mixture, exact compatibility with verified labels. Selective threshold .95. Common supervised consolidation after scoring: 24 fit labels and 16 distinct challenge labels from the 40 query candidates; candidate must be unique in restricted stable/region/global family and match every challenge. This extra consolidation supervision is not included in early-query budget and is identical for all arms; no inference from test holdout labels. Zero residual represented by base prior, not archived. Up to 8 residuals. No arbitrary residual acquisition. Admission correctness checked offline against complete simulator truth, not used by learner.

| probes | arm | correct | wrong | abstain | forced correct |
|---:|---|---:|---:|---:|---:|
|8|fresh passive|9818|134|23648|31925|
|8|fresh active|13160|126|20314|32320|
|8|recall passive|13016|158|20426|32110|
|8|recall active|15712|128|17760|32527|
|16|fresh passive|24588|160|8852|32286|
|16|fresh active|30340|70|3190|32894|
|16|recall passive|25491|148|7961|32444|
|16|recall active|30434|79|3087|32868|

8 probes, recall active vs fresh active +2552 correct (+19.39%), +2 wrong; 16 probes +94 correct, +9 wrong, -26 forced correct. No universal dominance. First return B (ABABA block index 3, 960 held-out predictions): 8 probes fresh passive 267/6/687, fresh active 296/4/660, recall passive 767/0/193, recall active 827/0/133. 16 probes fresh active 927/0/33, recall active 960/0/0. Near-change D (ABDBA block index 2, 8 probes): fresh active 187/11/762, recall active 591/25/344. The extra 14 errors illustrate negative transfer under small local changes. Random residual return R (ARARA block 3, 8 probes): both active arms 165/25/770; no random residual admitted. Outside O (ABOBA block 2, 16 probes): fresh active 0/0/960 vs recall active 10/8/942.

227 admissions, zero incorrect in this pilot, seven rejected; not a general proof of admission safety. All source history/verification noiseless, prior and grammar fixed, original competence supplied. No new-language understanding, no LLM calls, no core changes, no latency or statistical significance claim. Native BDR gate 02637edbd40637da9bbd772c3d43cd835ec0c87c stores immutable base and checksummed chained admission evidence with atomic head updates; closes/reopens and replays 28 episodes (140 expected reopens). Not executed locally: native extension unavailable. CI configured to run synthetic reproducibility and native BDR replay separately. Native gate is an experimental residual archive, not integration into production MCN. No power-loss/crash-injection guarantee.

Next M6.6: investigate locally revised residuals and uncertainty, compare calibrated archive-prior reduction and targeted counterexample probes, especially near D and arbitrary random R; preserve original base and provenance. Measure total supervision cost including consolidation, not just early queries. Do not promote current archive to production.
