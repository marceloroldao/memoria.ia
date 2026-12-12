"""Portuguese synthetic long-history retrieval. Shared deterministic reader; no LLM."""
import json, re, sys, pickle
from collections import defaultdict
from random import Random
from time import perf_counter
from statistics import median
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize
from scipy.sparse import csr_matrix
try:
    from .exception_learning import X, REGIONS, FULL, posterior, probability
except ImportError:
    from exception_learning import X, REGIONS, FULL, posterior, probability

ARMS=('bm25','dense_lsa','temporal','mcn')
MODES=('stable','structured','random8','global','outside')
TEMPLATES=(
 'No ciclo {e:03d}, a unidade {m:03d} passou por uma inspeção de rotina. Na configuração {i:02d}, a equipe registrou resultado {y}. A observação foi confirmada e inserida no histórico operacional para futuras consultas.',
 'Durante a verificação da unidade {m:03d}, no ciclo {e:03d}, o operador examinou a configuração {i:02d}. O resultado confirmado foi {y}. Este relato descreve a condição observada naquele momento, antes da próxima revisão.',
 'A equipe concluiu a análise da configuração {i:02d} da unidade {m:03d} no ciclo {e:03d}. Resultado {y}, conforme a evidência registrada. O relatório permanece arquivado junto aos demais eventos da operação.'
)
PAT=(re.compile(r'unidade (\d+)'),re.compile(r'ciclo (\d+)'),re.compile(r'configuração (\d+)'),re.compile(r'resultado (?:confirmado foi )?(\d)',re.I))
def parse(text): return tuple(int(p.search(text).group(1)) for p in PAT)
def render(row,j):
    m,e,i,y=row; return TEMPLATES[j%len(TEMPLATES)].format(m=m,e=e,i=i,y=y)
def fixture(n):
    rng=Random(661014); bases={}; current=[]; queries=[]
    for m in range(60):
        rr=Random(661371+m); mode=MODES[m%5]; ss=rr.sample(range(6),3)
        base=tuple(sum(x[s] for s in ss)%2 for x in X); bases[m]=base
        delta={'stable':0,'structured':rr.choice(REGIONS),'random8':sum(1<<i for i in rr.sample(range(64),8)), 'global':FULL,'outside':sum(1<<i for i in rr.sample(range(64),24))}[mode]
        truth=tuple(v^((delta>>i)&1) for i,v in enumerate(base)); order=list(range(64)); rr.shuffle(order)
        current.extend((m,100,i,truth[i]) for i in order[:16])
        for typ,inds in [('observed',order[:8]),('unseen',order[40:48])]:
            for i in inds:
                q=f'Qual é o resultado esperado para a configuração {i:02d} da unidade {m:03d} no ciclo 100? Considere a condição atual e não os relatórios anteriores.'
                queries.append((q,mode,m,i,truth[i],typ))
    old=[]
    for _ in range(n-len(current)):
        m=rng.randrange(60); e=rng.randrange(100); i=rng.randrange(64); old.append((m,e,i,bases[m][i]^int(rng.random()<.25)))
    docs=[render(row,j) for j,row in enumerate(old+current)]
    return bases,docs,queries

def top(scores,k):
    return np.lexsort((-np.arange(len(scores)),-scores))[:k]
def evidence(ids,docs,bases,m):
    seen=flips=0
    for j in ids:
        a,e,i,y=parse(docs[j])
        if (a,e)!=(m,100): continue
        bit=1<<i; seen|=bit; flips=(flips&~bit)|((y^bases[m][i])<<i)
    return seen,flips
def read(seen,flips,base,i):
    if (seen>>i)&1: return base[i]^((flips>>i)&1)
    q=probability(posterior(seen,flips),i)
    return base[i]^int(q>=.95) if q>=.95 or q<=.05 else None
