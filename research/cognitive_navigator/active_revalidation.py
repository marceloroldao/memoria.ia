"""M6.2: active current-block revalidation under equal early verification budgets."""
from itertools import combinations, product
from math import exp, log
from random import Random
import json
X=tuple(product((0,1),repeat=6))
PROJ={k:tuple(tuple(sum(x[s]<<(k-1-j) for j,s in enumerate(ss)) for x in X) for ss in combinations(range(6),k)) for k in (3,4)}
NEG=float('-inf')
MODES={'stable':('AAA','333'),'source':('ABA','333'),'return':('AAA','343'),'outside':('AAA','353'),'both':('ABA','353')}
ARMS=('passive_scratch','passive_recall','active_scratch','active_recall','active_guard')
def pattern(rng,r):
    if r=='A': bits=[rng.random()<p for p in (.04,.12,.30)]
    else:
        shock=rng.random()<.75; bits=[shock^(rng.random()<.03),shock^(rng.random()<.06),rng.random()<.08]
    return sum(int(b)<<j for j,b in enumerate(bits))
def dist(h):
    c=[1]*8
    for e in h[-16:]: c[e]+=1
    return [v/sum(c) for v in c]
def logadd(a,b):
    m=max(a,b); return m if m==NEG else m+log(exp(a-m)+exp(b-m))
def fresh(rows):
    out=[]
    for k in (3,4):
        for p in PROJ[k]:
            a=[0.]*(1<<k); b=a.copy()
            for i,l0,l1 in rows: a[p[i]]+=l0; b[p[i]]+=l1
            z=[logadd(u,v) for u,v in zip(a,b)]
            if NEG not in z: out.append((log(.425/len(PROJ[k]))+sum(q-log(2) for q in z),p,tuple(exp(v-q) for v,q in zip(b,z))))
    out.append((log(.15)+sum(logadd(a,b)-log(2) for _,a,b in rows),None,None)); return out
def posterior(models,rows,archive=()):
    if archive:
        models=[(e+log(.65),p,v) for e,p,v in models]+[(log(.35/len(archive))+sum((a,b)[r[i]] for i,a,b in rows),tuple(range(64)),r) for r in archive]
    m=max(e for e,_,_ in models); ws=[exp(e-m) for e,_,_ in models]; z=sum(ws)
    return [(w/z,p,v) for w,(_,p,v) in zip(ws,models)]
def prob(models,i): return sum(w*(.5 if p is None else v[p[i]]) for w,p,v in models)
def candidate(rows):
    w,p,v=max(posterior(fresh(rows),rows),key=lambda m:m[0])
    if p is None or w<.5 or min(max(q,1-q) for q in v)<.8: return None
    return tuple(int(v[p[i]]>=.5) for i in range(64))
def blank(): return dict(correct=0,wrong=0,abstain=0,forced_correct=0,guard_open=0)
def verify(row,y):
    i,a,b=row; return (i,NEG,b) if y else (i,a,NEG)
def compatible(rule,rows): return all((a,b)[rule[i]]!=NEG for i,a,b in rows)
def episode(arm,initial,pool,hold,truth,archive):
    rows=list(initial); available=list(pool); checks={r:0 for r in archive}
    for _ in range(4):
        f=posterior(fresh(rows),rows); survivors=[r for r in archive if compatible(r,rows)]
        if arm.startswith('passive'): chosen=available[0]
        else:
            def rank(row):
                i=row[0]; q=prob(f,i)
                if survivors and arm!='active_scratch':
                    # Challenge the most likely recalled rule against fresh hypotheses.
                    best=max(survivors,key=lambda r:sum((a,b)[r[j]] for j,a,b in rows))
                    return (q if best[i]==0 else 1-q,q*(1-q),-i)
                return (q*(1-q),0,-i)
            chosen=max(available,key=rank)
        available.remove(chosen); i=chosen[0]; q=prob(f,i)
        for r in survivors:
            if r[i]==truth[i] and (q if r[i]==0 else 1-q)>=.4: checks[r]+=1
        rows.append(verify(chosen,truth[i]))
    eligible=[r for r in archive if compatible(r,rows) and checks[r]>=2]
    use=() if arm.endswith('scratch') else eligible if arm=='active_guard' else archive
    models=posterior(fresh(rows),rows,use); s=blank(); s['guard_open']=bool(eligible) if arm=='active_guard' else 0
    for i in hold:
        q=prob(models,i); s['forced_correct']+=int(q>=.5)==truth[i]
        p=1 if q>=.95 else 0 if q<=.05 else None
        s['abstain' if p is None else 'correct' if p==truth[i] else 'wrong']+=1
    return s

def run(seeds=40):
    stats={m:{str(b):{a:blank() for a in ARMS} for b in range(12)} for m in MODES}; admissions={m:dict(accepted=0,incorrect=0,rejected=0,duplicate=0) for m in MODES}
    for mi,(mode,(rs,ks)) in enumerate(MODES.items()):
        for seed in range(seeds):
            rng=Random(620071+mi*10000+seed); h=[pattern(rng,'A') for _ in range(96)]; archive=[]; rules={k:rng.sample(range(6),k) for k in (3,4,5)}
            for block in range(12):
                phase=block//4; r=rs[phase]; ss=rules[int(ks[phase])]
                truth=tuple(sum(x[s] for s in ss)%2 if seed%2==0 else (sum(x[s] for s in ss[:-2])%2)^(x[ss[-2]]&x[ss[-1]]) for x in X)
                order=list(range(64)); rng.shuffle(order); raw=[]; errors=[]; p=dist(h)
                for i in order[:36]:
                    e=pattern(rng,r); v=7*truth[i]^e; raw.append((i,log(p[v]),log(p[v^7]))); errors.append(e)
                # Common archive training AFTER scoring: 24 fit observations and 12 disjoint challenges.
                # Four early noisy observations + four selected verified labels for EVERY arm.
                for arm in ARMS:
                    result=episode(arm,raw[:4],raw[4:16],order[36:],truth,archive)
                    for k,v in result.items(): stats[mode][str(block)][arm][k]+=v
                fit=raw[:4]+raw[16:]; fit=[verify(row,truth[row[0]]) if j%4==3 else row for j,row in enumerate(fit)]
                rule=candidate(fit); d=admissions[mode]
                if rule is not None:
                    if any(rule[i]!=truth[i] for i in order[4:16]): d['rejected']+=1
                    elif rule in archive: d['duplicate']+=1
                    elif len(archive)<8: archive.append(rule); d['accepted']+=1; d['incorrect']+=rule!=truth
                # Identical eventual calibration feedback, regardless of early query choices.
                h.extend(errors[j] for j in range(36) if 4<=j<16 or j%4==3)
    for blocks in stats.values():
        for group in blocks.values():
            for s in group.values(): assert s['correct']+s['wrong']+s['abstain']==seeds*28
    return dict(episodes=seeds*len(MODES),blocks_per_episode=12,early_noisy=4,early_verified=4,holdout=28,stats=stats,admissions=admissions,provider_calls=0)
if __name__=='__main__': print(json.dumps(run(),sort_keys=True))
