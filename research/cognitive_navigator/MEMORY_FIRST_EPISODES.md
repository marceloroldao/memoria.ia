# MCN | Tempo decorrido e pausas de uma atividade

[Execução de pesquisa](https://github.com/marceloroldao/memoria.ia/actions/runs/50172943100) no commit 3b5842e. Código isolado, sem gravações na memória, sem treinamento e sem chamada de modelo.

## Contrato experimental

O chamador fornece o contexto, a pessoa, a atividade e a identificação do episódio. Uma nova leitura do mesmo livro exige outro episódio. A rotina não descobre essa distinção sozinha. Os eventos aceitos são início, continuidade, pausa, retomada e término. A ordem usa a data do fato, respeitando o limite da data do relato. Repetir a mesma fonte com o mesmo conteúdo não reforça a evidência. Relatos em conflito com o mesmo identificador, dois eventos no mesmo dia e transições impossíveis bloqueiam o cálculo.

O dia de término não entra na contagem. Iniciar no dia 1, pausar no dia 3, retomar no dia 6 e terminar no dia 10 produz nove dias decorridos. Com cobertura completa declarada, são três dias em pausa e seis com a atividade em andamento. Isso não mede horas de dedicação. Sem essa declaração, os dois últimos valores ficam desconhecidos. Mesmo os nove dias pressupõem que os extremos sejam do mesmo episódio.

A entrada textual aceita apenas formas controladas na primeira pessoa em português e inglês com atividade entre aspas e datas relativas a hoje ou ontem. O chamador fornece linhas da mesma pessoa e atividade. Uma linha não interpretada suspende o cálculo.

## Testes sintéticos

Uma conferência local independente enumerou as 19.530 sequências de uma a seis ações. A rotina aceitou exatamente as 12 que começam com início, admitem continuidades ou pares de pausa e retomada, e encerram com término. Isso testa a gramática definida, sem medir a compreensão de narrativas livres.

Foram enumerados 2.047 calendários de dois a doze dias, com primeiro e último dias ativos. A contagem de dias foi comparada com a soma das posições ativas, incluindo travessia de 29 de fevereiro, relatos embaralhados e cópias. Todos coincidiram. Quatorze sequências incompletas, conflitantes ou fora de escopo foram bloqueadas. Oito narrativas controladas passaram. As narrativas usam quatro nomes e duas línguas com a mesma sequência.

| Experimento de dez dias | Com cobertura declarada | Sem declaração |
|---|---|---|
| 36 pausas completas, em posições diferentes | 36 durações ativas corretas | 36 abstenções sobre tempo ativo |
| Apenas a pausa ou apenas a retomada ausente | 72 sequências bloqueadas | 72 sequências bloqueadas |
| Pausa e retomada ausentes juntas | 36 durações ativas erradas | 36 abstenções sobre tempo ativo |

A omissão dupla conserva uma sequência plausível. A declaração de cobertura deve vir de uma fonte confiável. Conversas livres não recebem essa garantia por padrão.

## Piloto de 108 perguntas

A reprodução local usou o ZIP anterior com SHA-256 d5eb6b4ced3678d4e9404b9759e679857285618a2e59cd90a6f58ddc116f7234. A única proposta do adaptador de livros foi 2ebe6c90, nos três contextos. Os turnos 176 e 212 mantiveram o cálculo de 21 dias decorridos. A duração ativa ficou desconhecida. Esse é um teste de consistência de um exemplo já inspecionado.

Nos 316 fragmentos distintos do recorte anterior não ocorreram os termos paused, interrupted, stopped, resumed, restarted ou continued. A busca complementar verificou os seis termos nos turnos do usuário após deduplicação por tokens dentro de cada histórico. A ordem usa índices de sessões, sem provar ordem dos fatos ou identidade das atividades. Os históricos podem compartilhar conversas. Nenhuma resposta foi substituída.

A busca completa encontrou 44 turnos com alguma dessas palavras em 34 dos 108 históricos. Houve 26 turnos com stopped, 14 com continued, três com resumed, um com paused, um com interrupted e nenhum com restarted. Um turno pode conter mais de um termo. Nenhum histórico mostrou um termo de pausa e depois um termo de retomada em sessão posterior. Expressões alternativas e relatos na mesma sessão ficaram fora do critério. O piloto é insuficiente para validar a duração ativa.

Os três jobs passaram. Artefato 17170607870, SHA-256 62f77750348531f83674931402ee70903a7150059b1de3b27d38d6f5fd3cc275. Todos os arquivos preexistentes foram conferidos byte a byte contra o ZIP anterior.

## Reprodução

Executar da raiz do repositório em Python 3.12. O último comando local espera o ZIP da [execução anterior](https://github.com/marceloroldao/memoria.ia/actions/runs/50169874885). A busca nos históricos completos é executada pelo fluxo mcn-memory-first.yml no GitHub.

```sh
python -m research.cognitive_navigator.episode_clock_probe
python -m research.cognitive_navigator.episode_language_probe
python -m research.cognitive_navigator.mcn_object_history_pause_scan
python -m research.cognitive_navigator.episode_clock_audit events.zip
```
