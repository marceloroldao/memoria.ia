# Protocolo — admissão textual com incerteza e data ausente

Base do adaptador `74e1e016c2ab208b2194c921a7e322b0727369a4`.
BDR RC4 `317882a00f041fc1568ff986af8016b09453f21a`.
Executar 64 sementes novas (20400–20463). Cada mundo reconstrói 14
casos pareados com nomes, datas e ordem de chegada variados.
Cada braço recebe os mesmos textos e consultas de estado atual ou cadeia;
a comparação também inclui a gramática com o filtro de negação anterior.
Cada caso define os rótulos esperados dos eventos e uma resposta fora
do adaptador. O estado pendente é diferente de ausência de evidência.

Só afirmações positivas com data válida entram no R8 factual. Preservar
o texto e os registros de dúvida, negação ou data ausente. Um candidato
ativa a indicação de pendência se seu par exato estiver em um salto
consultado e sua versão puder competir com a resposta ativa:

- Data conhecida mais antiga que a confirmação ativa não bloqueia.
- Afirmação sem data ou dúvida bloqueia apenas se o valor diferir da
  confirmação única. A negação bloqueia se atingir um valor ativo.
- Quando não há candidato ativo, não responder com hipótese ou negação.
- Se um salto de uma cadeia estiver pendente, devolver a pendência com
  seus testemunhos. Não aceitar outro ramo como resposta única nesse caso.
- Perguntas, citações e modos sem interpretação permanecem fora do R8.

Casos incluem texto canônico, negação nova e antiga, hipóteses antes e
depois da relação, pergunta e fala citada, observação relativa conflitante
e concordante, conflito datado, negação de outro valor, data inválida,
fonte sem fato confirmado e uma cadeia com um ramo pendente.
Ordens de chegada são embaralhadas e não determinam o tempo do fato.
Medir classificação, admissão de afirmação não autorizada, exatidão de
resposta com testemunhos e respostas únicas indevidas. A bateria exige
nenhuma afirmação indevida, exatidão por caso e repetição após BDR.
Esta passagem avalia uma gramática explícita em moldes sintéticos.
