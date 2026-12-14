"""M15.1: acquire symbolic navigation priorities from independently verified traces.
Training produces only predicate-prefix statistics, never entities or answers.
The learned procedure orders legal operations; it cannot prune or certify completeness.
"""
from collections import Counter,defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter_ns
import json,sys
from .latest_slot_recovery_gate import core,projection
from .budgeted_route_discovery_gate import Explorer,LIMIT
from .variable_route_discovery_gate import reference,proof_valid,TRANSIT,TERMINAL,status
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-symbolic-navigation-skill-v1"
TRAIN_SEEDS=tuple(range(150101,150125))
TEST_SEEDS=tuple(range(150201,150207))
KINDS=("aligned","alternate","shifted","ambiguous","convergent","missing","conflict","historical","foreign","cycle")
ARMS=("fixed","typed_first","learned")
CAPS=(4,16,64,256,1024)
PREDICATES=tuple(sorted(TRANSIT))
A=("located_at","belongs_to","connected_to")
B=("belongs_to","located_at","connected_to")
C=("connected_to","connected_to","located_at")

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def hashfile(p):return sha256(Path(p).read_bytes()).hexdigest()

def fixture(seed,kind):
    rng=Random(seed*131+sum(map(ord,kind)));rows=[];nodes={};counter=0
    def token():
        nonlocal counter
        counter+=1;return "n"+format(rng.getrandbits(64),"016x")+"-"+str(counter)
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    root=token();leaves={}
    def tree(node,prefix,depth):
        if depth==3:
            leaves[prefix]=node;return
        for pred in PREDICATES:
            child=token();add(node,pred,child);tree(child,prefix+(pred,),depth+1)
        # Nontraversable distractor; root also has multiple same-predicate branches.
        add(node,"mentions",token())
        if depth==0:
            for i in range(2):
                x=token();add(node,"connected_to",x)
                y=token();add(x,"located_at",y);add(y,"mentions",token())
    tree(root,(),0)
    # Both positive and negative paths are generated; IDs/order randomized.
    target=A if kind!="alternate" else B
    if kind=="shifted":target=C
    endpoint=token();other=token()
    if kind=="missing":pass
    elif kind=="conflict":
        add(leaves[target],TERMINAL,endpoint,2);add(leaves[target],TERMINAL,other,2)
    elif kind=="foreign":add(leaves[target],TERMINAL,endpoint,1,"other")
    elif kind=="historical":
        add(leaves[target],TERMINAL,other,1);add(leaves[target],TERMINAL,endpoint,2)
        add(leaves[target],TERMINAL,token(),4)
    else:
        add(leaves[target],TERMINAL,endpoint)
        if kind in ("ambiguous","convergent"):
            add(leaves[B],TERMINAL,other if kind=="ambiguous" else endpoint)
        if kind=="cycle":
            # Reachable loop plus duplicate terminal evidence.
            add(leaves[target],"connected_to",root)
            add(leaves[target],TERMINAL,endpoint)
    for i,(prefix,node) in enumerate(sorted(leaves.items())):
        add(node,"mentions",token())
        if i%5==0:add(node,TERMINAL,token(),1,"other")
    rng.shuffle(rows)
    for i,r in enumerate(rows):r["id"]="e"+format(rng.getrandbits(64),"016x")+"-"+str(i)
    assert len({r["id"] for r in rows})==len(rows)
    return rows,root,3

def active(rows):
    return projection(core(rows))

