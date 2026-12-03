# Protocolo de transferência de uma habilidade por papel estrutural

Piloto sintético, com a revisão de pesquisa `a348a8e` e BDR RC4
`317882a00f041fc1568ff986af8016b09453f21a`. Cada cenário oferece três ações,
representadas por vértices num grafo. A ação recompensada depende do papel
ordinal por grau, sorteado por mundo. O aprendiz recebe apenas as arestas,
as opções e a recompensa após agir. A regra de representação por grau é
fornecida pelo experimento.

Cada mundo tem dois grafos de origem. O agente experimenta as três ações em
cada um e registra papel e recompensa observada no diário nativo. Reconstrói
o candidato após reabertura do BDR. Teste reservado em 128 mundos pareados,
sementes 18000–18127. Os grafos de destino têm identificadores disjuntos,
outros graus, arestas entre opções e uma ordem aleatória de apresentação.
A avaliação mede o primeiro gesto, antes de qualquer recompensa de destino,
e a chance de atingir o objetivo em até dois gestos consecutivos sem repetições.

- Compatível: o papel útil permanece, embora o grafo e os rótulos mudem.
- Incompatível: o papel útil muda sem aviso observável antes da ação.
- Ambíguo: os três papéis empatam. O destino tem uma ação útil sorteada,
  inexplicável pelas características apresentadas.

Controles: a mesma busca aleatória sem experiência e um candidato derivado
de recompensas permutadas na origem, preservando a contagem por demonstração.
Um candidato ausente faz o agente usar a sequência de exploração do controle
vazio. Cobertura mede a taxa de propostas antes da exploração. A discordância
entre origem e destino só pode ser observada após atuar no destino.

Critério primário: pelo menos 20 pontos percentuais de ganho no primeiro
gesto compatível contra cada controle e limite inferior do IC95% pareado
acima de zero. Bootstrap de 10.000 reamostragens por mundo, semente 41203.
Critérios de integridade: concordância dos candidatos antes e depois de
reabrir, decisões equivariantes sob renomeação bijetiva, cobertura zero no
ambíguo e nenhum registro de previsão como fato. Reportar transferência
negativa mesmo com sucesso no braço compatível. Executar sob filtro de rede.
