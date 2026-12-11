"""Isolated synthetic reliability learning, with trusted calibration references."""
from hashlib import sha256
from itertools import permutations
from math import log, exp
from random import Random
import json

RATES=(.05,.2,.45,.8) # teacher only; last sensor is anticorrelated
BUDGET=3
THRESHOLD=.9

def learn(samples,n=4):
    """Beta(1,1) smoothing; mismatch counts against trusted reference."""
    errors=[0]*n; counts=[0]*n
    for y, readings in samples:
        if type(y) is not int or y not in (0,1) or len(readings)!=n: raise ValueError('invalid sample')
        for s,v in enumerate(readings):
            if v is None: continue
            if type(v) is not int or v not in (0,1): raise ValueError('invalid reading')
            counts[s]+=1; errors[s]+=v!=y
    return tuple((e+1)/(n+2) for e,n in zip(errors,counts))

def evidence(readings, rates, order, budget=BUDGET):
    odds=0.; trace=[]
    for s in order[:budget]:
        v=readings[s]; trace.append(s)
        if v is None: continue
        r=rates[s]
        odds+=(2*v-1)*log((1-r)/r)
    return 1/(1+exp(-odds)), trace

def ranked(rates):
    return sorted(range(len(rates)),key=lambda s:(-abs(log((1-rates[s])/rates[s])),s))

def run():
    arms=('naive_fixed','learned_fixed','learned_ranked','oracle_ranked')
    totals={a:dict(correct=0,wrong=0,abstain=0,forced_wrong=0,reads=0,brier=0.) for a in arms}
    errors=[]; selected=[]
    for ep, rates in enumerate(permutations(RATES)):
        for seed in range(8):
            rng=Random(20261211+1000*ep+seed)
            def sample():
                y=rng.randrange(2)
                return y,tuple(None if rng.random()<.1 else y^int(rng.random()<r) for r in rates)
            calibration=[sample() for _ in range(64)]
            estimated=learn(calibration)
            errors.extend(abs(x-y) for x,y in zip(estimated,rates))
            selected.append(ranked(estimated)[0]==ranked(rates)[0])
            policies={'naive_fixed':((.2,)*4,list(range(4))), 'learned_fixed':(estimated,list(range(4))),
                      'learned_ranked':(estimated,ranked(estimated)), 'oracle_ranked':(rates,ranked(rates))}
            for _ in range(128):
                y, readings=sample()
                for a,(rs,order) in policies.items():
                    p,trace=evidence(readings,rs,order)
                    t=totals[a]; t['reads']+=len(trace); t['brier']+=(p-y)**2
                    pred=int(p>=.5); t['forced_wrong']+=pred!=y
                    t['abstain' if max(p,1-p)<THRESHOLD else 'correct' if pred==y else 'wrong']+=1
    n=24*8*128
    for t in totals.values():
        assert t['correct']+t['wrong']+t['abstain']==n and t['reads']==n*BUDGET
        t['brier']=round(t['brier']/n,6)
    assert learn([])==(.5,)*4
    assert evidence((None,)*4,(.1,)*4,range(4))[0]==.5
    assert evidence((1,0,0,0),(.8,.5,.5,.5),range(4))[0]<.5
    assert totals['learned_ranked']['forced_wrong']<totals['naive_fixed']['forced_wrong']
    return dict(episodes=192,tests_per_arm=n,calibration_per_episode=64,budget=BUDGET,threshold=THRESHOLD,
                mean_absolute_rate_error=round(sum(errors)/len(errors),6),best_sensor_ranked_first=sum(selected),totals=totals,provider_calls=0)

if __name__=='__main__':
    r=run(); raw=json.dumps(r,sort_keys=True,separators=(',',':')).encode()
    print(json.dumps(r,indent=2)); print('sha256',sha256(raw).hexdigest())
