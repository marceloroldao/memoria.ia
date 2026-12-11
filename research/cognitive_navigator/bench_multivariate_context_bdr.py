"""Native cold reconstruction of synthetic context evidence; no production writes."""
from itertools import combinations, product
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha256
import json
from .multivariate_context import essential, fixture, fit, predict
from .atomic_snapshots import AtomicSnapshotPersistence
from memoria_resolutiva.bdr_store import native_bdr_available

def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':')).encode()

def reconstruct(record):
    train, challenge = record['train'],record['challenge']
    for rows in (train,challenge):
        if len(rows)!=16 or any(len(x)!=5 or any(type(v) is not int or v not in (0,1) for v in x)
                                or type(y) is not int or y not in (0,1) for x,y in rows):
            raise ValueError('malformed evidence')
    if set(tuple(x) for x,y in train)&set(tuple(x) for x,y in challenge):
        raise ValueError('challenge overlaps training')
    h=fit(challenge,fit(train))
    if len(h)!=1 or encode(h)!=encode(record['admitted']):
        raise ValueError('admission mismatch')
    return h

def main():
    assert native_bdr_available()
    archive=[]
    for pair in combinations(range(4),2):
        for table in product((0,1),repeat=4):
            if not essential(table): continue
            train=fixture(pair,table,'train')
            challenge=fixture(pair,table,'challenge')
            admitted=fit(challenge,fit(train))
            archive.append({'train':train,'challenge':challenge,'admitted':admitted})
    raw=encode(archive)
    with TemporaryDirectory() as tmp:
        root=Path(tmp)/'snapshots'
        db=AtomicSnapshotPersistence(root,namespace='mcn-multivariate-context-v1')
        receipt=db.store_bytes(raw)
        del db
        reopened=AtomicSnapshotPersistence(root,namespace='mcn-multivariate-context-v1')
        cold=reopened.load_bytes(receipt)
        assert raw==cold
        correct=0
        for record in json.loads(cold):
            h=reconstruct(record)
            pair,table=h[0]
            for x,y in fixture(pair,table,'hold'):
                # Holdout is generated from admitted rule here solely for
                # round-trip consistency. Independent accuracy is scored by run().
                assert predict(h,x)==y
                correct+=1
        bad=json.loads(cold)[0]; bad['admitted']=[]
        try: reconstruct(bad)
        except ValueError: pass
        else: raise AssertionError('tampered admission accepted')
        assert correct==960
        print(json.dumps({'roundtrip_predictions':correct,'records':len(archive),
                          'canonical_bytes':len(raw),'sha256':sha256(raw).hexdigest(),
                          'native_bdr':True,'provider_calls':0}))
if __name__=='__main__': main()
