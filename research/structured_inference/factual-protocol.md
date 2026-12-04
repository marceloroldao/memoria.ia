# Protocolo — saltos factuais com testemunho por vínculo

Base da comparação `9834a98f649f4c849f0156f232608499a5691a16`,
correspondente ao R7/R8 da RC3. BDR RC4 `317882a00f041fc1568ff986af8016b09453f21a`.
O candidato opt-in consulta apenas trajetórias de três endereços admitidas
explicitamente como relações observadas. A chave é hierarquia, sujeito e
predicado. Seleciona a versão mais recente até o corte e mantém todos os
destinos simultâneos, com testemunhos por destino. Contagem de fontes
distintas ordena alternativas sem alterar a cardinalidade.

Executar a bateria original (64 sementes) e sementes 20100–20163 com
quatro moldes adicionais: caminho parcialmente morto, sujeito com outro
predicado mas sem o solicitado, correção seguida de novo destino e conflito
depois da correção. Verificar ainda corte histórico inclusivo, escopo,
proveniência por alternativa, empate e deduplicação em testes focados.

Exigir respostas exatas com testemunhos em ambas as baterias, estabilidade
após reabrir o BDR e reprodução da pontuação. Repetir a ablação anterior e
o grafo temporal. Medir p50/p95 em RAM e relatar a diferença para o grafo,
mesmo sem vantagem. Os eventos estruturados são dados a todos os braços.
A entrada bruta e o RAG completo ficam para outro ensaio.
