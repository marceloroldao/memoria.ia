# M2 first autonomous navigation experiment

A provider-neutral action loop accepts observable JSON actions (one to four calls per round) and final answers. It rejects citations not delivered by the witness tool and quotes not present in their observation. This is an exact citation gate, not semantic entailment. A separate fixture oracle checks the exact answer and the three necessary observation IDs. No private reasoning is requested or stored. Model output is never admitted to memory.

Live experiment: one randomized fictional cat identity and two randomized color labels, plus a distractor dog. The question requires identifying the cat and distinguishing old from new color. The model sees only the question and results of tools it selected. A single case is a feasibility smoke test, not a benchmark or claim of generalization. Textual temporal interpretation here is model-side; R7 temporal journal navigation remains a separate test. SQLite backend in live experiment, native BDR in structural gate.

Maximum eight provider calls, 512 output tokens per call, 12k input bytes per call, 80k cumulative input bytes, 16 tool calls. Provider token totals are checked after responses; this is not a strict pre-call token/cost cap. HTTP timeout 20 seconds per request; no retry. Uses repository's existing OpenAI provider configuration only for this synthetic run; if no key or provider error, report blocker. No secret in report. Model defaults to existing repo configured model, not verified to be available. No other data sent. No automated recurring paid runs.

Controller tests use explicit scripted doubles and are not evidence of model performance. Network/MCP security and semantic entailment remain unvalidated. An observed successful single live run cannot establish RAG superiority.
