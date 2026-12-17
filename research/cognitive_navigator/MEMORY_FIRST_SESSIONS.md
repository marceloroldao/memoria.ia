# MCN • Organização por sessão e posição da pergunta

## Diagnóstico anterior

[Execução 49952356893](https://github.com/marceloroldao/memoria.ia/actions/runs/49952356893), revisão fcef0c7. O resumo foi reproduzido a partir das 108 linhas. Com a instrução curta, as recusas literais no MCN aumentaram de 51 para 56 nas 96 perguntas respondíveis e caíram de 9 para 6 nas 12 sem resposta. A coincidência literal com a referência passou de zero para uma em cada método. Nos 75 casos completos, isolar os turnos anotados manteve 35 recusas, com 13 trocas em cada direção. Não há justificativa para adotar a instrução curta ou presumir que basta cortar o contexto.

### Revisão de sentido das mudanças do QA1

Revisão exploratória pelo assistente, com identificação dos métodos, das respostas originais que diferiam entre denso 14 e MCN limitado. Critério binário de concordância com a informação solicitada na referência, aceitando paráfrases e equivalência numérica. Uma resposta incompleta ou recusa em caso respondível conta como erro. As saídas idênticas não foram pontuadas para estimar precisão absoluta.

| ID | Denso | MCN | Referência |
|---|---|---|---|
| 86b68151 | Recusa | IKEA | IKEA |
| 6613b389 | Cinco meses | Dois meses | Dois meses |
| a1eacc2a | Sete contos | Quatro contos | Sete contos |
| gpt4_372c3eed_abs | Recusa | Quatro anos | Sem resposta |

Das 17 mudanças em casos respondíveis, duas favoreceram o MCN, uma favoreceu o denso e 14 empataram. Em 94f70d80 ambas as frases indicavam quatro horas. Nas outras 13 mudanças nenhuma trouxe a resposta pedida. No único caso de abstenção alterado, o denso foi melhor. Saldo zero se as 108 perguntas tiverem peso igual. Essa revisão não substitui o juiz oficial.

Nas duas perguntas que ganharam evidências anotadas, o MCN recusou com a instrução original. Em 9a707b82, até o controle com os trechos anotados respondeu pão de banana, enquanto a referência indica bolo de chocolate. Em 28dc39ac, o controle também recusou somar as 140 horas. É preciso inspecionar os trechos antes de atribuir a causa ao leitor ou à anotação.

## Experimento de apresentação

Reutilizar as 108 seleções do MCN em QA1 com o Qwen e a instrução original. Conferir o SHA-256 do ZIP e de cada contexto original. Não acessar respostas de referência durante a geração.

- Original usa as respostas arquivadas, com a pergunta antes das evidências.
- Last move a pergunta para o fim, mantendo as mesmas strings de evidência.
- Sessions mantém a pergunta no fim e agrupa turnos por sessão, com data e papéis explícitos. Reconstruir as strings originais e exigir igualdade exata, preservando sessões distintas com a mesma data.

Comparação principal entre Sessions e Last. Comparar Last com Original para isolar o efeito da posição. Registrar custos de contexto na interseção válida e casos que ultrapassem 4.096 tokens sem truncar evidências. A contagem literal é diagnóstica. Revisar mudanças de sentido e abstenções antes de propor qualquer adoção. Dados de desenvolvimento já observados, sem alteração do núcleo.
