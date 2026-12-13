# M13.4P — Initial workflow incident

Initial [CI 49149797396](https://github.com/marceloroldao/memoria.ia/actions/runs/49149797396), job 151193835801, failed after the genuine pinned native BDR library compiled successfully. The Python test did not start: ModuleNotFoundError: No module named 'memoria_resolutiva'. The workflow inherited the M9 BDR-only installation but this experiment also imports the Memoria.ia evidence engine.

Correction 8bff08ecdceb0489f10d61f66c3b79fe174a465c adds editable installation of the Memoria.ia test package and explicit import smoke checks. No algorithm, fixture, BDR version, acceptance criteria or core change. Structural gate 49149797268 was successful. No persistence result can be inferred from the failed first run. Re-run required before crash-recovery extension.
