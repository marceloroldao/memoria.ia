"""M15.2: context-conditioned navigation priorities with support-gated fallback."""
from collections import Counter,defaultdict
from fractions import Fraction
from pathlib import Path
from random import Random
from time import perf_counter_ns
from hashlib import sha256
import json,sys
from .symbolic_navigation_skill_gate import canonical,load_skill
from .latest_slot_recovery_gate import core,projection
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,proof_valid,TRANSIT,TERMINAL,status
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-contextual-navigation-v1"
TRAIN=tuple(range(152101,152125))
TEST=tuple(range(152201,152207))
KINDS=("small","wide","shifted","unknown","dag","short","ambiguous","missing","conflict","historical")
ARMS=("typed","m15_1","context")
CAPS=(4,16,64,256,1024)
PREDS=tuple(sorted(TRANSIT))
MIN_SUPPORT=8
MARGIN=Fraction(1,4)

def fixture(seed,kind):
    rng=Random(seed*101+sum(map(ord,kind)));rows=[];n=0
    def token():
        nonlocal n
        n+=1;return "n"+str(rng.getrandbits(64))+"-"+str(n)
    def add(s,p,o,epoch=1,ns="main"):
        rows.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns))
    wide=kind in ("wide","shifted","dag","ambiguous")
    unknown=kind=="unknown"
    root=token();leaf=None;otherleaf=None;level_nodes=defaultdict(list)
    length=1 if kind=="short" else 2+seed%2
    pattern=("belongs_to","connected_to","located_at") if wide else ("located_at","belongs_to","connected_to")
    if kind in ("shifted","unknown"):pattern=("connected_to","connected_to","located_at")
    pattern=pattern[:length]
    def tree(node,depth,onpath):
        nonlocal leaf
        level_nodes[depth].append(node)
        if depth==length:
            if onpath:leaf=node
            add(node,"mentions",token());return
        if depth==0:
            labels=["belongs_to","connected_to"] if unknown else list(PREDS)
            if wide:labels+=["connected_to","connected_to"]
        else:
            labels=list(PREDS)
            # Vary topology independently of target; force required legal edge only when needed.
            if rng.randrange(3)==0:labels.pop(rng.randrange(len(labels)))
            if onpath and pattern[depth] not in labels:labels.append(pattern[depth])
            if rng.randrange(4)==0:labels.append("connected_to")
        rng.shuffle(labels)
        choices=[i for i,p in enumerate(labels) if onpath and p==pattern[depth]]
        selected=rng.choice(choices) if choices else -1
        if onpath:assert selected>=0
        for i,p in enumerate(labels):
            child=token();add(node,p,child);tree(child,depth+1,onpath and i==selected)
        add(node,"mentions",token())
    tree(root,0,True);assert leaf
    end=token()
    if kind=="missing":pass
    elif kind=="conflict":add(leaf,TERMINAL,end,2);add(leaf,TERMINAL,token(),2)
    elif kind=="historical":add(leaf,TERMINAL,token(),1);add(leaf,TERMINAL,end,2);add(leaf,TERMINAL,token(),4)
    else:add(leaf,TERMINAL,end)
    if kind=="ambiguous":
        otherleaf=rng.choice([v for v in level_nodes[length] if v!=leaf]);add(otherleaf,TERMINAL,token())
    if kind=="dag":
        # Add alternate connected routes to the same live terminal, with duplicate witnesses and cycles.
        for node in level_nodes[length-1][:2]:add(node,"connected_to",leaf)
        add(leaf,TERMINAL,end);add(leaf,"connected_to",root)
    rng.shuffle(rows)
    for i,r in enumerate(rows):r["id"]="e"+str(rng.getrandbits(64))+"-"+str(i)
    return rows,root,3

def signature(es):
    c=Counter(e.predicate for e in es if e.predicate in TRANSIT)
    return tuple(min(2,c[p]) for p in PREDS)

def priority_rules(skill):
    return {(tuple(r["context"]),tuple(r["prefix"]),r["op"]):(r["attempts"],r["successes"]) for r in skill["rules"]}

