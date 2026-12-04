# Passagem A: estrutura de referência

Base Memoria.ia RC3 `e50ac89acdf45cf6b21db2135180e46aedd6b3d1`.
BDR `317882a00f041fc1568ff986af8016b09453f21a`. 64 sementes reservadas,
20000–20063. Eventos tipados têm sujeito, relação, valor, tempo e testemunho.
Ambos os motores recebem os mesmos eventos. Para cadeias, a mesma visão
ativa contém todas as afirmações mais recentes por sujeito e predicado.
Um conflito contemporâneo deve preservar os valores distintos. Correções
superam o estado antigo, que permanece no histórico.

O candidato usa R8 para expandir cada salto e R7/R8 para atual, anterior e
mudança. O comparador é um grafo temporal local com adjacências indexadas
e histórico por relação, sujeito e tempo. O mesmo executor de cadeias
encadeia os saltos dos dois motores, preservando testemunhos de caminhos
completos. O gabarito é declarado no desenho dos casos, fora dos motores.
Casos: duas e três etapas, alternativas reunificadas, conflito na cadeia,
suporte desigual simultâneo, evidência ausente, correção atual/anterior,
delta e conflito atual. As sementes mudam IDs, ordem, tempos e distratores.
Todos os casos ficam no mesmo conjunto e nenhum é escolhido pelo resultado.

Métrica primária: resposta exata em estado, valores e testemunhos.
Reportar também acerto de conteúdo, cobertura de resposta única, p50 e p95
da resolução, erros por categoria e reabertura com reconstrução. O limiar
exploratório para vantagem conjunta é acerto exato superior e p95 menor.
Usar três passagens cronometradas, depois de aquecer e alternando a ordem.
I/O e reconstrução ficam fora do cronômetro e são registrados à parte.
Persistir o mesmo log em BDR RC4, reabrir, reconstituir as projeções e
comparar o conteúdo e a proveniência de todas as respostas. Nenhum RAG,
serviço de grafo externo, front-end textual ou LLM entra nesta passagem.
