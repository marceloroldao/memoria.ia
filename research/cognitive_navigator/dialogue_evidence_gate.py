"""M10.0: conversational evidence retrieval gate, no provider or domain grammar."""
import json, math
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from random import Random
from time import perf_counter_ns
from memoria_resolutiva.structural_observation import StructuralObservationStore
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.textual import tokenize
from .scale_m2 import ingest,SCOPE
from .evidence_path import RefinedNavigator

K=12
SIZES=(1000,5000)
ARMS=("bm25","temporal","bridge","combined")
SEEDS=(100001,100002,100003)
GROUPS=("indirect","temporal","collection","conflict")

def fixture(n,seed):
    rng=Random(seed)
    def label(prefix):return prefix+format(rng.getrandbits(40),"010x")
    chunks=[]; tasks=[]
    for i in range(24):
        group=GROUPS[i%4]
        owner=label("Pessoa"); obj=label("Objeto"); place=label("Local"); val=label("Valor"); old=label("Antigo")
        other=label("Outro"); rival=label("Rival")
        if group=="indirect":
            facts=[f"{owner} adotou um cão chamado {obj}.",f"Hoje {obj} ficou hospedado no {place}.",f"A recepção do {place} atende pelo ramal {val}."]
            context=f"Estávamos conversando sobre o cachorro de {owner}."
            question="Qual número devo discar para falar com a recepção onde ele está?"
            decoys=[f"O cachorro {other} está no {rival}.",f"O ramal da recepção do {rival} é {old}."]
        elif group=="temporal":
            facts=[f"{owner} comprou o carro {obj}.",f"Na entrega, {obj} era vermelho.",f"Depois da pintura, ficou azul."]
            context=f"Quero retomar a conversa sobre o automóvel {obj}, de {owner}."
            question="Como ele era antes da reforma e como ficou?"
            decoys=[f"{other} pintou o carro {rival} de verde.",f"Antes da reforma o carro {rival} era branco."]
        elif group=="collection":
            facts=[f"{owner} cuida do gato {obj}.",f"Ela também adotou {other}, outro felino.",f"O terceiro gato dela se chama {val}."]
            context=f"Falávamos dos animais de {owner}."
            question="Quais são todos os felinos que ela tem?"
            decoys=[f"{rival} tem o gato {place}.",f"Os felinos de {rival} ficam no quintal."]
        else:
            facts=[f"{owner} relatou que seu aparelho {obj} parou de funcionar.",f"Um técnico afirma que a falha do {obj} é na fonte.",f"Outro técnico diz que o defeito está na placa, não na fonte."]
            context=f"Sobre aquele aparelho {obj} de {owner}."
            question="Os diagnósticos dos técnicos concordam? Qual foi a divergência?"
            decoys=[f"O técnico consertou a fonte do aparelho {other}.",f"A placa de {rival} foi trocada."]
        # Two independent chronological layouts; some links deliberately remote.
        indices=[]
        for j,text in enumerate(facts):
            tag=f"{i}:{j}"
            if group=="indirect" and j==2:
                chunks.append([(tag,text)])
            else:
                indices.append((tag,text))
        chunks.append(indices)
        chunks.extend([[(None,t)] for t in decoys])
        tasks.append(dict(group=group,query=context+" "+question,tags=[f"{i}:{j}" for j in range(3)]))
    rng.shuffle(chunks)
    used=sum(len(c) for c in chunks)
    # Scale with naturalistic but synthetic distractors, not random numeric words.
    for i in range(n-used):
        name=label("Pessoa"); item=label("Item")
        t=(f"{name} mencionou que o cachorro {item} voltou da consulta.",
           f"{name} perguntou se a oficina havia terminado a pintura do carro {item}.",
           f"O técnico informou a {name} que a placa do aparelho {item} estava em análise.",
           f"{name} ligou para a recepção do local {item} e pediu informações.",
           f"{name} levou o gato {item} ao veterinário.")[i%5]
        chunks.append([(None,t)])
    rng.shuffle(chunks)
    texts=[]; positions={}
    for chunk in chunks:
        for tag,text in chunk:
            if tag is not None:positions[tag]=len(texts)
            texts.append(text)
    assert len(texts)==n
    for task in tasks:
        task["required"]=[positions[t] for t in task.pop("tags")]
    return texts,tasks

class Lexical:
    def __init__(self,texts):
        self.docs=[Counter(tokenize(t)) for t in texts]
        self.n=len(texts);self.lengths=[sum(d.values()) for d in self.docs]
        self.avg=sum(self.lengths)/self.n
        self.post=defaultdict(list)
        for i,d in enumerate(self.docs):
            for w in d:self.post[w].append(i)
        self.idf={w:math.log1p((self.n-len(p)+.5)/(len(p)+.5)) for w,p in self.post.items()}
    def scores(self,query):
        out=defaultdict(float)
        for w in sorted(set(tokenize(query))):
            for i in self.post.get(w,()):
                count=self.docs[i][w]; norm=1.2*(.25+.75*self.lengths[i]/self.avg)
                out[i]+=self.idf[w]*count*2.2/(count+norm)
        return out
    def rank(self,query):
        scores=self.scores(query)
        return sorted(scores,key=lambda i:(-scores[i],i)),scores

