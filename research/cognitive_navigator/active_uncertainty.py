"""M6.9: joint structural/source hypotheses and costly exact checks."""
from random import Random
import json
import numpy as np
try:
    from .noisy_limits import REGIONS,EDGES,FULL,MODES
except ImportError:
    from noisy_limits import REGIONS,EDGES,FULL,MODES
REGIMES=('A','B','C','switch')
ARMS=('frozen','passive','structure','source','joint','adaptive')
def error(rng,r):
    if r=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    elif r=='B':
        s=rng.random()<.25; bits=[s^(rng.random()<.03),s^(rng.random()<.06),rng.random()<.10]
    else:
        s=rng.random()<.55; bits=[rng.random()<.08,s^(rng.random()<.04),s^(rng.random()<.07)]
    return sum(int(v)<<j for j,v in enumerate(bits))
def fixture(mode,regime,seed):
    rng=Random(seed); b=rng.choice(REGIONS)
    masks={'stable':0,'recall':b,'edge':b^rng.choice(EDGES),'random2':b^sum(1<<i for i in rng.sample(range(64),2)), 'random8':sum(1<<i for i in rng.sample(range(64),8)),'outside24':sum(1<<i for i in rng.sample(range(64),24)),'global':FULL,'unseen4':b^sum(1<<i for i in rng.sample(range(64),4))}
    delta=masks[mode]; truth=np.array([(delta>>i)&1 for i in range(64)])
    h=np.array([np.bincount([error(rng,r) for _ in range(96)],minlength=8)+1 for r in ('A','B')])/104
    order=list(range(64)); rng.shuffle(order); obs=np.array(order[:24]); hold=np.array(order[40:]); v=np.array([7*truth[i]^error(rng,('A' if j<12 else 'B') if regime=='switch' else regime) for j,i in enumerate(obs)])
    return b,truth,h,obs,hold,v

def models(b):
    points=[(0,.12,0.),(FULL,.08,0.),(b,.25,0.)]+[(r,.20/len(REGIONS),0.) for r in REGIONS]+[(b^e,.15/len(EDGES),0.) for e in EDGES]
    points += [(0,.06,.125),(0,.04,.375),(0,.04,.5),(b,.04,.03125),(b,.02,.125)]
    p=np.array([[1-d if r>>i&1 else d for i in range(64)] for r,w,d in points]); w=np.array([w for r,w,d in points]); assert abs(w.sum()-1)<1e-12
    return p,w

def initialize(b,h,obs,v,frozen):
    p,w=models(b); n=len(w); channels=h[:1] if frozen else h; prior=np.array([1.]) if frozen else np.array([.8,.2]); r=len(prior)
    p=np.tile(p,(r,1)); lp=np.log(np.concatenate([w*t for t in prior])); group=np.repeat(np.arange(r),n)
    a=channels[group[:,None],v[None,:]]; z=channels[group[:,None],(v^7)[None,:]]; t=p[:,obs]; den=(1-t)*a+t*z
    lp+=np.log(den).sum(axis=1); p[:,obs]=t*z/den; weights=np.exp(lp-lp.max()); weights/=weights.sum()
    return p,weights,group

def gain(p,w,group,pool,unseen):
    q=w@p; c=p[:,pool]; mean=q[pool]; denom=np.maximum(mean*(1-mean),1e-15)
    cov=(p[:,unseen].T*w)@c-q[unseen,None]*mean
    structural=(cov**2).mean(axis=0)/denom
    g=(group==1).astype(float); cv=(g*w)@c-(g@w)*mean; source=cv**2/denom
    return structural,source

def evaluate(b,truth,h,obs,hold,v,arm,budget=8):
    p,w,group=initialize(b,h,obs,v,arm=='frozen'); pool=list(obs); unseen=np.array([i for i in range(64) if i not in pool]); checks=0
    for _ in range(budget):
        if arm in ('frozen','passive'): j=0
        else:
            s,c=gain(p,w,group,pool,unseen); util=s if arm=='structure' else c if arm=='source' else s+.10*c
            j=int(np.argmax(util))
            if arm=='adaptive' and util[j]<.0008: break
        i=pool.pop(j); y=truth[i]; likelihood=p[:,i] if y else 1-p[:,i]; w*=likelihood; w/=w.sum(); p[:,i]=y; checks+=1
    q=(w@p)[hold]; confidence=np.maximum(q,1-q); ok=(q>=.5)==truth[hold]
    loss=-np.log(np.clip(np.where(truth[hold],q,1-q),1e-15,1)).sum()
    return [(float(c),int(o)) for c,o in zip(confidence,ok)],checks,float(w[group==1].sum()),float(loss)

def summarize(rows):
    def count(chosen):
        c=sum(y for _,y in chosen); return dict(correct=c,wrong=len(chosen)-c,abstain=len(rows)-len(chosen))
    return dict(fixed95=count([s for s in rows if s[0]>=.95]),matched80=count(sorted(rows,key=lambda s:-s[0])[:int(.8*len(rows))]),forced_correct=sum(y for _,y in rows))

def run(seeds=24):
    data={a:[] for a in ARMS}; counts={a:0 for a in ARMS}; loss={a:0. for a in ARMS}; source={a:{r:0. for r in REGIMES} for a in ARMS}; sub={r:{a:[] for a in ARMS} for r in REGIMES}; bymode={m:{a:[] for a in ARMS} for m in MODES}
    for mi,m in enumerate(MODES):
        for ri,r in enumerate(REGIMES):
            for seed in range(seeds):
                f=fixture(m,r,690071+mi*10000+ri*1000+seed)
                for a in ARMS:
                    rows,n,s,l=evaluate(*f,a); data[a].extend(rows); sub[r][a].extend(rows); bymode[m][a].extend(rows); counts[a]+=n; source[a][r]+=s; loss[a]+=l
    n=seeds*len(MODES)*len(REGIMES); out={a:dict(**summarize(data[a]),checks=counts[a],mean_checks=round(counts[a]/n,6),logloss=round(loss[a]/(24*n),6),mean_B_posterior={r:round(v/(seeds*len(MODES)),6) for r,v in source[a].items()}) for a in ARMS}
    return dict(episodes=n,observations=24,holdout=24,max_checks=8,history_per_channel=96,overall=out,by_regime={r:{a:summarize(rows) for a,rows in g.items()} for r,g in sub.items()},by_mode={m:{a:summarize(rows) for a,rows in g.items()} for m,g in bymode.items()},provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
