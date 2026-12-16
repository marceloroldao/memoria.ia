# MCN • Recuperação complementar por termo raro

## Resultado da replicação rep1

[Execução 49859818970](https://github.com/marceloroldao/memoria.ia/actions/runs/49859818970), revisão 6837f5c. A recontagem dos 96 arquivos reproduziu o resumo pareado. Nenhum ID coincide com os 48 de recovery1. Os testes estruturais e do BDR passaram. Não houve geração de respostas.

| Método | Perguntas completas / 96 | Turnos / 163 | Tokens de contexto |
|---|---:|---:|---:|
| Denso 12 | 82 | 142 | 174.696 |
| Termo raro 12 | 84 | 143 | 183.478 |
| Qwen 12 | 82 | 139 | 189.308 |
| Denso 14 | 83 | 146 | 199.126 |
| Qwen complementar 14 | 84 | 144 | 214.320 |

O número após cada método é o máximo de turnos. Os 48 candidatos por pergunta continham 159 turnos relevantes e permitiam completar 92 perguntas. As categorias ficaram desiguais após as exclusões, com apenas uma pergunta de preferência, 28 temporais, 19 multissessão e 16 em cada categoria restante. Não extrapolar a taxa para todo o LongMemEval.

O Qwen fez leituras verificadas em 91 casos e consumiu 13.683 tokens para escolher termos. O ganho de completude de recovery1 não se repetiu. Contra o denso 12, uma vitória e uma derrota em completude (p bilateral exato = 1), um turno recuperado e quatro perdidos. O termo raro teve duas vitórias e nenhuma derrota em completude contra o denso 12 (p = 0,5). O resultado é exploratório.

A versão complementar preservou todos os índices selecionados pelo denso 12. Ganhou dois turnos sem perder nenhum contra esse controle. Frente ao denso 14, ganhou um turno e perdeu três, consumindo 15.194 tokens de contexto a mais. Houve uma vitória e nenhuma derrota em completude nessa comparação (p = 1). Nenhuma promoção do método.

## Desenvolvimento rare1

Reutilizar os 48 e os 96 casos identificados acima e publicar totais separados. Os dados já orientaram a hipótese. Não contam como nova validação. Os cinco métodos prévios continuam como controles. O Qwen roda para os controles e seu tokenizador mede o contexto comum. Nenhuma saída do Qwen participa da escolha por termo raro.

1. rare14 mantém a prioridade dos 12 densos, tenta até duas testemunhas do termo menos frequente e completa na ordem densa até 14, com teto de 4.096 tokens.
2. rare_capped mantém exatamente os turnos que couberam no denso 12. Acrescenta testemunhas inéditas respeitando o custo real do denso 14 na mesma pergunta e completa com turnos daquele controle que ainda caibam. Verificar origem, preservação e limite após montar o contexto.
3. Comparação principal de desenvolvimento entre rare_capped e denso 14. Para justificar validação posterior, exigir mais perguntas completas e pelo menos tantos turnos relevantes no total dos 144 casos, sem perder completude agregada em nenhuma das duas amostras. Relatar ganhos e perdas individuais. Os limites cobrem o contexto do leitor, não o tempo de busca ou a computação do encoder.
