"""M6.6: local revisions with matched supervision and disjoint challenge."""
from math import comb
from random import Random
import json
try:
    from .evolving_competence import REGIONS,FULL
except ImportError:
    from evolving_competence import REGIONS,FULL
EDGES=tuple((1<<i)|(1<<(i^(1<<j))) for i in range(64) for j in range(6) if i<(i^(1<<j)))
MODES={'stable':'AAAAA','return':'ABABA','novel':'ABCBA','near_edge':'ABEBE','near_random':'ABDBD','random':'ARARA','outside':'ABOBA','global':'AGAGA'}
ARMS=('fresh','recall','repair','repair_strict')
def posterior(seen,flips,archive,repair):
    n=seen.bit_count(); missing=64-n
    scale=(.4 if repair else .55) if archive else 1.
    points=[(0,.2*scale),(FULL,.1*scale)]+[(r,.4*scale/len(REGIONS)) for r in REGIONS]
    diffuse=[(0,8,.2*scale)]; unknown=.1*scale*2**(-n)
    if archive:
        points.extend((r,(.25 if repair else .45)/len(archive)) for r in archive)
        if repair:
            points.extend((r^e,.20/(len(archive)*len(EDGES))) for r in archive for e in EDGES)
            diffuse.extend((r,2,.15/len(archive)) for r in archive)
    points=[(r,w) for r,w in points if r&seen==flips]
    ds=[]; z=unknown+sum(w for _,w in points)
    for r,k,w in diffuse:
        left=k-((r&seen)^flips).bit_count()
        if 0<=left<=missing:
            mass=w*comb(missing,left)/comb(64,k); z+=mass; ds.append((r,left/missing if missing else 0.,mass))
    out=[unknown*.5]*64
    for r,w in points:
        while r:
            b=r&-r; out[b.bit_length()-1]+=w; r^=b
    for r,p,w in ds:
        for i in range(64): out[i]+=w*(1-p if r>>i&1 else p)
    return [float(flips>>i&1) if seen>>i&1 else v/z for i,v in enumerate(out)]
def admit(archive,fit,challenge,repair):
    seen=sum(1<<i for i,y in fit); flips=sum(y<<i for i,y in fit)
    if any(r&seen==flips and all((r>>i)&1==y for i,y in challenge) for r in (0,*archive)): return 'duplicate'
    candidates={r for r in (0,*REGIONS,FULL) if r&seen==flips}
    if repair: candidates.update(r^e for r in archive for e in EDGES if (r^e)&seen==flips)
    if len(candidates)!=1: return 'ambiguous'
    r=candidates.pop()
    if any((r>>i)&1!=y for i,y in challenge): return 'rejected'
    if len(archive)>=8: return 'full'
    archive.append(r); return 'accepted'
def fixture(mode,seed):
    rng=Random(660119+10000*list(MODES).index(mode)+seed); b,c=rng.sample(REGIONS,2)
    masks={'A':0,'B':b,'C':c,'E':b^rng.choice(EDGES),'D':b^sum(1<<i for i in rng.sample(range(64),2)), 'R':sum(1<<i for i in rng.sample(range(64),8)), 'O':sum(1<<i for i in rng.sample(range(64),24)), 'G':FULL}
    for label in MODES[mode]:
        order=list(range(64)); rng.shuffle(order); yield masks[label],order[:40],order[40:]
def blank(): return dict(correct=0,wrong=0,abstain=0,forced_correct=0)
def score(qs,delta,hold,threshold):
    s=blank()
    for i in hold:
        q=qs[i]; y=(delta>>i)&1; s['forced_correct']+=int(q>=.5)==y
        p=1 if q>=threshold else 0 if q<=1-threshold else None
        s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
    return s
def run(seeds=30):
    stats={str(b):{m:{str(j):{a:blank() for a in ARMS} for j in range(5)} for m in MODES} for b in (8,16)}
    admissions={m:{a:dict(accepted=0,incorrect=0,duplicate=0,ambiguous=0,rejected=0,full=0) for a in ARMS if a!='fresh'} for m in MODES}
    for mode in MODES:
        for seed in range(seeds):
            archives={a:[] for a in ARMS}
            for block,(delta,pool0,hold) in enumerate(fixture(mode,seed)):
                for arm in ARMS:
                    repair=arm.startswith('repair'); archive=archives[arm]; pool=list(pool0); rows=[]; seen=flips=0
                    for j in range(16):
                        qs=posterior(seen,flips,archive,repair)
                        i=max(pool,key=lambda i:(qs[i]*(1-qs[i]),-i)); pool.remove(i)
                        y=(delta>>i)&1; seen|=1<<i; flips|=y<<i; rows.append((i,y))
                        if j+1 in (8,16):
                            s=score(posterior(seen,flips,archive,repair),delta,hold,.99 if arm=='repair_strict' else .95)
                            for k,v in s.items(): stats[str(j+1)][mode][str(block)][arm][k]+=v
                    challenge=[(i,(delta>>i)&1) for i in pool[:8]]
                    if arm!='fresh':
                        status=admit(archive,rows,challenge,repair); d=admissions[mode][arm]; d[status]+=1
                        if status=='accepted': d['incorrect']+=archive[-1]!=delta
    for modes in stats.values():
        for blocks in modes.values():
            for group in blocks.values():
                for s in group.values(): assert s['correct']+s['wrong']+s['abstain']==seeds*24
    assert len(set(EDGES))==192
    return dict(episodes=seeds*len(MODES),blocks=seeds*len(MODES)*5,holdout=24,fit_probes=16,challenge_probes=8,total_probes_per_block=24,stats=stats,admissions=admissions,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
