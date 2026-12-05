# Planejamento contrafactual para robô simulado

A “Live Infinita na cabeça” é uma busca de até três decisões. Em um entroncamento, o robô compara entrar nas rotas norte e sul, fazer um desvio, mover-se até um ponto de observação ou parar. O planejador avalia as duas hipóteses de bloqueio e permite que as decisões futuras dependam do que o sensor indicaria em cada hipótese. Executa uma ação por vez e recalcula com o resultado observado.

Este experimento usa navegação topológica em Python e zero LLMs. Durações inteiras representam deslocamento. O modelo de um único portão bloqueado, o tempo gasto por ação e a utilidade são especificados no código. No piloto anterior com Nav2 e MuJoCo, a política que usava o histórico de turno falhou no cenário de inversão. O novo experimento isola o planejamento antes de voltar ao simulador físico.

## Protocolo

- O agente conhece os tempos das rotas, a duração da inspeção e o orçamento restante. O simulador mantém o portão bloqueado e o erro do sensor ocultos até executar uma ação que produza uma leitura ou um resultado.
- Cada braço recebe as mesmas 640 configurações de avaliação, 160 por regime, com posições de bloqueio, orçamentos, custos e erros de sensor pareados. Os 40 episódios de treinamento usam uma semente separada e executam uma inspeção cada.
- Em 80% dos episódios compatíveis, o turno e o lado bloqueado seguem a associação do treino. A associação cai para 20% na inversão e 50% no regime sem associação. Na deriva de sensor, a associação é de 80% e a inspeção tem a leitura invertida em 20% dos cenários. O modelo de planejamento assume um sensor correto.
- O controle reativo e o planejador usam a mesma função de avaliação e o mesmo conjunto de ações. O controle considera uma ação, enquanto o planejador considera até três. Cada um é avaliado com e sem histórico. Um quinto controle usa uma regra que inspeciona se o menor trajeto após a inspeção cabe no orçamento e compete com o desvio.
- A competição de trajetórias da Memoria.ia produz o prior a partir das leituras de treino, com suavização de um voto por hipótese. Esse prior fica congelado durante a avaliação. A leitura e a tentativa em rota bloqueada atualizam a crença da missão corrente. Uma tentativa observada pode corrigir uma leitura errada anterior.
- A perda é o tempo gasto mais quatro unidades por tentativa em rota bloqueada e doze por missão sem chegada. Menor perda é melhor. Sucesso, tentativas bloqueadas e tempo são registrados separadamente. Os tempos representam custos simulados. O trabalho computacional é contado em transições hipotéticas avaliadas.
- Cada resultado de ação executada, inclusive uma leitura ou decisão de parar, entra no diário BDR RC4. A leitura gravada continua sendo um evento de sensor com a origem do episódio. As previsões permanecem temporárias em RAM. O benchmark encerra e reabre o BDR para verificar contagem, hash de conteúdo e prior.

## Resultados

| Regime | Reativo | Histórico | Planejamento | Planejamento + histórico | Regra de inspeção |
| --- | ---: | ---: | ---: | ---: | ---: |
| Compatível | 6,688 | 5,225 | 5,175 | **4,881** | 5,812 |
| Invertido | 6,950 | 7,706 | **5,844** | 7,037 | 6,013 |
| Sem associação | 6,931 | 6,875 | **5,912** | 6,344 | 6,175 |
| Deriva do sensor | 6,819 | **4,844** | 5,981 | 5,375 | 7,287 |

A tabela mostra perda média por episódio. Nas 640 missões, o planejador sem histórico chegou em 581 e registrou 66 tentativas em rotas bloqueadas. O reativo chegou em 547 e registrou 126. O custo computacional foi de 21.266 transições hipotéticas no planejador e 6.778 no reativo. O máximo medido foi de 30 e 10 transições por decisão, respectivamente.

O histórico reduziu a perda média do planejador em 0,294 no regime compatível. No regime invertido, aumentou a perda média em 1,194 e elevou as tentativas bloqueadas de 16 para 52. A regra de inspeção teve menos tentativas bloqueadas do que os dois planejadores no agregado, com um número menor de chegadas. O histórico sem planejamento obteve a menor perda no cenário em que o sensor podia errar.

No episódio invertido `reversed/012`, o histórico dava 77% de probabilidade de bloqueio no norte. O robô gastou uma unidade para olhar, recebeu a indicação de bloqueio no sul e chegou pelo norte com as quatro unidades restantes. O desvio também cabia nas cinco unidades iniciais naquele episódio.

A reabertura recuperou 4.780 observações, incluindo 40 de treino e 4.740 ações da avaliação. Uma segunda execução, com um BDR novo, produziu um JSON idêntico. A saída inclui as comparações pareadas, o número de missões vencidas e perdidas por braço e a sequência do episódio ilustrativo. [Resultados completos](results.json)

O ensaio mede o efeito do horizonte de planejamento sob um modelo de navegação conhecido. O uso do BDR foi verificado como armazenamento e recuperação do histórico. A análise ainda precisa testar recalibração do prior, incerteza nas leituras e execução física via Nav2. A geometria topológica, o oráculo de bloqueio único e a distribuição sintética limitam a interpretação dos resultados.

## Reprodução

Executar a partir da raiz deste checkout, com Python 3.12, Git, CMake, compilador C++ e zlib de desenvolvimento. O commit BDR em uso é `317882a00f041fc1568ff986af8016b09453f21a`.

```bash
git clone --branch v1.2.0-rc4 --depth 1 https://github.com/marceloroldao/resolutive-DB.git ../bdr-rc4
test "$(git -C ../bdr-rc4 rev-parse HEAD)" = "317882a00f041fc1568ff986af8016b09453f21a"
cmake -S ../bdr-rc4/experimental/api_v86 -B ../robot-bdr-build -DCMAKE_BUILD_TYPE=Release
cmake --build ../robot-bdr-build --parallel --target bdr_atomic_c_api_shared
python3 -m unittest research.robot_counterfactual.test_planner -v
PYTHONPATH=../bdr-rc4 python3 -m research.robot_counterfactual.benchmark \
  --db ../robot-observations.bdr \
  --bdr-lib ../robot-bdr-build/libbdr_atomic_c_api.so \
  --output ../robot-counterfactual-results.json
cmp research/robot_counterfactual/results.json ../robot-counterfactual-results.json
```

Use um diretório BDR novo para cada repetição.
