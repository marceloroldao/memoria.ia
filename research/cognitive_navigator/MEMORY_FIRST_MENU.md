# Diagnóstico de navegação por escolha restrita

Na [execução 49844877985](https://github.com/marceloroldao/memoria.ia/actions/runs/49844877985), o agente livre fez zero chamadas de ferramentas em oito perguntas. Houve seis saídas inválidas e duas respostas sem suporte. A seleção voltou à busca densa nos oito casos e as respostas dos leitores coincidiram. A navegação consumiu 4.173 tokens de entrada e 268 de saída.

Nas seis perguntas respondíveis, ambos os braços recuperaram 10/10 turnos e 9/9 sessões anotadas. Os dois casos de abstenção e a qualidade das respostas ainda precisam de avaliação. Essa amostra já atingiu o teto de cobertura da busca densa.

## Protocolo menu1

Repetir os oito casos como diagnóstico de desenvolvimento. Manter o protocolo de leitura e o MCN anterior. Sem MCN_MENU=1, o adaptador usa o agente livre.

1. No conjunto denso de 48 turnos, listar até oito termos da pergunta presentes em 1 a 24 corpos de mensagens, por frequência crescente, comprimento decrescente e ordem lexical.
2. Usar os logits do Qwen local para escolher uma letra entre os termos e a opção de recusa. Uma passagem, sem geração livre. O programa executa a busca escolhida.
3. Manter as quatro âncoras. Admitir até duas leituras adicionais com correspondência textual, trajetória, observação e fonte verificadas. Completar pela ordem densa. Aplicar o mesmo limite de 4.096 tokens e apresentação cronológica.
4. Medir perguntas com leituras verificadas e conjuntos efetivamente alterados após o corte. Conferir perdas de evidência por pergunta e consumo de tokens. Uma leitura pode repetir conteúdo do top 12.

O teste separa a execução da busca da geração de comandos. Não isola a contribuição do modelo frente à escolha automática do termo mais raro. Para medir ganho, comparar também essa regra em amostra maior pré-fixada, com margem para recuperação, e avaliar respostas e abstenções pelo protocolo de QA antes de comparar sistemas.
