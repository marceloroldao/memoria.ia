# MCN • Leitura pareada no LongMemEval S

## Validação de recuperação valid1

[Execução 49901945348](https://github.com/marceloroldao/memoria.ia/actions/runs/49901945348), revisão 76613e6. Os 96 arquivos individuais reproduziram o resumo pareado. Nenhum ID coincidiu com os 144 de desenvolvimento. Os testes estruturais e de BDR nativo passaram.

| Método | Evidência completa | Turnos relevantes | Tokens de contexto |
|---|---:|---:|---:|
| Denso 14 | 73/96 | 189/219 | 191.471 |
| MCN com termo raro limitado | 75/96 | 191/219 | 186.745 |

O MCN alterou 38 conjuntos. Acrescentou o turno 143 na pergunta temporal 9a707b82 e o 18 na pergunta multissessão 28dc39ac. Nenhum turno anotado foi perdido. Foram duas vitórias e 94 empates em completude, p bilateral exato de 0,5. A tendência se repetiu sem significância estatística. Economia de 4.726 tokens de contexto (2,47%), sem considerar custo de seleção. O conjunto de 48 candidatos permitia completar 88 perguntas. Em 13 das 21 incompletas do MCN, as evidências ainda estavam nesse conjunto.

A amostra contém 41 perguntas multissessão, 28 temporais, 16 atualizações, sete de sessão única do usuário e quatro do assistente. Não cobre preferências. Esta validação mede recuperação de evidência.

## Protocolo de diagnóstico qa1

Repetir as 96 perguntas e acrescentar 12 casos de abstenção fora das exclusões de valid1, ordenados pelo SHA-256 de mcn-qa1: seguido do ID. Fixar dados, modelos e políticas de seleção. Verificar os índices dos dois contextos das 96 contra o hash extraído do artefato anterior. Uma divergência invalida o resumo.

Para denso 14 e termo raro limitado usar o mesmo Qwen2.5-1.5B-Instruct local, prompt anterior, geração gulosa, até 4.096 tokens de entrada e 96 novos. Reutilizar a saída somente se o conteúdo serializado for idêntico na mesma pergunta. Gerar antes de consultar respostas de referência. Salvar duas listas JSONL de hipóteses e os registros por pergunta. Nenhuma chamada paga.

Contabilizar separadamente respostas que coincidem literalmente com a referência e recusas explícitas “I don't know”. Normalizar maiúsculas, espaços, apóstrofo e pontuação final. Uma paráfrase válida pode falhar nessa contagem. Uma recusa com outra redação também. As métricas são diagnósticas e não substituem a avaliação semântica oficial. Inspecionar em particular as duas perguntas que ganharam evidência, além das demais mudanças de resposta.
