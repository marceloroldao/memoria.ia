# Formação e reutilização de competências por experiência

O [ensaio anterior](../robot_competence/README.md) reutilizava um controlador criado para atravessar e parar. Aqui, o agente extrai da experiência parte da competência de parada e decide em quais cenas inéditas ensaiar cada fragmento. Sem LLM.

## Formação da biblioteca

O BDR RC4 recebe primeiro movimentos de treino para os modelos de avanço, manobra lateral e frenagem. O mesmo planejador local do teste anterior, com horizonte de uma ação, então executa 240 travessias. Em cada episódio que chegou ao alvo, o algoritmo examina os últimos três e quatro comandos, com direção expressa em relação à orientação da curva. Um padrão com pelo menos dois comandos distintos é admitido quando aparece em três ou mais episódios bem-sucedidos distintos. A forma de extrair sequências, as variáveis e o objetivo são definidos pelo experimento. O conteúdo das sequências vem das ações executadas.

O catálogo associa cada padrão a suas experiências de origem. Para recuperá-lo, o agente compara distância do alvo, velocidade, classe de piso, inclinação, curvatura, folga e desvio lateral. Ensaia até três padrões recuperados no estado observado. Só usa um padrão quando a projeção prevê parada dentro do alvo sem ultrapassar a folga. Cada comando é executado individualmente. Se o efeito observado divergir da trajetória projetada, o agente abandona o restante da sequência e retoma a busca local.

## Protocolo

- Ambos os agentes recebem os mesmos sensores estruturados, o mesmo modelo de movimento, as mesmas ações possíveis, o mesmo planejador local e ambos os limites de 15 ações executadas e 270 projeções por missão. As verificações hipotéticas do catálogo contam contra o orçamento de projeções.
- O primeiro lote contém 120 percursos, avaliados no freio normal e no freio enfraquecido. A sequência de cursos é a mesma para os dois agentes em cada regime. A semente das cenas difere da semente de treino. Os parâmetros reais de enfraquecimento são ocultos para os agentes.
- Uma segunda rodada usa outros 120 percursos, com os mesmos regimes, e inclui um terceiro braço. Ele habilita o reaproveitamento somente após uma frenagem observada confirmar a previsão naquela classe de piso. A confirmação exige velocidades previstas e medidas em faixa não saturada e erro de até 0,05. Uma sequência que depende de frear em um piso sem confirmação fica inelegível. A confirmação usa os comandos escolhidos normalmente durante a missão.
- O catálogo é congelado antes das avaliações e reconstruído do BDR após reabertura. As projeções hipotéticas ficam em RAM. O diário contém os resultados de ações executadas pelo simulador.
- Contamos missões concluídas, falhas, ações executadas, projeções e comparações de contexto. Comparações de contexto e projeções têm custos diferentes. O ensaio não mede latência nem uso de CPU.

## Resultados

De 240 travessias de treino, 231 chegaram ao alvo. O algoritmo consolidou 43 sequências. A mais frequente apareceu em 39 episódios e consistia em deixar o robô avançar sem potência por dois passos e então frear com meia força.

| Lote e condição | Planejar do zero | Reutilizar | Reutilizar após confirmação |
| --- | ---: | ---: | ---: |
| Primeiro, freio normal | 117/120 | 117/120 | — |
| Primeiro, freio enfraquecido | 93/120 | 71/120 | — |
| Segundo, freio normal | 117/120 | 117/120 | 117/120 |
| Segundo, freio enfraquecido | 78/120 | 53/120 | 78/120 |

No primeiro lote, o reaproveitamento em freio normal manteve as mesmas chegadas pareadas e reduziu as projeções de 17.115 para 12.356, uma redução de 27,8%. Também fez 15.164 comparações de contexto. Com freio enfraquecido, o reaproveitamento perdeu 22 chegadas que o planejador de uma ação conseguiu. A validação da sequência usava a mesma física desatualizada, e a detecção durante a execução veio tarde em parte das missões.

No segundo lote, a confirmação manteve as mesmas 117 chegadas no freio normal e reduziu as projeções de 17.190 para 12.260, uma redução de 28,7%, com 12.752 comparações de contexto. Executou 1.163 ações, frente a 1.146 do planejador local. Com freio enfraquecido, confirmou zero sequências para reutilização, recorreu ao planejamento local em todos os casos e preservou as mesmas 78 chegadas. A precisão da confirmação depende do tipo de mudança e da resolução dos sensores. O resultado mede a redução de projeções, sem estimar o custo total nem provar menor latência.

Após fechar e reabrir o BDR, foram recuperadas 13.739 observações e o mesmo catálogo de 43 padrões. Duas execuções completas em bancos novos geraram JSON idêntico. Doze testes unitários passaram, incluindo nove dos pilotos anteriores. [Dados completos, padrões e resultados pareados](results.json)

## Limites

O ensaio aprende fragmentos de parada em uma família de cenas sintéticas com percepção estruturada e um objetivo de parada previamente definido. As sequências aprendidas podem ser espelhadas e interrompidas com base na cena, mas a revisão do modelo de movimento e a invenção autônoma de objetivos ou de uma hierarquia de competências estão fora deste ensaio. A alteração do freio é um desvio controlado e consistente. A verificação com uma única medição ainda precisa ser avaliada com sensores ruidosos e mudanças dentro de uma manobra.

## Reprodução

Compile o BDR RC4 conforme as [instruções do primeiro piloto](../robot_counterfactual/README.md#reprodução) e execute na raiz do repositório com Python 3.12. Use um diretório BDR novo a cada repetição.

```bash
PYTHONPATH=../bdr-rc4 python3 -m unittest \
  research.robot_competence_recall.test_recall \
  research.robot_competence.test_competence \
  research.robot_skill_physics.test_skill \
  research.robot_counterfactual.test_planner -v
PYTHONPATH=../bdr-rc4 python3 -m research.robot_competence_recall.benchmark \
  --db ../robot-competence-recall.bdr \
  --bdr-lib ../robot-bdr-build/libbdr_atomic_c_api.so \
  --output ../robot-competence-recall-results.json
cmp research/robot_competence_recall/results.json ../robot-competence-recall-results.json
```
