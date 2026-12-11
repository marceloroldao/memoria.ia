"""Experimental atomic learning journal; single writer, no core changes."""
from collections import deque
from hashlib import sha256
import json, os, sys, subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from random import Random
try:
    from .regime_admission import Navigator, estimate
except ImportError:
    from regime_admission import Navigator, estimate

K=64
ZERO='0'*64

def enc(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def digest(x): return sha256(enc(x)).hexdigest()
def state(n): return {k:list(v) if isinstance(v,deque) else v for k,v in vars(n).items()}
def restore(s):
    n=Navigator(s['archive'][:2],s['recent'],True)
    n.__dict__.update(s); n.recent=deque(s['recent'],maxlen=16)
    return n

def seal(x): return enc([x,digest(x)])
def unseal(raw):
    if raw is None: raise ValueError('missing record')
    x,h=json.loads(raw)
    if digest(x)!=h: raise ValueError('checksum mismatch')
    return x

class FileTest:
    """Atomic replace model only; not a BDR or performance baseline."""
    def __init__(self,p): self.p=Path(p); self.data=json.loads(self.p.read_bytes()) if self.p.exists() else {}
    def get(self,k): return bytes.fromhex(self.data[k]) if k in self.data else None
    def put_many(self,items,sync):
        self.data.update({k:v.hex() for k,v in items}); tmp=self.p.with_suffix('.tmp')
        with tmp.open('wb') as f: f.write(enc(self.data)); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,self.p); fd=os.open(self.p.parent,os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
    def close(self): pass

def open_db(path,native):
    path=Path(path)
    if native:
        from memoria_resolutiva._bdr_native import Database
        path.mkdir(parents=True,exist_ok=True)
        return Database(str(path))
    return FileTest(path)

def batch(db,items):
    seq=db.put_many(items,True)
    if hasattr(db,'durable_sequence') and db.durable_sequence<seq: raise RuntimeError('not durable')

def step(n,e):
    t,y,b=e
    if type(t) is not int or t<0 or type(y) is not int or y not in (0,1) or len(b)!=5 or any(v is not None and (type(v) is not int or v not in (0,1)) for v in b): raise ValueError('invalid event')
    p,ps=n.forecast(b); n.observe(t,y,b,p,ps)

class Journal:
    def __init__(self,db,initial=None):
        self.db=db; self.replayed=0
        raw=db.get('head')
        if raw is None:
            if initial is None: raise ValueError('missing head')
            self.n=initial; self.head=[0,0,ZERO,-1]; batch(db,[('cp:0',seal([0,ZERO,-1,state(initial)])),('head',seal(self.head))])
        else:
            if initial is not None: raise ValueError('already initialized')
            end,cut,h,last=unseal(raw); pos,chain,t,s=unseal(db.get(f'cp:{cut}'))
            if pos!=cut or not 0<=end-cut<K: raise ValueError('bad cursor')
            self.n=restore(s)
            for i in range(cut+1,end+1):
                prev,e=unseal(db.get(f'e:{i}'))
                if prev!=chain or e[0]<=t: raise ValueError('broken chain')
                step(self.n,e); chain=digest([prev,e]); t=e[0]; self.replayed+=1
            if chain!=h or t!=last: raise ValueError('head mismatch')
            self.head=[end,cut,h,last]
    def append(self,e,crash=None):
        end,cut,h,last=self.head
        if e[0]<=last: raise ValueError('duplicate or old event')
        n=restore(json.loads(enc(state(self.n)))); step(n,e); i=end+1; chain=digest([h,e])
        items=[(f'e:{i}',seal([h,e]))]
        if i%K==0: cut=i; items.append((f'cp:{i}',seal([i,chain,e[0],state(n)])))
        head=[i,cut,chain,e[0]]; items.append(('head',seal(head)))
        if crash=='before': os._exit(71)
        batch(self.db,items)
        if crash=='after': os._exit(72)
        self.n=n; self.head=head
    def audit(self):
        pos,h,t,s=unseal(self.db.get('cp:0')); n=restore(s)
        if (pos,h,t)!=(0,ZERO,-1): raise ValueError('bad genesis')
        for i in range(1,self.head[0]+1):
            prev,e=unseal(self.db.get(f'e:{i}'))
            if prev!=h or e[0]<=t: raise ValueError('broken history')
            step(n,e); h=digest([prev,e]); t=e[0]
        if h!=self.head[2] or t!=self.head[3] or enc(state(n))!=enc(state(self.n)): raise ValueError('audit mismatch')

def fixture(seed):
    rng=Random(712+seed); a=[.05,.15,.35,.65,.8]; rng.shuffle(a); b=a[::-1]
    def sample(r):
        y=rng.randrange(2); return [y,[None if rng.random()<.1 else y^int(rng.random()<p) for p in r]]
    h=[[sample(r) for _ in range(96)] for r in (a,b)]
    return Navigator([estimate(x) for x in h],h[1],True),[[t,*sample(a if (t//100)%2 else b)] for t in range(258)]

def run(native=False):
    replays=[]; matches=0; crashes=0
    with TemporaryDirectory() as tmp:
        for seed in range(8):
            path=Path(tmp)/str(seed); n,events=fixture(seed); db=open_db(path,native); j=Journal(db,n)
            for e in events[:255]: j.append(e); step(n,e)
            db.close()
            for mode,idx in [('before',255),('after',255),('before',256),('after',256)]:
                cmd=[sys.executable,'-m',__spec__.name if __spec__ else 'incremental_learning','worker',str(path),json.dumps(events[idx]),mode,str(int(native))]
                assert subprocess.run(cmd).returncode==({'before':71,'after':72}[mode]); crashes+=1
                if mode=='after': step(n,events[idx])
                db=open_db(path,native); j=Journal(db); replays.append(j.replayed)
                assert j.head[0]==idx+(mode=='after') and enc(state(j.n))==enc(state(n)); db.close(); matches+=1
            db=open_db(path,native); j=Journal(db); j.append(events[257]); step(n,events[257]); j.audit()
            assert enc(state(j.n))==enc(state(n)); db.close(); matches+=1
    return dict(backend='bdr' if native else 'file_test_only',episodes=8,crash_processes=crashes,state_matches=matches,max_replayed=max(replays),checkpoint_interval=K,provider_calls=0)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker':
        _,_,path,event,mode,native=sys.argv; db=open_db(path,bool(int(native))); Journal(db).append(json.loads(event),mode)
    else: print(json.dumps(run('--native' in sys.argv),sort_keys=True))
