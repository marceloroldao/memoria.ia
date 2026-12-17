# MCN • Comparação por sessões e conferência de compras

## Leitura pareada

[Execução 50062287201](https://github.com/marceloroldao/memoria.ia/actions/runs/50062287201) em d75db94. Mesmo Qwen local de 1,5 bilhão de parâmetros, instrução, limite e organização por sessões. Os índices do MCN ainda partem de uma pré-seleção vetorial. As respostas MCN reproduziram o teste anterior. A recontagem das 108 linhas confirmou o resumo literal.

| Medida | Denso | MCN |
|---|---:|---:|
| Tokens de entrada | 187.687 | 183.507 |
| Recusas literais nas 96 respondíveis | 7 | 9 |
| Recusas literais nas 12 sem resposta | 6 | 8 |
| Respostas idênticas à referência após normalização | 2 | 1 |

A diferença de 4.180 tokens (2,23%) se refere à entrada do leitor. A economia anterior de 9,78% comparava formatos para a mesma seleção MCN.

## Revisão exploratória das divergências

Leitura pelo assistente com identificação dos métodos. A resposta deve comunicar o fato solicitado pela referência, admitindo paráfrases e alternativas aceitas. Em abstenções a recusa é preferível à afirmação sem base. As 81 saídas iguais não alteram o saldo entre métodos. Esta revisão das 27 divergências não mede a acurácia absoluta nem substitui o juiz oficial.

| Grupo | MCN melhor | Denso melhor | Empate com redação diferente |
|---|---:|---:|---:|
| 24 respondíveis | 4 | 2 | 18 |
| 3 sem resposta | 2 | 0 | 1 |

- Ganhos MCN em assinaturas (1a8a66a6), bolo de chocolate (9a707b82), montagem da estante (94f70d80) e entrega da mochila (60bf93ed).
- Perdas MCN por recusa sobre a idade (853b0a1d) e a raça do cão (75499fd8).
- Ganhos por recusa sobre violino (29f2956b_abs) e residência (2133c1b5_abs). Ambos propuseram números sem base em gpt4_372c3eed_abs.
- Os dois métodos acertaram 21436231 e d682f1a2. Nas demais 16 mudanças respondíveis ambos falharam.

Saldo de quatro casos em 108. Teste binomial exato bilateral dos oito pares discordantes, p = 0,2891. Amostra de desenvolvimento reutilizada, sem evidência suficiente de superioridade.

## Conferência aritmética

Nos dois métodos a declaração de US$ 85 em 85fa3a3f contradiz as parcelas 15, 5, 10 e 20. Cada parcela teve uma ocorrência nas mensagens do usuário selecionadas. Em d851d5ba ambos calcularam somas parciais corretas, mas os totais de US$ 750 e US$ 1.250 ficaram abaixo da referência de US$ 3.750. A checagem de soma sozinha não estabelece completude.

A extensão mcn_amount_binding.py usa a memória de procedimentos v1 restaurada. Para listas explícitas em inglês com três ou mais itens, tenta vincular cada nome a um preço em dólar inteiro no texto do usuário. Exige uma ocorrência válida por item e posições distintas. Guarda índices e intervalos de caracteres. Não resolve correções históricas, sinônimos gerais ou a identidade do comprador. A proximidade é uma hipótese linguística. Um candidato não altera a resposta. Não usa as respostas propostas para selecionar operandos.

Teste local com 24 variações numéricas de uma mesma lista, inclusive preços iguais em posições distintas, e 120 controles negativos. Testa regressões da regra, sem demonstrar generalização linguística. A memória vazia não ativa a soma. Os dados de treinamento da rota permanecem inalterados.

## Primeiro ensaio real

[Execução 50087032708](https://github.com/marceloroldao/memoria.ia/actions/runs/50087032708), revisão 9762b2d. Os 216 contextos produziram 188 casos sem rota de soma, 26 sem lista fechada e dois sem vínculos completos. São duas seleções da mesma pergunta 85fa3a3f. A primeira gramática encontrou zero dos quatro vínculos. Loja, destinatário, menção abreviada e preço por pacote dificultaram a associação.

A revisão seguinte admite alguns complementos de loja e destinatário, com controles sintéticos adicionais. Não completa uma lista com sinônimo sem confirmação nem transforma preço unitário em despesa total. A pergunta conhecida serve para diagnóstico de desenvolvimento. Repetir com os mesmos contextos não estabelece generalização.

## Repetição com complementos

[Execução 50087551352](https://github.com/marceloroldao/memoria.ia/actions/runs/50087551352), revisão 1ecc47a. Testes estruturais, BDR e repetição concluídos. SHA-256 do artefato ba50d1aaf49ae7d9fbdc4e6706468d384013c1f116208a6015ee4f8180c6c5ce.

Nos dois contextos da mesma pergunta, a regra passou de zero para três vínculos únicos entre quatro itens. Reconheceu tigela, copo medidor e coleira. O texto abrevia dental chews para chews e informa US$ 10 por pacote. O código não estabeleceu o quarto vínculo nem confirmou quantidade comprada. Nenhum candidato completo entre as 216 seleções. Nenhuma resposta foi substituída. Para a próxima etapa, testar referências abreviadas e quantidade explícita, com casos de item concorrente, pacote repetido e quantidade ausente.
