"""M14.9: adaptive search planning, exact witness parity, charged planning work."""
from collections import defaultdict
from random import Random
import json
from .generic_domain_propagation_gate import fixture, prune, KINDS, SIZES, WIDTHS, BUDGETS
from .generic_constraint_graph_gate import build_index, resolve, expand, independent, status
from .latest_slot_recovery_gate import core, projection
from .conjunctive_goals_gate import SharedExplorer, groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference, TRANSIT, TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL = "mcn-adaptive-search-planning-v1"
SEEDS = (140901, 140902)

def dynamic(parts, edges, ix):
    ds = [groups(p) for p in parts]
    n = len(ds)
    incident = [[] for _ in ds]
    for k, (i, j, p) in enumerate(edges):
        incident[i].append(k)
        incident[j].append(k)
    m = dict(candidate_checks=0, constraint_probes=0, search_states=0,
             planning_checks=0, domain_copy_entries=0, forward_probes=0)
    out, assign, witness = {}, {}, {}
    def visit(domains):
        m["search_states"] += 1
        if not domains:
            key = tuple(assign[v] for v in range(n))
            out[key] = tuple(set(ds[v][key[v]]) for v in range(n)) + tuple(set(witness[k]) for k in range(len(edges)))
            return
        m["planning_checks"] += len(domains)
        v = min(domains, key=lambda u: (len(domains[u]), -len(incident[u]), u))
        for value in sorted(domains[v]):
            m["candidate_checks"] += 1
            assign[v] = value
            added = []
            rest = {u:d for u,d in domains.items() if u != v}
            m["domain_copy_entries"] += len(rest)
            valid = True
            for k in incident[v]:
                i,j,p = edges[k]
                u = j if i == v else i
                if u in assign:
                    m["constraint_probes"] += 1
                    ws = ix.get((p,assign[i]),{}).get(assign[j])
                    if not ws:
                        valid = False
                        break
                    witness[k] = ws
                    added.append(k)
                else:
                    allowed = set()
                    for other in rest[u]:
                        m["forward_probes"] += 1
                        x,y = (value,other) if i == v else (other,value)
                        if ix.get((p,x),{}).get(y):
                            allowed.add(other)
                    rest[u] = allowed
                    if not allowed:
                        valid = False
                        break
            if valid:
                visit(rest)
            for k in added:
                del witness[k]
            del assign[v]
    visit({v:set(d) for v,d in enumerate(ds)})
    return out,m

def plan(parts, edges, ix):
    # Bounded observable sample: one endpoint per nonempty constraint.
    # Charges group scans, variable/edge inspection, and each index probe.
    ds = [groups(p) for p in parts]
    cost = sum(len(p) for p in parts) + len(ds) + len(edges)
    if len(ds) < 3 or any(len(d) < 2 for d in ds):
        return "static", cost
    hits = total = 0
    for i,j,p in edges:
        x = min(ds[i])
        cost += len(ds[i])
        for y in ds[j]:
            total += 1
            cost += 1
            hits += bool(ix.get((p,x),{}).get(y))
    # Frozen heuristic, not fit to test labels or reference answers.
    return ("dynamic" if total and 2*hits < total else "static"), cost

def work(m):
    return sum(m.get(k,0) for k in ("candidate_checks","constraint_probes",
        "search_states","planning_checks","domain_copy_entries","forward_probes"))

def evaluate(seed,n,width,kind):
    rows, roots, edges = fixture(seed,n,width,kind)
    active = projection(core(rows))
    adj = defaultdict(list)
    for e in active:
        adj[e.subject].append(e)
    for es in adj.values():
        es.sort(key=lambda e:e.evidence_id)
    ix = build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
    ref_parts = [reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records = [(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_ = independent(ref_parts,edges,records)
    expected = {key for key,_ in full}
    exs = [SharedExplorer(adj,s) for s in roots]
    m = defaultdict(int,cases=1)
    prev = 0
    for cap in BUDGETS:
        packets = [x.advance(cap-prev) for x in exs]
        prev = cap
        parts = [p["proofs"] for p in packets]
        complete = all(p["complete"] for p in packets)
        filtered,pm = prune(parts,edges,ix)
        base,bm = resolve(filtered,edges,ix)
        alt,am = dynamic(filtered,edges,ix)
        strategy,pc = plan(filtered,edges,ix)
        selected = alt if strategy == "dynamic" else base
        partial = {(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(n))}
        assert base == alt and expand(selected) == partial
        assert status(selected,complete) in ("incomplete",status(expected,True))
        if complete:
            assert expand(selected) == full
        bw,aw = work(bm),work(am)
        sw = (aw if strategy == "dynamic" else bw) + pc
        m["checkpoints"] += 1
        m["exact_checkpoints"] += 1
        m["partial"] += int(not complete)
        m["static_work"] += bw
        m["dynamic_work"] += aw
        m["adaptive_work"] += sw
        m["planning_work"] += pc
        m["oracle_work"] += min(bw,aw)
        m["selected_"+strategy] += 1
        m["adaptive_wins"] += int(sw<bw)
        m["adaptive_losses"] += int(sw>bw)
        m["unsafe"] += int(status(selected,complete) not in ("incomplete",status(expected,True)))
    assert complete and set(selected)==expected and [x.proofs for x in exs]==ref_parts
    m["exact_final"]=1
    return dict(m)

def main():
    by=defaultdict(list)
    for seed in SEEDS:
        for n in SIZES:
            for width in WIDTHS:
                for kind in KINDS:
                    by[kind].append(evaluate(seed,n,width,kind))
    def summarize(rs):
        return {k:sum(r.get(k,0) for r in rs) for k in sorted(set().union(*(r.keys() for r in rs)))}
    summary={k:summarize(v) for k,v in by.items()}
    summary["all"]=summarize([r for v in by.values() for r in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==240
    assert a["checkpoints"]==a["exact_checkpoints"]==1200 and a["unsafe"]==0
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))
if __name__=="__main__":
    main()
