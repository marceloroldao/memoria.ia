"""M6.8: noisy witness inference and region-sensitive risk calibration."""
from itertools import combinations, product
from math import exp, log
from random import Random
from collections import defaultdict
import json
X=tuple(product((0,1),repeat=6)); FULL=(1<<64)-1
REGIONS=tuple(sum(1<<i for i,x in enumerate(X) if tuple(x[s] for s in ss)==v) for ss in combinations(range(6),3) for v in product((0,1),repeat=3))
EDGES=tuple((1<<i)|(1<<(i^(1<<j))) for i in range(64) for j in range(6) if i<(i^(1<<j)))
MODES=('stable','recall','edge','random2','random8','outside24','global','unseen4')
REGIMES=('independent','correlated','shift')
ARMS=('hard_majority','soft_independent','soft_joint','regional_risk')
def error(rng,regime):
    if regime=='independent': bits=[rng.random()<p for p in (.04,.12,.30)]
    else:
        shock=rng.random()<.25
        bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.10]
    return sum(int(b)<<j for j,b in enumerate(bits))
def probs(history,joint):
    c=[history.count(i) for i in range(8)]; n=len(history)
    if joint: return [(v+1)/(n+8) for v in c]
    rates=[(1+sum(c[i] for i in range(8) if i>>j&1))/(n+2) for j in range(3)]
    return [__import__('math').prod(p if i>>j&1 else 1-p for j,p in enumerate(rates)) for i in range(8)]
def infer(rows,archive,channel,hard=False):
    # Prior: stable/global/region, exact archive, edge repairs and independent residual alternatives.
    points=[(0,.12),(FULL,.08),(archive,.25)]+[(r,.20/len(REGIONS)) for r in REGIONS]+[(archive^e,.15/len(EDGES)) for e in EDGES]
    diffuse=[(0,.125,.06),(0,.375,.04),(0,.5,.04),(archive,.03125,.04),(archive,.125,.02)]
    seen=sum(1<<i for i,v in rows); data=[]
    for i,v in rows:
        if hard:
            y=int(v.bit_count()>=2); a,b=(1.,0.) if not y else (0.,1.)
        else: a,b=channel[v],channel[v^7]
        data.append((i,a,b))
    models=[]
    for r,w in points:
        ll=log(w)
        for i,a,b in data:
            p=b if r>>i&1 else a
            if not p: break
            ll+=log(p)
        else: models.append((ll,r,0.))
    for r,p,w in diffuse:
        ll=log(w)
        for i,a,b in data:
            z=(b*(1-p)+a*p) if r>>i&1 else (a*(1-p)+b*p)
            ll+=log(z)
        models.append((ll,r,p))
    m=max(t[0] for t in models); w=[exp(ll-m) for ll,_,_ in models]; z=sum(w)
    out=[0.]*64
    for weight,(_,r,p) in zip(w,models):
        for i in range(64): out[i]+=weight*(1-p if r>>i&1 else p)/z
    return out

def fixture(mode,regime,seed):
    rng=Random(seed); b=rng.choice(REGIONS)
    masks={'stable':0,'recall':b,'edge':b^rng.choice(EDGES),'random2':b^sum(1<<i for i in rng.sample(range(64),2)), 'random8':sum(1<<i for i in rng.sample(range(64),8)),'outside24':sum(1<<i for i in rng.sample(range(64),24)),'global':FULL,'unseen4':b^sum(1<<i for i in rng.sample(range(64),4))}
    truth=masks[mode]; hist=[error(rng,'independent' if regime=='shift' else regime) for _ in range(64)]
    order=list(range(64)); rng.shuffle(order); rows=[(i,7*((truth>>i)&1)^error(rng,regime)) for i in order[:24]]
    return b,truth,hist,rows,order[40:]
def collect(split,n,modes):
    out=[]
    for mi,mode in enumerate(modes):
        for ri,regime in enumerate(REGIMES):
            for seed in range(n):
                b,t,h,rows,hold=fixture(mode,regime,split+mi*10000+ri*1000+seed)
                a=infer(rows,b,None,True); p=infer(rows,b,probs(h,False)); q=infer(rows,b,probs(h,True))
                conflicts=[i for i,v in rows if int(v.bit_count()>=2)!=((b>>i)&1)]
                for i in hold:
                    near=min(((i^j).bit_count() for j in conflicts),default=6)<=1
                    disagreement=int((p[i]>=.5)!=(q[i]>=.5) or abs(p[i]-q[i])>=.15)
                    out.append((mode,regime,a[i],p[i],q[i],int(near),disagreement,(t>>i)&1))
    return out
def bucket(q): return sum(max(q,1-q)>=t for t in (.6,.7,.8,.9,.95,.98,.99))
def calibrate(rows):
    coarse=defaultdict(lambda:[0,0]); local=defaultdict(lambda:[0,0])
    for _,_,_,_,q,near,dis,y in rows:
        e=int(int(q>=.5)!=y); k=bucket(q)
        for d,key in ((coarse,k),(local,(k,near,dis))): d[key][0]+=e; d[key][1]+=1
    return coarse,local
def risk(q,near,dis,cal):
    coarse,local=cal; k=bucket(q); e,n=coarse[k]; base=(e+1)/(n+2); e,n=local[k,near,dis]
    return (e+20*base)/(n+20)
def scores(row,cal):
    _,_,a,p,q,near,dis,y=row
    return [(max(v,1-v),int(v>=.5)==y) for v in (a,p,q)]+[(1-risk(q,near,dis,cal),int(q>=.5)==y)]
def summarize(rows,cal):
    lists=[[] for _ in ARMS]
    for row in rows:
        for l,s in zip(lists,scores(row,cal)): l.append(s)
    result={}
    for arm,l in zip(ARMS,lists):
        def count(chosen):
            c=sum(ok for _,ok in chosen); return dict(correct=c,wrong=len(chosen)-c,abstain=len(l)-len(chosen))
        result[arm]={'threshold95':count([s for s in l if s[0]>=.95]),'matched80':count(sorted(l,key=lambda s:-s[0])[:int(.8*len(l))]),'matched60':count(sorted(l,key=lambda s:-s[0])[:int(.6*len(l))]),'forced_correct':sum(ok for _,ok in l)}
    return result
def run():
    cal=collect(680119,20,MODES[:-1]); test=collect(980119,30,MODES); c=calibrate(cal)
    return dict(calibration_episodes=7*3*20,test_episodes=8*3*30,calibration_predictions=len(cal),test_predictions=len(test),history=64,observations=24,witnesses=3,holdout=24,overall=summarize(test,c),by_regime={r:summarize([x for x in test if x[1]==r],c) for r in REGIMES},by_mode={m:summarize([x for x in test if x[0]==m],c) for m in MODES},provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
