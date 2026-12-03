# Protocolo de transferência com preferência revisável

Base `6a52626cb94dbeb03aaac7777cea2a7a1a600661` e BDR RC4
`317882a00f041fc1568ff986af8016b09453f21a`. Usar 256 mundos reservados
(19300–19555), oito ações por destino, grafos e identificadores novos por
rodada. Emparelhar dois destinos do mesmo mundo, regra preservada e regra
alterada. O avaliador gera a mesma realização exógena de ruído para todos os
braços, por rodada e ação. Testar inversão de recompensa de 0%, 10% e 25%.
A política bayesiana supõe 10% nos três ensaios, sem receber o rótulo do canal.

Um modelo contém três hipóteses mutuamente exclusivas, uma por papel ótimo.
Inicializar pesos em 1:1:1 sem memória, em 4:1:1 favorecendo o papel
aprendido para o candidato primário e em 16:1:1 como diagnóstico. Uma
recompensa positiva multiplica o peso da hipótese do papel escolhido por
9 em relação às outras. Uma negativa divide esse peso por 9. Escolher a
hipótese de maior peso, com desempate pela ordem aleatória comum. A origem
só afeta os pesos iniciais. Comparar também com as políticas Beta(1,1) do
ensaio anterior, com e sem a primeira ação orientada pela origem.

A métrica primária é a proporção de ações ótimas latentes nas oito ações
sob inversão de 10%. A preferência 4:1 deve superar a primeira ação
transferida seguida de Beta no cenário incompatível por pelo menos 2 p.p.,
com limite inferior do IC95% acima de zero. No compatível, deve preservar
o resultado do mesmo comparador com perda de até 3 p.p. e limite inferior
acima de −3 p.p. Reportar também a comparação contra o modelo com prior
uniforme em cada cenário. Recompensa observada, primeira ação, 0% e 25% de
inversão e a versão 16:1 são diagnósticos. IC95% marginais por bootstrap
pareado, 10.000 reamostragens de mundos, RNG 41203.

Separar uma ação escolhida de uma hipótese de recompensa. Somente registros
ação–recompensa observada entram no BDR. Verificar reabertura de origem e
destino, invariância a renomeação e dados idênticos na repetição.
