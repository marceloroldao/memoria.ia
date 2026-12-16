# MCN • Recuperação de evidências no LongMemEval S

## Resultado do piloto com escolha restrita

[Execução 49850439400](https://github.com/marceloroldao/memoria.ia/actions/runs/49850439400), revisão 7476e43. Os testes estruturais e BDR nativo passaram. O Qwen2.5-1.5B-Instruct local escolheu um termo nas oito perguntas. O programa executou oito buscas e 12 leituras verificadas em seis perguntas. Cinco conjuntos de contexto e duas respostas mudaram.

Nos seis casos respondíveis, busca densa e MCN entregaram os mesmos 10/10 turnos e 9/9 sessões anotados. Quatro respostas densas e cinco do MCN foram literalmente “I don't know.”. Nas duas perguntas de abstenção ambos devolveram essa frase. É uma contagem textual, sem juiz de QA. O leitor recebeu 16.444 tokens no braço denso e 15.721 no MCN. Somando 1.137 tokens de escolha, o MCN consumiu 414 tokens de entrada a mais. Essas contagens excluem o encoder comum.

## Protocolo anterior aos resultados de recovery1

Ativar MCN_RECOVERY=1. Selecionar oito perguntas respondíveis por categoria, ordenadas pelo SHA-256 de mcn-recovery-v1: seguido do ID. Excluir as 120 perguntas dos estudos semânticos anteriores e o piloto de oito. O conjunto público já foi usado em estudos lexicais. Esta é uma comparação de desenvolvimento.

- Denso usa os 12 primeiros candidatos.
- Rare escolhe sempre o primeiro termo do menu, o menos frequente pelos critérios de menu1.
- MCN usa o mesmo menu com escolha pelo Qwen. Ambos os navegadores mantêm quatro âncoras, leem até duas testemunhas e completam pela ordem densa.

Compartilhar os 48 candidatos, a verificação de origem e o limite de 4.096 tokens por contexto. Não gerar respostas. Abrir rótulos de evidência somente depois de fechar os três contextos. Salvar índices locais de turnos relevantes recuperados para distinguir trocas mesmo quando o total empata.

Comparação primária por número de perguntas com todos os turnos anotados recuperados. Exigir vantagem sobre ambos os controles e ausência de perda líquida de turnos frente a cada um antes de propor replicação independente. Relatar ganhos, perdas, sessões e margem de recuperação dentro dos 48 candidatos. O teste não mede precisão de respostas nem permite declarar superioridade sobre outros sistemas.
