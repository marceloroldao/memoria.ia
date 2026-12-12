"""M5.8 prequential witness reliability under unannounced temporal shifts."""
from collections import deque
from math import log
from random import Random
import json

ARMS=('frozen','cumulative','recent16','recent48','adaptive')
MODES=('stationary','shift','return')

def distribution(counts):
    n=sum(counts)+8
    return tuple((v+1)/n for v in counts)

def pattern(rng,regime):
    if regime=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    else:
        shock=rng.random()<.75
        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.08]
    return sum(int(b)<<j for j,b in enumerate(bits))

class Learner:
    def __init__(self,history):
        self.total=[history.count(i) for i in range(8)]
        self.frozen=distribution(self.total)
        self.windows=[deque(history[-k:],maxlen=k) for k in (16,48)]
        self.weights=[.25]*4
    def experts(self):
        return [self.frozen,distribution(self.total)]+[distribution([w.count(i) for i in range(8)]) for w in self.windows]
    def predict(self):
        ex=self.experts()
        return ex+[tuple(sum(w*p[i] for w,p in zip(self.weights,ex)) for i in range(8))]
    def observe(self,e):
        ex=self.experts(); u=[w*p[e] for w,p in zip(self.weights,ex)]; z=sum(u)
        self.weights=[.96*v/z+.04/4 for v in u]
        self.total[e]+=1
        for w in self.windows: w.append(e)

def run():
    stats={m:{str(p):{a:dict(correct=0,wrong=0,abstain=0,forced_correct=0,logloss=0.) for a in ARMS} for p in range(3)} for m in MODES}
    for mode in MODES:
        for seed in range(60):
            rng=Random(581021+seed); history=[pattern(rng,'A') for _ in range(96)]; learner=Learner(history)
            for t in range(600):
                phase=t//200
                regime='B' if (mode=='shift' and phase>=1) or (mode=='return' and phase==1) else 'A'
                y=rng.randrange(2); e=pattern(rng,regime); v=7*y^e
                for a,p in zip(ARMS,learner.predict()):
                    q=p[v^7]/(p[v]+p[v^7]); forced=int(q>=.5)
                    pred=1 if q>=.9 else 0 if q<=.1 else None
                    s=stats[mode][str(phase)][a]; s['forced_correct']+=forced==y
                    s['abstain' if pred is None else 'correct' if pred==y else 'wrong']+=1
                    s['logloss']-=log(q if y else 1-q)
                # Verification is released only AFTER every fourth prediction.
                if t%4==3: learner.observe(e)
    for group in stats.values():
        for phase in group.values():
            for s in phase.values():
                assert s['correct']+s['wrong']+s['abstain']==12000
                s['logloss']=round(s['logloss']/12000,6)
    return dict(episodes=180,steps=600,history=96,verified_per_episode=150,stats=stats,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
