# M5.8 Dynamic witness reliability — verified local pilot

Implementation 73dc5a24b47ef66f0b083e9ca7a87198b3e8f79f. Executed in local Python container. Canonical result SHA-256 31ce2ecfcf5f142601cb5b53736d8104317df4daea767e34dd793b1df67f5f62; integer metrics excluding rounded log loss SHA-256 02103cc46c28c7680914f6271b6a287c6ca66c98d0589a5f1b1cc0a482c523d6. Prior M5.7 CI 48917284101 and structural 48917284323 passed.

180 episodes (60 seeds reused across stationary A-A-A, permanent A-B-B and return A-B-A), 600 target steps, 200 per phase. 96 initial externally verified error patterns in A. A has independent flips .04/.12/.30; B common shock .75 for first two with additional independent .03/.06 flips, third independent .08. True label balanced random. Every fourth target label verified only after prediction (150 labels per episode), same budget and stream across arms; no announced shifts. Laplace smoothing over eight joint error patterns; frozen, cumulative, last 16 and last 48 verified patterns; adaptive fixed-share mixture of four experts, likelihood update on verified pattern, share .04. Selective confidence threshold .9, forced prediction also evaluated, log loss on all labels. This isolates witness decoding rather than integrating M5.7 structural unknown model.

| arm | correct | wrong | abstain | forced correct | mean log loss |
|---|---:|---:|---:|---:|---:|
| frozen |68794|22701|16505|79164|.806420|
| cumulative |66718|4075|37207|85058|.418077|
| recent16 |44437|640|62923|97309|.279774|
| recent48 |64615|2251|41134|95091|.294883|
| adaptive |66248|1450|40302|99230|.231099|

108000 evaluations per arm, with repeated seed trajectories across modes (not independent observations). First B phase identical for shift and return: frozen 2869/7400/1731, cumulative 2702/1491/7807, recent16 3865/170/7965, recent48 2774/670/8556, adaptive 2428/455/9117 (correct/wrong/abstain, 12000 each). Return A phase: frozen 10034/59/1907, cumulative 7353/43/4604, recent16 4141/101/7758, recent48 3955/420/7625, adaptive 7288/65/4647. Stationary final phase cumulative 10324/72/1604, adaptive 9956/57/1987. Adaptive best aggregate forced accuracy and log loss; recent16 has fewer selective errors and much lower coverage. No universal dominance, no significance claim. Adaptive has selective accuracy 66248/67698 and coverage 67698/108000. All models updated only on verified feedback; regime labels used by generator only. No explicit drift alarms, unknown-model discrimination, causal source inference, persistent shock across time, missing witnesses, noisy verification, learned verification schedule, BDR persistence, latency or RSS test. Fixed parameters chosen as pilot design, not independently tuned. No LLM calls and no core changes.

Next M5.9: archived reliability regimes with posterior switching and admission of genuinely new regimes; compare against recent16 and fixed-share under independent seeds, matched feedback and new/return/stationary controls. Then integrate with M5.7 structural model mismatch discrimination. CI checks integer result digest and records floating diagnostics without demanding bit-identical log arithmetic.
