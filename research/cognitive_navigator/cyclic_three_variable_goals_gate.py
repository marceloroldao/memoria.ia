"""M14.6: exact cyclic three-variable conjunction and witness factors."""
from collections import defaultdict
from random import Random
from itertools import product
import json
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer,groups
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-cyclic-three-variable-goals-v1"
SEEDS=range(140601,140609)
WIDTHS=(4,16)
KINDS=("unique","ambiguous","local_only","disjoint","wrong_direction","wrong_predicate","historical","future","conflict","foreign","duplicate","convergence","missing")
BUDGETS=(4,16,64,256,1024)
BRIDGES=("belongs_to","located_at","connected_to")

def fixture(seed,width,kind):
    rng=Random(seed*97+width*31+KINDS.index(kind))
    def token():return "n"+format(rng.getrandbits(64),"016x")
    roots=[token() for _ in range(3)]
    domains=[[token() for _ in range(width)] for _ in roots]
    outside=token();rows=[]
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=f"p{len(rows):06d}"))
    for j,(root,ends) in enumerate(zip(roots,domains)):
        for i,e in enumerate(ends):
            n=token();add(root,"connected_to",n)
            if kind=="missing" and j==2 and i==width-1:add(n,"mentions",e)
            else:add(n,TERMINAL,e)
            if kind=="convergence" and i==width-1:
                q=token();add(root,"connected_to",q);add(q,TERMINAL,e)
    xs,ys,zs=domains
    if kind=="local_only":
        # Every candidate has a supporting neighbor on each incident constraint,
        # but identity XY/YZ plus cyclic-shift ZX has no global assignment.
        for i in range(width):
            add(xs[i],BRIDGES[0],ys[i]);add(ys[i],BRIDGES[1],zs[i])
            add(zs[i],BRIDGES[2],xs[(i+1)%width])
        return rows,roots
    for i in range(width):
        if i==width-1 or kind=="ambiguous" and i==0:continue
        add(xs[i],BRIDGES[0],outside);add(ys[i],BRIDGES[1],outside)
        add(zs[i],BRIDGES[2],outside)
    chosen=[0,width-1] if kind=="ambiguous" else [width-1]
    for i in chosen:
        x,y,z=xs[i],ys[i],zs[i]
        if kind=="conflict":
            add(x,BRIDGES[0],y,2);add(x,BRIDGES[0],outside,2)
        elif kind=="historical":
            add(x,BRIDGES[0],outside,1);add(x,BRIDGES[0],y,2)
        elif kind=="future":
            add(x,BRIDGES[0],outside,1);add(x,BRIDGES[0],y,4)
        else:add(x,BRIDGES[0],y)
        add(y,BRIDGES[1],z)
        if kind=="disjoint":add(z,BRIDGES[2],outside)
        elif kind=="wrong_direction":add(x,BRIDGES[2],z)
        elif kind=="wrong_predicate":add(z,"mentions",x)
        elif kind=="foreign":add(z,BRIDGES[2],x,1,"other")
        else:
            add(z,BRIDGES[2],x)
            if kind=="duplicate":add(z,BRIDGES[2],x);add(y,BRIDGES[1],z)
    return rows,roots

def reference_index(rows):
    # Independent active specification; no EvidenceCore index used here.
    records=reference_active(rows,CUTOFF)
    return [{(r["subject"],r["object"],r["id"]) for r in records if r["predicate"]==p} for p in BRIDGES]

def independent(parts,records):
    # Cartesian domain enumeration, followed by independent bridge witness checks.
    ds=[groups(p) for p in parts];out=set()
    for x,y,z in product(*(d.keys() for d in ds)):
        a={w for s,t,w in records[0] if (s,t)==(x,y)}
        b={w for s,t,w in records[1] if (s,t)==(y,z)}
        c={w for s,t,w in records[2] if (s,t)==(z,x)}
        if a and b and c:
            for factors in product(ds[0][x],ds[1][y],ds[2][z],a,b,c):
                out.add(((x,y,z),factors))
    return out

def expand(d):
    return {(key,factors) for key,parts in d.items() for factors in product(*parts)}

