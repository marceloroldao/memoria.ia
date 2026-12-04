# Admissão textual e estado atual pendente

O adaptador experimental passou de **576/896 para 896/896 respostas exatas**
em 64 mundos sintéticos com 14 moldes. Todos os braços receberam os mesmos
textos. Resposta exata inclui estado, conteúdo e testemunhos. O gabarito
distingue estado pendente de ausência de evidência.

| Medida | Adaptador anterior | Com admissão e pendência |
| --- | ---: | ---: |
| Respostas exatas | 576/896 | 896/896 |
| Respostas únicas indevidas | 320 | 0 |
| Admissões indevidas como fato | 256 | 0 |

A classificação coincidiu com os rótulos em 1.856/1.856 ocorrências.
As melhorias de resposta concentram-se em cinco moldes, cada um com
64 casos: negação recente, dúvida antes do sujeito, dúvida após o valor,
data relativa conflitante e cadeia com um ramo pendente. O comparador
também admitiu citações e hipóteses cujas falsas identidades não foram
atingidas pelas consultas daquela bateria. Por isso, medir apenas a
resposta final teria escondido parte dos erros de ingestão.

## Comportamento testado

A camada mantém modo da afirmação, polaridade, data ou sua ausência e
testemunho. Só a afirmação positiva com data válida entra no R8 factual.
Uma observação que pode competir com o estado atual produz pendência,
com sua fonte, sem substituir o valor confirmado. A negação datada
anterior ao estado atual não o bloqueia. Uma observação sem data que
concorda com o valor atual também não o bloqueia. O teste inclui ordem
de chegada embaralhada. Em uma cadeia, a pendência de um salto impede
que a alternativa remanescente apareça como conclusão única.

A hipótese isolada permanece registrável como texto de origem e a consulta
factual sem afirmação confirmada responde sem evidência. O ensaio mede
consultas de estado atual e cadeias sobre o estado atual. O tratamento de
pendências em consultas históricas merece avaliação própria.

## Reprodução e limites

Usar a base e o BDR RC4 nativo do [protocolo](admission-pt-protocol.md).
Com `src` e o módulo Python do BDR no `PYTHONPATH`, rodar na raiz:

```sh
python -m research.structured_inference.admission_pt_benchmark \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/admission-pt.json
cmp /tmp/admission-pt.json research/structured_inference/admission-pt-results.json
```

As 896 consultas por braço foram reproduzidas depois de reabrir os
envelopes brutos no BDR. O hash cobre a classificação e as respostas
completas. A repetição gerou JSON idêntico, a passagem anterior reproduziu
seu JSON original e os 46 testes anteriores passaram. Sem LLM no
adaptador ou no núcleo. [Resultados por molde](admission-pt-results.json)

O protocolo define a gramática e as famílias sintéticas. A cobertura
fora dela é limitada: em uma checagem separada, `provavelmente` antes de
um nome ainda foi absorvido como parte da identidade e admitido como
afirmação. A mudança fica na trilha experimental. Identidade degradada,
paráfrases livres e a comparação direta com RAG completo continuam abertas.
