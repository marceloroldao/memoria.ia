# Competência de atravessar e parar

Este experimento estende o [piloto de habilidades compostas](../robot_skill_physics/README.md). Ele acrescenta frenagem à biblioteca, combina avanço, direção e frenagem para alcançar uma posição com velocidade baixa e reutiliza a mesma competência em uma missão com duas paradas.

## Como funciona

1. **Treino isolado.** São 45 movimentos por habilidade e por classe de piso, em três classes. O avanço e a frenagem são treinados em trechos retos, com inclinações e velocidades iniciais variadas. A manobra lateral é treinada em curvas largas e planas. Os deslocamentos e velocidades medidas ajustam os coeficientes de cada habilidade.
2. **Cópia da cena.** Cada trecho tem classe de piso, inclinação, curvatura e folga. O estado inicial tem posição longitudinal, posição lateral e velocidade. A função de projeção aplica a habilidade longitudinal indicada pelo comando e usa o avanço previsto para estimar o deslocamento lateral.
3. **Composição.** O buscador recebe apenas ações, projeção de estado, avaliação do objetivo e horizonte. A biblioteca inclui os comandos de frenagem quando a habilidade está cadastrada. O buscador não usa nomes de habilidades. A meta informa a posição de parada e a velocidade máxima. Nenhuma sequência de comandos é dada ao agente.
4. **Execução e revisão.** Após cada comando real, o agente planeja de novo a partir do estado medido. O braço adaptativo também ajusta a estimativa de frenagem com observações cuja velocidade final ficou fora dos limites de saturação, que impedem calcular diretamente o efeito da frenagem. A revisão vale para a missão corrente.
5. **Reutilização.** A missão de duas paradas chama a mesma função de atravessar e parar para cada destino. Após a primeira parada, passa a posição medida e a biblioteca atualizada para a segunda travessia. A sequência de destinos é dada, e a sequência motora é descoberta pelo agente.

O buscador genérico desta etapa é uma extração experimental. A versão anterior, que enumerava comandos de avanço e direção na própria busca, permanece no piloto original. A implementação de `search.py` é comum a todos os braços deste ensaio.

## Avaliação

- 72 percursos de uma parada e 36 de duas paradas, todos inéditos. Cada cenário é avaliado com frenagem normal e com a frenagem enfraquecida sem aviso. A cena e o orçamento de 15 comandos por parada são iguais entre os braços.
- O alvo aceita posição dentro de 0,24 unidade da meta e velocidade de até 0,075. Exceder a folga lateral ou passar do limite do alvo encerra a missão como falha.
- O controle sem frenagem mantém avanço, direção e a possibilidade de deixar o robô rodar sem potência. A frenagem agrupada usa um único ajuste para os três pisos. Os demais braços variam o horizonte, o acesso aos coeficientes reais e a atualização pela experiência.
- O horizonte longo compara até três comandos e mantém até oito trajetórias por nível. O horizonte curto compara um comando. O oráculo recebe os coeficientes reais e usa a busca de três comandos. Ele é uma referência de qualidade do modelo naquele planejador. O oráculo e o horizonte curto ajudam a diagnosticar perdas da estratégia de busca.
- A comparação de uma ação foi estendida às missões de duas paradas e ao braço adaptativo após a primeira execução diagnóstica. A extensão manteve os layouts, os parâmetros e a regra de parada.

## Resultados

| Estratégia | Uma parada normal / 72 | Uma parada com freio fraco / 72 | Duas paradas normais / 36 | Duas paradas com freio fraco / 36 |
| --- | ---: | ---: | ---: | ---: |
| Sem habilidade de frear | 0 | 0 | 0 | 0 |
| Frenagem agrupada, três ações | 56 | 22 | — | — |
| Três habilidades, uma ação | 70 | 60 | 34 | 17 |
| Três habilidades adaptativas, uma ação | 70 | 61 | 34 | 15 |
| Três habilidades, três ações | 64 | 8 | 30 | 0 |
| Três habilidades adaptativas, três ações | 64 | 14 | 30 | 0 |
| Oráculo, três ações | 65 | 44 | 30 | 6 |

Com o piso normal, o buscador montou trajetórias de travessia e parada usando as três habilidades. O mesmo controlador completou as duas paradas em 34 de 36 missões com horizonte de uma ação e em 30 de 36 com horizonte de três ações. O braço sem comandos de frenagem falhou em todos esses percursos sintéticos.

O horizonte de três ações produziu mais ultrapassagens do alvo do que o horizonte de uma ação. Com freio enfraquecido, caiu de 58 para 49 ultrapassagens após habilitar a correção local, e as chegadas subiram de 8 para 14. O oráculo de três ações também ultrapassou o alvo em 24 dos 72 casos. A diferença de horizonte mede o efeito da busca e da avaliação deste protótipo. Ela merece um teste específico de como a busca preserva e ordena trajetórias com frenagem antecipada.

Em uma cena de freio enfraquecido, o alvo era 3,810. A versão congelada de três ações terminou em 4,080, com velocidade 0,217. A versão adaptativa terminou em 3,803, com velocidade 0,032. No agregado, a adaptação de uma ação reduziu o erro médio da velocidade prevista durante as frenagens de 0,1021 para 0,0431 nas missões de duas paradas alteradas. As trajetórias executadas podem diferir entre braços. O número de missões completas caiu de 17 para 15. Melhorar a previsão local ainda precisa se traduzir em maior sucesso da missão.

O BDR RC4 recuperou 13.984 observações após reabrir, incluindo 405 de treino e 13.579 ações simuladas efetivamente executadas. Duas execuções completas geraram JSON idêntico. Nove testes unitários passaram, incluindo seis dos pilotos anteriores. [Dados completos e trajetória ilustrativa](results.json)

## Limites

O ambiente é um simulador cinemático discreto, sem ruído em avaliação. A forma das equações, as classes de piso e a segmentação da cena são dadas. A memorização recupera os coeficientes de treino a partir do diário. As correções locais são usadas dentro da missão. Este ensaio cobre composição motora e reutilização da competência em dois destinos prescritos. A descoberta autônoma de uma competência como nova entrada do catálogo e a transferência para física independente ainda precisam de testes.

## Reprodução

Na raiz do repositório, compile o BDR RC4 conforme as [instruções do primeiro piloto](../robot_counterfactual/README.md#reprodução). Use Python 3.12 e um diretório BDR novo em cada execução.

```bash
PYTHONPATH=../bdr-rc4 python3 -m unittest \
  research.robot_competence.test_competence \
  research.robot_skill_physics.test_skill \
  research.robot_counterfactual.test_planner -v
PYTHONPATH=../bdr-rc4 python3 -m research.robot_competence.benchmark \
  --db ../robot-competence-observations.bdr \
  --bdr-lib ../robot-bdr-build/libbdr_atomic_c_api.so \
  --output ../robot-competence-results.json
cmp research/robot_competence/results.json ../robot-competence-results.json
```