class SkillExplorer(Explorer):
    def __init__(self,edges,source,mode,skill=None,trace=False):
        super().__init__(edges,source)
        self.mode=mode;self.skill=skill or {};self.trace=[] if trace else None
        self.predicates={e.evidence_id:e.predicate for e in edges}
        self.orders={};self.ranking_reads=0;self.first=None;self.ambiguity=None
    def ordered(self,node,ids):
        es=self.adj[node]
        if self.mode=="fixed":return es
        prefix=tuple(self.predicates[eid] for eid in ids)
        key=(node,prefix)
        if key not in self.orders:
            def priority(e):
                self.ranking_reads+=1
                allowed=e.predicate in TRANSIT or e.predicate==TERMINAL
                if self.mode=="typed_first":
                    return (not allowed,e.predicate!=TERMINAL,e.evidence_id)
                n,s=self.skill.get(prefix+(e.predicate,),(0,0))
                return (not allowed,-Fraction(s+1,n+2),e.evidence_id)
            self.orders[key]=sorted(es,key=priority)
        return self.orders[key]
    def advance(self,budget):
        count=0
        while self.frames:
            node,nodes,ids,i=self.frames[-1]
            if len(ids)>=LIMIT:
                self.frames.pop();continue
            # Do not rank a new frontier beyond the requested inspection budget.
            if count>=budget and i<len(self.adj[node]):break
            es=self.ordered(node,ids)
            if i>=len(es):
                self.frames.pop();continue
            e=es[i];self.frames[-1]=(node,nodes,ids,i+1)
            self.inspected+=1;count+=1;path=ids+(e.evidence_id,)
            if self.trace is not None:
                self.trace.append((tuple(self.predicates[k] for k in path),path))
            if e.object in nodes:continue
            if e.predicate==TERMINAL:
                self.proofs.add((e.object,path))
                if self.first is None:self.first=self.inspected
                if self.ambiguity is None and len({x for x,_ in self.proofs})>=2:self.ambiguity=self.inspected
            elif e.predicate in TRANSIT and len(path)<LIMIT:
                self.frames.append((e.object,nodes+(e.object,),path,0))
        assert count<=budget
        return self.packet()

def acquire():
    total=Counter();success=Counter();records=[]
    for seed in TRAIN_SEEDS:
        kind="alternate" if seed%4==0 else "aligned"
        rows,root,cutoff=fixture(seed,kind);ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT)
        x=SkillExplorer(active(rows),root,"fixed",trace=True);packet=x.advance(1024)
        assert packet["complete"] and packet["proofs"]==ref and ref
        good={p[:i] for _,p in ref for i in range(1,len(p)+1)}
        for pattern,path in x.trace:
            total[pattern]+=1;success[pattern]+=int(path in good)
        records.append(dict(seed=seed,kind=kind,inspected=x.inspected,verified_paths=len(ref)))
    rules=[dict(prefix=list(p[:-1]),operation=p[-1],attempts=total[p],successes=success[p])
           for p in sorted(total) if p[-1] in TRANSIT|{TERMINAL}]
    skill=dict(v=1,preconditions=dict(goal_terminal=TERMINAL,allowed_transit=sorted(TRANSIT),depth_limit=LIMIT,namespace="main",epoch=3),
               procedure="rank every legal outgoing operation by smoothed verified prefix success; exhaustive fallback",
               postconditions="all returned paths independently valid; unique/unresolved only after frontier exhaustion",
               evidence_requirement="verified active trajectory witness; no stored entity or answer",
               rules=rules,training_seeds=list(TRAIN_SEEDS))
    return skill,records

def load_skill(skill):
    assert skill["v"]==1 and skill["preconditions"]==dict(goal_terminal=TERMINAL,allowed_transit=sorted(TRANSIT),depth_limit=LIMIT,namespace="main",epoch=3)
    assert not set(skill["training_seeds"])&set(TEST_SEEDS)
    result={}
    for r in skill["rules"]:
        p=tuple(r["prefix"])+(r["operation"],)
        assert 1<=len(p)<=LIMIT and all(x in TRANSIT for x in p[:-1]) and p[-1] in TRANSIT|{TERMINAL}
        assert p not in result and 0<=r["successes"]<=r["attempts"]
        result[p]=(r["attempts"],r["successes"])
    return result

