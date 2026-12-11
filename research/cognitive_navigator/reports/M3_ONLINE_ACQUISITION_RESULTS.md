# M3 Online acquisition — measured results

Implementation 75a31c9b215120794089072c3b3d8415cb66eb8b; paid workflow restored to manual-only 9289ea909fc828bcb60fcdb5e66cfdf3c2c1583c. Dedicated live run https://github.com/marceloroldao/memoria.ia/actions/runs/48773369817 succeeded, two specific unit tests passed. Regression https://github.com/marceloroldao/memoria.ia/actions/runs/48773369770 native 143 passed in 11.30 s, peak regression process RSS 88188 KiB; structural 34 passed/1 skipped, MCN 97 passed/41 skipped without native binding. Suites overlap.

Four separate native committed BDR corpora (1000 train, 1000 validation, 1000 and 10000 holdout), different entity/property/value/cutoff bindings. Positive and negative definitions frozen before acquisition; additional two unseen controls constructed from fixed source code after acquisition (not included in definition digest). Typed topology shared. Three single-source investigations with gpt-6.1-terra; all independently scored correct. Candidate compiler derived three additional exact surface patterns without manual role annotations for these patterns. Each candidate adds exactly one program, preserves all previous program records, passes separate positive/negative and cumulative validation checks, then host-approved experimental snapshot stored and cold reloaded with source recompilation. Parent snapshot retained. Source archives in result JSON allow reproducible reconstruction; temporary BDR runtime itself not distributed. No automatic admission into core and no facts generated/admitted. All raw/journal invariants passed.

| Acquisition | Calls | Tokens | Validation checks | Compile ms | Validation ms | Programs | Library bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| current | 3 | 2256 | 2/2 | 7.504 | 6.022 | 12 | 5681 |
| history | 3 | 2266 | 4/4 | 7.046 | 8.032 | 13 | 6003 |
| comparison | 4 | 3625 | 6/6 | 7.563 | 11.928 | 14 | 6433 |

| Arm | Matched holdout positives /6 | Negatives /6 | Additional unseen /2 | Wrong nonempty |
|---|---:|---:|---:|---:|
| Frozen | 0/6 | 6/6 | 0/2 | 0 |
| Learned | 6/6 | 6/6 | 0/2 | 0 |
| Fresh LLM | 6/6 | not evaluated | not evaluated | 0 |

Library 5349 -> 6433 serialized bytes including provenance (+1084, 20.27%). Acquisition 10 calls, 8147 tokens, 16009.117 ms live provider loop. Fresh matched baseline 21 calls, 17679 tokens, 29716.907 ms live provider loop; learned replay zero provider calls, 14.514 ms aggregate on same six correct tasks (ratio 2047.5x, excludes acquisition, library cold load and initial index preparation; provider network/inference included). Acquisition plus replay used 10 calls vs 21 for fresh baseline on six holdout positives, but comparison counts different workloads (one acquisition per pattern and two evaluations per pattern). Total experimental usage 31 calls, 25826 tokens (25108 input, 718 output); usage complete, no monetary estimate. Single timings, not population statistics. Six negatives evaluated deterministically only; no claim of safety parity with LLM. Two genuinely unlearned formulations still fail. All admissions explicitly host-approved; validation is a trusted test harness, not autonomous goal correctness detection. Evidence of supervised online acquisition and exact-pattern transfer, not general semantic understanding or AGI.

Limitations of gate: host supplies independent oracle and approval flags; candidate validation and persistence are separate host-controlled operations, not an authenticated admission transaction. Validation loop includes all earlier kinds even if prior acquisition failed, potentially blocking later candidates; all succeeded in this run. Training/validation/holdout share controlled grammar and fixture topology; no broad generalization, adversarial online admission or concurrent-write claim. Next: versioned admission receipts binding parent/candidate/source/validation digest, reject stale/forged validation and conflicts without losing earlier skills, independent admission of later valid candidates despite failed earlier ones, then repeated varied paraphrase/temporal-role challenges. No new provider calls needed for receipt tests; core/RC4 untouched.
