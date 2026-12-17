# MCN • Memória de referências abreviadas v1

## Escopo

A rotina recebe pares supervisionados de nome completo e menção curta. Para cada par, separa a primeira palavra da menção e testa se o restante reproduz uma sequência contígua no início ou no fim do nome. Guarda marcador, lado, largura e suporte somente quando ao menos três nomes distintos sustentam a mesma transformação. Ignora duplicatas e alinhamentos que servem para ambos os lados. As operações de cópia e o limiar foram definidos no código. A seleção de padrões depende dos exemplos.

O arquivo mcn_reference_v1.json contém cinco padrões apoiados por quatro nomes cada e o SHA-256 do conjunto de treino normalizado. Os 20 exemplos sintéticos estão em mcn_reference_memory.py. O estado salvo é comparado com a reconstrução em nova execução. O modo train cria o arquivo apenas se ainda não existir. A memória aritmética v1 e o núcleo foram preservados.

A navegação aceita uma proposta somente com menção completa anterior do usuário na mesma sessão e sem concorrente na lista declarada. Os registros apontam para o turno e os intervalos do texto. A lista de nomes é uma entrada necessária. Produtos concorrentes omitidos nessa lista podem gerar propostas erradas. A rotina não compreende negação, posse ou intenção de compra. Nenhum vínculo novo altera o verificador de quantidade, autoriza um subtotal ou entra na memória principal.

## Resultados locais

| Teste | Resultado |
|---|---|
| 20 nomes novos, cinco moldes ensinados | 20 vínculos corretos, contra 4 com o padrão antigo e 0 com memória vazia |
| 12 pares mistos adicionais | 5 corretos, 7 sem vínculo, 0 incorretos |
| Quatro referências ambíguas com finais iguais | 4 bloqueadas |
| Quatro referências mais específicas para os mesmos pares | 4 propostas corretas |

A comparação com o padrão antigo usa somente a transformação inglesa the + última palavra sob o mesmo mecanismo de busca. Não corresponde a uma avaliação do MCN anterior completo. Os conjuntos são pequenos e construídos manualmente. No teste misto, os cinco acertos usam padrões treinados. Os sete casos com marcador ou flexão ausente do treino ficaram sem resposta. O teste mede transferência lexical em formatos conhecidos. Não há evidência de transferência para novas construções.

Os controles também cobrem ordem de entrada, nome posterior, sessão diferente, falas do assistente e nomes concorrentes. A etapa adicional de transferência foi feita localmente após congelar o estado. Não houve chamadas a modelos pagos.

## Reprodução local

Na raiz do repositório, com Python 3.12, executar os comandos em processos separados.

```sh
python -m research.cognitive_navigator.mcn_reference_memory
python -m research.cognitive_navigator.reference_transfer_probe
python -m research.cognitive_navigator.mcn_package_trail
python -m research.cognitive_navigator.mcn_amount_binding self-test
```

## Verificação no LongMemEval

Na [execução 50104064015](https://github.com/marceloroldao/memoria.ia/actions/runs/50104064015), revisão a5cce98, passaram os testes estruturais, o BDR nativo e o diagnóstico. SHA-256 do artefato fabb869931ce3c89e5c314481ac370b4a727bc2546af8152b2ef8ef08ec4ef1f.

Foram processadas 108 perguntas com duas seleções cada. O filtro de compras com lista fechada e vínculo faltante acionou a rotina nova em apenas uma pergunta, 85fa3a3f, nos dois métodos. A memória treinada e o controle fixo propuseram a mesma relação entre dental chews [203,215) e the chews [272,281) no turno 76 da sessão 7. A memória vazia não propôs vínculo. Sem os campos novos, os 216 registros coincidiram com o arquivo anterior. Não houve ganho sobre a regra fixa nesse caso e a quantidade comprada continua pendente.

Uma cópia temporária do estado com o suporte alterado de 4 para 40 foi rejeitada. Testes locais com duas sementes de hash confirmaram a leitura e o resultado esperado de cada conjunto.
