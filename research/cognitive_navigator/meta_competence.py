"""M6.7: prequential expert weighting with separate calibration."""
from math import exp,log
from random import Random
from collections import defaultdict
import json
try:
    from .refined_competence import posterior,admit,REGIONS,EDGES,FULL
except ImportError:
    from refined_competence import posterior,admit,REGIONS,EDGES,FULL
MODES={'stable':'AAAAA','return':'ABABA','novel':'ABCBA','near_edge':'ABEBE','near_random':'ABDBD','random':'ARARA','outside':'ABOBA','global':'AGAGA','unseen4':'ABUBU'}
ARMS=('fresh','recall','repair','uniform','controller')
BETAS=(0.,.25,.5,1.,2.,4.)
def fixture(mode,seed):
    rng=Random(seed); b,c=rng.sample(REGIONS,2)
    masks={'A':0,'B':b,'C':c,'E':b^rng.choice(EDGES),'D':b^sum(1<<i for i in rng.sample(range(64),2)),'R':sum(1<<i for i in rng.sample(range(64),8)),'O':sum(1<<i for i in rng.sample(range(64),24)),'G':FULL,'U':b^sum(1<<i for i in rng.sample(range(64),4))}
    for label in MODES[mode]:
        order=list(range(64)); rng.shuffle(order); yield masks[label],order[:40],order[40:]
def experts(s,f,a): return (posterior(s,f,(),False),posterior(s,f,a,False),posterior(s,f,a,True))
def mixed(ps,loss,beta):
    m=min(loss); w=[exp(-beta*(x-m)) for x in loss]; return sum(a*b for a,b in zip(ps,w))/sum(w)
def ce(q,y): return -log(max(1e-15,min(1.,q if y else 1-q)))
def collect(split,seeds,modes):
    rows=[]; admission=defaultdict(int)
    for mode in modes:
        for seed in range(seeds):
            archive=[]
            for block,(delta,pool,hold) in enumerate(fixture(mode,split+10000*list(MODES).index(mode)+seed)):
                seen=flips=0; fit=[]; challenge=[]; loss=[0.]*3; pool=list(pool)
                for _ in range(16):
                    q=posterior(seen,flips,(),False); i=max(pool,key=lambda i:(q[i]*(1-q[i]),-i)); pool.remove(i)
                    y=(delta>>i)&1; fit.append((i,y)); seen|=1<<i; flips|=y<<i
                for i in pool[:8]:
                    qs=experts(seen,flips,archive); y=(delta>>i)&1
                    for j,q in enumerate(qs): loss[j]+=ce(q[i],y)
                    challenge.append((i,y)); seen|=1<<i; flips|=y<<i
                qs=experts(seen,flips,archive)
                for i in hold: rows.append((mode,block,tuple(q[i] for q in qs),tuple(loss),(delta>>i)&1))
                status=admit(archive,fit,challenge,True); admission[status]+=1
                if status=='accepted': admission['incorrect']+=archive[-1]!=delta
    return rows,dict(admission)
def predictions(rows,beta):
    for mode,block,ps,loss,y in rows: yield mode,block,(*ps,sum(ps)/3,mixed(ps,loss,beta)),y
def blank(): return dict(correct=0,wrong=0,abstain=0)
def run():
    cal,ca=collect(670011,12,tuple(MODES)[:-1]); test,ta=collect(870011,20,tuple(MODES))
    losses={str(b):sum(ce(mixed(ps,loss,b),y) for _,_,ps,loss,y in cal)/len(cal) for b in BETAS}
    beta=min(BETAS,key=lambda b:(losses[str(b)],b))
    conf=[[] for _ in ARMS]
    for _,_,qs,_ in predictions(cal,beta):
        for j,q in enumerate(qs): conf[j].append(max(q,1-q))
    thresholds=[sorted(c,reverse=True)[int(.8*len(c))-1] for c in conf]
    stats={m:{a:dict(**blank(),forced_correct=0,logloss=0.) for a in ARMS} for m in MODES}
    fixed={a:blank() for a in ARMS}; ranked=[[] for _ in ARMS]
    for mode,block,qs,y in predictions(test,beta):
        for j,(a,q) in enumerate(zip(ARMS,qs)):
            c=max(q,1-q); ok=int(q>=.5)==y; s=stats[mode][a]
            s['forced_correct']+=ok; s['logloss']+=ce(q,y)
            for t,th in ((s,thresholds[j]),(fixed[a],.95)): t['abstain' if c<th else 'correct' if ok else 'wrong']+=1
            ranked[j].append((c,ok))
    matched={}
    for a,rows in zip(ARMS,ranked):
        chosen=sorted(rows,key=lambda r:-r[0])[:int(.8*len(rows))]; c=sum(ok for _,ok in chosen)
        matched[a]=dict(correct=c,wrong=len(chosen)-c,abstain=len(rows)-len(chosen))
    for g in stats.values():
        for s in g.values():
            assert s['correct']+s['wrong']+s['abstain']==20*5*24
            s['logloss']=round(s['logloss']/(20*5*24),8)
    return dict(calibration_episodes=96,test_episodes=180,calibration_predictions=len(cal),test_predictions=len(test),fit=16,challenge=8,holdout=24,beta=beta,calibration_loss={k:round(v,8) for k,v in losses.items()},thresholds=dict(zip(ARMS,thresholds)),stats=stats,fixed95=fixed,matched80=matched,calibration_admissions=ca,test_admissions=ta,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
