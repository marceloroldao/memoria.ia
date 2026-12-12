# Long-context retrieval benchmark — M6.4 vs RAG

Implementation cb39f3fe595e2811d2f0799ca00087c38d8bd28e. Executed locally on Python 3.13.5. M6.4 CI 48921354580 and isolated structural gate 48921354492 both passed. Canonical deterministic result digest (events, queries, stats, provider_calls only, in size order): f38ff32c4f94af12b333dd5a63a7fa6349ed24df1e934ff89b472d96eb2606eb.

Controlled retrieval + shared deterministic M6.4 reader, not a full LLM RAG benchmark. All arms receive identical known historical base truth tables (100 devices) and 16 verified current observations/device, with 16 observed and 24 disjoint unseen questions/device. Five target modes stable, structured eight-cell residual, random eight-cell, global inversion, outside random 24-cell. Two corpora of 10,000 and 100,000 events, same current observations and questions, longer historical prefix contains distractors from same devices, 100 previous epochs, repeated vectors and contradictory old labels. Query includes exact entity, epoch and input tokens; no natural language parsing, embeddings, LLM, chunking or generation. Base profile supplied directly to all arms. BM25 over three fixed-length field tokens, recency tie-break, top 8/32/128; deterministic reader rejects wrong entity/epoch documents, retains current evidence and then uses identical M6.4 posterior (.95 threshold) or exact observed answer. Scoped RAG uses metadata index and ranks exact input first, then latest, top8/16. MCN prototype materializes latest observed/residual bitsets by entity and epoch, retaining raw records separately for audit. It is not a benchmark of native BDR persistence or production Memoria.ia. Scoped top16 equivalence asserted per question. All arms have access to full corpus, no future target labels. No active probing in this test.

| Corpus | arm | observed C/W/A | unseen C/W/A | median query us | p95 us |
|---:|---|---|---|---:|---:|
|10000|BM25 top8|1600/0/0|759/12/1629|285.72|334.17|
|10000|BM25 top32|1600/0/0|1355/36/1009|298.46|351.96|
|10000|BM25 top128|1600/0/0|1355/36/1009|969.28|1100.51|
|10000|scoped top8|1600/0/0|898/26/1476|16.93|24.09|
|10000|scoped top16|1600/0/0|1355/36/1009|13.58|17.68|
|10000|MCN|1600/0/0|1355/36/1009|7.42|9.81|
|100000|BM25 top8|1600/0/0|106/5/2289|853.98|1007.20|
|100000|BM25 top32|1600/0/0|1303/36/1061|944.34|1135.01|
|100000|BM25 top128|1600/0/0|1355/36/1009|1048.67|1249.72|
|100000|scoped top8|1600/0/0|898/26/1476|18.88|25.70|
|100000|scoped top16|1600/0/0|1355/36/1009|14.60|19.08|
|100000|MCN|1600/0/0|1355/36/1009|7.70|10.53|

At 100k, MCN matches scoped top16 and BM25 top128 exactly in aggregate, and scoped top16 per prediction. 2955/4000 correct, 36 wrong, 1009 abstain, selective accuracy 2955/2991. Unseen breakdown for MCN and full scope, per 480: stable 384/0/96; structured 358/0/122; random8 115/15/350; global 480/0/0; outside 18/21/441. All errors in unstructured/outside changes. BM25 top8 loses 653 correct unseen (86.03%) when corpus grows; fewer errors due to abstaining. Not evidence of inevitable RAG degradation; metadata filtering and sufficient top-k eliminate this failure on benchmark.

| events | common raw pickle bytes | BM25+scope index bytes | scope-only index bytes | materialized MCN state bytes | RAG build ms | MCN build ms |
|---:|---:|---:|---:|---:|---:|---:|
|10000|123349|176139|84240|107166|12.103289|7.660370|
|100000|1113664|1578892|469765|253215|94.652866|38.697914|

Both require shared raw corpus for full audit; materialized state alone loses historical within-epoch updates. Pickle serialized sizes of prototype Python objects only, not memory RSS or production disk footprints. At 10k scoped-only index smaller than MCN. At 100k MCN total raw+index 1366879 bytes vs scoped-only 1583429 vs BM25+scope 2692556. Timing is one local run per corpus, alternating arm order per query, in-memory retrieval+reader only, no I/O or LLM latency. MCN ~1.90x faster than matched scoped top16 and ~136x faster than equal-accuracy BM25 top128 in this implementation; no portable performance claims. A scoped RAG could cache the same materialized state and attain comparable speed, converging architecturally. No general RAG superiority, no long natural-language context token benchmark, no comparisons against previous MCN version, no independent statistical testing. Priorities: paired natural-language long-history benchmark with BM25, dense retrieval and metadata/temporal RAG, identical small LLM and token budget; actual native BDR storage/restart/latency, pre-registered evaluation. No core changes, no LLM provider calls.
