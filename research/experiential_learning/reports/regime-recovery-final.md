# Recuperação de padrões na Memoria.ia

## Estado em 30 de novembro de 2026

Nas 32 sementes reservadas, a Memoria.ia retomou um padrão conhecido
**1,24 observação mais cedo**, em média, quando pôde identificar a recorrência
pela memória de modos confirmados. A comparação manteve a mesma regra de
adaptação recente nos dois lados. Isso confirma o ganho dentro do simulador.
Ao surgir um padrão novo, a regra às vezes antecipou uma resposta antiga
incorreta. A política original de decaimento continua registrada como
resultado negativo.

## Baseline e protocolo

- Baseline [`f219166`](https://github.com/marceloroldao/memoria.ia/commit/f21916611044a4aa7681e8dc61e6f98fe8fcec64),
  ponta de partida `5c8b1fd` e BDR Atomic nativo
  `317882a00f041fc1568ff986af8016b09453f21a` (RC4).
- Os 11 testes originais passaram. Nas 32 sementes originais, as métricas
  funcionais e o CSV coincidiram com os artefatos versionados. As latências
  diferiram entre execuções. Nenhum arquivo da baseline foi alterado.
- Quatro prefixos opacos são intercalados por semente. Cada prefixo passa por
  A→B→A ou A→B→C, em regimes de 12 a 24 ocorrências locais, com ruído de 0%,
  20% ou 35%. As sementes 2000–2007 foram usadas para desenvolvimento.
  As sementes 3000–3031 foram usadas uma vez na avaliação reservada.
- O modelo histórico reutiliza a política da baseline com meia-vida de seis
  ocorrências do próprio prefixo. A primeira ablação mantém a política e
  reinicia apenas a projeção na troca real informada pelo simulador. Esse
  controle tem acesso privilegiado à fronteira do regime. Os outros controles
  são última observação, pluralidade na janela de seis ocorrências e pluralidade
  acumulada. Empates nessas contagens geram abstenção.
- Cada previsão precede a admissão da consequência no BDR. O rastreio opcional
  registra os dois eventos separadamente. O diário mantém o prefixo, a
  consequência, a sequência global e a linhagem original, inclusive quando
  se reinicia uma projeção. Todas as 48 reaberturas reais do BDR recuperaram
  o diário e as previsões históricas finais. O experimento registrou zero
  tentativas de socket Python e o caminho cognitivo usa apenas cálculo local.
  A auditoria de sockets Python tem alcance limitado para chamadas nativas.

## Resultados pareados de desenvolvimento

Cada célula mostra **acurácia / demora média penalizada**. Acurácia conta
acertos sobre todas as consultas, inclusive abstenções. A demora é o número
de observações locais consumidas antes do primeiro início de quatro previsões
consecutivas do alvo dominante nas primeiras 12 consultas do novo regime.
Quando essa sequência não ocorre, a demora recebe 12. Cada linha tem 32
episódios, 384 consultas e oito sementes pareadas.

| Transição avaliada | Ruído | Histórico | Reinício | Última | Janela | Acumulada |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B→A | 0% | 44,8% / 6,63 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 80,7% / 2,38 |
| B→A | 20% | 21,9% / 10,19 | 64,1% / 2,84 | 63,3% / 2,69 | 55,2% / 4,06 | 58,1% / 4,03 |
| B→A | 35% | 9,6% / 11,25 | 43,0% / 4,63 | 47,1% / 4,97 | 44,0% / 4,13 | 44,8% / 4,75 |
| B→C | 0% | 33,3% / 8,00 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 0,0% / 12,00 |
| B→C | 20% | 16,9% / 11,06 | 64,1% / 2,84 | 64,8% / 2,63 | 55,7% / 4,09 | 5,2% / 12,00 |
| B→C | 35% | 8,9% / 11,50 | 43,0% / 4,63 | 49,0% / 4,78 | 43,5% / 4,38 | 10,4% / 12,00 |

- No retorno com 20% de ruído, o histórico errou em 25,8% e se absteve em 52,3%;
  o reinício errou em 12,5% e se absteve em 23,4%. Houve recuperação em 11/32
  episódios com histórico e em 31/32 com reinício.
- O histórico foi mais lento que cada controle nas oito sementes, em todos
  os níveis de ruído no retorno. Frente ao reinício, o atraso médio foi de
  4,63, 7,34 e 6,63 observações, respectivamente.
- A contagem acumulada teve bom desempenho quando A voltou, mas não recuperou
  C em nenhum dos 32 episódios por nível de ruído. A predominância de A na
  contagem total é um controle importante para qualquer ganho aparente no retorno.

O [JSON de desenvolvimento](../results/regime-recovery-development.json)
preserva os resultados por semente e fase, os erros, as abstenções, os episódios
sem recuperação na janela e as diferenças pareadas contra os quatro controles.
Os [testes experimentais](../experiments/test_regime_recovery.py) verificam o
pareamento do simulador, a ordem dos eventos, o reinício, a retenção e a
contagem de abstenções. Os 14 testes experimentais passaram com o BDR nativo.

## Recuperação explícita de um padrão conhecido

A política lê somente consequências já admitidas, separadas por prefixo.
A referência local confirma um padrão se ele tiver pelo menos três votos e
maioria estrita na janela de seis ocorrências. Ela conserva o modo ativo
durante um empate ou evidência insuficiente para confirmar outro. A recuperação
histórica mantém a mesma regra de confirmação e permite antecipar a previsão
quando as duas últimas ocorrências coincidem com um modo confirmado antes.
A antecipação altera apenas a resposta e não altera a referência local, a
janela ou a lista de modos confirmados. Ambas as políticas desconhecem as
fronteiras de regime, o alfabeto de saídas e o alvo dominante do simulador.

Resultados nas mesmas oito sementes de desenvolvimento. A demora tem a
mesma definição da tabela anterior. A ablação desliga a antecipação histórica
e mantém o mesmo estado local. A coluna por semente conta quantas tiveram
demora média menor, igual ou maior para a política com recuperação.

| Transição | Ruído | Recuperação histórica | Ablação local | Mais cedo / igual / mais tarde |
| --- | ---: | ---: | ---: | ---: |
| B→A | 0% | 83,3% / 2,00 | 66,7% / 4,00 | 8 / 0 / 0 |
| B→A | 20% | 64,6% / 3,09 | 51,6% / 4,66 | 8 / 0 / 0 |
| B→A | 35% | 46,9% / 4,78 | 39,1% / 5,72 | 7 / 1 / 0 |
| B→C | 0% | 66,7% / 4,00 | 66,7% / 4,00 | 0 / 8 / 0 |
| B→C | 20% | 53,6% / 4,53 | 53,1% / 4,59 | 1 / 7 / 0 |
| B→C | 35% | 40,1% / 5,78 | 40,4% / 5,69 | 1 / 6 / 1 |

- A regra mudou 55 previsões no retorno com ruído de 20%; as 55 apontaram
  para o alvo dominante. Contra a consequência observada, houve 51 acertos
  adicionais e um acerto perdido. Em B→C com ruído de 35%, houve oito
  ativações, seis para um modo diferente do alvo dominante. A política
  recuperou C em 27/32 episódios, contra 28/32 da ablação.
- No retorno determinístico, a última observação recuperou o padrão uma
  ocorrência antes. Com 35% de ruído, a janela recente teve demora de
  4,13, frente a 4,78 da recuperação. Com 20% de ruído, recuperação e
  janela recente erraram respectivamente 35,4% e 37,2%, com abstenção de
  0% e 7,6%. O reinício com fronteira informada errou 12,5% e se absteve
  em 23,4%. Acurácia total e taxa de erro medem aspectos diferentes dessa troca.
- Os 17 testes passaram no BDR RC4 compilado do commit fixado. As 48
  reaberturas preservaram observações e previsões; um teste também
  reconstruiu as projeções em um processo novo para prefixos intercalados,
  com o histórico ativado para um prefixo e isolado do outro. O ensaio
  contou zero tentativas de sockets Python.

O [JSON com recuperação explícita](../results/regime-recall-development.json)
contém erros, abstenções, demora, número de episódios recuperados e contrastes
por semente contra todos os controles. O
[resultado inicial](../results/regime-recovery-development.json) continua
disponível no [commit 8ef309c](https://github.com/marceloroldao/memoria.ia/commit/8ef309c5f1567845ec6b5039cb08ea9e7abb7d97).

## Protocolo fixado para sementes reservadas

- Rodar sementes 3000–3031 uma vez com janela 6, confirmação por três votos
  e maioria estrita, e antecipação após dois testemunhos consecutivos.
  Usar os mesmos três níveis de ruído e o mesmo horizonte de 12 consultas.
- Contraste primário: diferença da demora penalizada da recuperação
  histórica menos a ablação local em B→A. Calcular a média simples dos
  três níveis de ruído dentro de cada semente e então a média entre as
  32 sementes. Reportar intervalo percentil de 95% por bootstrap com
  10.000 reamostragens da semente experimental como bloco, com RNG
  inicializado em 41203. Um intervalo todo abaixo de zero será o
  critério de evidência para aceleração neste simulador.
- Reportar por nível de ruído acurácia, erro, abstenção, censura e demora,
  inclusive contra os demais controles. Reportar B→C como contraste
  secundário de custo da recuperação indevida e B→A menos B→C como
  contraste secundário de especificidade. Conservar efeitos desfavoráveis.
- O simulador usa linhagens distintas por ocorrência e rótulos sem
  informação semântica. Generalização a mudanças graduais, fontes
  correlacionadas e ambientes reais permanece em aberto.

## Avaliação nas 32 sementes reservadas

Foi executada a política fixada em
[`fd258a8`](https://github.com/marceloroldao/memoria.ia/commit/fd258a8f5bebe55ea8611c5f837ff45ae5be4716).
O contraste primário da demora penalizada, recuperação menos ablação local,
foi **−1,24 observação** (IC de 95% **[−1,33; −1,15]**). O intervalo ficou
abaixo de zero e satisfez o critério fixado. Na troca para um padrão novo,
o mesmo contraste foi **+0,04** (IC **[−0,02; +0,15]**). A diferença entre
retorno e novidade foi **−1,29** (IC **[−1,42; −1,17]**, análise secundária).
Cada linha abaixo reúne 128 episódios e 1.536 consultas. Valores são
**acurácia / demora média penalizada**.

| Troca | Ruído | Recuperação | Ablação local | Histórico com decaimento | Reinício | Última | Janela | Acumulada |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B→A | 0% | 83,3% / 2,00 | 66,7% / 4,00 | 44,1% / 6,71 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 73,8% / 3,38 |
| B→A | 20% | 57,7% / 3,97 | 48,7% / 5,06 | 18,3% / 10,62 | 57,3% / 3,72 | 59,0% / 4,34 | 53,6% / 4,12 | 55,9% / 3,85 |
| B→A | 35% | 40,7% / 5,60 | 36,2% / 6,23 | 6,1% / 11,59 | 33,4% / 6,45 | 41,2% / 7,71 | 38,7% / 5,44 | 44,8% / 4,20 |
| B→C | 0% | 66,7% / 4,00 | 66,7% / 4,00 | 33,3% / 8,00 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 0,0% / 12,00 |
| B→C | 20% | 48,4% / 5,16 | 48,7% / 5,13 | 13,2% / 11,29 | 57,3% / 3,72 | 59,0% / 4,34 | 52,9% / 4,26 | 6,7% / 11,94 |
| B→C | 35% | 35,2% / 6,80 | 35,5% / 6,70 | 4,4% / 11,76 | 33,4% / 6,45 | 41,4% / 7,61 | 38,8% / 5,44 | 11,7% / 11,80 |

- Com 20% de ruído no retorno, 30/32 sementes melhoraram e duas empataram
  frente à ablação. Houve 124/128 episódios recuperados, contra 122/128.
  A recuperação errou em 42,3% das consultas, a ablação em 51,3% e o
  reinício informado em 15,8%. As duas primeiras políticas responderam a
  todas as consultas dessa fase; o reinício se absteve em 27,0%.
- Com 35% de ruído em B→C, 24 das 30 antecipações da regra apontaram para
  outro modo que o alvo vigente. Comparada à ablação, a regra ganhou seis
  acertos e perdeu 11, com recuperação em 98/128 episódios contra 100/128.
  Com 35% em B→A, a contagem acumulada e a janela recente tiveram menor
  demora média. Isso delimita a vantagem atribuída à regra histórica.
- Foram conferidos **41.130 pares previsão–observação** e **192 reaberturas
  exatas** do BDR RC4. A auditoria Python registrou zero tentativas de socket.
  Um filtro Linux seccomp validado com uma tentativa de abertura de socket
  esteve ativo durante o ensaio, inclusive para código nativo. O ensaio
  completo, com rastreio e reaberturas, consumiu 6,45 s de CPU, 6,41 s
  decorridos e pico de RSS de 22.588 KiB neste executor. Esses números são
  do processo inteiro, sem estimativa isolada do custo da recuperação.
- Os 18 testes experimentais passaram. A reprodução da análise a partir do
  JSON compactado gerou o mesmo resumo. A conferência independente do
  rastreio reproduziu todos os totais de acerto, erro e abstenção da tabela.

[Resumo pareado e intervalos](../results/regime-recall-reserved-summary.json)
· [Métricas completas por semente](../results/regime-recall-reserved.json.gz)
· [Rastreio de previsão e observação](../results/regime-recall-reserved-trace.jsonl.xz)
· [Registro da execução e checksums](../results/regime-recall-reserved-execution.json).

## Custo isolado da recuperação

Foram reconstruídos 10.212 estados de pré-observação dos ensaios de
desenvolvimento após reabrir 48 diários no BDR RC4. O cronômetro cobre
somente os lotes de chamadas de previsão em memória. Foram 32 pares de
lotes nos mesmos estados, com ordem alternada. As respostas permaneceram
idênticas em todas as repetições de cada política. A recuperação alterou
204 das 10.212 respostas em relação à ablação.

| Custo por previsão | Mediana do tempo decorrido | Mediana de CPU |
| --- | ---: | ---: |
| Ablação local | 0,127 µs | 0,128 µs |
| Recuperação histórica | 0,743 µs | 0,744 µs |
| Acréscimo pareado | 0,617 µs | 0,617 µs |

Os percentis 5 e 95 do acréscimo de tempo decorrido entre lotes foram
0,499 e 0,763 µs por previsão. São percentis de médias de lote, em
CPython 3.12.14 x86-64. O ensaio exclui I/O durável, reabertura e
atualização do estado do intervalo cronometrado. A contabilidade de modos
confirmados permanece presente nos dois lados deste contraste, de modo
que o ensaio mede o acréscimo da consulta histórica. Memória em escala
e tempo de admissão permanecem em aberto.
[Tempos brutos e agregados](../results/regime-recall-cost.json).

A conclusão vale para recorrências com transições abruptas e linhagens
sintéticas distintas. Um próximo experimento com sementes novas pode
testar transições graduais e rajadas de ruído correlacionado, mantendo a
regra congelada como comparação.

## Reprodução e CI

Após preparar o BDR RC4 conforme o [README](../README.md), execute na raiz do
repositório:

```bash
python -m pytest -q research/experiential_learning/experiments
python -m research.experiential_learning.experiments.regime_recovery \
  --library "$BDR_ATOMIC_LIBRARY" --split development \
  --output /tmp/regime-recall-development.json --trace /tmp/regime-recall.jsonl
```

Para recalcular os intervalos a partir dos dados publicados:

```bash
python -m research.experiential_learning.experiments.analyze_regime_recovery \
  --input research/experiential_learning/results/regime-recall-reserved.json.gz \
  --output /tmp/regime-recall-reserved-summary.json
```

Para medir o custo da previsão sobre estados de desenvolvimento:

```bash
python -m research.experiential_learning.experiments.regime_recall_cost \
  --library "$BDR_ATOMIC_LIBRARY" --output /tmp/regime-recall-cost.json
```

A execução reservada aplicou o
[filtro local de sockets](../experiments/run_regime_offline.py) disponível
com `python -m research.experiential_learning.experiments.run_regime_offline`
e os mesmos argumentos do benchmark.

A CI compilou o BDR RC4 fixado, executou os contratos e publicou os
artefatos da baseline no
[commit da avaliação reservada](https://github.com/marceloroldao/memoria.ia/actions/runs/46476474793).
A suíte atual, com 19 testes aprovados localmente, também recalcula os
intervalos a partir das métricas reservadas versionadas e compara o
resultado ao resumo publicado. A avaliação reservada com o seccomp e a
medição de custo foram executadas neste executor. Consulte o
[GitHub Actions da branch](https://github.com/marceloroldao/memoria.ia/actions/workflows/experiential-prediction.yml?query=branch%3Aresearch%2Fexperiential-skill-acquisition-v2).
