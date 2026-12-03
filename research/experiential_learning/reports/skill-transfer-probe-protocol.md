# Protocolo de sondagem de transferência no destino

Base `3967951928c71a174fe50b758b4f1bb3fd92c9e8` e BDR RC4
`317882a00f041fc1568ff986af8016b09453f21a`. Sementes reservadas 19000–19255.
Usar a mesma aprendizagem por tentativa e recompensa na origem do piloto.
Em cada destino, o agente dispõe de oito ações, uma por grafo, sem ação
gratuita de sondagem. São oito grafos novos, com IDs disjuntos entre
rodadas. O papel ótimo permanece fixo nesses oito grafos. A compatibilidade
com a origem é avaliada em pares. No braço incompatível, sorteia-se um dos
dois papéis alternativos. Dois canais de recompensa, determinístico e com
10% de inversão independente por rodada e papel. As políticas recebem a
mesma tabela exógena de recompensa por mundo e condição, mas só observam
a entrada da ação escolhida.

- Transferência fixa: repete o papel aprendido na origem.
- Sondagem com transferência: testa o papel aprendido como primeira ação,
  mantém após recompensa e o veta após falha. Depois do veto, usa o primeiro
  papel disponível na ordem aleatória comum. Usa só a primeira recompensa.
- Sondagem sem experiência: mesma regra, com primeiro papel aleatório.
- Busca adaptativa sem experiência: primeiro papel aleatório, depois escolhe
  a melhor média posterior Beta(1,1) usando todo o feedback. Empates pela
  ordem comum.
- Sondagem e busca adaptativa: testa o papel aprendido, depois usa exatamente
  o mesmo atualizador Beta(1,1) da busca adaptativa sem experiência.

Métrica principal: proporção de ações ótimas latentes nas oito rodadas.
Reportar também primeira ação, rodadas 2–8, recompensa observada, veto
incorreto e retenção incorreta após a sonda. A aprovação da sonda isolada
exige no determinístico pelo menos 20 p.p. de recuperação contra transferência
fixa no incompatível, IC95% pareado positivo, e perda de até 5 p.p. no
compatível, com limite inferior do IC acima de −5 p.p. Comparações com
controles locais são diagnósticas e devem ser publicadas mesmo quando o
controle vence. Não ranquear políticas agregando condições com uma
prevalência arbitrária. IC95% marginais de 10.000 reamostragens pareadas
por mundo, RNG 41203. As doses com ruído são análise de robustez.

Cada braço tem diário BDR próprio. Admite apenas ações executadas e
recompensas observadas após a escolha. Reabrir no meio das oito ações,
reconstruir o histórico e checar a próxima decisão. Renomear todos os vértices
bijetivamente para verificar que a decisão acompanha a renomeação.
Executar sob o filtro de rede existente.
