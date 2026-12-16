# MCN • Validação por pergunta da recuperação por termo raro

## Desenvolvimento rare1

[Execução 49871431642](https://github.com/marceloroldao/memoria.ia/actions/runs/49871431642), revisão 1d5d5c2. A recontagem por ID reproduziu os resultados anteriores de todos os controles disponíveis nas duas amostras. Em cada uma das 144 perguntas o MCN limitado preservou os trechos efetivamente selecionados pelo denso 12 e respeitou o custo do denso 14.

| Método | Perguntas completas em 48 | Em 96 | Total em 144 | Turnos em 250 | Tokens de contexto |
|---|---:|---:|---:|---:|---:|
| Denso 14 | 40 | 83 | 123 | 218 | 291.694 |
| Termo raro limitado | 40 | 84 | 124 | 219 | 285.300 |

A regra alterou 52 conjuntos. Em gpt4_d31cdae3 acrescentou o turno 208 e completou a evidência. Em gpt4_f420262c trocou 395 por 298, mantendo três de cinco turnos. Ambas são perguntas temporais. Saldo de dois turnos recuperados e um perdido. Uma vitória e zero derrotas em completude, p bilateral exato de 1. O resultado atende ao critério de desenvolvimento, com evidência estatística insuficiente. A economia de 6.394 tokens (2,19%) se refere ao contexto preparado. Não inclui custos do encoder, navegação ou controles. Não houve geração ou correção de respostas.

## Protocolo valid1 fixado antes da execução

Congelar a seleção de evidências de rare1. O MCN escolhe o termo menos frequente do menu sem usar a saída da LLM. O conjunto inicial de 48 candidatos continua vetorial. O Qwen permanece nos controles e o tokenizador é comum.

Excluir por hash de ID os estudos semânticos anteriores, piloto, recovery1 e rep1. Remover casos de abstenção. Ordenar as perguntas restantes pelo SHA-256 de mcn-rare-validation1: seguido do ID. Selecionar as primeiras 96 sem reposição, sem consultar resultados. Salvar IDs e exclusões antes da avaliação. Não misturar com os 144 resultados de desenvolvimento. Não há garantia de separação de históricos, representatividade por categoria ou independência do estudo lexical anterior.

Comparação primária única entre rare_capped e dense14. Contar perguntas com todos os turnos relevantes e comparar vitórias e derrotas pelo teste binomial exato bilateral dos pares discordantes. Exigir mais vitórias que derrotas e saldo não negativo de turnos para reproduzir a direção do ganho. Exigir também p menor que 0,05 para declarar ganho estatisticamente significativo neste teste. Reportar trocas ocultas pelo empate na contagem e tokens poupados. Demais análises exploratórias.

Abortar se faltar pergunta ou anotação de completude, houver duplicação, mudança de memória lógica, inclusão sem testemunha fora do denso 14, perda do contexto denso 12 ou excesso de tokens por pergunta. Esse teste avalia recuperação de evidências, sem medir precisão de respostas nem superioridade sobre outros sistemas de memória.
