"""Paired sparse vs dense checkpoint benchmark, independent processes per arm."""
import argparse,json,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from math import ceil
from itertools import product
from .compact_learning import pack_block,unpack_block
from .sparse_learning import SparseJournal, INTERVAL
from .bench_learning_scale import source,disk,peak_rss,state_hash
from .incremental_learning import K,ZERO,open_db

def codec_gate():
    rows=[[i,y,list(bits)] for i,(y,bits) in enumerate(product((0,1),product((0,1,None),repeat=5)))]
    for start in range(0,len(rows),K):
        block=rows[start:start+K]; raw=pack_block(start//K,ZERO,block)
        assert unpack_block(raw,start//K)==(ZERO,block)
        for bad,index in [(raw[:-1],start//K),(raw[:-1]+bytes([raw[-1]^1]),start//K),(raw,start//K+1)]:
            try: unpack_block(bad,index)
            except ValueError: pass
            else: raise AssertionError("invalid block accepted")
    return len(rows)

def partial_gate():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"bdr"; h,stream=source(20261211); rows=list(stream(65))
        db=open_db(path,True); j=SparseJournal(db,h); j.append_group(rows[:7]); db.close()
        db=open_db(path,True); j=SparseJournal(db); assert j.replayed==7
        j.append_group(rows[7:64]); j.append_group(rows[64:]); expected=state_hash(j); db.close()
        db=open_db(path,True); j=SparseJournal(db); assert j.replayed==65 and state_hash(j)==expected; j.audit(); db.close()

def worker(root,n,expected,chain):
    t=perf_counter(); db=open_db(root,True); opened=perf_counter()
    try:
        j=SparseJournal(db); recovered=perf_counter()
        assert j.head[0]==n and j.head[2]==chain and state_hash(j)==expected and j.replayed==n%INTERVAL
        a=perf_counter(); j.audit(); elapsed=perf_counter()-a
        return dict(open_seconds=opened-t,recovery_seconds=recovered-t,replay_seconds=recovered-opened,
                    audit_seconds=elapsed,replayed=j.replayed,peak_rss_bytes=peak_rss(),integrity=True)
    finally: db.close()

def run(root,n):
    h,events=source(20261211); db=open_db(root,True)
    try:
        j=SparseJournal(db,h); lat=[]; chunk=[]; start=perf_counter()
        for e in events(n):
            chunk.append(e)
            if len(chunk)==K:
                t=perf_counter(); j.append_group(chunk); lat.append(perf_counter()-t); chunk=[]
        if chunk:
            t=perf_counter(); j.append_group(chunk); lat.append(perf_counter()-t)
        duration=perf_counter()-start
        assert len(lat)==ceil(n/K) and j.head[0]==n
        expected=state_hash(j); chain=j.head[2]
    finally:
        t=perf_counter(); db.close(); close=perf_counter()-t
    lat.sort()
    def pct(p): return lat[max(0,ceil(p*len(lat))-1)]
    out=dict(backend="bdr",events=n,group_size=K,durable_batches=len(lat),checkpoint_interval=INTERVAL,
             write_seconds=duration,close_seconds=close,events_per_second=n/duration,
             batch_latency_p50_seconds=pct(.5),batch_latency_p95_seconds=pct(.95),batch_latency_p99_seconds=pct(.99),
             writer_peak_rss_bytes=peak_rss(),disk_after_close=disk(root),state_sha256=expected,chain_sha256=chain,provider_calls=0)
    proc=subprocess.run([sys.executable,"-m",__spec__.name,"--worker",str(root),str(n),expected,chain],
                        check=True,capture_output=True,text=True)
    out["cold_process"]=json.loads(proc.stdout)
    return out

def boundary_gate():
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"bdr"; h,stream=source(20261211); rows=list(stream(INTERVAL+1))
        db=open_db(path,True); j=SparseJournal(db,h)
        for i in range(0,INTERVAL-K,K): j.append_group(rows[i:i+K])
        j.append_group(rows[INTERVAL-K:INTERVAL-1]); expected=state_hash(j); db.close()
        db=open_db(path,True); j=SparseJournal(db)
        assert j.replayed==INTERVAL-1 and state_hash(j)==expected
        j.append_group(rows[INTERVAL-1:INTERVAL]); expected=state_hash(j); db.close()
        db=open_db(path,True); j=SparseJournal(db)
        assert j.replayed==0 and state_hash(j)==expected
        j.append_group(rows[INTERVAL:]); expected=state_hash(j); db.close()
        db=open_db(path,True); j=SparseJournal(db)
        assert j.replayed==1 and state_hash(j)==expected
        j.audit(); db.close()

def paired(n):
    checks=codec_gate(); partial_gate(); boundary_gate()
    arms={}
    for key,module,extra in [("reference","research.cognitive_navigator.bench_compact_learning",["--compact-only"]),
                             ("sparse",__spec__.name,["--compact-only"])]:
        p=subprocess.run([sys.executable,"-m",module,"--events",str(n),*extra],check=True,capture_output=True,text=True)
        arms[key]=json.loads(p.stdout)
    a,b=arms.values()
    assert all(a[k]==b[k] for k in ("events","state_sha256","chain_sha256","durable_batches"))
    assert a["cold_process"]["integrity"] and b["cold_process"]["integrity"]
    assert b["cold_process"]["replayed"]==n%INTERVAL
    return dict(arms=arms,codec_cases=checks,partial_resume=True,boundary_resume=True,equivalent=True,
                disk_reduction=1-b["disk_after_close"]["logical_bytes"]/a["disk_after_close"]["logical_bytes"],
                writer_rss_reduction=1-b["writer_peak_rss_bytes"]/a["writer_peak_rss_bytes"],
                reader_rss_reduction=1-b["cold_process"]["peak_rss_bytes"]/a["cold_process"]["peak_rss_bytes"])

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--events",type=int,default=10000)
    p.add_argument("--compact-only",action="store_true"); p.add_argument("--worker",nargs=4)
    a=p.parse_args()
    if a.worker:
        root,n,expected,chain=a.worker; result=worker(Path(root),int(n),expected,chain)
    elif a.compact_only:
        with TemporaryDirectory() as tmp: result=run(Path(tmp)/"bdr",a.events)
    else: result=paired(a.events)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