class Navigator:
    def __init__(self,edges,root,mode,old=None,rules=None,trace=False):
        self.mode=mode;self.old=old or {};self.rules=rules or {};self.adj=defaultdict(list)
        for e in edges:self.adj[e.subject].append(e)
        for es in self.adj.values():es.sort(key=lambda e:e.evidence_id)
        self.root=root;self.context=signature(self.adj[root]);self.frames=[(root,(root,),(),(),0)]
        self.proofs=set();self.orders={};self.trace=[] if trace else None
        self.m=Counter();self.first=None;self.first_work=None;self.first_ns=None;self.ambiguity=None;self.elapsed=0
        self.m["context_reads"]=len(self.adj[root]) if mode=="context" else 0
    def ordered(self,node,prefix):
        key=(node,prefix)
        if key in self.orders:return self.orders[key]
        es=self.adj[node];m=self.m
        def typed(e):return (e.predicate not in TRANSIT|{TERMINAL},e.predicate!=TERMINAL,e.evidence_id)
        priority=None
        if self.mode=="context":
            # Rank only when a supported best operation is separated from all other legal alternatives.
            # Local terminal is always preferred, independent of training.
            ops=sorted({e.predicate for e in es if e.predicate in TRANSIT})
            m["feature_reads"]+=len(es)
            scores={}
            for op in ops:
                a,s=self.rules.get((self.context,prefix,op),(0,0));m["rule_reads"]+=1
                scores[op]=(Fraction(s+1,a+2),a)
            if len(scores)>=2:
                ordered=sorted(scores,key=lambda op:(-scores[op][0],op))
                first,second=ordered[:2]
                if scores[first][1]>=MIN_SUPPORT and scores[first][0]-scores[second][0]>=MARGIN:
                    priority={op:i for i,op in enumerate(ordered)};m["guided_nodes"]+=1
            if priority is None:m["fallback_nodes"]+=1
        def keyfn(e):
            m["ranking_reads"]+=1
            if self.mode=="m15_1":
                a,s=self.old.get(prefix+(e.predicate,),(0,0));m["rule_reads"]+=1
                return (e.predicate not in TRANSIT|{TERMINAL},-Fraction(s+1,a+2),e.evidence_id)
            if priority is not None:return (e.predicate not in TRANSIT|{TERMINAL},e.predicate!=TERMINAL,priority.get(e.predicate,len(priority)),e.evidence_id)
            return typed(e)
        out=sorted(es,key=keyfn);self.orders[key]=out;return out
    def work(self):
        return sum(self.m[k] for k in ("inspections","context_reads","feature_reads","ranking_reads","rule_reads"))
    def advance(self,budget):
        t=perf_counter_ns();count=0
        while self.frames:
            node,nodes,ids,prefix,i=self.frames[-1]
            if len(ids)>=LIMIT or i>=len(self.adj[node]):self.frames.pop();continue
            if count>=budget:break
            es=self.ordered(node,prefix);e=es[i];self.frames[-1]=(node,nodes,ids,prefix,i+1)
            count+=1;self.m["inspections"]+=1
            path=ids+(e.evidence_id,);pp=prefix+(e.predicate,)
            if self.trace is not None:self.trace.append((pp,path))
            if e.object in nodes:continue
            if e.predicate==TERMINAL:
                self.proofs.add((e.object,path))
                if self.first is None:
                    self.first=self.m["inspections"];self.first_work=self.work()
                    self.first_ns=self.elapsed+perf_counter_ns()-t
                if self.ambiguity is None and len({v for v,_ in self.proofs})>=2:self.ambiguity=self.m["inspections"]
            elif e.predicate in TRANSIT and len(path)<LIMIT:
                self.frames.append((e.object,nodes+(e.object,),path,pp,0))
        self.elapsed+=perf_counter_ns()-t
        complete=not self.frames
        return dict(proofs=frozenset(self.proofs),complete=complete,outcome="ambiguous" if status(self.proofs)=="ambiguous" else status(self.proofs) if complete else "incomplete")

