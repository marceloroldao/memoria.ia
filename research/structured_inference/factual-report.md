# R8 factual por vínculo observado

O modo experimental acertou **1.664 de 1.664** consultas estruturadas,
incluindo estado, valores e testemunhos. Empatou com o grafo temporal
local em acurácia. O grafo continuou mais rápido neste ensaio.

| Motor | Original | Reservado | p95 original | p95 reservado |
| --- | ---: | ---: | ---: | ---: |
| R7/R8 legado | 538/704 | 728/960 | 2.981 µs | 3.229 µs |
| R8 legado com exigência de âncora exata | 640/704 | 896/960 | 2.228 µs | 2.414 µs |
| R8 factual com testemunhos | 704/704 | 960/960 | 11,9 µs | 11,9 µs |
| Grafo temporal local | 704/704 | 960/960 | 7,8 µs | 7,9 µs |

O reservado contém 64 mundos com 15 moldes, dos quais quatro são novos.
O modo factual acertou 64/64 em cada molde novo: cadeia com um ramo
sem continuação, predicado trocado, correção de uma cadeia e conflito
após correção. O conflito contemporâneo de suporte desigual também
passou 64/64 em cada bateria. A contagem de fontes distintas ordena
alternativas. Cada alternativa mantém apenas os próprios testemunhos,
e um caminho que termina antes da resposta não empresta sua evidência
a outro caminho.

O novo método exige uma projeção fornecida explicitamente pelo chamador
com triplas observadas. Consulta por hierarquia, sujeito, predicado e
versão mais recente até o corte inclusivo. A ausência da chave produz
abstenção. A ordenação não muda o estado ambíguo. A síntese de caminhos é
o mesmo executor experimental para os braços, e a consulta temporal
R7 continua compartilhada com o candidato legado. A melhoria de latência
vem do índice exato pré-projetado e do menor trabalho na consulta,
sem atribuição ao BDR ou aos atratores. A RC3 e o modo associativo
preservam suas interfaces e comportamento neste experimento.

## Reprodução

1. Usar o BDR RC4 nativo e colocar suas bindings Python e `src` no
   `PYTHONPATH`, conforme [protocolo](factual-protocol.md).
2. Rodar da raiz:

```sh
python -m research.structured_inference.factual_benchmark \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/factual-results.json
```

Resultados e contraexemplos em [factual-results.json](factual-results.json).
Os 6.656 eventos foram persistidos e os 1.664 casos foram verificados por
braço após a reabertura dos logs. Duas execuções reproduziram todos os
resultados e testemunhos, com variação de latência. No reservado, o p95
foi de 11,9–12,5 µs no R8 factual e de 7,9–8,4 µs no grafo local. Passaram
46 testes, incluindo regressão R7/R8 e casos focados de proveniência,
isolamento e corte temporal. Latências são de resolução em RAM, após
preparar as duas projeções. O programa bloqueia sockets Python.

O resultado se aplica a relações tipadas, ativas na última versão no
benchmark. Os testes focados também cobrem a busca de um salto em versão
histórica. A passagem com entrada bruta e RAG completo continua pendente.
