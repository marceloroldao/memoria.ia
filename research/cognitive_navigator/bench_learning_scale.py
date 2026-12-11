"""M4.2 native BDR scale benchmark; group durability, single writer, fresh database."""
from hashlib import sha256
from math import ceil
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import argparse
import json
import resource
import subprocess
import sys
from .incremental_learning import Journal, K, ZERO, batch, digest, enc, open_db, restore, seal, state, step, unseal
from .regime_admission import Navigator, estimate

def genesis(h):
    return Navigator([estimate(b) for b in h], h[1], True)

class GroupJournal(Journal):
    def __init__(self,db,historical=None):
        if historical is not None:
            if db.get('head') is not None or db.size!=0 or db.last_sequence!=0:
                raise ValueError('database not empty')
            n=genesis(historical)
            batch(db,[('genesis-evidence',seal(historical)),('cp:0',seal([0,ZERO,-1,state(n)])),
                      ('head',seal([0,0,ZERO,-1]))])
        super().__init__(db)

    def append_group(self,events):
        if not 1<=len(events)<=K: raise ValueError('invalid group size')
        end,cut,h,last=self.head
        n=restore(json.loads(enc(state(self.n))))
        items=[]
        for e in events:
            if e[0]<=last: raise ValueError('duplicate or old event')
            step(n,e); end+=1; last=e[0]
            items.append((f'e:{end}',seal([h,e])))
            h=digest([h,e])
            if end%K==0:
                cut=end; items.append((f'cp:{end}',seal([end,h,last,state(n)])))
        head=[end,cut,h,last]
        items.append(('head',seal(head)))
        batch(self.db,items)
        self.n=n; self.head=head

    def audit(self):
        h=unseal(self.db.get('genesis-evidence'))
        if len(h)!=2 or any(len(b)!=96 for b in h): raise ValueError('invalid genesis')
        if enc(state(genesis(h)))!=enc(unseal(self.db.get('cp:0'))[3]):
            raise ValueError('genesis evidence mismatch')
        super().audit()

def source(seed):
    rng=Random(seed)
    a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]; c=a[2:]+a[:2]
    def sample(r):
        y=rng.randrange(2)
        return [y,[None if rng.random()<.1 else y^int(rng.random()<p) for p in r]]
    historical=[[sample(r) for _ in range(96)] for r in (a,b)]
    def events(n):
        for t in range(n):
            yield [t,*sample((a,b,c)[(t//1000)%3])]
    return historical,events

def disk(root):
    files=[p.stat() for p in root.rglob('*') if p.is_file()]
    return {'logical_bytes':sum(s.st_size for s in files),'allocated_bytes':sum(s.st_blocks*512 for s in files),'files':len(files)}

def state_hash(j): return sha256(enc(state(j.n))).hexdigest()
def peak_rss(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 # Linux only

def worker(root,n,expected,chain):
    start=perf_counter(); db=open_db(root,True); opened=perf_counter()
    try:
        j=GroupJournal(db); recovered=perf_counter()
        assert j.head[0]==n and j.head[2]==chain and state_hash(j)==expected
        assert j.replayed==n%K
        a=perf_counter(); j.audit(); elapsed=perf_counter()-a
        return {'open_seconds':opened-start,'replay_seconds':recovered-opened,
                'recovery_seconds':recovered-start,'replayed':j.replayed,
                'audit_seconds':elapsed,'peak_rss_bytes':peak_rss(),'integrity':True}
    finally: db.close()

def run(root,n,group):
    if not 1<=group<=K or n<1: raise ValueError('invalid size')
    h,events=source(20261211); db=open_db(root,True)
    try:
        j=GroupJournal(db,h); lat=[]; chunk=[]; start=perf_counter()
        for e in events(n):
            chunk.append(e)
            if len(chunk)==group:
                t=perf_counter(); j.append_group(chunk); lat.append(perf_counter()-t); chunk=[]
        if chunk:
            t=perf_counter(); j.append_group(chunk); lat.append(perf_counter()-t)
        duration=perf_counter()-start
        assert len(lat)==ceil(n/group) and j.head[0]==n
        expected=state_hash(j); chain=j.head[2]
    finally:
        t=perf_counter(); db.close(); close_seconds=perf_counter()-t
    sorted_lat=sorted(lat)
    def percentile(p): return sorted_lat[max(0,ceil(p*len(lat))-1)]
    out={'backend':'bdr','events':n,'group_size':group,'durable_batches':len(lat),
         'checkpoint_interval':K,'write_seconds':duration,'close_seconds':close_seconds,
         'events_per_second':n/duration,'batch_latency_p50_seconds':percentile(.5),
         'batch_latency_p95_seconds':percentile(.95),'batch_latency_p99_seconds':percentile(.99),
         'writer_peak_rss_bytes':peak_rss(),'disk_after_close':disk(root),
         'state_sha256':expected,'chain_sha256':chain,'provider_calls':0}
    # Fresh process: no inherited Python state. OS page cache not explicitly dropped.
    proc=subprocess.run([sys.executable,'-m',__spec__.name,'--worker',str(root),str(n),expected,chain],
                        check=True,capture_output=True,text=True)
    out['cold_process']=json.loads(proc.stdout)
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--events',type=int,default=10000); p.add_argument('--group',type=int,default=64)
    p.add_argument('--worker',nargs=4)
    args=p.parse_args()
    if args.worker:
        root,n,expected,chain=args.worker
        result=worker(Path(root),int(n),expected,chain)
    else:
        with TemporaryDirectory() as tmp: result=run(Path(tmp)/'bdr',args.events,args.group)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
