# Estrutura de referência: R7/R8 versus grafo temporal

**Resultado negativo para a hipótese de vantagem conjunta.** Com identidades,
predicados, tempos e testemunhos fornecidos, o grafo temporal de referência
resolveu mais casos que a RC3 e teve menor latência de consulta neste piloto.
A falha também aparece em entradas sem ambiguidade de identidade.

| Motor | Respostas exatas com testemunhos | Respostas únicas emitidas | p50 de consulta | p95 de consulta |
| --- | ---: | ---: | ---: | ---: |
| RC3 R7/R8 | 538/704 (76,4%) | 529/704 | 1,125 ms | 2,658 ms |
| Grafo temporal de referência | 704/704 (100%) | 384/704 | 4,8 µs | 7,8 µs |
| RC3 com exigência de âncora exata, diagnóstico pós-hoc | 640/704 (90,9%) | 448/704 | 0,735 ms | 1,985 ms |

O resultado exato exige o estado da resposta, os valores e o conjunto de
testemunhos. Conservar um conflito e reconhecer ausência contam como acerto
quando são a resposta esperada. Cobertura de resposta única, sozinha, não mede
qualidade. As 704 consultas são 11 moldes em 64 mundos reservados, com IDs,
ordem, tempos e distratores variados. Não são 704 famílias independentes.

| Família | RC3 | Grafo | RC3 com âncora |
| --- | ---: | ---: | ---: |
| Duas etapas | 64/64 | 64/64 | 64/64 |
| Três etapas | 64/64 | 64/64 | 64/64 |
| Caminhos que reconvergem | 64/64 | 64/64 | 64/64 |
| Cadeias com destinos em conflito | 64/64 | 64/64 | 64/64 |
| Conflito contemporâneo com suporte desigual | 0/64 | 64/64 | 0/64 |
| Continuação ausente após um salto válido | 0/64 | 64/64 | 64/64 |
| Identidade sem fato relevante | 26/64 | 64/64 | 64/64 |
| Atual, anterior, mudança e conflito atual | 256/256 | 256/256 | 256/256 |

## Diagnóstico

A camada de composição é experimental e idêntica nos dois motores. Cada
salto R8 recebe a sequência `(sujeito, marcador do predicado)`. Em consultas
sem par observado, o atrator pode devolver candidatos apoiados por outras
trajetórias da mesma relação, inclusive quando só o marcador coincide.
Em exemplos registrados, o próprio R8 declarou atrator único, ambiguidade
ou limite de ramificação. Isso testa o R8 nesse adaptador e não afirma que
a API de produção apresente os mesmos casos.

O diagnóstico pós-hoc exige que o par exato sujeito–predicado exista antes
de consultar o R8. Recuperou 102 respostas de ausência e preservou os acertos
originais neste conjunto. A ablação usa um índice exato, por isso não mede
generalização ou interpretação textual. Os 64 conflitos restantes têm
quatro testemunhos de um valor e um testemunho de outro. O R8 devolve o valor
dominante. O gabarito pede preservar a contradição contemporânea para
auditoria, mesmo quando a evidência é desigual. Para esse contrato, a
recorrência serve para ordenar evidências e a presença de alternativas
continua sendo parte da resposta.

## Reprodução e limites

Base RC3 e BDR RC4 registrados no [protocolo](protocol.md). O comparador é um
grafo local de dicionários Python com adjacência e revisões por relação.
As projeções recebem o mesmo log de 2.944 eventos. Os caminhos consultam a
visão ativa mais recente. O histórico é consultado nas operações temporais
separadas. Cadeias históricas com corte arbitrário permanecem fora do piloto.

A latência mede resolução em RAM, incluindo a normalização e a travessia.
O log comum foi persistido via Atomic BDR, reaberto com novo handle e
reprojetado. As 704 respostas completas de cada braço se mantiveram iguais.
Essa validação não mede latência de I/O da consulta nem desempenho de um
grafo de produção como Graphiti. Em duas execuções, resultados e
testemunhos coincidiram, e os p95 variaram de 2,62 a 2,66 ms na RC3, de
1,90 a 1,99 ms na RC3 com âncora e de 7,4 a 7,8 µs no grafo local.
Passaram 14 testes existentes de R9, R13 e R14. O script bloqueia sockets
Python por auditoria e verifica os contadores de chamadas do R8.

Com o módulo Python do BDR RC4 e `src` no `PYTHONPATH`, execute:

```sh
python research/structured_inference/benchmark.py \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/structured.json
```

[Resultados completos e contraexemplos](results.json). A passagem com
texto bruto e a comparação com RAG completo permanecem pendentes.
