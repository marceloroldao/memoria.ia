"""Bounded Boolean context induction with independent challenge and abstention."""
from itertools import combinations, product
from hashlib import sha256
import json

SENSORS = tuple(range(5))

def essential(table):
    return all(any(table[i] != table[i ^ bit] for i in range(4)) for bit in (1, 2))

def grammar():
    yield from (((), (v,)) for v in (0, 1))
    for s in reversed(SENSORS):
        yield from (((s,), t) for t in ((0, 1), (1, 0)))
    for pair in combinations(SENSORS, 2):
        for t in product((0, 1), repeat=4):
            if essential(t): yield pair, t

def possible(h, values):
    ss, table = h
    return {table[sum(b << (len(ss)-1-j) for j,b in enumerate(bits))]
            for bits in product(*( (0,1) if values[s] is None else (values[s],) for s in ss))}

def fit(rows, hypotheses=None):
    return tuple(h for h in (grammar() if hypotheses is None else hypotheses)
                 if all(y in possible(h,x) for x,y in rows))

def predict(hs, x):
    if len(x)!=5 or any(v is not None and (type(v) is not int or v not in (0,1)) for v in x):
        raise ValueError('invalid sensor vector')
    ys = set().union(*(possible(h,x) for h in hs))
    return next(iter(ys)) if len(ys)==1 else None

def fixture(pair, table, phase):
    rows=[]
    for x in product((0,1), repeat=4):
        y=table[2*x[pair[0]]+x[pair[1]]]
        decoy=y if phase=='train' else 1-y if phase=='challenge' else y ^ (sum(x)%2)
        rows.append((x+(decoy,),y))
    return rows

def run():
    totals={k:dict(correct=0,wrong=0,abstain=0) for k in ('first_fit','train_consensus','challenged','missing_one','missing_both')}
    episodes=[]
    def record(k,p,y):
        totals[k]['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    for pair in combinations(range(4),2):
        for table in product((0,1),repeat=4):
            if not essential(table): continue
            train=fixture(pair,table,'train'); challenge=fixture(pair,table,'challenge'); hold=fixture(pair,table,'hold')
            hs=fit(train); admitted=fit(challenge,hs)
            assert len(hs)>1 and admitted==((pair,table),)
            for x,y in hold:
                record('first_fit',predict(hs[:1],x),y)
                record('train_consensus',predict(hs,x),y)
                record('challenged',predict(admitted,x),y)
                a=list(x); a[pair[0]]=None
                record('missing_one',predict(admitted,a),y)
                a[pair[1]]=None
                record('missing_both',predict(admitted,a),y)
            episodes.append({'pair':pair,'table':table,'training_candidates':len(hs),'admitted':admitted})
    assert totals['challenged']==dict(correct=960,wrong=0,abstain=0)
    assert totals['missing_both']==dict(correct=0,wrong=0,abstain=960)
    assert totals['missing_one']['wrong']==0
    x=(0,0,0,0,0)
    assert fit([(x,0),(x,1)])==()
    assert predict((),x) is None
    try: predict(tuple(grammar()),(0,0,0,0,2))
    except ValueError: pass
    else: raise AssertionError('malformed value')
    return {'episodes':episodes,'totals':totals,'provider_calls':0,'grammar_size':len(tuple(grammar()))}

if __name__=='__main__':
    r=run(); raw=json.dumps(r,sort_keys=True,separators=(',',':')).encode()
    print(json.dumps({k:v for k,v in r.items() if k!='episodes'},indent=2))
    print('sha256',sha256(raw).hexdigest())
