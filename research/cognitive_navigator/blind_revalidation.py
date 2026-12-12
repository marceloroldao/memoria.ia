"""M6.3: blind probes versus recall-directed probes, matched verification budgets."""
from random import Random
from math import log
import json
try:
    from . import active_revalidation as m
except ImportError:
    import active_revalidation as m

ARMS=('passive','active','mixed','mixed_strict')
MODES={**m.MODES,'local_change':('AAA','333')}

def episode(arm,initial,pool,hold,truth,archive,budget):
    rows=list(initial); available=list(pool)
    for j in range(budget):
        survivors=[r for r in archive if m.compatible(r,rows)]
        if arm=='passive' or (arm.startswith('mixed') and j<budget//2):
            chosen=available[0]
        else:
            f=m.posterior(m.fresh(rows),rows)
            best=max(survivors,key=lambda r:sum((a,b)[r[i]] for i,a,b in rows)) if survivors else None
            def rank(row):
                i=row[0]; q=m.prob(f,i)
                return (q if best is not None and best[i]==0 else 1-q if best is not None else q*(1-q),q*(1-q),-i)
            chosen=max(available,key=rank)
        available.remove(chosen); rows.append(m.verify(chosen,truth[chosen[0]]))
    survivors=[r for r in archive if m.compatible(r,rows)]
    models=m.posterior(m.fresh(rows),rows,archive)
    s=dict(correct=0,wrong=0,abstain=0,forced_correct=0,compatible_wrong=int(any(r!=truth for r in survivors)),blocks=1)
    threshold=.99 if arm=='mixed_strict' else .95
    for i in hold:
        q=m.prob(models,i); s['forced_correct']+=int(q>=.5)==truth[i]
        pred=1 if q>=threshold else 0 if q<=1-threshold else None
        s['abstain' if pred is None else 'correct' if pred==truth[i] else 'wrong']+=1
    return s

def run(seeds=40):
    stats={str(b):{mode:{str(block):{a:dict(correct=0,wrong=0,abstain=0,forced_correct=0,compatible_wrong=0,blocks=0) for a in ARMS} for block in range(12)} for mode in MODES} for b in (4,8)}
    for mi,(mode,(rs,ks)) in enumerate(MODES.items()):
        for seed in range(seeds):
            rng=Random(630113+mi*10000+seed); h=[m.pattern(rng,'A') for _ in range(96)]; archive=[]; rules={k:rng.sample(range(6),k) for k in (3,4,5)}; changed=set(rng.sample(range(64),8))
            for block in range(12):
                phase=block//4; r=rs[phase]; ss=rules[int(ks[phase])]
                truth=tuple((sum(x[s] for s in ss)%2 if seed%2==0 else (sum(x[s] for s in ss[:-2])%2)^(x[ss[-2]]&x[ss[-1]])) ^ int(mode=='local_change' and phase==1 and i in changed) for i,x in enumerate(m.X))
                order=list(range(64)); rng.shuffle(order); raw=[]; errors=[]; p=m.dist(h)
                for i in order[:36]:
                    e=m.pattern(rng,r); v=7*truth[i]^e; raw.append((i,log(p[v]),log(p[v^7]))); errors.append(e)
                for budget in (4,8):
                    for arm in ARMS:
                        result=episode(arm,raw[:4],raw[4:16],order[36:],truth,archive,budget)
                        for k,v in result.items(): stats[str(budget)][mode][str(block)][arm][k]+=v
                fit=raw[:4]+raw[16:]; fit=[m.verify(row,truth[row[0]]) if j%4==3 else row for j,row in enumerate(fit)]
                rule=m.candidate(fit)
                if rule is not None and all(rule[i]==truth[i] for i in order[4:16]) and rule not in archive and len(archive)<8: archive.append(rule)
                h.extend(errors[j] for j in range(36) if 4<=j<16 or j%4==3)
    for modes in stats.values():
        for blocks in modes.values():
            for group in blocks.values():
                for s in group.values(): assert s['blocks']==seeds and sum(s[k] for k in ('correct','wrong','abstain'))==seeds*28
    return dict(episodes=seeds*len(MODES),blocks_per_episode=12,early_noisy=4,verified_budgets=[4,8],holdout=28,stats=stats,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
