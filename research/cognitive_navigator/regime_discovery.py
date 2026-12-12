"""M7.0: unknown/switching channels and prospective admission."""
from random import Random
from math import log
import json
import numpy as np
try:
    from .active_uncertainty import fixture,models,error,summarize,MODES
except ImportError:
    from active_uncertainty import fixture,models,error,summarize,MODES
ARMS=('baseline','expanded','archive','archive_adaptive')
SEQUENCES={'stable':'AAAAAAA','change':'ACCACBS'}

def estimate(es): return (np.bincount(es,minlength=8)+1)/(len(es)+8)
def admission(h,archive,fit,challenge):
    candidate=estimate(fit); existing=[*h,*archive]
    def loss(p): return -sum(log(p[e]) for e in challenge)/len(challenge)
    if min(loss(p) for p in existing)-loss(candidate)<.15: return False
    if min(abs(p-candidate).sum()/2 for p in existing)<.20 or len(archive)>=3: return False
    archive.append(candidate); return True

def bank(h,archive,expanded):
    if not expanded: return np.repeat(h[:,None,:],24,axis=1),np.array([.8,.2]),['A','B']
    channels=[*h,*archive]; labels=['A','B']+['novel']*len(archive)
    patterns=[np.repeat(p[None,:],24,axis=0) for p in channels]; priors=[.65/len(channels)]*len(channels)
    for a,b in ((0,1),(1,0)):
        for cut in (6,12,18):
            patterns.append(np.concatenate((np.repeat(h[a][None,:],cut,axis=0),np.repeat(h[b][None,:],24-cut,axis=0))))
            priors.append(.25/6); labels.append('switch')
    patterns.append(np.full((24,8),.125)); priors.append(.10); labels.append('unknown')
    return np.array(patterns),np.array(priors),labels

def evaluate(f,h,archive,arm):
    b,truth,_,obs,hold,v=f; channels,prior,labels=bank(h,archive if arm.startswith('archive') else [],arm!='baseline')
    p,w=models(b); n=len(w); g=len(prior); p=np.tile(p,(g,1)); lp=np.log(np.concatenate([w*t for t in prior])); group=np.repeat(np.arange(g),n)
    js=np.arange(24)[None,:]; a=channels[group[:,None],js,v[None,:]]; z=channels[group[:,None],js,(v^7)[None,:]]; t=p[:,obs]; den=(1-t)*a+t*z
    lp+=np.log(den).sum(axis=1); p[:,obs]=t*z/den; w=np.exp(lp-lp.max()); w/=w.sum()
    pool=list(obs); unseen=np.array([i for i in range(64) if i not in pool]); checks=0
    groups=np.eye(g)[group].T
    for _ in range(8):
        q=w@p; c=p[:,pool]; mean=q[pool]; denom=np.maximum(mean*(1-mean),1e-15)
        cov=(p[:,unseen].T*w)@c-q[unseen,None]*mean
        structural=(cov**2).mean(axis=0)/denom
        cv=(groups*w)@c-(groups@w)[:,None]*mean; source=(cv**2).sum(axis=0)/denom/2
        util=structural+.10*source; j=int(np.argmax(util))
        if arm=='archive_adaptive' and util[j]<.0008: break
        i=pool.pop(j); y=truth[i]; w*=p[:,i] if y else 1-p[:,i]; w/=w.sum(); p[:,i]=y; checks+=1
    q=(w@p)[hold]; ok=(q>=.5)==truth[hold]; conf=np.maximum(q,1-q)
    mass=groups@w; novelty=sum(v for v,l in zip(mass,labels) if l in ('novel','unknown')); switching=sum(v for v,l in zip(mass,labels) if l=='switch')
    return [(float(c),int(o)) for c,o in zip(conf,ok)],checks,float(novelty),float(switching)

def run(seeds=8):
    out={a:[] for a in ARMS}; checks=dict.fromkeys(ARMS,0); by={s:{str(j):{a:[] for a in ARMS} for j in range(7)} for s in SEQUENCES}; alarms={s:{str(j):{a:dict(novel=0,switch=0) for a in ARMS} for j in range(7)} for s in SEQUENCES}; admitted={s:[0]*7 for s in SEQUENCES}
    for si,(seq,rs) in enumerate(SEQUENCES.items()):
        for mi,m in enumerate(MODES):
            for seed in range(seeds):
                rng=Random(700119+si*100000+mi*1000+seed); h=np.array([estimate([error(rng,r) for _ in range(96)]) for r in ('A','B')]); archive=[]
                for j,r in enumerate(rs):
                    f=fixture(m,'switch' if r=='S' else r,710019+si*100000+mi*1000+seed*10+j)
                    for arm in ARMS:
                        rows,n,nov,sw=evaluate(f,h,archive,arm); out[arm].extend(rows); by[seq][str(j)][arm].extend(rows); checks[arm]+=n
                        alarms[seq][str(j)][arm]['novel']+=int(nov>=.5); alarms[seq][str(j)][arm]['switch']+=int(sw>=.5)
                    feedback=[error(rng,('A' if k<16 else 'B') if r=='S' else r) for k in range(32)]
                    admitted[seq][j]+=int(admission(h,archive,feedback[:16],feedback[16:]))
    episodes=len(SEQUENCES)*len(MODES)*seeds; blocks=episodes*7
    return dict(episodes=episodes,blocks=blocks,holdout_per_block=24,observations=24,history_per_channel=96,extra_calibration_per_block=32,overall={a:dict(**summarize(out[a]),checks=checks[a]) for a in ARMS},by_block={s:{j:{a:summarize(rows) for a,rows in arms.items()} for j,arms in bs.items()} for s,bs in by.items()},alarms=alarms,admissions=admitted,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
