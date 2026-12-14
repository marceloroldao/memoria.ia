# M14.7 — Independent reference incident

Initial CI [49191602613](https://github.com/marceloroldao/memoria.ia/actions/runs/49191602613), discovery job151327855045 failed with NameError in independent Cartesian reference before evaluation: domain factor lookup used undefined d instead of ds. Isolated structural gate49191602502 passed. Fix ca2ab6ce352df6a89664a7ed2cac56abc9a58a2b changes only that reference lookup. Solver, fixtures, expected outcomes, and gate thresholds unchanged. No M14.7 correctness or performance claim until corrected run passes. No stable core changes.
