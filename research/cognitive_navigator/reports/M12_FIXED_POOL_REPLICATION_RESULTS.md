# M12.5 — Frozen fixed-pool replication results

Verified [CI 49135422439](https://github.com/marceloroldao/memoria.ia/actions/runs/49135422439), six retrieval jobs and aggregate job 151152015512 passed; isolated structural gate 49135422343 passed. Head 81d4d2d5b3fd93a8ccf62fe53bf58c2eebdfb6a4. Exact 48 disjoint semantic-evaluation IDs excluding 72 prior IDs; 288 outputs, 87 annotated turns, 88 sessions. Same frozen model revisions/weights and 48-to-12 cap. All witness/read-only checks passed; zero paid inference calls.

| arm | turns /87 | complete turns /48 | sessions /88 | complete sessions /48 | words |
|---|---:|---:|---:|---:|---:|
| dense |73|39|83|43|48926|
| dense_address |73|39|83|43|49113|
| dense_session |70|36|86|46|40914|
| cross |68|35|80|42|74003|
| cross_address |68|35|80|42|74055|
| cross_session |72|35|87|47|61871|
| fixed pool oracle |85|46|88|48|—|

Cross vs dense loses five gold turns, four complete sets; four queries improve, seven worsen, 37 tie in turn hit count. Paired descriptive bootstrap recall delta -5.75 pp interval [-17.05,+4.44] pp; complete delta -8.33 pp interval [-18.75,+2.08] pp. M12.4 improvement does not replicate descriptively, no universal inferiority or equivalence conclusion. Cross_session improves over cross by four turns and seven session hits, but not complete turn sets; descriptive turn interval [+1.19,+8.42] pp, not multiplicity-corrected. Address novelty ties corresponding rank-only baseline on every case's evidence counts; not identical IDs or proof of equivalence. Multi-session dense 21/26 vs cross16/26, temporal dense13/19 vs cross15/19. Pool misses 2; dense selection misses12, cross17, cross_session13. Candidate ceiling is not attainable performance guarantee. Cross stage 70.957s across workers, document encoding1601.628s, resident query1.028s. Different words/compute despite matched turn cap, no deployment latency inference. Reused dataset, no QA accuracy or persistent DB test.

Decision: freeze M10–M12 retrieval work. M13 begins controlled evidence-conditioned resolution, with explicit finite relational premises, independent reference solver, candidate and proof attribution, missing/conflicting evidence, time and distractor tests. Start with an oracle-premise experiment to isolate deterministic reasoning before natural-language extraction, not another claim of RAG superiority. A generic symbolic baseline must receive the same premises. No stable core or BDR modifications.