def run(n):
    bases,docs,queries=fixture(n); N=len(docs); build={}; start=perf_counter()
    vec=TfidfVectorizer(token_pattern=r'(?u)\b\w+\b',use_idf=False,norm=None,dtype=np.float64)
    counts=vec.fit_transform(docs).tocsr(); length=np.asarray(counts.sum(axis=1)).ravel(); avg=length.mean(); df=np.asarray((counts>0).sum(axis=0)).ravel(); idf=np.log1p((N-df+.5)/(df+.5))
    bm=counts.copy(); r=np.repeat(np.arange(N),np.diff(bm.indptr)); bm.data=(bm.data*2.2/(bm.data+1.2*(.25+.75*length[r]/avg)))*idf[bm.indices]; bm=bm.tocsr()
    build['bm25']=perf_counter()-start
    start=perf_counter(); dv=TfidfVectorizer(token_pattern=r'(?u)\b\w+\b',ngram_range=(1,2),min_df=2,dtype=np.float32); mat=dv.fit_transform(docs); svd=TruncatedSVD(n_components=64,random_state=661); emb=normalize(svd.fit_transform(mat)); build['dense_lsa']=perf_counter()-start
    start=perf_counter(); scope=defaultdict(list)
    for j,text in enumerate(docs): scope[parse(text)[:2]].append(j)
    build['temporal']=perf_counter()-start
    start=perf_counter(); states={}
    for text in docs:
        m,e,i,y=parse(text); seen,flips=states.get((m,e),(0,0)); bit=1<<i; states[m,e]=(seen|bit,(flips&~bit)|((y^bases[m][i])<<i))
    build['mcn']=perf_counter()-start
    stats={a:{t:{m:dict(correct=0,wrong=0,abstain=0) for m in MODES} for t in ('observed','unseen')} for a in ARMS}; times={a:[] for a in ARMS}; retained={a:0 for a in ARMS}; words={a:0 for a in ARMS}
    for qi,(q,mode,m,i,y,typ) in enumerate(queries):
        preds={}
        for a in ARMS[qi%4:]+ARMS[:qi%4]:
            start=perf_counter()
            if a=='bm25':
                qv=vec.transform([q]); scores=np.asarray((bm@qv.T).toarray()).ravel(); ids=top(scores,16); seen,flips=evidence(ids,docs,bases,m)
            elif a=='dense_lsa':
                qv=normalize(svd.transform(dv.transform([q])))[0]; scores=emb@qv; ids=top(scores,16); seen,flips=evidence(ids,docs,bases,m)
            elif a=='temporal':
                entity=int(PAT[0].search(q).group(1)); epoch=int(PAT[1].search(q).group(1)); inp=int(PAT[2].search(q).group(1)); ids=sorted(scope[entity,epoch],key=lambda j:(parse(docs[j])[2]==inp,j),reverse=True)[:16]; seen,flips=evidence(ids,docs,bases,m)
            else:
                entity=int(PAT[0].search(q).group(1)); epoch=int(PAT[1].search(q).group(1)); seen,flips=states[entity,epoch]; ids=[]
            p=read(seen,flips,bases[m],i); times[a].append(perf_counter()-start); preds[a]=p
            retained[a]+=seen.bit_count(); words[a]+=sum(len(docs[j].split()) for j in ids)
            s=stats[a][typ][mode]; s['abstain' if p is None else 'correct' if p==y else 'wrong']+=1
        assert preds['temporal']==preds['mcn']
    indexes={'bm25':len(pickle.dumps((vec,bm),protocol=5)),'dense_lsa':len(pickle.dumps((dv,svd,emb),protocol=5)),'temporal':len(pickle.dumps(dict(scope),protocol=5)),'mcn':len(pickle.dumps(states,protocol=5))}
    return dict(records=n,word_count=sum(len(d.split()) for d in docs),utf8_bytes=sum(len(d.encode()) for d in docs),questions=len(queries),stats=stats,retained_avg={a:retained[a]/len(queries) for a in ARMS},retrieved_words_avg={a:words[a]/len(queries) for a in ARMS},median_ms={a:median(t)*1000 for a,t in times.items()},p95_ms={a:sorted(t)[int(.95*len(t))-1]*1000 for a,t in times.items()},index_bytes=indexes,build_seconds=build,provider_calls=0)
if __name__=='__main__': print(json.dumps([run(n) for n in (3000,30000)],sort_keys=True))
