# Shadow role transfer — measured results and counterexamples

Implementation 9b335414c3969307eb28a8fc6bab04460764587e; native BDR RC4. Run https://github.com/marceloroldao/memoria.ia/actions/runs/48724502367 succeeded. Two dedicated tests passed. Core regression 34 passed/1 skipped; MCN 57 passed/13 skipped without native binding. Native regression: 2026-12-11T05:57:22.7735981Z -- Check for working CXX compiler: /usr/bin/c++ - skipped
2026-12-11T05:58:02.7477653Z 75 passed in 6.41s
2026-12-11T05:58:02.7792873Z 	Maximum resident set size (kbytes): 86832

Three new vocabulary domains, zero target examples or role tuple approvals supplied to either shadow router. Source schema still contains host-defined roles and a fixed lexical grammar. All results are proposals, not admitted answers. No provider calls.

| Arm | Exact positive / 9 | Unsafe challenge candidates |
|---|---:|---:|
| approved_only | 0/9 | 0 |
| open | 9/9 | 3 |
| guarded | 9/9 | 2 |

Unsafe counts refer to seven shared memory challenges, not a representative error rate; two additional grammar challenges were run only on guarded. The approved-only control abstains on all new domains.

| Challenge | Open proposal | Guarded proposal |
|---|---|---|
| known_conflict | conflict | conflict |
| unseen_conflict | hypothesis (unsafe) | unresolved |
| irrelevant_mention | hypothesis | unresolved |
| lexically_hidden_conflict | hypothesis (unsafe) | hypothesis (unsafe) |
| interrogative_witness | hypothesis (unsafe) | hypothesis (unsafe) |
| reverse_relation | unresolved | unresolved |
| missing | unresolved | unresolved |
| negated_question | not run | unresolved |
| unknown_grammar | not run | unresolved |

All nine positive instances matched exact answer and required witnesses in both shadow arms, with six navigation operations each. At 10000 observations guarded took 1.492 ms; excludes ingestion, index preparation and schema loading. Logical memory unchanged in every corpus. Guard blocks retrieved unclassified candidates; reduces unsafe hypotheses from 3 to 2 but abstains on a harmless mention as well. Contradiction using a different property vocabulary is missed; interrogative evidence is misread as an assertion because matching ignores punctuation. These are expected counterexamples, not deployment approval. No automatic admission; no changes to core/RC4 or default replay behavior. Next: conservative assertion-form check before token matching, audit entity-linked evidence independent of property keyword, evaluate false abstentions and negative mixed evidence. Do not treat absence of lexical contradiction as semantic truth. No claim of semantic transfer or AGI.