# MCN • Replicação de recuperação

## Resultado de recovery1

[Execução 49854279064](https://github.com/marceloroldao/memoria.ia/actions/runs/49854279064), revisão b4f140b. Recontagem dos 48 arquivos individuais reproduziu os totais e as diferenças pareadas.

| Método | Perguntas com todos os turnos | Turnos | Sessões | Tokens de contexto |
|---|---:|---:|---:|---:|
| Denso | 40/48 | 72/87 | 77/83 | 80.029 |
| Termo raro | 40/48 | 71/87 | 77/83 | 85.029 |
| MCN com Qwen | 41/48 | 72/87 | 78/83 | 84.676 |

O MCN leu testemunhas em 43 perguntas e mudou 36 conjuntos. O Qwen usou mais 6.782 tokens de seleção. O contexto foi montado e medido, sem gerar respostas. Os 48 candidatos iniciais continham 81 dos 87 turnos e permitiam completar 45 perguntas. Das 15 omissões densas, nove ainda estavam no conjunto de candidatos.

Em gpt4_ec93e27f a leitura 125 completou a evidência. Em gpt4_d6585ce8 o turno 481, último dos 12 densos, saiu do contexto, deixando três dos cinco turnos em vez de quatro. Ambos os casos são temporais. O critério exploratório para replicar foi atingido, mas a cobertura completa teve só uma vitória e nenhuma derrota frente ao denso (teste exato bilateral pareado, p = 1). Não há vantagem estatística demonstrada.

## Protocolo rep1 fixado antes da execução

Usar MCN_RECOVERY=rep1. Excluir os IDs dos estudos semânticos anteriores, do piloto e de recovery1. Ordenar perguntas respondíveis por SHA-256 de mcn-recovery-rep1: seguido do ID. Selecionar até 16 por categoria e completar até 96 na ordem global restante se faltar alguma. A separação é por pergunta, sem garantia de independência entre históricos. O estudo lexical anterior teve acesso ao conjunto público.

Manter os três braços originais, versões de modelos, 48 candidatos, até 12 turnos e 4.096 tokens. Métrica primária de recuperação é a contagem de perguntas com todos os turnos anotados. Para declarar sinal replicado, exigir mais perguntas completas e nenhum déficit líquido de turnos contra ambos os controles. Para evidência estatística exigir também p bilateral exato menor que 0,025 nas duas comparações pareadas de completude (correção de Bonferroni). Relatar separadamente da primeira amostra.

Análise exploratória adicional com até 14 turnos e os mesmos 4.096 tokens. Preservar a prioridade dos 12 densos e acrescentar as testemunhas inéditas, completando por ordem densa. Comparar com os primeiros 14 densos para controlar a capacidade adicional. Conferir por pergunta que nenhum dos dois contextos ampliados perdeu um turno dos 12 originais após o limite de tokens. Essa análise não altera a métrica primária nem avalia a precisão de respostas.
