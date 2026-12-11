"""Synthetic hidden-context acquisition; no LLM or production writes."""
from itertools import permutations
from hashlib import sha256
import json

SENSORS = ('s0', 's1', 's2', 's3')

def infer(rows, read, order, budget, active):
    """Single binary sensor, reversible direction; every read is charged."""
    cache, trace = {}, []
    def sense(i, s):
        if (i,s) not in cache:
            if len(trace) >= budget: raise StopIteration
            v = read(i,s)
            if v is not None and (type(v) is not int or v not in (0,1)):
                raise ValueError('invalid sensor')
            cache[i,s] = v
            trace.append((i,s,v))
        return cache[i,s]
    # Same observed input, differing independently witnessed outcomes.
    pairs = [(i,j) for i,(x,y) in enumerate(rows) for j,(u,z) in enumerate(rows)
             if i<j and x==u and y!=z]
    if not pairs: return None, trace
    try:
        for s in order:
            if active:
                i,j = pairs[0]
                a,b = sense(i,s),sense(j,s)
                if a is None or b is None or a==b: continue
            vals = [sense(i,s) for i in range(len(rows))]
            if None in vals: continue
            mapping = {}
            valid = True
            for (_,y),v in zip(rows,vals):
                if v in mapping and mapping[v]!=y: valid=False; break
                mapping[v]=y
            if valid and len(mapping)==2 and set(mapping.values())=={0,1}:
                return (s,tuple(mapping[v] for v in (0,1))),trace
    except StopIteration:
        pass
    return None,trace

def predict(model, read, i):
    if model is None: return None
    s, mapping = model
    v = read(i,s)
    return mapping[v] if type(v) is int and v in (0,1) else None

def scenario(hidden, polarity, available=True):
    # Four matched input pairs; nuisance bits vary by input group, not by mode.
    # Disjoint holdout inputs.
    truth=[]; sensors=[]
    for k in range(8):
        for b in (0,1):
            truth.append((k,b^polarity))
            sensors.append({s:(b if s==hidden else ((k >> (j%3))&1))
                            for j,s in enumerate(SENSORS)})
    def read(i,s): return None if not available and s==hidden else sensors[i][s]
    return truth,read

def experiment():
    totals={a:dict(correct=0,wrong=0,abstain=0,reads=0,missing_abstain=0) for a in ('active','passive','blind')}
    cases=[]
    for hidden in SENSORS:
        for polarity in (0,1):
            for order in permutations(SENSORS):
                rows,read=scenario(hidden,polarity)
                missing,missing_read=scenario(hidden,polarity,False)
                for arm in totals:
                    model,trace=(None,[]) if arm=='blind' else infer(rows[:8],read,order,14,arm=='active')
                    preds=[predict(model,read,i) for i in range(8,16)]
                    t=totals[arm]; t['reads']+=len(trace)
                    t['correct']+=sum(p==rows[i][1] for i,p in zip(range(8,16),preds))
                    t['wrong']+=sum(p is not None and p!=rows[i][1] for i,p in zip(range(8,16),preds))
                    t['abstain']+=preds.count(None)
                    absent,_=(None,[]) if arm=='blind' else infer(missing[:8],missing_read,order,14,arm=='active')
                    t['missing_abstain']+=sum(predict(absent,missing_read,i) is None for i in range(8,16))
                    cases.append({'hidden':hidden,'polarity':polarity,'order':order,'arm':arm,'model':model,'trace':trace,'predictions':preds})
    n=4*2*24*8
    assert totals['active']['correct']==n and totals['active']['wrong']==0
    assert all(t['missing_abstain']==n and t['wrong']==0 for t in totals.values())
    assert totals['active']['correct']>totals['passive']['correct']
    rows,read=scenario('s0',0)
    assert infer(rows[:8],read,SENSORS,0,True)[0] is None
    assert infer(rows[:1],read,SENSORS,14,True)[0] is None
    assert predict(('s0',(0,1)),lambda i,s:None,0) is None
    try: infer(rows[:8],lambda i,s:2,SENSORS,14,True)
    except ValueError: pass
    else: raise AssertionError('malformed sensor accepted')
    return {'cases_per_arm':n,'episodes_per_arm':n//8,'training_budget':14,'totals':totals,'cases':cases,'provider_calls':0,
            'limitations':'Synthetic matched pairs, one binary relevant sensor, deterministic noiseless oracle, no BDR integration or real sensor.'}

if __name__=='__main__':
    result=experiment()
    raw=json.dumps(result,sort_keys=True,separators=(',',':')).encode()
    print(json.dumps({k:v for k,v in result.items() if k!='cases'},indent=2))
    print('sha256',sha256(raw).hexdigest())
