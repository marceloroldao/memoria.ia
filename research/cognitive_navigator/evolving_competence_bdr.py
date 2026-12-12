"""Native BDR replay gate for M6.5 residual competence archives."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from .evolving_competence import MODES,fixture,admit,evaluate
from .incremental_learning import open_db,batch,seal,unseal,digest,ZERO

def load(db):
    n,chain,base,stored=unseal(db.get('head'))
    archive=[]; previous=ZERO
    for j in range(n):
        link,fit,challenge,status=unseal(db.get(f'e:{j}'))
        if link!=previous: raise ValueError('broken chain')
        if admit(archive,fit,challenge)!=status: raise ValueError('admission mismatch')
        previous=digest([link,fit,challenge,status])
    if previous!=chain or archive!=stored: raise ValueError('archive mismatch')
    return n,chain,tuple(base),archive

def run():
    reopen=0; predictions=0
    with TemporaryDirectory() as tmp:
        for mode in MODES:
            for seed in range(4):
                path=Path(tmp)/f'{mode}-{seed}'; archive=[]; chain=ZERO
                db=open_db(path,True)
                for j,(base,delta,pool,hold) in enumerate(fixture(mode,seed)):
                    expected=evaluate(base,delta,pool,hold,archive,8,True)
                    if j:
                        n,h,b,a=load(db)
                        assert (n,h,b,a)==(j,chain,base,archive)
                        assert evaluate(b,delta,pool,hold,a,8,True)==expected
                        predictions+=len(hold)
                    rows=[(i,(delta>>i)&1) for i in pool]
                    status=admit(archive,rows[:24],rows[24:])
                    event=[chain,rows[:24],rows[24:],status]; chain=digest(event)
                    batch(db,[(f'e:{j}',seal(event)),('head',seal([j+1,chain,base,archive]))])
                    db.close(); db=open_db(path,True); reopen+=1
                    assert load(db)==(j+1,chain,base,archive)
                db.close()
    return dict(backend='bdr',episodes=28,reopens=reopen,replayed_predictions=predictions,integrity=True,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