def indexed_join(parts,ix):
    a,b,c=[groups(p) for p in parts];out={};probes=0
    for x,px in a.items():
        for y,wxy in ix[0].get(x,{}).items():
            probes+=1
            if y not in b:continue
            for z,wyz in ix[1].get(y,{}).items():
                probes+=1
                if z not in c:continue
                probes+=1
                wzx=ix[2].get(z,{}).get(x)
                if wzx:out[x,y,z]=(set(px),set(b[y]),set(c[z]),set(wxy),set(wyz),set(wzx))
    return out,probes

def pairwise_control(parts,ix):
    # Arc-consistency fixed point. Nonempty domains do NOT certify a solution.
    ds=[set(groups(p)) for p in parts];passes=0
    while True:
        before=[set(d) for d in ds];passes+=1
        for i,j in ((0,1),(1,2),(2,0)):
            allowed={(s,t) for s in ds[i] for t in ix[i].get(s,{}) if t in ds[j]}
            ds[i]&={s for s,t in allowed};ds[j]&={t for s,t in allowed}
        if ds==before:return ds,passes

def status(bindings,complete):
    if len(bindings)>=2:return "ambiguous"
    if not complete:return "incomplete"
    return "unique" if bindings else "unresolved"

def evaluate(seed,width,kind):
    rows,roots=fixture(seed,width,kind);active=projection(core(rows))
    ref_parts=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=reference_index(rows);full=independent(ref_parts,records)
    expected={key for key,_ in full}
    n=2 if kind=="ambiguous" else 0 if kind in ("local_only","disjoint","wrong_direction","wrong_predicate","future","conflict","foreign","missing") else 1
    assert len(expected)==n
    adj=defaultdict(list);ix=[defaultdict(lambda:defaultdict(set)) for _ in BRIDGES]
    for e in active:
        adj[e.subject].append(e)
        if e.predicate in BRIDGES:ix[BRIDGES.index(e.predicate)][e.subject][e.object].add(e.evidence_id)
    for es in adj.values():es.sort(key=lambda e:e.evidence_id)
    exs=[SharedExplorer(adj,s) for s in roots]
    m=dict(cases=1,rows=len(rows),checkpoints=0,exact_checkpoint=0,exact_final=0,unsafe=0,partial=0,
        index_edge_reads=len(active),index_records=sum(len(ws) for idx in ix for d in idx.values() for ws in d.values()),
        bridge_probes=0,cartesian_triples=0,final_bridge_probes=0,final_cartesian_triples=0,
        final_bindings=n,expanded_witnesses=len(full),factor_entries=0,local_false_positive=0,
        arc_passes=0,arc_surviving_candidates=0,forward=0)
    prev=0
    for cap in BUDGETS:
        packets=[ex.advance(cap-prev) for ex in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        d,probes=indexed_join(parts,ix)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(3))}
        assert expand(d)==partial and set(d)=={key for key,_ in partial}
        assert status(d,complete) in ("incomplete",status(expected,True))
        if complete:assert expand(d)==full
        triples=1
        for p in parts:triples*=len(groups(p))
        m["bridge_probes"]+=probes;m["cartesian_triples"]+=triples
        m["checkpoints"]+=1;m["exact_checkpoint"]+=1;m["partial"]+=int(not complete)
    assert complete and [x.proofs for x in exs]==ref_parts and set(d)==expected
    local,passes=pairwise_control(ref_parts,ix)
    assert all(all(key[i] in local[i] for i in range(3)) for key in expected)
    if kind=="local_only":assert all(len(s)==width for s in local) and not expected
    m.update(exact_final=1,final_bridge_probes=probes,final_cartesian_triples=triples,
        factor_entries=sum(sum(map(len,fs)) for fs in d.values()),
        local_false_positive=int(all(local) and not expected),arc_passes=passes,
        arc_surviving_candidates=sum(map(len,local)),forward=sum(x.inspected for x in exs))
    return m

def main():
    cases=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for kind in KINDS:cases[kind].append(evaluate(seed,width,kind))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in cases.items()}
    summary["all"]=summarize([r for v in cases.values() for r in v])
    a=summary["all"]
    assert a["cases"]==a["exact_final"]==208 and a["checkpoints"]==a["exact_checkpoint"]==1040
    assert a["unsafe"]==0 and a["local_false_positive"]>=16 and a["final_bridge_probes"]<a["final_cartesian_triples"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
