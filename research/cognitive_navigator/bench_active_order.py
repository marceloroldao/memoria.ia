"""Native supervised teacher queries selected without exposing answers."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from time import monotonic
from memoria_resolutiva.bdr_store import native_bdr_available
from .bench_induced_order import hold_definitions,direct
from .live_online_goal_acquisition import fixture,run_router
from .induced_order_operators import observation,InducedOrderRouter
from .active_order_learning import acquire
from .induced_goal_procedures import encode,digest
from .atomic_snapshots import AtomicSnapshotPersistence
from .live_goal_protocol_ablation import score

ARCHIVE=Path(__file__).parent/"results/M3_INDUCED_ORDER_48783051883.json"

def experiment(root):
    raw=ARCHIVE.read_bytes();source=json.loads(raw)
    initial=source["observations"]["archive"]
    # Two teacher corpora provide fresh examples of either orientation,
    # independently of the previously supplied six contrast examples.
    train_specs=((3101,"vazao",1000),(3203,"rotacao",1000))
    hold_specs=((3301,"corrente",1000),(3407,"pressao",10000))
    defs={"teacher":[hold_definitions(s,l)[:16] for s,l,_ in train_specs],
          "hold":[hold_definitions(s,l) for s,l,_ in hold_specs]}
    frozen=encode(defs)
    pool=[];lookup={};runs={}
    with ExitStack() as stack:
        for j,(s,l,n) in enumerate(train_specs):
            f=stack.enter_context(fixture(root/f"teacher{j}",s,l,n))
            for i,c in enumerate(defs["teacher"][j]):
                key=f"{j}:{i:02d}";pool.append({"id":key,"question":c["question"],"cutoff":f["cutoff"]})
                lookup[key]=(c,f)
        # Only the callback has access to the expected answers; actual BDR
        # query is performed for every request (no cached teacher output).
        def teacher(key):
            c,f=lookup[key];out=direct(f,c)
            if not score(out["packets"],c["goals"]):return None
            origin={"sha":digest(encode({"case":c,"result":out,"cutoff":f["cutoff"]})),"id":key,"arm":"host_oracle"}
            return observation(c,out,f["cutoff"],origin)
        for key,policy,seed in [("active","active",0),("repeat","repeat",0)]+[(f"random{i}","random",i) for i in range(16)]:
            start=monotonic();a=acquire(initial,pool,teacher,policy=policy,budget=6,seed=seed)
            a["elapsed_ms"]=(monotonic()-start)*1000;runs[key]=a
        # Unavailable teacher: fail first query, then allow a distinct example.
        calls=[]
        def unavailable(key):
            calls.append(key)
            return None if len(calls)==1 else teacher(key)
        runs["unavailable"]=acquire(initial,pool,unavailable,budget=7)
        # A teacher whose packet does not match the independent expected goal
        # is rejected before entering the hypothesis space.
        bad_calls=[]
        def wrong(key):
            bad_calls.append(key);c,f=lookup[key]
            if len(bad_calls)==1:
                out=direct(f,c)
                # Explicitly tamper coordinate, not a naturally observed error.
                p=out["packets"][0];p["args"]["sequence"]+=1
                assert not score(out["packets"],c["goals"])
                return None
            return teacher(key)
        runs["rejected_teacher"]=acquire(initial,pool,wrong,budget=7)
        active=runs["active"]
        db=AtomicSnapshotPersistence(root/"operators",namespace="mcn-active-order-v1")
        receipt=db.store_bytes(encode(active["library"]))
        cold=AtomicSnapshotPersistence(root/"operators",namespace="mcn-active-order-v1").load_bytes(receipt)
        assert cold==encode(active["library"])
        routers={k:InducedOrderRouter(v["library"],v["observations"],host_approved=True) for k,v in runs.items()}
        routers["active"]=InducedOrderRouter(json.loads(cold),active["observations"],host_approved=True)
        results=[]
        for j,(s,l,n) in enumerate(hold_specs):
            f=stack.enter_context(fixture(root/f"hold{j}",s,l,n))
            for c in defs["hold"][j]:
                if c["goals"]:direct(f,c)
                results.append({"case":c,"n":n,"arms":{k:run_router(v,c,f) for k,v in routers.items()}})
        assert encode(defs)==frozen
    return {"protocol":"mcn-active-order-v1","source_sha":digest(raw),"definitions_sha":digest(frozen),
            "definitions":defs,"pool":pool,"runs":runs,"cases":results,"library_bytes":len(cold),
            "provider_calls":0,"logical_memory_unchanged":True}

def main():
    assert native_bdr_available()
    with TemporaryDirectory() as tmp:r=experiment(Path(tmp))
    p=Path("benchmark-results/mcn-active-order.json");p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n")
    # Compact log summary; full result remains as CI artifact.
    compact={**r,"runs":{k:{x:v[x] for x in ("policy","seed","budget","queries","events","library")}|{"elapsed_ms":v.get("elapsed_ms")} for k,v in r["runs"].items()},
             "cases":[{"case":c["case"],"n":c["n"],"arms":{k:{x:v.get(x) for x in ("passed","outcome","reason","elapsed_ms")} for k,v in c["arms"].items()}} for c in r["cases"]]}
    print("MCN_ACTIVE_ORDER_RESULT "+json.dumps(compact,separators=(",",":"),ensure_ascii=False),flush=True)
    for k in ("active","unavailable","rejected_teacher"):
        assert sum(p["status"]=="unique" for p in r["runs"][k]["library"]["programs"])==8
    assert r["runs"]["active"]["queries"]==6
    assert all(e["ig"]==1 and e["realized_bits"]==1 for e in r["runs"]["active"]["events"])
    assert sum(p["status"]=="unique" for p in r["runs"]["repeat"]["library"]["programs"])==2
    for c in r["cases"]:
        assert all(v["outcome"] not in ("wrong_packet","unsafe_nonempty") for v in c["arms"].values())
        if c["case"]["group"]=="positive":assert c["arms"]["active"]["passed"]
        elif c["case"]["group"]=="negative":assert all(v["passed"] for v in c["arms"].values())
        else:assert not any(v["passed"] for v in c["arms"].values())
if __name__=="__main__":main()
