# Recuperação de padrões na Memoria.ia

## Estado em 30 de novembro de 2026

A primeira rodada reproduziu a [baseline de previsão](prediction.md) do commit
[`f219166`](https://github.com/marceloroldao/memoria.ia/commit/f21916611044a4aa7681e8dc61e6f98fe8fcec64)
e executou a primeira comparação intercalada. No ensaio de desenvolvimento,
guardar todas as ocorrências com a política atual de decaimento ajudou o modelo
a recuperar um padrão antigo um pouco antes de aprender um terceiro padrão.
Ainda assim, o retorno foi mais lento que em todos os controles. Guardar a
experiência no diário e saber quando reutilizá-la são capacidades distintas.

## Baseline e protocolo

- Ponta de partida `5c8b1fd`; BDR Atomic nativo
  `317882a00f041fc1568ff986af8016b09453f21a` (RC4).
- Os 11 testes originais passaram. Nas 32 sementes originais, as métricas
  funcionais e o CSV coincidiram com os artefatos versionados. As latências
  diferiram entre execuções. Nenhum arquivo da baseline foi alterado.
- Quatro prefixos opacos são intercalados por semente. Cada prefixo passa por
  A→B→A ou A→B→C, em regimes de 12 a 24 ocorrências locais, com ruído de 0%,
  20% ou 35%. As sementes 2000–2007 foram usadas para desenvolvimento.
  As sementes 3000–3031 seguem reservadas.
- O modelo histórico reutiliza a política da baseline com meia-vida de seis
  ocorrências do próprio prefixo. A primeira ablação mantém a política e
  reinicia apenas a projeção na troca real informada pelo simulador. Esse
  controle tem acesso privilegiado à fronteira do regime. Os outros controles
  são última observação, pluralidade na janela de seis ocorrências e pluralidade
  acumulada. Empates nessas contagens geram abstenção.
- Cada previsão precede a admissão da consequência no BDR. O rastreio opcional
  registra os dois eventos separadamente. O diário mantém o prefixo, a
  consequência, a sequência global e a linhagem original, inclusive quando
  se reinicia uma projeção. Todas as 48 reaberturas reais do BDR recuperaram
  o diário e as previsões históricas finais. O experimento registrou zero
  tentativas de socket Python e o caminho cognitivo usa apenas cálculo local.
  A auditoria de sockets Python tem alcance limitado para chamadas nativas.

## Resultados pareados de desenvolvimento

Cada célula mostra **acurácia / demora média penalizada**. Acurácia conta
acertos sobre todas as consultas, inclusive abstenções. A demora é o número
de observações locais consumidas antes do primeiro início de quatro previsões
consecutivas do alvo dominante nas primeiras 12 consultas do novo regime.
Quando essa sequência não ocorre, a demora recebe 12. Cada linha tem 32
episódios, 384 consultas e oito sementes pareadas.

| Transição avaliada | Ruído | Histórico | Reinício | Última | Janela | Acumulada |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B→A | 0% | 44,8% / 6,63 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 80,7% / 2,38 |
| B→A | 20% | 21,9% / 10,19 | 64,1% / 2,84 | 63,3% / 2,69 | 55,2% / 4,06 | 58,1% / 4,03 |
| B→A | 35% | 9,6% / 11,25 | 43,0% / 4,63 | 47,1% / 4,97 | 44,0% / 4,13 | 44,8% / 4,75 |
| B→C | 0% | 33,3% / 8,00 | 83,3% / 2,00 | 91,7% / 1,00 | 66,7% / 4,00 | 0,0% / 12,00 |
| B→C | 20% | 16,9% / 11,06 | 64,1% / 2,84 | 64,8% / 2,63 | 55,7% / 4,09 | 5,2% / 12,00 |
| B→C | 35% | 8,9% / 11,50 | 43,0% / 4,63 | 49,0% / 4,78 | 43,5% / 4,38 | 10,4% / 12,00 |

- No retorno com 20% de ruído, o histórico errou em 25,8% e se absteve em 52,3%;
  o reinício errou em 12,5% e se absteve em 23,4%. Houve recuperação em 11/32
  episódios com histórico e em 31/32 com reinício.
- O histórico foi mais lento que cada controle nas oito sementes, em todos
  os níveis de ruído no retorno. Frente ao reinício, o atraso médio foi de
  4,63, 7,34 e 6,63 observações, respectivamente.
- A contagem acumulada teve bom desempenho quando A voltou, mas não recuperou
  C em nenhum dos 32 episódios por nível de ruído. A predominância de A na
  contagem total é um controle importante para qualquer ganho aparente no retorno.

O [JSON de desenvolvimento](../results/regime-recovery-development.json)
preserva os resultados por semente e fase, os erros, as abstenções, os episódios
sem recuperação na janela e as diferenças pareadas contra os quatro controles.
Os [testes experimentais](../experiments/test_regime_recovery.py) verificam o
pareamento do simulador, a ordem dos eventos, o reinício, a retenção e a
contagem de abstenções. Os 14 testes experimentais passaram com o BDR nativo.

## Limites e próxima entrega

O resultado negativo vale para a política de decaimento avaliada. O desenho
ainda precisa testar uma política que recupere um regime antigo quando surgirem
evidências compatíveis. O próximo passo é comparar essa política com uma
ablação de histórico que mantenha o mesmo detector de mudança e a mesma janela
recente. Isso permite medir o ganho atribuível à recuperação histórica, além
da adaptação recente, sem informar a fronteira do regime a essa política ou à
sua ablação. Antes de abrir as sementes reservadas, fixar os parâmetros e
o critério principal de ganho e testar o custo de confundir um padrão novo com
um antigo, além da reabertura em processo independente.

## Reprodução e CI

Após preparar o BDR RC4 conforme o [README](../README.md), execute na raiz do
repositório:

```bash
python -m pytest -q research/experiential_learning/experiments
python -m research.experiential_learning.experiments.regime_recovery \
  --library "$BDR_ATOMIC_LIBRARY" --split development \
  --output /tmp/regime-recovery-development.json --trace /tmp/regime-recovery.jsonl
```

A CI do commit de partida `5c8b1fd` concluiu com sucesso. A CI dos commits
desta campanha pode ser consultada no
[GitHub Actions da branch](https://github.com/marceloroldao/memoria.ia/actions/workflows/experiential-prediction.yml?query=branch%3Aresearch%2Fexperiential-skill-acquisition-v2).
