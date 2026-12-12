"""Controlled retrieval + shared M6.4 inference; no LLM or embeddings."""
from collections import defaultdict
from math import log
from random import Random
from time import perf_counter_ns
from statistics import median
import json, pickle, heapq
try:
    from .exception_learning import X, REGIONS, FULL, posterior, probability
except ImportError:
    from exception_learning import X, REGIONS, FULL, posterior, probability
MODES=('stable','structured','random8','global','outside')
ARMS=('bm25_top8','bm25_top32','bm25_top128','scoped_rag_top8','scoped_rag_top16','mcn')
def fixture(n):
    rng=Random(651114); bases={}; current=[]; queries=[]
    for m in range(100):
        rr=Random(651301+m); mode=MODES[m%5]; ss=rr.sample(range(6),3)
        base=tuple(sum(x[s] for s in ss)%2 for x in X); bases[m]=base
        delta={'stable':0,'structured':rr.choice(REGIONS),'random8':sum(1<<i for i in rr.sample(range(64),8)), 'global':FULL,'outside':sum(1<<i for i in rr.sample(range(64),24))}[mode]
        truth=tuple(v^((delta>>i)&1) for i,v in enumerate(base)); order=list(range(64)); rr.shuffle(order)
        current.extend((m,100,i,truth[i]) for i in order[:16]); queries.extend((mode,m,i,truth[i],typ) for typ,idx in [('observed',order[:16]),('unseen',order[40:])] for i in idx)
    old=[]
    for j in range(n-len(current)):
        m=rng.randrange(100); e=rng.randrange(100); i=rng.randrange(64)
        y=bases[m][i]^int(rng.random()<.25); old.append((m,e,i,y))
    return bases,old+current,queries

def tokens(row): return tuple((j,v) for j,v in enumerate(row[:3]))
def build(rows,bases):
    start=perf_counter_ns(); inv=defaultdict(list); scope=defaultdict(list)
    for j,row in enumerate(rows):
        for t in tokens(row): inv[t].append(j)
        scope[row[:2]].append(j)
    rag_ns=perf_counter_ns()-start
    start=perf_counter_ns(); states={}
    for m,e,i,y in rows:
        seen,flips=states.get((m,e),(0,0)); bit=1<<i
        states[m,e]=(seen|bit,(flips&~bit)|((y^bases[m][i])<<i))
    mcn_ns=perf_counter_ns()-start
    return inv,scope,states,rag_ns,mcn_ns

def retrieve(inv,rows,m,i,k):
    scores={}; n=len(rows)
    # BM25 for fixed length, unique field tokens; term frequency and length factor cancel.
    for t in ((0,m),(1,100),(2,i)):
        posting=inv.get(t,()); w=log(1+(n-len(posting)+.5)/(len(posting)+.5))
        for j in posting: scores[j]=scores.get(j,0.)+w
    return heapq.nlargest(k,scores,key=lambda j:(scores[j],j))

def evidence(ids,rows,bases,m):
    seen=flips=0
    for j in ids:
        a,e,i,y=rows[j]
        if (a,e)!=(m,100): continue
        bit=1<<i; seen|=bit; flips=(flips&~bit)|((y^bases[m][i])<<i)
    return seen,flips

def read(seen,flips,base,i):
    if seen>>i&1: return base[i]^((flips>>i)&1)
    q=probability(posterior(seen,flips),i)
    return base[i]^int(q>=.95) if q>=.95 or q<=.05 else None

def run(n):
    bases,rows,queries=fixture(n); inv,scope,states,rag_ns,mcn_ns=build(rows,bases)
    stats={a:{t:{m:dict(correct=0,wrong=0,abstain=0,retained=0) for m in MODES} for t in ('observed','unseen')} for a in ARMS}; times={a:[] for a in ARMS}
    for qi,(mode,m,i,y,typ) in enumerate(queries):
        qarms=ARMS[qi%len(ARMS):]+ARMS[:qi%len(ARMS)]; results={}
        for a in qarms:
            start=perf_counter_ns()
            if a.startswith('bm25'):
                ids=retrieve(inv,rows,m,i,int(a.split('top')[1])); seen,flips=evidence(ids,rows,bases,m)
            elif a.startswith('scoped'):
                k=int(a.split('top')[1]); ids=heapq.nlargest(k,scope[m,100],key=lambda j:(rows[j][2]==i,j)); seen,flips=evidence(ids,rows,bases,m)
            else: seen,flips=states[m,100]
            p=read(seen,flips,bases[m],i); times[a].append(perf_counter_ns()-start)
            s=stats[a][typ][mode]; s['retained']+=seen.bit_count(); s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1; results[a]=p
        assert results['mcn']==results['scoped_rag_top16']
    raw_bytes=len(pickle.dumps((bases,rows),protocol=5))
    indexes={'rag_bm25_and_scope':len(pickle.dumps((dict(inv),dict(scope)),protocol=5)), 'rag_scope_only':len(pickle.dumps(dict(scope),protocol=5)), 'mcn_state':len(pickle.dumps(states,protocol=5))}
    return dict(events=n,queries=len(queries),stats=stats,build_ms={'rag':rag_ns/1e6,'mcn':mcn_ns/1e6},median_query_us={a:median(v)/1e3 for a,v in times.items()},p95_query_us={a:sorted(v)[int(.95*len(v))-1]/1e3 for a,v in times.items()},raw_bytes=raw_bytes,index_bytes=indexes,provider_calls=0)

if __name__=='__main__':
    import sys
    sizes=list(map(int,sys.argv[1:])) or [10000,100000]
    print(json.dumps([run(n) for n in sizes],sort_keys=True))
