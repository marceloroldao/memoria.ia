# M13.18P — Guarded layout selection results

Verified [CI 49180324412](https://github.com/marceloroldao/memoria.ia/actions/runs/49180324412), native job151291388324 and isolated gate49180324289 passed. Head bb18d8994906356096bd0f8d608ebe3e188032c5. Disjoint calibration seeds141801/2/3 and evaluation141804/5; three shuffled repetitions, 7800 exact checkpoints,7200 update evaluations,2400 negative checks. Zero provider calls.

| profile | fixed | unrestricted | guarded | oracle | guarded wins/ties/losses |
|---|---:|---:|---:|---:|---|
| balanced |0.9617479|0.9380376|0.9516315|0.9351681|5/10/1|
| recovery |1|1|1|0.9984179|0/16/0|
| storage |0.7439768|0.7284798|0.7284798|0.7273338|4/12/0|
| write |0.7925203|0.7951400|0.7925203|0.7824217|0/16/0|

Guarded relative changes -1.05%,0,-2.08%,0; unrestricted -2.47%,0,-2.08%,+0.33%. Four of24 feature/profile overrides admitted: balanced large/light and large/medium bucket16, storage large/deep and small/deep bucket4. Guard does not establish dominance over unrestricted; balanced unrestricted better. Calibration summed save6.069s/recovery7.150s/WAL57,827,730 bytes; evaluation3.993s/4.806s/38,372,604 bytes. Full counterfactual experimental cost, not deployed cost. Small held-out same-family sample, timing noise, synthetic weights; no statistical generalization beyond this experiment. Freeze selection optimization at this stage; no live migration.

Next M13.19P: integrate durable exact prefix cursor and compact bucket projection, retaining complete archive and ID index. Fix bucket16 as experimental layout, not a claim of learned optimum. Restore cursor and projection without reading archive; audit independently. Charge projection reconstruction and cursor overhead; no stable core/BDR changes.
