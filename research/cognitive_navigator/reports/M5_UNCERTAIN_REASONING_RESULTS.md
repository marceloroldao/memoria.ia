# M5.5 Noisy evidence and out-of-grammar targets

Implementation 4b6d330520a3521b9e470545c4a5f8eb4696c840. Executed twice in local Python container; canonical JSON SHA-256 976604f2cffccf7e49fcd0959151127e8f6ae3ef0900a31cc4950dc2355c5c31. M5.4 CI 48910489089 and structural gate 48910489007 passed.

600 scenarios (100 base seeds per target category, paired clean/two-flip conditions). Six binary inputs, 4524 hypotheses with up to three essential inputs. Outside targets are four-input parity. 16 randomly selected observations, 48 disjoint clean held-out vectors. Two flips selected without replacement in noisy condition, shared across arms. Fixed evidence, not active inquiry. Historical source table supplied. Bitset mismatch layers exactly partition grammar by observed label disagreements. Exact consensus uses zero mismatch layer; bounded2 uses union of layers 0..2; forced MAP label and selective95 use posterior predictive mass under assumed independent 10% label error and equal prior mass to source-family and complement. True noise process is exactly zero or two flips, not independent 10%. No teacher labels used on held-out predictions. All arms see same evidence. 

| stratum | exact C/W/A | forced C/W/A | selective95 C/W/A | bounded2 C/W/A |
|---|---|---|---|---|
| related clean |3994/0/806|4752/48/0|3998/0/802|255/0/4545|
| related two flips |467/213/4120|4260/540/0|1600/22/3178|1121/0/3679|
| unrelated clean |3735/0/1065|4240/560/0|1133/8/3659|175/0/4625|
| unrelated two flips |273/142/4385|3477/1323/0|432/54/4314|1018/0/3782|
| outside clean |0/0/4800|1740/3060/0|57/286/4457|494/984/3322|
| outside two flips |54/90/4656|1928/2872/0|107/319/4374|670/1157/2973|

In-grammar noisy combined bounded2 2139 correct, 0 wrong, 7461 abstain, exact 740/355/8505. Bounded2 zero errors across all 19200 in-grammar predictions (by construction if true hypothesis present and <=2 flips). Outside combined bounded2 1164/2141/6295, selective95 164/605/8831. Exact empty in related clean/noisy 0/84, unrelated 0/90, outside 100/97; bounded empty in grammar 0, outside clean/noisy 54/28. Thus empty bounded space detects 82/200 outside episodes, misses 118. Exact empty confounds noise and model misspecification. Outside high-confidence predictive errors are important negative results. No general safety guarantee or production promotion. Two-error bound supplied, not learned. Missing feature values not tested; independent witness provenance, correlated noise, calibration across regimes and broader OOD functions still pending. No timing claim, no confidence intervals, no BDR integration. Zero LLM calls, core unchanged.

Next M5.6: distinguish label corruption from missing hypothesis using fresh targeted observations and independent witnesses; compare model expansion and explicit unknown policy against fixed grammar under identical query budgets. Reserve held-out vectors, introduce new outside target families beyond parity, measure false alarms, coverage and errors, and do not treat expansion as proof of generalization. 
