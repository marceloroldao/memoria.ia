# Pistas em sessões diferentes do LongMemEval-S

[Execução do diagnóstico](https://github.com/marceloroldao/memoria.ia/actions/runs/50168977981) no commit c6a6c82. O objetivo é verificar se a conversa oferece pistas para pedir uma segunda evidência. A busca não altera respostas, memória treinada ou registros de identidade.

## Procedimento

Usamos as mesmas 108 perguntas do piloto QA1. Comparamos o histórico completo com os turnos já selecionados por dense14 e rare_capped. Em cada conjunto, ordenamos os turnos e consideramos só falas do usuário. Descartamos cópias por sequência de palavras e números, ignorando caixa e pontuação separada.

Uma pista exige duas palavras consecutivas distintas, alfabéticas, com três ou mais letras e fora da lista de exclusão em inglês. Pelo menos uma deve aparecer na pergunta. O par deve ocorrer em sessões distintas e cada fala precisa acrescentar ao menos uma palavra de conteúdo ausente da pergunta e da outra fala. Não há interpretação de negação, propriedade ou troca.

O controle usa a pergunta seguinte em ordem circular, mantendo o histórico e os recortes originais. É um único deslocamento exploratório. Os recortes já foram selecionados para a pergunta original. Os rótulos de evidência só são lidos depois da busca. Uma dupla anotada significa que os dois turnos têm has_answer verdadeiro. Isso não garante que o trecho repetido se refira à mesma entidade ou que o conjunto baste para responder. Duas falas do mesmo usuário também podem ter a mesma origem.

## Reprodução

Executar na raiz do repositório com Python 3.12. O fluxo mcn-memory-first.yml fixa o arquivo oficial e o artefato QA1 por SHA-256.

```sh
python -m research.cognitive_navigator.mcn_object_history_trails
python -m research.cognitive_navigator.mcn_object_history_trails longmemeval.json qa1.zip trails.json
```

Cada linha do vetor JSON registra a pergunta por ID e o método. As triplas em hits e annotated trazem os índices globais dos dois turnos a partir de zero e a expressão encontrada. O campo control conta as triplas com pergunta deslocada.

## Resultado por pergunta

Os três jobs passaram. O artefato 17169792015 tem SHA-256 712a8a02a0aaa40d8e34a52faa17a4113e4d124dad937616f6ba46a96ef5c9bc. Os arquivos blind.json e review.json são idênticos aos do ciclo anterior.

| Contexto | Com pista entre 96 respondíveis | Com dupla anotada entre 96 | Controle entre 96 | Com pista entre 12 sem resposta |
|---|---:|---:|---:|---:|
| Histórico integral | 51 | 19 | 21 | 6 |
| Denso 14 | 38 | 18 | 0 | 4 |
| MCN limitado | 39 | 18 | 0 | 4 |

Os métodos selecionaram conjuntos de turnos iguais em 64 das 108 perguntas. As 18 perguntas com dupla anotada foram exatamente as mesmas. A pista adicional do MCN em 2788b940 foi “fitness goals” numa pergunta sobre a frequência de aulas. Nenhuma dupla anotada sustentou essa pista. O único caso adicional com dupla anotada no histórico completo foi 0bc8ad92, “history museum” nos turnos 115 e 258. A pergunta pede o tempo desde a última visita com um amigo. A expressão sozinha não estabelece companhia, data ou identidade do evento.

Em uma análise posterior, exigir o par literal também na pergunta reduziu a cobertura no histórico de 51 para 18 perguntas respondíveis e de 19 para 11 com dupla anotada. Nos dois recortes ficaram 16 com pista e 11 com dupla anotada. Ainda houve pistas em três das doze sem resposta no histórico e duas em cada recorte. O controle deslocado não foi recalculado para esse filtro.

```sh
python -m research.cognitive_navigator.trail_counts trails.json
python -m research.cognitive_navigator.trail_exact trails.json longmemeval.json
```

A análise local do filtro usou o campo question do review.jsonl do mesmo piloto por ID. O programa também aceita o JSON oficial. Nenhuma nova resposta foi gerada ou avaliada. A recomendação é usar a expressão apenas para abrir uma busca por papéis e tempo, conferindo quem participou e quando antes de unir eventos.
