"""M10.2 holdout: authored Portuguese dialogue cases with ambiguous/absent anchors.
All fictional; no real user history. Gold labels are for retrieval scoring only.
Frozen before evaluating the M10.1 anchor policy on this corpus.
"""
from random import Random

# Each case has 3 designated supporting turns, 2 competing distractors,
# prior query context, and a fixed intended question. The turns are not a
# semantic parser training set. Retrieval of the 3 turns is not answer accuracy.
CASES=(
 ("indirect", "unique", (
  "Minha cadela Brisa está ficando com a tia Celina enquanto viajo.",
  "A Celina deixou a Brisa na clínica veterinária do bairro.",
  "O telefone da clínica veterinária do bairro termina em 4821."),
  ("A clínica do centro mudou de telefone, agora termina em 9107.",
   "A cadela Luna está na clínica do centro."),
  "Falei com você sobre a Brisa. Qual é o final do telefone do lugar onde ela está?"),
 ("indirect", "common", (
  "O João da oficina está cuidando da minha bicicleta.",
  "Ele guardou a bicicleta no depósito do mercado.",
  "O portão do depósito do mercado abre com o código 537."),
  ("O João do mercado emprestou a bicicleta ao Pedro.",
   "O portão da oficina abre com o código 735."),
  "Sobre a minha bicicleta que ficou com o João da oficina: qual é o código do lugar onde está guardada?"),
 ("indirect", "implicit", (
  "O instrumento que uso nas aulas é um osciloscópio.",
  "Deixei o osciloscópio na bancada da sala de eletrônica.",
  "A bancada da sala de eletrônica está reservada até quinta."),
  ("O multímetro está na bancada da sala de informática.",
   "A bancada da sala de informática está reservada até terça."),
  "Até quando está reservado o lugar onde deixei o instrumento que uso para dar aula?"),
 ("temporal", "unique", (
  "Comprei a Kombi que apelidei de Estrela.",
  "Quando chegou, a Estrela tinha a pintura bege.",
  "Depois de passar pela funilaria, ficou verde."),
  ("A Kombi do vizinho era verde e foi pintada de bege.",
   "Hoje o vizinho comentou que vai vender a Kombi."),
  "Quero falar da Estrela. Que cor ela tinha quando chegou e como ficou depois?"),
 ("temporal", "common", (
  "A Marina do escritório trocou de celular.",
  "O aparelho anterior da Marina do escritório era preto.",
  "O novo é branco."),
  ("A Marina da escola comprou um celular preto.",
   "O aparelho branco da Marina da escola quebrou."),
  "Qual era a cor do telefone da Marina do escritório antes da troca, e qual é a atual?"),
 ("temporal", "implicit", (
  "A entrega da peça que encomendei ficou marcada para segunda de manhã.",
  "A transportadora adiou essa entrega para quarta.",
  "Hoje confirmaram que ela chega sexta à tarde."),
  ("A entrega do pedido do meu irmão chega quarta.",
   "A transportadora entrega outra peça na segunda à tarde."),
  "Em que dia ficou mesmo a chegada da minha encomenda, e quais eram os dois dias anteriores?"),
 ("collection", "unique", (
  "A Irene tem um gato chamado Tico.",
  "Ela também adotou a gata Amora.",
  "O terceiro felino da Irene é o Simba."),
  ("A gata Amora da Sandra não é a mesma da Irene.",
   "O cão da Irene chama-se Bob."),
  "Quais são todos os gatos da Irene?"),
 ("collection", "common", (
  "O Carlos do laboratório tem uma fonte de bancada.",
  "Além disso ele possui um gerador de funções.",
  "O terceiro instrumento do Carlos do laboratório é um multímetro."),
  ("O Carlos da oficina tem um multímetro e uma furadeira.",
   "O gerador de funções da escola pertence à Ana."),
  "Liste os três instrumentos do Carlos que trabalha no laboratório."),
 ("collection", "implicit", (
  "Na caixa de ferramentas que ganhei do meu pai há um alicate.",
  "Também veio uma chave de fenda.",
  "Por último, encontrei uma trena dentro dela."),
  ("Na caixa de ferramentas do vizinho há um alicate e uma serra.",
   "Ganhei uma chave inglesa do meu irmão."),
  "O que veio naquela caixa que ganhei do meu pai?"),
 ("conflict", "unique", (
  "O barco que apelidei de Aruana apresentou um vazamento.",
  "A primeira vistoria da Aruana apontou problema na mangueira.",
  "Já o segundo vistoriador afirmou que era uma junta, não a mangueira."),
  ("No barco do Paulo o vazamento era numa junta.",
   "A mangueira da lancha do Pedro foi substituída."),
  "Os dois profissionais concordaram sobre a causa do vazamento da Aruana?"),
 ("conflict", "common", (
  "O Pedro da manutenção verificou o computador da sala de reuniões.",
  "Segundo o Pedro, o defeito do computador da sala de reuniões estava na memória.",
  "O outro técnico afirmou que a fonte era a culpada, e descartou a memória."),
  ("O Pedro do suporte resolveu um defeito de memória em outro computador.",
   "A fonte do computador da recepção foi trocada."),
  "Quais foram os dois diagnósticos conflitantes do computador da sala de reuniões?"),
 ("conflict", "implicit", (
  "O equipamento que usamos para medir a corrente começou a apresentar leituras estranhas.",
  "Uma pessoa disse que o sensor estava descalibrado.",
  "Outra pessoa disse que o erro era do circuito de referência, não do sensor."),
  ("O sensor do equipamento de pressão foi calibrado.",
   "O circuito de referência do aparelho de tensão apresentou falha."),
  "Naquele problema de medição de corrente, quais foram as explicações diferentes?"),
)