def train():
    attempts=Counter();success=Counter();audit=Counter()
    for seed in TRAIN:
        for kind in ("small","wide","missing"):
            rows,root,cutoff=fixture(seed,kind);ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT)
            x=Navigator(projection(core(rows)),root,"typed",trace=True);p=x.advance(1024);assert p["complete"] and p["proofs"]==ref
            valid={p[:i] for _,p in ref for i in range(1,len(p)+1)}
            for pp,path in x.trace:
                if pp[-1] not in TRANSIT|{TERMINAL}:continue
                k=(x.context,pp[:-1],pp[-1]);attempts[k]+=1;success[k]+=int(path in valid)
            audit["cases"]+=1;audit["positive"]+=bool(ref);audit["inspections"]+=x.m["inspections"]
    rules=[dict(context=list(c),prefix=list(p),op=o,attempts=attempts[c,p,o],successes=success[c,p,o]) for c,p,o in sorted(attempts)]
    return dict(v=1,training_seeds=list(TRAIN),min_support=MIN_SUPPORT,margin="1/4",rules=rules,
                precondition="root legal predicate multiplicities capped at two; typed prefix",
                postcondition="priority only; exhaustive independent witness parity"),dict(audit)

def evaluate(rows,root,cutoff,old,rules,seed):
    ref=reference(rows,root,cutoff,TRANSIT,TERMINAL,LIMIT);expected=status(ref);admitted={r["id"]:r for r in reference_active(rows,cutoff)}
    edges=projection(core(rows));assert {e.evidence_id for e in edges}==set(admitted)
    result={};order=list(ARMS);Random(seed).shuffle(order)
    for arm in order:
        t=perf_counter_ns();x=Navigator(edges,root,arm,old,rules);x.elapsed=perf_counter_ns()-t
        prev=0;cert=0
        for cap in CAPS:
            p=x.advance(cap-prev);prev=cap
            assert x.m["inspections"]<=cap and p["proofs"]<=ref
            assert all(proof_valid(q,admitted,root,TRANSIT,TERMINAL,LIMIT) for q in p["proofs"])
            assert p["outcome"] in ("incomplete",expected)
            if p["complete"]:assert p["proofs"]==ref
            cert+=int(p["outcome"]!="incomplete")
        assert p["complete"] and p["proofs"]==ref
        assert (x.first is not None)==bool(ref)
        result[arm]=dict(x.m,first=x.first or 0,first_work=x.first_work or 0,first_ns=x.first_ns or 0,
                         total_work=x.work(),elapsed_ns=x.elapsed,ambiguity=x.ambiguity or 0,certified=cert,positive=int(bool(ref)))
    return result

def test(skill,old):
    assert not set(skill["training_seeds"])&set(TEST)
    rules=priority_rules(skill);summary={k:{a:Counter() for a in ARMS} for k in ("all",)+KINDS};audit=Counter()
    for seed in TEST:
        for kind in KINDS:
            rows,root,cutoff=fixture(seed,kind);r=evaluate(rows,root,cutoff,old,rules,seed)
            for k in ("all",kind):
                for a in ARMS:summary[k][a].update(r[a])
            audit["cases"]+=1;audit["checkpoints"]+=len(CAPS)
            if kind in ("shifted","unknown"):audit["shift_cases"]+=1
    a=summary["all"];z=a["context"];b=a["typed"];o=a["m15_1"]
    gate=dict(exact=True,abstention=True,fallback=z["fallback_nodes"]>0,guidance=z["guided_nodes"]>0,
        first_inspections=z["first"]<=.8*b["first"],charged_first_work=z["first_work"]<=.95*b["first_work"],
        first_latency=z["first_ns"]<=.95*b["first_ns"],
        shift_no_regression=all(summary[k]["context"]["first_work"]<=1.1*summary[k]["typed"]["first_work"] for k in ("shifted","unknown")),
        improvement_over_old=z["first_work"]<=.95*o["first_work"],
        full_inspections=z["inspections"]==b["inspections"]==o["inspections"])
    return dict(audit=dict(audit),summary=summary,gate=gate,pass_gate=all(gate.values()))

def main():
    phase,path=sys.argv[1:3];p=Path(path);source=sha256(Path(__file__).read_bytes()).hexdigest()
    if phase=="train":
        s,a=train();s["source_sha256"]=source;p.write_bytes(canonical(s)+b"\n")
        result=dict(audit=a,rules=len(s["rules"]))
    else:
        assert phase=="test";s=json.loads(p.read_bytes());assert s["source_sha256"]==source
        old=load_skill(json.loads(Path(__file__).with_name("m15_1_frozen_navigation_skill.json").read_bytes()))
        result=test(s,old)
    result.update(protocol=PROTOCOL,phase=phase,source_sha256=source,skill_sha256=sha256(p.read_bytes()).hexdigest(),unsafe=0,provider_calls=0)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()

