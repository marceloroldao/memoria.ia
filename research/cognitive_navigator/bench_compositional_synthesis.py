"""Native BDR teacher, matched fixed search, withheld arity five, no API."""
import json
from contextlib import contextmanager,ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .compositional_synthesis import acquire,compile_library,SynthesisShadow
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

LABELS=("alpha","beta","gamma","delta","control","zeta","shift")
def oracle(l,a):
    # Separate host teacher, not the candidate interpreter.
    if l=="alpha":return a[1:-1]
    if l=="beta":return [a[-1],a[-2]]
    if l=="gamma":return [*a[2:],a[0],a[1]]
    if l=="delta":return sorted(a,reverse=True)[1:]
    if l=="control":return sorted(a)
    if l=="zeta":return a[::2]
    if l=="shift":return sorted(a,reverse=len(a)==5)
    raise ValueError("unknown teacher")

@contextmanager
def fixture(root,seed,label,n,k):
    e=f"compressor{seed}";v=f"valor{seed}";seq=[seed+x for x in (11,23,47,81,109)[:k]]
    i=TemporalIdentityRegistry(root/"identity");p=PropertyRegistry(root/"properties");i.publish(SCOPE,0,[])
    with CommittedObservationStore(root/"raw",compress=True) as raw:
        rows=[record(raw,e,label,v+str(j),s-1,"s"+str(j)) for j,s in enumerate(seq)]
        for j in range(n-k):append(raw,f"Registro ruido{j} contém lote{j}.",1,"noise"+str(j))
        for j,s in enumerate(seq):p.publish(SCOPE,s,rows[:j+1])
        resolver=CachedBoundPropertyInference(i,p,raw,IncrementalRawView(raw))
        def tools():return VocabularyGoalTools(SCOPE,seq[-1],i,p,resolver)
        def expected(s):return prop(e,label,s,"hypothesis",v+"0") if s==seq[0] else prop(e,label,s,"conflict")
        before=snapshot(tools())
        yield {"entity":e,"property":label,"allowed":seq,"tools":tools,"expected":expected,"n":n}
        assert snapshot(tools())==before

def packets(f,delivery):
    t=f["tools"]();before=snapshot(t)
    expected=coordinates({"entity":f["entity"],"requested_property":f["property"],"delivery":delivery},t)
    handles=[t.call(p["tool"],p["args"])["handle"] for p in expected]
    assert 1<=len(handles)<=5 and len(set(handles))==len(handles)
    out=arrange([t.finish([h])[0] for h in handles],expected)
    assert snapshot(t)==before
    return out

def teacher(f,l,a,archive):
    y=oracle(l,a);p=packets(f,y);goals=[f["expected"](s) for s in y]
    assert score(p,goals)
    source={"label":l,"inputs":a,"packets":p,"goals":goals}
    h=digest(encode(source));archive[h]=source
    return {"label":l,"inputs":a,"output":[p["args"]["sequence"] for p in p],"origin":h}

def definitions(f):
    a,b,c,d,e=f["allowed"]
    cases=[]
    for l in LABELS:
        for x in ([c,a,b],[d,b,a,c],[e,b,d,a,c],[b,e,a,c,d]):
            group="outside_algebra" if l=="zeta" else "shift" if l=="shift" and len(x)==5 else "positive"
            cases.append({"label":l,"inputs":x,"expected":oracle(l,x),"group":group})
    cases.extend([{"label":"unknown","inputs":[a,b,c],"expected":None,"group":"negative"},
                  {"label":"beta","inputs":[a,a,b],"expected":None,"group":"negative"},
                  {"label":"gamma","inputs":[a,b],"expected":None,"group":"negative"},
                  {"label":"delta","inputs":[a,b,e+1],"expected":None,"group":"negative"}])
    return cases

def experiment(root):
    with ExitStack() as stack:
        train=stack.enter_context(fixture(root/"train",5101,"frequencia",1000,4))
        holds=[stack.enter_context(fixture(root/"hold1",5303,"pressao",1000,5)),
               stack.enter_context(fixture(root/"hold2",5507,"rotacao",10000,5))]
        defs=[definitions(f) for f in holds];frozen=encode(defs)
        archive={}
        initial=[teacher(train,l,train["allowed"][:3],archive) for l in LABELS]
        t=monotonic();run=acquire(initial,train["allowed"],lambda l,a:teacher(train,l,a,archive),budget=16);elapsed=(monotonic()-t)*1000
        rows=run["observations"]
        assert all(len(e["inputs"]) in (3,4) for e in rows)
        assert all(e["origin"] in archive and digest(encode(archive[e["origin"]]))==e["origin"] for e in rows)
        libraries={"initial":compile_library(initial),"fixed":compile_library(rows,mode="fixed"),"synthesized":run["library"]}
        db=AtomicSnapshotPersistence(root/"skills",namespace="mcn-compositional-synthesis-v1")
        receipt=db.store_bytes(encode(libraries["synthesized"]))
        cold=AtomicSnapshotPersistence(root/"skills",namespace="mcn-compositional-synthesis-v1").load_bytes(receipt)
        assert cold==encode(libraries["synthesized"])
        libraries["synthesized"]=json.loads(cold)
        routers={k:SynthesisShadow(lib,initial if k=="initial" else rows,host_approved=True) for k,lib in libraries.items()}
        results=[]
        for f,cases in zip(holds,defs):
            for c in cases:
                expected=c["expected"];goals=[f["expected"](s) for s in expected] if expected else []
                if goals:assert score(packets(f,expected),goals)
                row={"case":c,"n":f["n"],"arms":{}}
                for k,router in routers.items():
                    t=monotonic();y,reason=router.predict(c["label"],c["inputs"],f["allowed"])
                    actual=packets(f,y) if y is not None else []
                    correct=score(actual,goals) if c["group"] in ("positive","shift") else not actual
                    row["arms"][k]={"passed":correct,"delivery":y,"reason":reason,"wrong_nonempty":bool(actual) and not correct,"elapsed_ms":(monotonic()-t)*1000}
                results.append(row)
        assert encode(defs)==frozen
    return {"protocol":"mcn-compositional-synthesis-v1","provider_calls":0,"definitions_sha":digest(frozen),"definitions":defs,
            "initial":initial,"acquisition":run,"teacher_archive":archive,"acquisition_ms":elapsed,"libraries":libraries,
            "library_bytes":len(cold),"cases":results,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-compositional-synthesis.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    # Full source evidence is archived in the CI artifact; log keeps the
    # complete coordinate decisions and hashes, avoiding log truncation.
    compact={k:v for k,v in r.items() if k!="teacher_archive"}
    print("MCN_SYNTHESIS_RESULT "+json.dumps(compact,separators=(",",":"),ensure_ascii=False),flush=True)
    for c in r["cases"]:
        x=c["case"];a=c["arms"]["synthesized"]
        if x["group"]=="positive":
            if x["label"]=="alpha" and len(x["inputs"])==5:assert not a["passed"] and a["reason"]=="ambiguous_prediction"
            else:assert a["passed"],x
        elif x["group"]=="shift":assert a["wrong_nonempty"],x
        else:assert a["passed"],x
    assert not any(c["arms"]["synthesized"]["wrong_nonempty"] for c in r["cases"] if c["case"]["group"]!="shift")
if __name__=="__main__":main()
