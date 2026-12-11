# M3.6 Unannounced source drift — synthetic pilot

Implementation b4234e59544d853ea2bbd9505820dd5a82a1c085. Executed locally with Python standard library. Canonical SHA-256 f0ebb7c9b296176d9879cb8a41fd076a2c60f842d3b9a32e678ad880c3a23bce.

120 seeded episodes, 80 abrupt rate reversals at a random hidden time between steps 140 and 220, 40 stationary controls. Five independent binary sensors, initial error rates shuffled from .05/.15/.35/.65/.8, 10% missing readings. 80 trusted initial examples and 360 online steps per episode. All policies receive identical labels after prediction; frozen ignores them; oracle knows the true rates. 43,200 online feedback samples offered per arm. All post-shift predictions scored (14,167 per arm). No LLM calls.

| Policy | Correct | Wrong | Abstain |
|---|---:|---:|---:|
| Frozen | 7150 | 7017 | 0 |
| Cumulative | 9406 | 4761 | 0 |
| Detector | 12567 | 1600 | 0 |
| Sliding window | 12978 | 1189 | 0 |
| Oracle | 13505 | 662 | 0 |

Detector: compare last 32 feedback observations against baseline rates every 8 steps; alarm if at least two sources differ by .35 or more, then reset inference history to recent observations. 64/80 shifted episodes detected; 16 missed; zero pre-shift alarms and zero stationary-control alarms. Median delay (upper middle order statistic) 23 steps among detected episodes, maximum 104. No confidence intervals. Window outperformed explicit detector on accuracy. Detector threshold and window size chosen as pilot design, not independently calibrated. Reversal may leave the central sensor unchanged; small changes may escape detector. No claim of general drift detection. Assumes reliable labels at every step, independent stationary noise within each regime, balanced binary targets. No correlated failures, partial/delayed labels, gradual drift, real sensors or BDR integration. No stable-control accuracy reported. Next: hybrid short/long time scales, single-source and gradual drift, sparse feedback, matched budgets and separate calibration/holdout seeds. Core and RC4 untouched. Prior structural gate run 48861187543 succeeded; previous announced-shift experiment has no dedicated CI evidence.