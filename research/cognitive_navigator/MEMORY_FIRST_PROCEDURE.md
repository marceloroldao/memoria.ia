# MCN • Apresentação da evidência e memória de procedimentos v1

## Leitura dos 108 casos

[Execução 50039256218](https://github.com/marceloroldao/memoria.ia/actions/runs/50039256218), revisão 7e037dd. A recontagem reproduziu as comparações literais nos 108 casos, sem exclusões pelo limite de contexto.

| Apresentação | Recusas literais entre 96 respondíveis | Recusas literais entre 12 sem resposta | Tokens de entrada |
|---|---:|---:|---:|
| Original | 51 | 9 | 203.403 |
| Pergunta no fim | 4 | 3 | 203.511 |
| Sessões e pergunta no fim | 9 | 8 | 183.507 |

Agrupar por sessão economizou 19.896 tokens frente ao original (9,78%). As mudanças de recusa não medem acurácia. A revisão de exemplos encontrou ganhos e perdas. Em 9a707b82 a resposta passou de uma recusa para bolo de chocolate, de acordo com a referência. Em 28dc39ac o modelo respondeu 145 horas para uma referência de 140. Em 6613b389 o original acertou dois meses e o agrupamento respondeu um mês. O agrupamento não foi adotado em produção.

## Memória de procedimentos experimental

mcn_arithmetic_v1.json é o estado aprendido reproduzível. Preservar junto de mcn_arithmetic.py na mesma revisão Git. Para verificar em outro processo, executar python -m research.cognitive_navigator.mcn_arithmetic na raiz. O modo train cria o arquivo somente se ele não existir. A recuperação confere a igualdade com o estado reconstruído dos exemplos sintéticos. Não depende da retenção dos artefatos do GitHub Actions.

Os operadores soma, mínimo, máximo e amplitude são programados. O aprendiz intersecta os operadores compatíveis com cada exemplo e guarda associações inequívocas com pelo menos três sequências de operandos distintas. Trinta exemplos sintéticos em inglês produziram cinco associações, cada uma com seis sequências. A palavra difference foi aprendida como amplitude somente nesse domínio. A auditoria aceita apenas a rota soma. Nenhum dado do LongMemEval alimenta o estado. O desenho do exercício foi motivado por falhas observadas e não demonstra generalização independente.

O módulo externo não altera o núcleo, o BDR ou a saída do leitor. Ele confere somas explícitas de dólares inteiros e procura cada valor nas mensagens do usuário, registrando índice e posição. Uma ocorrência única não comprova vínculo com o item, completude ou atualidade. Em 85fa3a3f o leitor declarou 85 para 15 + 5 + 10 + 20, que resulta em 50. Em d851d5ba o cálculo de 1.000 + 250 estava correto, mas a resposta de 1.250 ficou abaixo dos 3.750 de referência. Não substituir automaticamente.

## Próximo controle

Aplicar a mesma organização por sessões às seleções densas e do MCN, com o mesmo leitor, instrução e limite. Reproduzir as respostas MCN já arquivadas. Validar os dois arquivos por SHA-256. Auditar propostas antes de consultar respostas de referência. Relatar separadamente as mudanças de sentido, as recusas, os custos e a origem dos operandos. Os 108 casos são de desenvolvimento e o resultado literal não equivale à avaliação oficial.