def evaluate(rows,root,cutoff,skill):
    ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT)
    expected=status(ref);admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    edges=active(rows);assert {e.evidence_id for e in edges}==set(admitted)
    res={}
    for arm in ARMS:
        t=perf_counter_ns();x=SkillExplorer(edges,root,arm,skill);previous=0
        m=Counter(checkpoints=0,certified=0,partial=0,early_witness=0,early_ambiguity=0)
        for cap in CAPS:
            p=x.advance(cap-previous);previous=cap
            assert p["inspected"]<=cap and p["proofs"]<=ref
            assert all(proof_valid(q,admitted,root,TRANSIT,TERMINAL,LIMIT) for q in p["proofs"])
            assert p["outcome"] in ("incomplete",expected)
            if p["complete"]:assert p["proofs"]==ref
            m["checkpoints"]+=1;m["certified"]+=int(p["outcome"]!="incomplete")
            m["partial"]+=int(not p["complete"]);m["early_witness"]+=int(bool(p["proofs"]) and not p["complete"])
            m["early_ambiguity"]+=int(p["outcome"]=="ambiguous" and not p["complete"])
        assert p["complete"] and p["proofs"]==ref
        m.update(inspections=x.inspected,ranking_reads=x.ranking_reads,first_witness=x.first or 0,
                 ambiguity_witness=x.ambiguity or 0,positive=int(bool(ref)),ambiguous=int(expected=="ambiguous"),
                 elapsed_ns=perf_counter_ns()-t)
        res[arm]=dict(m)
    assert len({v["inspections"] for v in res.values()})==1
    return res,ref

def rename(rows,root,seed):
    rng=Random(seed+901);tokens=sorted({r[k] for r in rows for k in ("subject","object")})
    mapping={v:"renamed-"+str(i)+"-"+str(rng.getrandbits(64)) for i,v in enumerate(tokens)}
    rr=[dict(r,subject=mapping[r["subject"]],object=mapping[r["object"]],id="new-"+str(i)+"-"+str(rng.getrandbits(64))) for i,r in enumerate(rows)]
    rng.shuffle(rr)
    return rr,mapping[root]

def test(skill):
    rules=load_skill(skill);summary={k:{a:Counter() for a in ARMS} for k in ("all",)+KINDS}
    audit=Counter();raw=[]
    for seed in TEST_SEEDS:
        for kind in KINDS:
            rows,root,cutoff=fixture(seed,kind);res,ref=evaluate(rows,root,cutoff,rules)
            for k in ("all",kind):
                for a in ARMS:summary[k][a].update(res[a])
            raw.append(dict(seed=seed,kind=kind,arms=res))
            audit["cases"]+=1;audit["checkpoints"]+=len(CAPS)
            rr,rt=rename(rows,root,seed);evaluate(rr,rt,cutoff,rules);audit["renamed"]+=1
            if ref:
                eid=sorted(ref)[0][1][-1];old=next(r for r in rows if r["id"]==eid)
                update=dict(old,id="update-"+str(seed),object="updated-"+str(seed),epoch=3)
                changed=rows+[update];_,newref=evaluate(changed,root,cutoff,rules)
                assert newref!=ref;audit["updates"]+=1
            if not ref:audit["unresolved"]+=1
    a=summary["all"];f=a["fixed"];h=a["typed_first"];l=a["learned"]
    gate=dict(exact=True,renamed=True,updates=True,abstention=True,
        first_witness_vs_fixed=l["first_witness"]<=.8*f["first_witness"],
        first_witness_vs_typed=l["first_witness"]<=.9*h["first_witness"],
        ambiguity_no_regression=l["ambiguity_witness"]<=1.05*h["ambiguity_witness"],
        shifted_no_regression=summary["shifted"]["learned"]["first_witness"]<=1.1*summary["shifted"]["typed_first"]["first_witness"],
        full_inspections=l["inspections"]==f["inspections"])
    return dict(audit=dict(audit),summary=summary,rows=raw,gate=gate,pass_gate=all(gate.values()))

def main():
    if len(sys.argv)!=3:raise SystemExit("train|test skill.json")
    phase=sys.argv[1];path=Path(sys.argv[2]);source=hashfile(__file__)
    if phase=="train":
        skill,records=acquire();skill["source_sha256"]=source;path.write_bytes(canonical(skill)+b"\n")
        result=dict(phase=phase,source_sha256=source,skill_sha256=hashfile(path),rules=len(skill["rules"]),training=records)
    elif phase=="test":
        skill=json.loads(path.read_bytes());assert skill["source_sha256"]==source
        result=test(skill);result.update(phase=phase,source_sha256=source,skill_sha256=hashfile(path))
    else:raise SystemExit("bad phase")
    result.update(protocol=PROTOCOL,unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