def select(nav,lex,query,arm,tid_by_seq,seq_by_tid):
    ranked,scores=lex.rank(query)
    if arm=="bm25":return ranked[:K],0
    seeds=ranked[:4]; result=list(seeds); operations=0
    temporal=[]
    if arm in ("temporal","combined"):
        temporal=sorted({j for i in seeds for j in range(max(0,i-2),min(lex.n,i+3)) if j not in seeds},
                        key=lambda j:(min(abs(j-i) for i in seeds),-scores.get(j,0),j))
    bridge=[]
    if arm in ("bridge","combined"):
        # Candidate expansion via real trajectory address postings and witness gate.
        # No names, question roles, gold evidence, semantic labels or regex rules.
        candidates={}
        for i in seeds:
            rare=sorted((w for w in lex.docs[i] if 2<=len(lex.post[w])<=12),key=lambda w:(len(lex.post[w]),w))[:4]
            for w in rare:
                packet=nav.refine_text(w);operations+=1
                assert packet["status"] in ("candidates","unresolved")
                for m in packet["matches"]:
                    j=seq_by_tid[m["trajectory_id"]]
                    if j not in seeds:
                        candidates[j]=min(candidates.get(j,1000),len(lex.post[w]))
        bridge=sorted(candidates,key=lambda j:(candidates[j],-scores.get(j,0),j))
    streams=[x for x in (temporal,bridge) if x]
    # Interleave sources to avoid letting either dominate all available slots.
    for k in range(max(map(len,streams),default=0)):
        for stream in streams:
            if k<len(stream) and stream[k] not in result and len(result)<K:result.append(stream[k])
    for j in ranked:
        if len(result)>=K:break
        if j not in result:result.append(j)
    return result,operations

def run(n,seed):
    texts,tasks=fixture(n,seed)
    with TemporaryDirectory(prefix="mcn-dialogue-") as tmp:
        root=Path(tmp)
        raw=StructuralObservationStore(root/"raw",backend="sqlite",allow_fallback=False)
        ids=[ingest(raw,t,i) for i,t in enumerate(texts)]
        rows=raw.ordered_from(0)
        index=StructuralTrajectoryIndex();index.sync_observations(raw)
        snapshot=index.snapshot()
        tid_by_seq={t.sequence:t.trajectory_id for t in snapshot}
        seq_by_tid={v:k for k,v in tid_by_seq.items()}
        assert len(tid_by_seq)==n
        lex=Lexical(texts)
        stats={a:{g:dict(queries=0,complete=0,retrieved_gold=0,required_gold=0,documents=0,words=0,ns=0,operations=0) for g in GROUPS} for a in ARMS}
        details=[]
        for task in tasks:
            required=set(task["required"])
            record={"group":task["group"],"arms":{}}
            for a in ARMS:
                t=perf_counter_ns()
                # Same immutable host snapshot. Construction cost recorded separately.
                nav=RefinedNavigator(index,hierarchy_id=SCOPE,observations=rows,max_calls=128,max_rows=64,max_seconds=120)
                init_ns=perf_counter_ns()-t
                t=perf_counter_ns()
                selected,ops=select(nav,lex,task["query"],a,tid_by_seq,seq_by_tid)
                assert len(selected)<=K and len(selected)==len(set(selected))
                for j in selected:
                    w=nav.witnesses(tid_by_seq[j])
                    assert w["status"]=="observed" and w["observation_id"]==ids[j] and w["source_text"]==texts[j]
                ns=perf_counter_ns()-t
                count=len(required&set(selected));s=stats[a][task["group"]]
                s["queries"]+=1;s["complete"]+=int(count==len(required));s["retrieved_gold"]+=count;s["required_gold"]+=len(required)
                s["documents"]+=len(selected);s["words"]+=sum(len(texts[j].split()) for j in selected);s["ns"]+=ns;s["operations"]+=ops+len(selected)
                record["arms"][a]=dict(complete=count==len(required),retrieved=count,init_ns=init_ns,query_ns=ns)
            details.append(record)
        assert index.snapshot()==snapshot and raw.ordered_from(0)==rows
    return dict(records=n,seed=seed,queries=len(tasks),stats=stats,cases=details,logical_memory_unchanged=True)

def main():
    results=[run(n,seed) for n in SIZES for seed in SEEDS]
    print(json.dumps(dict(protocol="mcn-dialogue-evidence-v1",provider_calls=0,results=results),sort_keys=True))
if __name__=="__main__":main()
