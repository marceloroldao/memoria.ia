"""Native BDR persistence gate for the natural-context materialized-state pilot."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from hashlib import sha256
from .natural_context import fixture,parse,read
from .incremental_learning import open_db,batch,seal,unseal
import json

def run(n):
    bases,docs,queries=fixture(n); states={}
    start=perf_counter()
    with TemporaryDirectory() as tmp:
        root=Path(tmp)/'bdr'; db=open_db(root,True)
        for offset in range(0,n,256):
            items=[]; changed=set()
            for j,text in enumerate(docs[offset:offset+256],offset):
                m,e,i,y=parse(text); key=(m,e); seen,flips=states.get(key,(0,0)); bit=1<<i
                states[key]=(seen|bit,(flips&~bit)|((y^bases[m][i])<<i))
                changed.add(key); items.append((f'raw:{j}',text.encode('utf-8')))
            items.extend((f's:{m}:{e}',seal(states[m,e])) for m,e in sorted(changed))
            items.extend([('head',seal(offset+len(docs[offset:offset+256])))])
            if offset==0: items.extend((f'base:{m}',seal(v)) for m,v in bases.items())
            batch(db,items)
        db.close(); write_seconds=perf_counter()-start
        disk_bytes=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
        t=perf_counter(); db=open_db(root,True); reopen_seconds=perf_counter()-t
        assert unseal(db.get('head'))==n
        times=[]; stats=dict(correct=0,wrong=0,abstain=0)
        for q,mode,m,i,y,typ in queries:
            t=perf_counter(); s=unseal(db.get(f's:{m}:100')); base=unseal(db.get(f'base:{m}')); p=read(*s,base,i)
            times.append(perf_counter()-t)
            assert p==read(*states[m,100],bases[m],i)
            stats['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
        t=perf_counter(); h=sha256()
        for j,text in enumerate(docs):
            raw=db.get(f'raw:{j}'); assert raw==text.encode('utf-8'); h.update(len(raw).to_bytes(8,'big')); h.update(raw)
        for (m,e),s in states.items(): assert tuple(unseal(db.get(f's:{m}:{e}')))==s
        for m,base in bases.items(): assert tuple(unseal(db.get(f'base:{m}')))==base
        audit_seconds=perf_counter()-t; db.close()
        return dict(records=n,states=len(states),questions=len(queries),stats=stats,write_seconds=write_seconds,reopen_seconds=reopen_seconds,query_median_ms=median(times)*1000,query_p95_ms=sorted(times)[int(.95*len(times))-1]*1000,disk_bytes=disk_bytes,audit_seconds=audit_seconds,raw_sha256=h.hexdigest(),audit=True,equivalent=True,provider_calls=0)
if __name__=='__main__': print(json.dumps([run(n) for n in (3000,30000)],sort_keys=True))
