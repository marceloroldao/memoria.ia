# Auditoria da Memoria.ia

## Base escolhida

| Referência | Revisão examinada | Papel |
| --- | --- | --- |
| `main` | `a26c8d1d1fedd2aa3a9506d9879577993bde22e3` | Base da experiência. Inclui R1–R14 e o gate de checkpoint do espelho BDR. |
| `feat/native-temporal-recall` | `89207554b61efbde8bb99aa109e3b543a0ccc321` | Ponta mais recente encontrada. Diverge da `main` desde `83e0a973` e inclui geração de trajetórias, previsões temporais, mudança de regimes e revisão por testemunhos. |
| `experiment/address-trajectory-v2` | `45fdbe5b2404e00d40f492c2e503172a8eb22433` | Fonte dos sete módulos históricos. |
| `v2.0.0-rc1` / `v2.0.0-rc2` | `e239a40c` / `e38f27b6` | Tags de publicação preservadas. |
| BDR `v1.2.0-rc4` | `317882a00f041fc1568ff986af8016b09453f21a` | Biblioteca C Atomic ABI compilada para a baseline e para o experimento. |

A `main` foi escolhida pela presença do contrato BDR auditado e por fornecer uma
base com regressão abrangente. A branch temporal tem um modo posicional que
preserva repetições consecutivas e é a referência a comparar antes de integrar
o laboratório ao core. Seus probes de regime e previsão fazem inferência em
séries de entidades e ticks, enquanto este experimento utiliza apenas prefixos
opacos com consequências categóricas.

## R1–R14

| Etapa | Mecanismo no repositório | Aplicação nesta pesquisa |
| --- | --- | --- |
| R1 `bc69bde` | Trajetória de ocorrência, sequência, vizinhança exata, consulta somente leitura | Admissão de ocorrências imutáveis. A projeção local preserva posições e repetições consecutivas, que o índice R1 da main colapsa. |
| R2 `f90191d` | Trajetórias duráveis, cursor e revisões de endereço | Reconstrução pelo diário observado e teste de reabertura. |
| R3 `3187451` | Composição recorrente e convergência multiescala | Candidato para Fase 3. Exigir suporte por ocorrências independentes. |
| R4 `34171df` | Fronteiras, rollout local e recuperação após esgotamento | Reutilizar invariantes de não costurar ocorrências por um hub e preservar alternativas. |
| R5 `946aedb` | Atratores por dominância de dimensões e massa de associação | Inspira competição e abstenção. O experimento testa decaimento de testemunhos em ablação, com comparação por frequência. |
| R6 `6e788b6` | Equivalência revogável por linhagens independentes | Candidato para testar transferência com símbolos renomeados e papéis equivalentes. |
| R7 `3f4b6f4` | Estado atual, histórico, mudanças e navegação temporal | Distinguir observações históricas, regime atual e futuros ainda possíveis. |
| R8 `7aacaf9` | Interface somente leitura de inferência, com precedência da evidência direta | Referência para futura integração. |
| R9 `32c5222` / `c30c01a` | Gate estrutural sem LLM, com casos negativos e concorrentes | Reusar critérios de abstenção e isolamento. |
| R10 `ff3e4c7` | Context Compiler com evidência, conflito e incerteza | Estrutura de referência para transporte dos testemunhos e alternativas. |
| R11 `64115e1` / `f11ffa0` / `029d16b` | Validação epistêmica, evidência em quarentena e admissão explícita | O diário aceita a consequência observada. O rastreio de previsão é separado. |
| R12 `f1df467` | Envelope cognitivo versionado e gate do transporte Server | Possível interface futura para LIVE/NOV. |
| R13 `2b75204` | Convergência de portadores do Bit.analyze para endereços estruturais | Adaptadores de modalidade ficam para prova posterior. |
| R14 `b197299` | Controle de recuperação e medição da trilha antes da linguagem | Reexecução local reproduziu 5/5 casos, zero chamadas externas e zero chamadas LLM. Pacotes de ambiguidade e ausência permaneceram maiores que a recuperação bruta. |

O [plano de reconciliação](../../../docs/V2_POST_RC1_RECONCILIATION.md) contém os
gates originais. O controle R14 de tokens é uma estimativa com adaptador simulado.

## Módulos históricos recuperados como referência

| Módulo | Ideia aproveitável | Decisão |
| --- | --- | --- |
| `prediction_error_v2` | Classificar divergência estrutural | Adaptado para acerto, abstenção, alternativa concorrente e resultado inédito. |
| `active_information_v2` | Intenção efêmera de observar o que separa futuros | Adiar até existir ação experimental com custo e consequência observável. |
| `branch_evolution_v2` | Eliminar hipóteses efêmeras conforme a observação | Usar R4 nas fases de rollout. Preservar invariantes de posição e cache. |
| `active_causal_loop_v2` | Ciclo de intervenção sobre hipóteses explícitas | Recuperar protocolo quando o agente puder escolher e executar ações no ambiente. |
| `structural_curiosity_v2` | Explorar divergências entre futuros candidatos | Reavaliar com orçamento de exploração, alternativas e controles no servidor. |
| `structural_transfer_forecast_v2` | Transferir futuro sob compatibilidade relacional | Reusar casos adversariais como testes de compatibilidade futura. |
| `structural_role_abstraction_v2` | Comparar papéis topológicos por geometria relacional | Comparar com R6 e com controles de renomeação em ambientes reservados. |

Os 44 testes dos módulos históricos passaram no checkout original. Entradas
dependentes da tokenização histórica, superfícies textuais e políticas de
compatibilidade antigas ficaram fora da implementação.

## Baseline local

- Linux x86_64, Python 3.12.14 e GCC 14.2 com BDR RC4 compilado em Release.
- `main` com `BDR_ATOMIC_LIBRARY` e sem proxies no processo do teste: **920
  aprovados e 32 pulados**. Os pulos são de ABI mobile/produto e da extensão
  legada BDR v1.1, executados em workflows próprios.
- A primeira execução sem BDR Atomic teve 903 aprovados, 48 pulados e uma falha
  no adaptador Gemini, provocada pelo proxy SOCKS do executor sem `socksio`.
  Com BDR mas mantendo o proxy foram 919 aprovados, 32 pulados e a mesma falha.
- A ponta de recall temporal teve 27 aprovados na bateria de trajetória estrutural,
  estado temporal e R9.
- Na mesma ponta, os três probes de regime recente, previsão de transição e
  testemunhos tiveram **70 aprovados** com a biblioteca mobile nativa compilada
  contra o BDR RC4. Os 36 pulos da primeira execução foram cobertos nessa rodada.
