# M13.1 — Typed endpoint discovery results

Verified [CI 49146952314](https://github.com/marceloroldao/memoria.ia/actions/runs/49146952314), job 151184762613 and isolated structural gate 49146952270 passed. Head 97fd68fd7ea15ba095ab7a8dd106b40aae73f690. 208 cases, 13 families, 7024 explicit premise occurrences, 624 outputs, zero provider calls. All history/snapshot/digest and raw witness checks passed.

| arm | exact status /208 | exact endpoint sets /208 | exact proof sets /208 | invalid proofs | proofs |
|---|---:|---:|---:|---:|---:|
| untyped |192|192|192|16|176|
| typed |208|208|208|0|160|
| reference |208|208|208|0|160|

Typed/reference: 96 unique,16 ambiguous,96 unresolved. All 16 extra endpoints in untyped control are wrong-relation shortcuts. Convergent and duplicate support correctly produce one endpoint with two distinct proof sequences, not two answers. Typed traversal 1.120ms summed, active projection 9.248ms, reference 9.106ms including its own projection; no end-to-end speed advantage established. Existing EvidenceCore active projection plus experimental DFS, oracle premises and exact ordered predicates, not autonomous semantic interpretation or general reasoning. Reference parity is limited-contract correctness, not superiority over relational joins. No persistence or stable core change.

Next M13.2: remove exact predicate sequence; supply source, admissible transit-predicate set, terminal predicate, epoch/namespace and maximum length. Discover variable-length admissible routes to unknown endpoints with exact proof enumeration. Compare untyped transit control and independent bounded relational expansion; retain explicit contract, no semantic inference of rules.
