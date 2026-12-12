"""M5.9: admit and recall joint witness error regimes with verified evidence only."""
from collections import deque
from math import log
from random import Random
import json

ARMS=('frozen','recent16','fixed_share','archive')
MODES={'stationary':'AAAAA','shift':'ABBBB','return':'ABAAA','novel_return':'ABCBA'}
STEPS=200

def distribution(rows):
    return tuple((rows.count(i)+1)/(len(rows)+8) for i in range(8))

def pattern(rng,regime):
    if regime=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    elif regime=='B':
        shock=rng.random()<.75
        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.08]
    else:
        shock=rng.random()<.65
        bits=[rng.random()<.08,shock^(rng.random()<.04),shock^(rng.random()<.07)]
    return sum(int(b)<<j for j,b in enumerate(bits))

def mix(experts,weights):
    return tuple(sum(w*p[i] for w,p in zip(weights,experts)) for i in range(8))

def update(experts,weights,e):
    u=[w*p[e] for w,p in zip(weights,experts)]; z=sum(u)
    return [.96*v/z+.04/len(u) for v in u]

class Learner:
    def __init__(self,history):
        self.history=list(history); self.frozen=distribution(history)
        self.fixed_weights=[.25]*4
        self.archives=[self.frozen]; self.archive_weights=[.5,.5]
        self.n=0; self.last_admission=-40; self.admissions=[]
    def experts(self):
        r16=distribution(self.history[-16:]); r48=distribution(self.history[-48:])
        fixed=[self.frozen,distribution(self.history),r16,r48]
        return fixed,[*self.archives,r16]
    def predict(self):
        fixed,archive=self.experts()
        return [self.frozen,fixed[2],mix(fixed,self.fixed_weights),mix(archive,self.archive_weights)]
    def observe(self,e):
        fixed,archive=self.experts()
        self.fixed_weights=update(fixed,self.fixed_weights,e)
        self.archive_weights=update(archive,self.archive_weights,e)
        self.history.append(e); self.n+=1
        # Candidate fitted on earlier 24 verified labels, challenged on next 16.
        # No regime labels, no evaluation labels, and no reuse of validation in fit.
        if self.n<40 or self.n%8 or self.n-self.last_admission<40 or len(self.archives)>=5: return
        candidate=distribution(self.history[-40:-16]); challenge=self.history[-16:]
        def loss(p): return -sum(log(p[v]) for v in challenge)/len(challenge)
        gain=min(map(loss,self.archives))-loss(candidate)
        distance=min(sum(abs(a-b) for a,b in zip(p,candidate))/2 for p in self.archives)
        if gain>=.20 and distance>=.25:
            self.archives.append(candidate); self.last_admission=self.n
            self.admissions.append(self.n)
            self.archive_weights=[.75*w for w in self.archive_weights[:-1]]+[.25,.75*self.archive_weights[-1]]
            assert abs(sum(self.archive_weights)-1)<1e-10

def blank(): return dict(correct=0,wrong=0,abstain=0,forced_correct=0,logloss=0.)

def score(s,p,v,y):
    q=p[v^7]/(p[v]+p[v^7]); forced=int(q>=.5)
    pred=1 if q>=.9 else 0 if q<=.1 else None
    s['forced_correct']+=forced==y
    s['abstain' if pred is None else 'correct' if pred==y else 'wrong']+=1
    s['logloss']-=log(q if y else 1-q)

def run():
    stats={m:{a:blank() for a in ARMS} for m in MODES}
    phases={m:{str(i):{a:blank() for a in ARMS} for i in range(5)} for m in MODES}
    early={m:{str(i):{a:blank() for a in ARMS} for i in range(5)} for m in MODES}
    admissions={m:dict(episodes=0,total=0,by_phase=[0]*5,max_archives=1) for m in MODES}
    for mi,(mode,sequence) in enumerate(MODES.items()):
        for seed in range(60):
            rng=Random(590081+mi*10000+seed); learner=Learner([pattern(rng,'A') for _ in range(96)])
            for t in range(5*STEPS):
                phase=t//STEPS; y=rng.randrange(2); e=pattern(rng,sequence[phase]); v=7*y^e
                for a,p in zip(ARMS,learner.predict()):
                    score(stats[mode][a],p,v,y); score(phases[mode][str(phase)][a],p,v,y)
                    if t%STEPS<64: score(early[mode][str(phase)][a],p,v,y)
                if t%4==3: learner.observe(e)
            d=admissions[mode]; d['episodes']+=bool(learner.admissions); d['total']+=len(learner.admissions)
            d['max_archives']=max(d['max_archives'],len(learner.archives))
            for n in learner.admissions: d['by_phase'][(4*n-1)//STEPS]+=1
    for groups,n in [(list(stats.values()),60000),([g for m in phases.values() for g in m.values()],12000),([g for m in early.values() for g in m.values()],3840)]:
        for g in groups:
            for s in g.values():
                assert s['correct']+s['wrong']+s['abstain']==n
                s['logloss']=round(s['logloss']/n,6)
    return dict(episodes=240,steps=1000,history=96,verified_per_episode=250,stats=stats,phases=phases,early64=early,admissions=admissions,provider_calls=0)

if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
