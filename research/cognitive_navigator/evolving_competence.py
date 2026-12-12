"""M6.5: archive validated residuals; compare fresh vs recall, paired probes."""
from itertools import combinations, product
from math import comb
from random import Random
import json
X=tuple(product((0,1),repeat=6))
REGIONS=tuple(sum(1<<i for i,x in enumerate(X) if tuple(x[s] for s in ss)==v)
              for ss in combinations(range(6),3) for v in product((0,1),repeat=3))
FULL=(1<<64)-1
MODES={'stable':'AAAAA','return':'ABABA','novel':'ABCBA','random':'ARARA',
       'near':'ABDBA','outside':'ABOBA','global':'AGAGA'}
ARMS=('fresh_passive','fresh_active','recall_passive','recall_active')

def posterior(seen,flips,archive=()):
    n=seen.bit_count(); d=flips.bit_count(); scale=.55 if archive else 1.
    regions=[r for r in REGIONS if r&seen==flips]
    points=[(0,.2*scale)] if not flips else []
    points.extend((r,.4*scale/len(REGIONS)) for r in regions)
    if flips==seen: points.append((FULL,.1*scale))
    if archive: points.extend((r,.45/len(archive)) for r in archive if r&seen==flips)
    random=.2*scale*comb(64-n,8-d)/comb(64,8) if 0<=8-d<=64-n else 0.
    unknown=.1*scale*2**(-n)
    total=sum(w for _,w in points)+random+unknown
    rate=(8-d)/(64-n) if 0<=8-d<=64-n and n<64 else 0.
    return points,random,unknown,total,rate

def prob(post,i):
    points,r,u,z,p=post
    return (sum(w for mask,w in points if mask>>i&1)+r*p+u*.5)/z

def admit(archive,fit,challenge):
    seen=sum(1<<i for i,y in fit); flips=sum(y<<i for i,y in fit)
    candidates=[r for r in (0,*REGIONS,FULL) if r&seen==flips]
    if len(candidates)!=1: return 'ambiguous'
    r=candidates[0]
    if any((r>>i)&1!=y for i,y in challenge): return 'rejected'
    if r==0 or r in archive: return 'duplicate'
    if len(archive)>=8: return 'full'
    archive.append(r); return 'accepted'

def fixture(mode,seed):
    rng=Random(650071+list(MODES).index(mode)*10000+seed)
    ss=rng.sample(range(6),3); base=tuple(sum(x[s] for s in ss)%2 for x in X)
    b,c=rng.sample(REGIONS,2); masks={'A':0,'B':b,'C':c,'D':b^sum(1<<i for i in rng.sample(range(64),2)),
        'R':sum(1<<i for i in rng.sample(range(64),8)), 'O':sum(1<<i for i in rng.sample(range(64),24)),'G':FULL}
    for label in MODES[mode]:
        order=list(range(64)); rng.shuffle(order)
        yield base,masks[label],order[:40],order[40:]

def evaluate(base,delta,pool,hold,archive,budget,active):
    seen=flips=0; pool=list(pool)
    for _ in range(budget):
        if active:
            post=posterior(seen,flips,archive)
            def score(i):
                q=prob(post,i); return q*(1-q),-i
            i=max(pool,key=score)
        else: i=pool[0]
        pool.remove(i); seen|=1<<i; flips|=delta&(1<<i)
    post=posterior(seen,flips,archive)
    s=dict(correct=0,wrong=0,abstain=0,forced_correct=0)
    for i in hold:
        q=prob(post,i); y=base[i]^((delta>>i)&1)
        s['forced_correct']+=base[i]^int(q>=.5)==y
        p=base[i]^int(q>=.95) if q>=.95 or q<=.05 else None
        s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    return s

def run(seeds=40):
    stats={str(b):{m:{str(j):{a:dict(correct=0,wrong=0,abstain=0,forced_correct=0) for a in ARMS} for j in range(5)} for m in MODES} for b in (8,16)}
    admissions={m:dict(accepted=0,incorrect=0,ambiguous=0,rejected=0,duplicate=0,full=0) for m in MODES}
    for mode in MODES:
        for seed in range(seeds):
            archive=[]
            for block,(base,delta,pool,hold) in enumerate(fixture(mode,seed)):
                for budget in (8,16):
                    for arm in ARMS:
                        s=evaluate(base,delta,pool,hold,archive if arm.startswith('recall') else (),budget,arm.endswith('active'))
                        for k,v in s.items(): stats[str(budget)][mode][str(block)][arm][k]+=v
                # Common supervised consolidation after scoring: 24 fit and 16 independent challenge labels.
                rows=[(i,(delta>>i)&1) for i in pool]
                status=admit(archive,rows[:24],rows[24:]); d=admissions[mode]; d[status]+=1
                if status=='accepted': d['incorrect']+=archive[-1]!=delta
    for modes in stats.values():
        for blocks in modes.values():
            for group in blocks.values():
                for s in group.values(): assert s['correct']+s['wrong']+s['abstain']==seeds*24
    return dict(episodes=seeds*len(MODES),blocks_per_episode=5,holdout=24,budgets=[8,16],consolidation_fit=24,consolidation_challenge=16,stats=stats,admissions=admissions,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
