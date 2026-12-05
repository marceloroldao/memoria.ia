# Planejamento com a dinâmica aprendida de duas habilidades

Este ensaio dá continuidade ao [teste de planejamento contrafactual](../robot_counterfactual/README.md). A Memoria.ia aprende os coeficientes de duas habilidades com movimentos observados separadamente. Em uma cena nova, compõe as duas previsões e usa o resultado para comparar trajetórias antes de agir.

## Cena, habilidades e experiência

A cópia estrutural contém classe de piso, inclinação, curvatura, folga lateral e distância até o objetivo. Durante a busca, cada trajetória aparece como uma sequência de posições projetadas nessa cópia. A busca compara seis comandos de potência e direção em um horizonte de até três ações. O agente executa um comando e começa a próxima decisão na posição efetivamente medida.

- **Avanço longitudinal.** Em pistas abertas e retas de inclinação variável, o agente aprende quanto avança para cada potência e inclinação. A previsão é `Δx = potência × (g − d × inclinação)`. Os coeficientes `g` e `d` são ajustados por mínimos quadrados a partir de 90 movimentos.
- **Manobra lateral.** Em uma pista larga, plana e com curvas, o agente observa potência, direção, curvatura e avanço medido. A previsão é `Δy = k × curvatura × Δx² + s × direção × Δx`. Aprende `k` e `s` a partir de 108 movimentos.
- **Composição.** Em uma passagem estreita com rampa e curva, a previsão de avanço vira entrada da previsão lateral. A folga delimita as trajetórias admissíveis. Nenhuma passagem estreita aparece no treino.
- **Correção.** No braço adaptativo, o erro entre a previsão e o deslocamento observado ajusta os coeficientes locais antes da próxima ação. A correção usa o avanço medido no ajuste lateral. Cada missão começa com o mesmo conhecimento de treino, e os ajustes locais não passam de uma missão para outra.

## Avaliação

São 120 cenas inéditas. Cada cena é usada uma vez com a física esperada do piso e uma vez após uma alteração não anunciada na resposta de avanço e manobra. Os seis braços recebem geometria, classe de piso, estado inicial, seis comandos, horizonte de busca e orçamento de 11 ações idênticos. Cada braço executa 240 missões.

O modelo agrupado ajusta as mesmas duas equações com todos os pisos juntos. Os controles de habilidade única especializam uma equação por piso e deixam a outra agrupada. O modelo composto especializa as duas. O adaptativo acrescenta a correção em missão. O oráculo recebe os coeficientes reais da cena como referência para o mesmo planejador.

O erro de previsão inicial é a distância euclidiana entre o deslocamento previsto e o observado para os mesmos seis comandos em todas as cenas. O avaliador faz essas medições isoladamente. O agente não as recebe. O erro durante a execução usa os comandos que cada agente escolheu, que podem variar entre braços. O simulador contabiliza contato quando a posição lateral de chegada excede a folga da cena.

| Modelo | Chegadas / 120, piso esperado | Contatos | Chegadas / 120, piso alterado | Contatos |
| --- | ---: | ---: | ---: | ---: |
| Agrupado | 49 | 63 | 61 | 27 |
| Avanço por piso | 57 | 58 | 63 | 25 |
| Manobra por piso | 85 | 19 | 63 | 10 |
| Composto | 108 | 4 | 72 | 7 |
| Composto adaptativo | 111 | 0 | 75 | 1 |
| Oráculo | 111 | 0 | 76 | 0 |

No piso esperado, o erro inicial médio para o mesmo conjunto de comandos caiu de 0,1702 no modelo agrupado para 0,0176 no composto. Na física alterada, ambos os braços compostos partiram do mesmo erro inicial médio de 0,1547. O adaptativo chegou em três cenas em que o congelado falhou, e a relação inversa ocorreu em zero cenas. Em ambos os regimes, o oráculo também contou missões que esgotaram o orçamento.

Na cena alterada 117, o primeiro comando teve avanço previsto de 0,493 e avanço observado de 0,418. Após incorporar a diferença, o braço adaptativo escolheu potência máxima no segundo passo, enquanto o congelado manteve a potência de 0,55. O adaptativo chegou após nove passos. O congelado atingiu a lateral no décimo.

As 198 observações de treino e as 11.482 ações de avaliação foram gravadas no BDR RC4. O planejador fez as projeções em memória. Fechamento e reabertura recuperaram a mesma sequência, o mesmo hash e os mesmos modelos de treino. Duas execuções completas com BDRs novos geraram JSON idêntico, e seis testes unitários passaram, incluindo os três do piloto anterior. [Dados completos](results.json)

## Limites

O ensaio usa um simulador discreto de baixa dimensão, poses observadas com precisão e classes de piso fornecidas como entrada. A forma das equações é especificada e coincide com a do simulador. Os dados determinam os coeficientes e testam a composição em geometrias inéditas. Ainda é preciso avaliar descoberta de variáveis, incerteza de sensores, dinâmica fora da forma escolhida e transferência para física independente ou hardware.

## Reprodução

Na raiz do repositório, compile o BDR RC4 conforme as [instruções do piloto](../robot_counterfactual/README.md#reprodução). Use Python 3.12 e um diretório BDR novo a cada execução.

```bash
python3 -m unittest research.robot_skill_physics.test_skill research.robot_counterfactual.test_planner -v
PYTHONPATH=../bdr-rc4 python3 -m research.robot_skill_physics.benchmark \
  --db ../robot-skill-observations.bdr \
  --bdr-lib ../robot-bdr-build/libbdr_atomic_c_api.so \
  --output ../robot-skill-results.json
cmp research/robot_skill_physics/results.json ../robot-skill-results.json
```
