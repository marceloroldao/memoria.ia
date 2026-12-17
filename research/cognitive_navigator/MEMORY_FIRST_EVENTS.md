# Eventos e intervalos no piloto de 108 perguntas

A [execução 50169874885](https://github.com/marceloroldao/memoria.ia/actions/runs/50169874885) gerou os fragmentos no commit 017783c. Os três jobs passaram. O ZIP 17169264790 tem SHA-256 d5eb6b4ced3678d4e9404b9759e679857285618a2e59cd90a6f58ddc116f7234. Os três arquivos preexistentes coincidiram byte a byte com o piloto anterior. O avaliador e a rotina de intervalo foram executados localmente sobre esse artefato.

## Triagem

A unidade é uma tripla de dois turnos e uma expressão, podendo haver várias por pergunta. O extrator guarda frases do usuário contendo a expressão, com posição, sessão e data do relato. O avaliador verifica uma forma explícita de primeira pessoa, verbo conhecido, ordem e companhia quando indicada por with. Usa datas explícitas ou expressões relativas limitadas. A data da fala não substitui a do fato. A anotação só entra para contabilizar resultados. Os motivos agregados incluem frases ambíguas ou bloqueadas.

| Contexto | Triplas | Sem ação ou papéis reconhecidos | Ações diferentes | Mesma ação sem data suficiente | Mesma ação e data comparável |
|---|---:|---:|---:|---:|---:|
| Completo | 351 | 348 | 2 | 1 | 0 |
| Denso 14 | 188 | 186 | 1 | 1 | 0 |
| MCN limitado | 184 | 182 | 1 | 1 | 0 |

Das 32 triplas com ambos os turnos anotados no histórico completo, 31 falharam antes da comparação de ações. A triagem é restritiva demais para filtrar a recuperação. Não há evidência de que os eventos recusados sejam falsos. No caso 0bc8ad92, o turno 115 menciona uma palestra e o 258 uma visita com o pai. As frases extraídas não comprovam a visita com um amigo. Outros trechos dos turnos não foram avaliados.

## Experimento posterior à inspeção

Em 2ebe6c90 os turnos 176 e 212 descrevem etapas complementares. A nova rotina exige uma pergunta específica de duração em dias, título entre aspas, autor de dois termos, uma abertura e um término reconhecidos em sessões distintas e ordem crescente. A verificação de unicidade vale apenas para os fragmentos selecionados. O cálculo usa dias transcorridos e não faz gravações.

A única proposta nas 108 perguntas foi a mesma nos três contextos. Para The Nightingale, de Kristin Hannah, a diferença entre 10 e 31 de janeiro de 2023 é 21 dias. A referência aceita 21 ou 22 dias. As duas respostas anteriores com contexto recuperado estimaram um dia. O procedimento foi escrito depois de observar esse exemplo e a referência. Não constitui avaliação cega, ganho oficial ou vantagem de um recuperador. Os controles sintéticos incluem ano bissexto, inversão temporal, repetição, negação, autoria e obra divergentes.

## Reprodução local

Extrair events.json e trails.json do artefato e executar na raiz do repositório.

```sh
python -m research.cognitive_navigator.event_review events.json trails.json scored.json
python -m research.cognitive_navigator.event_interval events.json trails.json
```

O próximo teste deve congelar as regras e medir casos inéditos, incluindo releituras, várias obras do mesmo autor e datas em frases vizinhas. Manter os dois módulos fora do leitor até validação independente.
