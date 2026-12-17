# MCN • Composição de referências V3

## Experimento

A política da V2 conhecia “the” com uma ou duas palavras finais do objeto e “my”, “these” e “those” com uma palavra final. A V3 aplica uma regra de analogia programada. Se dois marcadores compartilham a mesma posição e largura de cópia, e um deles suporta uma largura maior, o sistema propõe essa largura para o outro. As três associações de origem devem ter apoio observado de pelo menos três exemplos cada. Nenhum exemplo adicional foi incorporado ao treino.

A memória V3 registra três hipóteses novas com apoio direto zero e os caminhos de apoio indireto. Uma hipótese não serve como observação para produzir novas regras. Os estados de origem permanecem intactos. Carregar a V3 exige reproduzir o conteúdo a partir da política da V2. SHA-256 do arquivo mcn_reference_v3.json neste experimento em 17 de dezembro de 2026, 3fd97c3ec038377d04238d3fa5506e20d5a9b3f963952f09058022884692b099.

## Teste sintético

Seis pares de nomes com a mesma palavra final, dois alvos por par e três marcadores produzem 36 combinações correlacionadas. Exemplo com “outdoor solar lamps” e “indoor reading lamps”. A pergunta sobre “my lamps” continua ambígua. A menção “my solar lamps” permite propor a primeira referência se o nome completo já apareceu na sessão do usuário.

| Método | Vínculos corretos nas 36 combinações positivas |
|---|---:|
| V2 congelada | 0 |
| V3 com composição | 36 |
| Busca direta pelas duas últimas palavras | 36 |

O controle simples recebe a menção isolada e o inventário, sem precisar verificar as mensagens. O resultado mede a capacidade de resolver o nome nas condições construídas. Não demonstra superioridade sobre esse controle, aquisição autônoma da regra ou compreensão de linguagem aberta.

A V3 passou por 216 verificações negativas, seis por combinação. As verificações cobrem referência curta ambígua, dois nomes com as mesmas duas palavras finais, sessão diferente, mensagem do assistente, menção antes do nome e marcador desconhecido. As propostas desapareceram ao remover o marcador doador ou a largura maior. A ordem das regras foi permutada 30 vezes sem mudar as hipóteses. O teste não estabelece que os objetos pertençam ao usuário ou que ele os tenha comprado. A omissão de um concorrente no inventário ainda pode gerar vínculo incorreto.

## Reprodução

Executar na raiz do repositório.

```sh
python -m research.cognitive_navigator.mcn_reference_memory
python -m research.cognitive_navigator.mcn_reference_growth
python -m research.cognitive_navigator.mcn_reference_composition
python -m research.cognitive_navigator.reference_growth_probe
python -m research.cognitive_navigator.reference_transfer_probe
```

## LongMemEval S

Mantivemos as seleções congeladas das 108 perguntas, duas por pergunta. A sondagem procura nas falas do usuário um dos três marcadores seguido de duas palavras e de uma fronteira ou verbo aceito. Procura também as mesmas duas palavras ao final de uma sequência anterior de três palavras na mesma sessão. Essas ocorrências são oportunidades de inspeção. A existência de uma sequência de três palavras não comprova o nome de uma entidade. A rotina de vínculos ainda depende de uma lista de nomes declarada e fica isolada da resposta final.

[Execução 50107100844](https://github.com/marceloroldao/memoria.ia/actions/runs/50107100844), revisão 4a0cd8c. Testes estruturais, BDR nativo e piloto concluídos. SHA-256 do ZIP d4e67873a6517e6f58db2e112731958288973308ddb163fe92dd6bb2ae3acefe.

| Seleção | Ocorrências superficiais | Com sequência anterior | Perguntas com sequência anterior | Com sequência em outro turno |
|---|---:|---:|---:|---:|
| Densa | 261 | 15 | 11 | 13 |
| MCN | 263 | 14 | 10 | 12 |

Em cada seleção, dez menções tinham exatamente uma sequência anterior compatível. São contagens por contexto, com possíveis repetições. Na única pergunta que passou pelo filtro de inventário, a V3 reproduziu os vínculos da V2 nos dois métodos. Removidos os campos de composição, os 216 registros coincidiram com os da V2. Não foram avaliadas respostas novas. A próxima verificação deve distinguir nomes de objetos de combinações ocasionais de palavras antes de aceitar qualquer antecedente.
