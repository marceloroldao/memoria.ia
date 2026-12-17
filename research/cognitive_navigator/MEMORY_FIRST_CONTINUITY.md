# MCN • Continuidade de objetos sem identificador persistente

## Resultado e decisão

O protótipo consegue propor continuidade em observações estruturadas quando os atributos usados para distinguir objetos permanecem estáveis. Nos testes adversos, a troca desses atributos gerou associações falsas. Manter as propostas em diagnóstico, sem criar ou unir identidades R7. A memória treinada anterior não foi alterada.

## Método

Cada observação possui um identificador de origem próprio, escopo, sequência, tipo, modelo, característica, responsável e cor. O identificador de origem muda a cada observação e não é utilizado para calcular a correspondência. O programa recebe dois conjuntos temporalmente ordenados. Compara somente registros do usuário no mesmo escopo. A cor pode mudar. Modelo, característica e responsável precisam coincidir. Um atributo ausente não elimina um concorrente. É preciso haver apenas um predecessor e apenas um sucessor compatíveis. Uma interrupção declarada bloqueia a proposta. Não há fechamento transitivo ou escrita no histórico.

Trata-se de uma regra programada. Não houve aprendizado por linguagem natural, treino de pesos, extração automática de características ou teste de identidade em carros reais. O teste não mede ganho de QA no LongMemEval.

## Frota fechada

Dois veículos do mesmo modelo em dois momentos, três cores para cada uma das quatro observações, duas opções de diferenciação por acessório e duas por responsável. São 324 cenários correlacionados, com duas decisões em cada. Nenhum carro entra ou sai da frota. Ambos mantêm seus responsáveis e acessórios. O controle usa apenas modelo e cor, propondo o único predecessor compatível. O método experimental recebe mais atributos. Não é uma comparação com um sistema RAG.

| Método | Corretas | Erradas | Sem proposta |
|---|---:|---:|---:|
| Modelo e cor | 144 | 144 | 360 |
| Continuidade com atributos estáveis | 486 | 0 | 162 |

Em 324 das 486 associações corretas, a cor mudou. As 162 abstenções ocorreram quando modelo, responsável e característica eram iguais nos dois carros. O teste também verifica ordem de entrada, repetição do evento, isolamento entre escopos, fonte do assistente, evidência futura e atributos ausentes.

## Limite de identificação

Se outro carro substitui o primeiro e herda todos os atributos observáveis, os mesmos dados de entrada representam dois mundos distintos. O método propôs continuidade indevidamente no caso de substituição oculta e bloqueou a proposta quando a substituição foi informada. Esse contraexemplo não faz parte das 648 decisões acima.

Na sondagem local adicional, trocamos acessórios e responsáveis mantendo a identidade física. A regra conservadora exige que o vínculo continue único ao retirar a característica e, em teste separado, ao retirar o responsável. É uma análise de sensibilidade, não uma confirmação de identidade.

| Cenário | Método | Corretas | Erradas | Sem proposta |
|---|---|---:|---:|---:|
| Atributos estáveis, 8 decisões | Inicial | 6 | 0 | 2 |
| Atributos estáveis, 8 decisões | Conservador | 2 | 0 | 6 |
| Atributos trocados, 10 decisões | Inicial | 0 | 6 | 4 |
| Atributos trocados, 10 decisões | Conservador | 0 | 2 | 8 |

A troca simultânea dos dois atributos ainda engana a proteção. Os cenários são construídos para localizar falhas e as frações não estimam taxas de erro em produção. Um próximo teste útil exigiria uma testemunha independente, como um evento de transferência validado, que não dependa dos atributos trocados.

## Reprodução

Na raiz do repositório com Python 3.12, executar os dois módulos em processos separados.

```sh
python -m research.cognitive_navigator.mcn_object_history_continuity_probe
python -m research.cognitive_navigator.continuity_stress
```

Na [execução 50113243257](https://github.com/marceloroldao/memoria.ia/actions/runs/50113243257), revisão 3e238cf, os trabalhos estrutural, BDR nativo e piloto passaram. O log do trabalho estrutural reproduziu as 648 decisões e a falha por substituição oculta. O segundo módulo de estresse foi executado separadamente no ambiente local. Os arquivos blind.json e review.json do piloto permaneceram idênticos aos da execução 50109795134, pois a regra experimental não participou das respostas.
