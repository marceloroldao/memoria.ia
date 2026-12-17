# MCN • Revisão de identidade referencial

## Pergunta experimental

A repetição das duas últimas palavras de uma expressão identifica a mesma entidade, ou apenas o mesmo assunto? A revisão mantém a V3 congelada. Não adiciona pares de treino nem altera a resposta do leitor.

## Procedimento

Reutilizar os 108 casos com duas seleções de evidência. Conferir os índices e os intervalos de caracteres das menções e dos antecedentes. Ambos precisam vir de mensagens do usuário selecionadas na mesma sessão. A ordem é a do histórico, inclusive quando as duas expressões aparecem na mesma mensagem. Não admitir um trecho posterior como antecedente. Registrar uma janela de 64 caracteres de cada lado para inspeção, sem fornecer a resposta de referência ao procedimento. Marcar cópias exatas de uma mensagem na seleção pela primeira ocorrência do mesmo SHA-256 na sessão.

## Critério de revisão

1. Uma cópia integral de mensagem não reforça o vínculo.
2. Uma expressão com os mesmos substantivos pode indicar apenas uma classe, um tema ou uma parte de uma oração. Não atribuir identidade com base nessa coincidência.
3. Separar continuidade plausível de identidade confirmada. Um atributo ou relacionamento distinto pode tornar uma hipótese mais plausível. Uma referência inequívoca exige testemunha identificadora sem concorrência ou contradição no escopo.
4. Quando o recorte não permite decidir, preservar a incerteza. Uma possível troca de estado não prova que houve troca de objeto.

Os critérios orientam a inspeção exploratória e não constituem rótulos oficiais do LongMemEval. Não há escrita no núcleo ou ativação de respostas. O controle por cópia opera apenas nas mensagens selecionadas e não detecta paráfrases.

## Resultado da inspeção

[Execução 50108645895](https://github.com/marceloroldao/memoria.ia/actions/runs/50108645895), revisão 438da79. Estrutural, BDR nativo e piloto passaram. O ZIP mcn-identity-108 tem SHA-256 e8e7a36e471bfba99f8b25f077aa9925c3ff76e79ab53346179f119e0c3093c0. Removidos os novos campos, houve igualdade com os 216 registros da execução V3.

Depois de olhar os recortes, foi programada uma triagem exploratória específica para compra seguida de referência possessiva. Ela exige descrição indefinida, compra explícita em primeira pessoa, mensagem posterior com marcador possessivo e ausência de alguns sinais de negação ou troca. Não aprendemos essa regra automaticamente. O teste é retrospectivo e não constitui validação em dados inéditos.

| Classificação das menções | Densa | MCN |
|---|---:|---:|
| Mensagem repetida | 2 | 2 |
| Múltiplos trechos anteriores | 3 | 3 |
| Mudança de referência possessiva | 1 | 1 |
| Evidência insuficiente para o critério de compra | 8 | 7 |
| Hipótese de continuidade por compra | 1 | 1 |
| Total | 15 | 14 |

- Em 6456829e o turno 355 repete o 353 integralmente. As duas menções na cópia foram excluídas como confirmação independente.
- Em 6071bd76 a transição de “your French press” para “my French press” não prova identidade nem mudança de propriedade.
- Em 89941a93, sessão 29, a compra da bicicleta híbrida no turno 307, intervalo [427,442), antecede a referência possessiva no turno 313, intervalo [453,467). As duas seleções contêm a mesma evidência. A palavra “new” não identifica uma bicicleta específica. Pode haver outra do mesmo tipo.
- Nas demais menções, a ausência de evidência de compra tampouco exclui continuidade para temas ou eventos.

## Reprodução da triagem

Com o ZIP original baixado, executar na raiz do repositório o comando abaixo. Sem o argumento, apenas os controles sintéticos rodam. O ZIP do GitHub Actions tem retenção limitada. O script verifica o hash antes de ler o arquivo blind.json e não usa respostas de referência.

```sh
python -m research.cognitive_navigator.reference_identity_review mcn-identity-108.zip
```

Os controles locais produziram quatro hipóteses esperadas e 28 verificações de veto em variações de um mesmo molde. O filtro vê somente a janela extraída, é específico para certas formulações em inglês e pode perder uma correção mais distante. Antes de aceitar identidade seria preciso um identificador estável ou uma cadeia de atributos e relações que exclua concorrentes. Nenhuma identidade foi confirmada automaticamente. Não houve aumento demonstrado de precisão no LongMemEval.
