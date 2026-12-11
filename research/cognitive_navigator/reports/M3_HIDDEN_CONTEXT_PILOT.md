# M3 Hidden context — synthetic pilot

Implementation: 00cc326dad777bdee59436fbb0b84c6b2f6acb41.
Executed locally with Python stdlib, no paid provider calls. Reproduce: python -m research.cognitive_navigator.hidden_context

192 episodes per arm: 4 hidden sensor identities × 2 polarities × all 24 sensor orders. Four matched pairs for learning, four disjoint input pairs for evaluation per episode. Same maximum 14 acquisition reads per episode for active and passive. Each evaluation prediction requires one additional sensor read when a model is available (not included in the acquisition reads).

| Arm | Correct /1536 | Wrong | Abstain | Acquisition reads | Missing-sensor abstentions /1536 |
|---|---:|---:|---:|---:|---:|
| Active matched-pair probe | 1536 | 0 | 0 | 2112 | 1536 |
| Passive full-column scan | 384 | 0 | 1152 | 2400 | 1536 |
| No sensing | 0 | 0 | 1536 | 0 | 1536 |

Mean acquisition reads per episode: 11 active, 12.5 passive. Four additional guards: zero budget, no contradiction, unavailable runtime sensor, malformed sensor value.
Canonical result SHA-256: 42008d827e8fba73faa37dbb98be6c45d058d214ce316b884257a9c50a8cb99b.

Interpretation: a contradictory matched pair permits cheap rejection of candidate sensors that cannot distinguish its two outputs. The budgeted strategy acquires the relevant binary context in this fixture; passive is a simple full-column baseline, not an optimal competing policy. The 1536 outcomes repeat related deterministic cases, not independent real-world samples.

Limitations: host-supplied sensor menu, single binary noiseless relevant feature, nuisance sensors constant within matched pairs, first consistent model selected, no independent admission challenge, no causal claim, no native BDR integration, no actual external sensors. Not a production feature. Next: add deceptive/noisy sensors and multi-feature conditions, independent challenge and consensus, then native witness verification and cold BDR persistence. Main/RC4/core unchanged.