def fixture(n,seed):
    rng=Random(seed)
    chunks=[]; tasks=[]
    for i,(group,condition,turns,decoys,query) in enumerate(CASES):
        # Alternating adjacent and remote layouts, fixed before retrieval.
        tagged=[(f"{i}:{j}",text) for j,text in enumerate(turns)]
        # Preserve chronology: do not shuffle the three turns. The last one is
        # separated by interleaved other topics for half the cases.
        if i%2==0: chunks.append(tagged)
        else:
            chunks.append(tagged[:2])
            chunks.append([tagged[2]])
        chunks.extend([[(None,t)] for t in decoys])
        tasks.append(dict(group=group,condition=condition,query=query,tags=[t for t,_ in tagged]))
    # Preserve per-case chronology by random interleaving of chunk groups.
    names=("João","Marina","Carlos","Pedro","Ana","Paulo","Sandra","Irene")
    places=("oficina","mercado","escola","laboratório","clínica","escritório","recepção","depósito")
    subjects=("carro","bicicleta","gato","aparelho","computador","fonte","peça","sensor")
    colors=("preto","branco","verde","azul","vermelho","bege")
    fillers=(
     "{name} passou pela {place} e perguntou se o {subject} estava pronto.",
     "O {subject} de {name} ficou na {place} até amanhã.",
     "{name} disse que o {subject} era {color}, mas não tinha certeza.",
     "Hoje conversei com {name} na {place} sobre o {subject}.",
     "O técnico da {place} perguntou a {name} sobre a entrega do {subject}.",
    )
    remaining=n-sum(map(len,chunks))
    if remaining<0:raise ValueError("insufficient corpus")
    for j in range(remaining):
        text=fillers[j%len(fillers)].format(name=rng.choice(names),place=rng.choice(places),subject=rng.choice(subjects),color=rng.choice(colors))
        chunks.append([(None,text)])
    rng.shuffle(chunks)
    # Sort only slots occupied by the same case's gold chunks, keeping all
    # other positions unchanged. This preserves before/after direction.
    for i in range(len(CASES)):
        slots=[k for k,c in enumerate(chunks) if c[0][0] is not None and c[0][0].split(":")[0]==str(i)]
        ordered=sorted((chunks[k] for k in slots),key=lambda c:int(c[0][0].split(":")[1]))
        for k,c in zip(slots,ordered):chunks[k]=c
    texts=[];pos={}
    for chunk in chunks:
        for tag,text in chunk:
            if tag is not None:pos[tag]=len(texts)
            texts.append(text)
    assert len(texts)==n
    for task in tasks:
        task["required"]=[pos[t] for t in task.pop("tags")]
        assert task["required"]==sorted(task["required"])
    return texts,tasks

def audit():
    from collections import Counter
    for n in (1000,5000):
        for seed in (102201,102202):
            texts,tasks=fixture(n,seed)
            assert (texts,tasks)==fixture(n,seed)
            assert len(tasks)==12 and sum(len(t["required"]) for t in tasks)==36
            assert Counter(t["group"] for t in tasks)==dict.fromkeys(("indirect","temporal","collection","conflict"),3)
            assert Counter(t["condition"] for t in tasks)==dict.fromkeys(("unique","common","implicit"),4)
            assert len({j for t in tasks for j in t["required"]})==36
    return {"fixture_audit":True,"cases":12,"corpora":4,"provider_calls":0}

if __name__=="__main__":
    import json
    print(json.dumps(audit(),sort_keys=True))
