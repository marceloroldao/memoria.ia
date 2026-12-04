# Passagem B — onde se perde a precisão com texto bruto

O R8 factual recebeu as mesmas perguntas e fatos em quatro braços.
Em 32 mundos, cada condição contém 480 perguntas (15 moldes por mundo),
1.856 ocorrências positivas e 96 distratores de admissão. As condições
mudam a forma textual dos mesmos fatos. Os números contam respostas
exatas em estado, conteúdo e testemunhos.

| Condição | Tudo anotado | Fatos brutos | Perguntas brutas | Ambos brutos |
| --- | ---: | ---: | ---: | ---: |
| Forma canônica | 480 | 480 | 480 | 480 |
| Caixa, Unicode e formato de data | 480 | 480 | 480 | 480 |
| Paráfrase fora da gramática | 480 | 168 | 224 | 77 |
| Perda de acento em identidades | 480 | 134 | 384 | 145 |
| Tempo relativo sem referência | 480 | 220 | 480 | 220 |

## O que falhou

- **Paráfrase.** 928/1.856 afirmações foram recusadas. Das perguntas,
  256/480 não foram interpretadas e contam como erro, inclusive quando
  o gabarito era abstenção por falta de evidência. Com as duas entradas
  brutas, 20 respostas tiveram um único valor incorreto ou prometeram
  resposta única quando o gabarito exigia outro estado.
- **Identidade.** 1.202/1.856 sujeitos extraídos receberam um endereço
  diferente do gabarito. Em 20 ocorrências, esse endereço pertencia a
  outra entidade conhecida. O gerador inclui `Sabiá 17` e `Sabia 17`
  como identidades separadas. Com as duas entradas brutas, houve
  85 respostas únicas erradas em conteúdo ou estado e outras 11 cujo
  erro estava só no conjunto de testemunhos. Uma coincidência entre
  duas grafias degradadas pode acertar uma consulta sem corrigir a
  identidade. Por isso, o braço completamente bruto pode acertar mais
  que o braço com apenas os fatos brutos, nesta condição.
- **Tempo.** O adaptador recusou 640/1.856 ocorrências com data relativa.
  Com as duas entradas brutas houve 73 respostas únicas de conteúdo ou
  estado errados e 18 com divergência apenas em testemunhos. O gerador
  retirou deliberadamente a referência de calendário. Recuperar a data
  exata nesses casos é impossível pelo texto fornecido. A perda mede
  o efeito de descarregar a observação sem sinalizar sua data desconhecida,
  especialmente quando sobra uma versão mais antiga.

A primeira gramática interpretou 32 negações por condição como fatos
positivos ao absorver **não** no nome do sujeito. O controle está no JSON.
Um filtro pós-hoc para negação imediatamente antes do verbo levou as
admissões indevidas a 0/96 nos três tipos de distrator testados por condição.
Um exemplo separado com `talvez` no começo do sujeito ainda passa pela
gramática. O filtro não valida linguagem natural geral.

## Reprodução e alcance

O adaptador usa uma gramática pequena, normalização Unicode e endereços
derivados dos nomes, com acentos preservados. Redação, papéis dos nomes
e mudanças de data são sintéticos. O adaptador não consulta um catálogo
de nomes esperado. O gerador usa a base da passagem factual, com sementes
novas e as mesmas 15 famílias. Não há treinamento ou chamadas a LLM.

Os envelopes de texto foram gravados no BDR RC4 pelo ABI Atomic. A
reabertura confirmou os bytes e reproduziu os resultados e o hash das
triplas extraídas e respostas completas. A segunda execução reproduziu
o JSON byte a byte. Passaram 46 testes preexistentes e sete verificações
pontuais do adaptador, incluindo o contraexemplo que permanece aberto.

Usar o BDR RC4 do [protocolo](raw-pt-protocol.md), sua biblioteca Atomic e
`src` no `PYTHONPATH` juntamente com o módulo Python do BDR:

```sh
python -m research.structured_inference.raw_pt_benchmark \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/raw-pt.json
cmp /tmp/raw-pt.json research/structured_inference/raw-pt-results.json
```

[Resultados detalhados](raw-pt-results.json). Este ensaio mede as perdas
de um adaptador experimental na fronteira textual. O parser de produção,
a entrada linguística independente, latência ponta a ponta e uma
comparação com RAG completo permanecem em aberto.
