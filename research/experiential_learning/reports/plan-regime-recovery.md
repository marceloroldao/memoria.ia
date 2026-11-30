# Ciclo autônomo para medir recuperação de padrões

Partida: experimento de previsão estrutural no commit `f219166` da branch
`research/experiential-skill-acquisition-v2` de `marceloroldao/memoria.ia`.
Escopo: até 12 rodadas em 24 horas, com uma rodada a cada duas horas.

## Sequência de trabalho

| Rodadas | Entrega esperada |
| --- | --- |
| 1–2 | Reproduzir a baseline, especificar métricas e sementes de avaliação e construir o simulador de prefixos intercalados, com regimes de duração variável. |
| 3–4 | Implementar controles pareados: histórico completo, limpeza do modelo na troca sem apagar o diário, última observação, janela recente simples e contagem acumulada. |
| 5–6 | Rodar mudanças com e sem ruído, retornos de regimes e ablações. Medir acurácia, erros, abstenção e observações até recuperação. |
| 7–8 | Verificar retenção por reabertura real do BDR e ausência de chamadas externas. Investigar falhas e corrigir problemas demonstráveis. |
| 9–10 | Validar com sementes reservadas, repetir a comparação pareada e registrar efeitos, custos e limites. |
| 11–12 | Verificar GitHub Actions, fechar as conclusões e publicar o resumo final em português. |

Cada rodada retoma a primeira entrega incompleta, confirma a ponta atual da
branch e registra código, testes e resultados efetivamente executados. O
relatório `regime-recovery-final.md` é atualizado assim que houver evidência.
Na última rodada ele consolida avanços, falhas, evidência, lacunas, próximo
experimento e links para commits, métricas e CI. Uma rodada bloqueada registra
o motivo e o que pôde verificar.

Use o BDR RC4 fixado na baseline. Preserve observações originais, mantenha
inferência somente leitura e separe previsão de consequência observada.
Execute sem LLM ou embeddings externos na trilha cognitiva. Trabalhe somente
na branch experimental, preservando a main, as releases e os dados de produção.
Habilidades, navegação e transferência ficam para uma etapa posterior.
