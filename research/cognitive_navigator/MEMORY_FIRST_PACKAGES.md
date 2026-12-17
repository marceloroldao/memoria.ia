# MCN • Referência abreviada e preço por embalagem

## O que foi implementado

Experimento de leitura, sem troca automática de respostas. O verificador de compras anterior permanece como controle. Quando encontra uma lista fechada com vínculo ausente ou ambíguo, uma rotina adicional percorre as mensagens selecionadas em ordem original, limitada a falas do usuário. O diagnóstico usa os mesmos 108 casos em duas seleções e não cria uma nova amostra.

O procedimento novo separa o nome completo, a menção abreviada, o preço e a quantidade. Para aceitar uma abreviação em inglês, exige uma ocorrência anterior do nome completo na mesma sessão, uma terminação única na lista pedida e uma referência com artigo definido. Conserva o índice do turno e os intervalos de caracteres em cada evidência. A busca é por sequências de símbolos, sem nova expressão regular. A seleção inicial e a identificação de listas continuam dependendo dos componentes experimentais anteriores.

O subtotal exige quantidade de embalagens compradas explicitamente em primeira pessoa, unidade compatível, preço em dólar inteiro e ausência de ambiguidade detectada. A rotina não presume uma unidade. A menção de outra embalagem da mesma unidade ou de uma possível devolução na sessão bloqueia o cálculo por precaução. Pode haver recusas indevidas quando a devolução é de outro item. Não há resolução geral de correções, sinônimos ou compras entre sessões.

## Controles

Testes locais com quatro produtos e três quantidades por produto. Verificações incluem ordem de entrada invertida, ausência de quantidade, referência em outra sessão, fonte do assistente, unidade incompatível, repetição de quantidade ou preço, nomes concorrentes, decimal, negação e pergunta. Na primeira versão, duas frases adicionais sobre devolução e segunda compra passaram indevidamente. A revisão incluiu esses controles e conferiu também que uma fala do assistente ou uma devolução em outra sessão não afeta o subtotal daquela sessão. São variações sintéticas e não uma medida de generalização.

Para repetir a parte local no repositório, executar python -m research.cognitive_navigator.mcn_package_trail e python -m research.cognitive_navigator.mcn_amount_binding self-test. A execução sobre o conjunto público depende dos arquivos congelados QA1 e pair, verificados por SHA-256. Os procedimentos são programados. A memória de associações aritméticas v1 permanece congelada e nenhum exemplo do teste foi incorporado a ela.

Em verificação local adicional, 60 combinações de cinco unidades (pack, bag, box, bottle, package), quatro quantidades (one, two, five, 9) e três preços (1, 7, 19) para green beads produziram os subtotais esperados e intervalos de origem válidos. Todas usam o mesmo molde de frase. Esses testes não são perguntas novas do LongMemEval.

## Execuções

As duas primeiras execuções, [677ef41](https://github.com/marceloroldao/memoria.ia/actions/runs/50102243995) e [d31611c](https://github.com/marceloroldao/memoria.ia/actions/runs/50102374453), passaram pelas verificações estruturais e pelo BDR nativo. A comparação dos arquivos blind.json confirmou os mesmos 216 resultados após o veto adicional de devoluções. O turno 82 gerou uma ressalva na análise de dental chews. A revisão seguinte preserva também os possíveis preços unitários encontrados antes de aplicar o veto, com os intervalos de origem e o motivo de bloqueio.

[Execução final 8995106](https://github.com/marceloroldao/memoria.ia/actions/runs/50102768737). Os três trabalhos passaram. SHA-256 do artefato f5fe8e78aef556dd4239d8c65fff350599c35869e33ea30c5429de4c58889cde. Nos dois contextos da pergunta 85fa3a3f, a sessão de índice 7 contém no turno 76 a sequência de intervalos [203,215), [272,281) e [286,296), correspondentes ao nome completo, à referência abreviada e ao preço de US$ 10 por pacote. O turno 82 contém um qualificador ou pergunta que ativa o veto conservador. Isso não demonstra uma contradição factual. A rotina não reconheceu uma compra com quantidade explícita. Ficaram três preços de itens e um preço unitário, sem quarto subtotal confirmado. Se fosse comprado exatamente um pacote, a soma seria US$ 50. A referência não autoriza assumir essa premissa durante a resolução. Nenhuma resposta foi substituída.

A seleção densa e a seleção MCN produziram a mesma trilha nesse exemplo. É um ganho de rastreabilidade em um caso conhecido. Não há nova evidência de ganho na precisão final.
