# MCN • Diagnóstico do leitor

## QA1

[Execução 49914409514](https://github.com/marceloroldao/memoria.ia/actions/runs/49914409514) no commit e72f063. O hash dos índices dos 96 casos respondíveis reproduziu valid1. As verificações estruturais e de BDR passaram.

| Medida literal | Denso 14 | MCN limitado |
|---|---:|---:|
| Correspondência exata com a referência | 0/96 | 0/96 |
| “I don't know” nos respondíveis | 53/96 | 51/96 |
| “I don't know” com todos os turnos anotados | 36/73 | 35/75 |
| “I don't know” nos casos sem resposta | 10/12 | 9/12 |

A saída normalizada mudou em 17 perguntas respondíveis e uma sem resposta. O MCN completou a evidência em 9a707b82 e 28dc39ac, mas o leitor respondeu “I don't know” nas duas. O denso respondeu “Vegetable Korma” na primeira e recusou a segunda. A correção semântica dessas respostas continua em aberto. Recusas com explicação escapam à contagem literal e respostas corretas em frases completas podem divergir da referência.

## Diagnóstico seguinte

Reutilizar o ZIP de QA1 com SHA-256 verificado, as versões anteriores do conjunto e do modelo e os mesmos limites. A reprodução requer conservar o ZIP após a expiração do artefato no GitHub. O comando do módulo longmemeval_reader_diagnostic recebe o JSON oficial, o ZIP e uma pasta nova de saída.

1. Nos 108 casos, conferir o hash de cada contexto, manter ambas as seleções e pedir uma resposta curta ao Qwen. Comparar cada método com suas respostas armazenadas e comparar os dois métodos sob a nova instrução. A instrução altera também a redação e a ênfase nas datas. Atribuir efeitos à instrução como um todo.
2. Após a etapa cega, nos 75 casos completos do MCN, fornecer apenas os turnos anotados ao mesmo leitor com a instrução original. Esse controle privilegiado investiga o efeito de remover outros trechos, que também podem conter contexto útil. Não é uma estratégia de recuperação utilizável em produção.
3. Separar recusas, coincidências literais e casos acima do limite. Guardar as saídas com perguntas e referências para revisão posterior. Reduzir recusas pode aumentar erros. Nenhuma contagem literal equivale à avaliação semântica oficial.
