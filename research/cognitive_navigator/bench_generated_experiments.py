"""Native BDR teacher and independent holdout, no paid API calls."""
import json
from contextlib import contextmanager,ExitStack
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .generated_experiments import learn,compile_space,resolve
from .induced_goal_procedures import encode,digest
from .atomic_snapshots import AtomicSnapshotPersistence
from .committed_observations import CommittedObservationStore
from .bench_property_witnesses import append,record
from .identity_r7 import TemporalIdentityRegistry
from .property_r8 import PropertyRegistry
from .incremental_raw_view import IncrementalRawView
from .temporal_raw_view import CachedBoundPropertyInference
from .goal_protocol_v2 import VocabularyGoalTools
from .goal_order_contract import snapshot,coordinates,arrange
from .live_goal_protocol_ablation import prop,score
from .scale_m2 import SCOPE

# Opaque labels for the learner; independently defined teacher functions.
LABELS=("alfa","bravo","charlie","delta","eco","foxtrot")
def oracle(label,a):
    if label=="alfa":return list(reversed(a))
    if label=="bravo":return sorted(a)
    if label=="charlie":return list(a[:2])
    if label=="delta":return sorted(a)[1:]
    if label=="eco":return [a[-1],*a[:-1]]
    if label=="foxtrot":return [max(a)]
    raise ValueError("unknown teacher")

@contextmanager
def fixture(root,seed,label,n):
    e=f"bomba{seed}";v=f"valor{seed}";seq=[seed+11,seed+25,seed+47,seed+81]
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"properties");i.publish(SCOPE,0,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        rows=[record(raw,e,label,v+str(j),s-1,"s"+str(j)) for j,s in enumerate(seq)]
        for j in range(n-4):append(raw,f"Registro item{j} contém lote{j}.",1,f"noise{j}")
        for j,s in enumerate(seq):p.publish(SCOPE,s,rows[:j+1])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools():return VocabularyGoalTools(SCOPE,seq[-1],i,p,resolver)
        def expected(s):return prop(e,label,s,"hypothesis",v+"0") if s==seq[0] else prop(e,label,s,"conflict")
        before=snapshot(tools())
        yield {"entity":e,"property":label,"allowed":seq,"tools":tools,"expected":expected,"n":n}
        assert snapshot(tools())==before

def packets(f,delivery):
    t=f["tools"]();before=snapshot(t)
    c={"entity":f["entity"],"requested_property":f["property"],"delivery":delivery}
    expected=coordinates(c,t)
    # Original GoalTools.finish has a two-packet limit. This new isolated
    # experiment selects <=4 individually issued trusted handles, no core change.
    handles=[t.call(p["tool"],p["args"])["handle"] for p in expected]
    assert 1<=len(handles)<=4 and len(set(handles))==len(handles)
    out=arrange([t.finish([h])[0] for h in handles],expected)
    assert snapshot(t)==before
    return out

def teacher(f,label,a):
    delivery=oracle(label,a)
    result=packets(f,delivery)
    goals=[f["expected"](s) for s in delivery]
    assert score(result,goals)
    return {"label":label,"inputs":a,"output":[p["args"]["sequence"] for p in result],
            "origin":digest(encode({"label":label,"inputs":a,"packets":result,"goals":goals}))}

def definitions(f):
    a,b,c,d=f["allowed"]
    # New numerical bindings, distinct input permutations, both arities.
    # Also two unsupported inputs and an unknown operator.
    return [{"label":l,"inputs":list(x),"expected":oracle(l,x),"group":"positive"} for l in LABELS for x in
            ((c,a,b),(b,c,a),(d,b,a,c),(b,a,d,c))]+[
        {"label":"unknown","inputs":[a,b,c],"expected":None,"group":"negative"},
        {"label":"alfa","inputs":[a,a,b],"expected":None,"group":"negative"},
        {"label":"bravo","inputs":[a,b],"expected":None,"group":"negative"},
        {"label":"charlie","inputs":[a,b,d+1],"expected":None,"group":"negative"}]

def experiment(root):
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",4101,"frequencia",1000))
        hold=[stack.enter_context(fixture(root/"hold1",4301,"vazao",1000)),stack.enter_context(fixture(root/"hold2",4507,"potencia",10000))]
        defs=[definitions(f) for f in hold];frozen=encode(defs)
        initial=[teacher(train,l,train["allowed"][:3]) for l in LABELS]
        runs={}
        for k,policy,arities,seed in [("three_only","active",(3,),0),("active","active",(3,4),0),("cost_aware","cost_aware",(3,4),0)]+[(f"random{i}","random",(3,4),i) for i in range(12)]:
            start=monotonic()
            runs[k]=learn(initial,train["allowed"],lambda l,a:teacher(train,l,a),policy=policy,arities=arities,budget=12,seed=seed)
            runs[k]["elapsed_ms"]=(monotonic()-start)*1000
        active=runs["active"]
        db=AtomicSnapshotPersistence(root/"skills",namespace="mcn-generated-experiments-v1")
        receipt=db.store_bytes(encode(active["library"]))
        cold=AtomicSnapshotPersistence(root/"skills",namespace="mcn-generated-experiments-v1").load_bytes(receipt)
        assert cold==encode(active["library"])
        active["library"]=json.loads(cold)
        results=[]
        for f,cases in zip(hold,defs):
            for c in cases:
                row={"case":c,"n":f["n"],"arms":{}}
                expected=c["expected"]
                if expected is not None:assert score(packets(f,expected),[f["expected"](s) for s in expected])
                for k,r in runs.items():
                    t=monotonic()
                    delivery=resolve(r["library"],r["observations"],c["label"],c["inputs"]) if set(c["inputs"])<=set(f["allowed"]) else None
                    actual=packets(f,delivery) if delivery is not None else []
                    ok=(not actual) if expected is None else score(actual,[f["expected"](s) for s in expected])
                    row["arms"][k]={"passed":ok,"delivery":delivery,"wrong_nonempty":bool(actual) and not ok,"elapsed_ms":(monotonic()-t)*1000}
                results.append(row)
        assert encode(defs)==frozen
        # A genuinely independently scored teacher outside the language:
        # ascending inputs with a middle/last transposition unavailable in DSL.
        a=train["allowed"][:3];delivery=[a[0],a[2],a[1]]
        out=packets(train,delivery);assert score(out,[train["expected"](s) for s in delivery])
        outside={"label":"outside_algebra","inputs":a,"output":delivery,"origin":digest(encode(out))}
        bad=compile_space([outside]);assert bad["programs"][0]["status"]=="conflict"
        assert resolve(bad,[outside],"outside_algebra",a) is None
    return {"protocol":"mcn-generated-experiments-v1","provider_calls":0,"initial":initial,"definitions_sha":digest(frozen),
            "runs":runs,"cases":results,"library_bytes":len(cold),"out_of_algebra":outside,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-generated-experiments.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    print("MCN_GENERATED_EXPERIMENTS_RESULT "+json.dumps(r,separators=(",",":"),ensure_ascii=False),flush=True)
    for k in ("active","cost_aware"):assert all(p["status"]=="unique" for p in r["runs"][k]["library"]["programs"])
    assert sum(p["status"]=="unique" for p in r["runs"]["three_only"]["library"]["programs"])==4
    assert all(c["arms"]["active"]["passed"] and c["arms"]["cost_aware"]["passed"] for c in r["cases"])
    assert not any(a["wrong_nonempty"] for c in r["cases"] for a in c["arms"].values())
if __name__=="__main__":main()
