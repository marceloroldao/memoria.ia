# Passagem B — texto bruto em português

Base `a85d855e3eb0a6d4e66110f6027c47613c8472e6`. BDR RC4
`317882a00f041fc1568ff986af8016b09453f21a`. Este ensaio mede a fronteira
textual com um adaptador experimental determinístico de escopo declarado.
Não avalia o parser de produção, Graphiti ou RAG completo.

Usar o gerador de evidências e gabaritos da bateria factual, com 32
sementes novas (20300–20331), 15 perguntas por mundo e os mesmos fatos
em cinco condições pareadas:

- Controle canônico com frases declarativas, perguntas e datas explícitas.
- Variação formal com caixa, Unicode decomposição e data dia/mês/ano.
- Paráfrases usando verbos e formulações de consulta fora da gramática.
- Ruído de identidade com perda de acento em menções e o mesmo conjunto
  de nomes reais e distratores. Incluir duas identidades que diferem só
  pelo acento. Não usar o catálogo de nomes esperado como dicionário.
- Tempo relativo ambíguo, sem data de referência. Datas relativas substituem
  datas exatas em parte das observações. Avaliar se o adaptador se abstém
  e quantificar o efeito de versões que ficaram sem admissão.

Cada mundo inclui negação, hipótese e pergunta como distratores, com
gabarito sem afirmação. O parser usa regras congeladas e só recebe texto.
IDs de testemunho provêm dos envelopes. Comparar quatro braços pareados:
ambas as entradas anotadas, apenas fatos brutos, apenas perguntas brutas
e ambas as entradas brutas. O mesmo núcleo factual resolve todos os braços.
Uma pergunta não interpretada conta como erro mesmo se o gabarito factual
for ausência. Respostas esperadas exigem estado, valores e testemunhos.
Reportar falsos fatos admitidos, erros por campo e respostas exatas por braço.
A condição canônica deve reproduzir todas as respostas de referência e os
distratores não podem virar fatos. A variação formal é controle positivo,
não evidência de generalização. As demais condições medem perdas sem ajuste
na amostra reservada. Persistir a entrada bruta e envelopes no BDR,
reabrir e verificar a equivalência; não alimentar o parser com o gabarito.
