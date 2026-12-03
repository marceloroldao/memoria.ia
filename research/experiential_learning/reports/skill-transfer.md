# Transferência de uma ação aprendida para grafos inéditos

## Resultado

Em 128 mundos sintéticos reservados, o agente aprendeu por recompensa qual
papel de uma ação funcionava. Com as regras de recompensa preservadas, ele
selecionou a ação correta na primeira tentativa em 128/128 destinos inéditos.
A origem e o destino têm IDs disjuntos. O destino muda os graus absolutos,
adiciona arestas entre as opções e permuta a apresentação. A representação
por ordem de grau foi fornecida no protocolo e apenas o papel recompensado
foi aprendido. O algoritmo usa a projeção experimental sobre
`AnalogicalTransfer` e o diário BDR RC4.

| Destino | Política | Propostas | Acertos na 1ª ação | Acertos em até 2 ações |
| --- | --- | ---: | ---: | ---: |
| Compatível | Experiência | 128/128 | 128/128 | 128/128 |
| Compatível | Sem experiência | 0/128 | 31/128 | 79/128 |
| Compatível | Recompensas permutadas | 128/128 | 38/128 | 75/128 |
| Incompatível | Experiência | 128/128 | 0/128 | 70/128 |
| Incompatível | Sem experiência | 0/128 | 44/128 | 92/128 |
| Incompatível | Recompensas permutadas | 128/128 | 48/128 | 92/128 |
| Ambíguo | Todos os braços | 0/128 | 49/128 | 84/128 |

Ganho na primeira tentativa compatível de 75,8 p.p. frente à busca sem
experiência (IC95% pareado 68,0 a 82,8 p.p.) e de 70,3 p.p. frente às
recompensas permutadas (62,5 a 78,1 p.p.). A permutação aplica uma rotação
uniforme, inclusive a identidade, aos papéis na origem. O critério primário
pré-fixado passou. No destino incompatível, transferir reduziu o acerto
inicial em 34,4 p.p. frente à busca sem experiência (IC95% −43,0 a −26,6 p.p.).
Na ambiguidade estrutural, os três braços usaram a mesma sequência de
exploração após abstenção.

Houve 128 reaberturas com novo handle no mesmo processo e 1.152 verificações
de equivariância por renomeação bijetiva. O BDR registrou as seis observações
de recompensa da origem por mundo. As propostas de destino foram avaliadas
em memória. O teste de socket encerrou por SIGSYS e o ensaio foi executado
sob o mesmo filtro. A repetição produziu JSON idêntico byte a byte.

## Alcance

O ensaio demonstra transferência de escolha sob uma representação explícita
em grafos sintéticos. A estrutura prévia do alvo é conhecida. O agente
não aprende a descobrir essa representação, não compõe ações e não conhece
o objetivo do destino antes da primeira recompensa. O caso incompatível é
indistinguível do compatível pelas características observadas antes da ação.
Uma validação em domínio novo deve medir se sondas no destino reduzem
transferência negativa sob o mesmo orçamento de interação.

## Reprodução

Usar o BDR RC4 pinado no [protocolo](skill-transfer-protocol.md) e a biblioteca
Atomic compilada conforme as [instruções do laboratório](../README.md).
Com o BDR e o diretório `src` no `PYTHONPATH`, rodar na raiz do repositório:

```sh
python -c 'from research.experiential_learning.experiments.run_regime_offline import main; main("research.experiential_learning.experiments.skill_transfer")' \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/skill-transfer.json
cmp /tmp/skill-transfer.json research/experiential_learning/results/skill-transfer.json
```

Execução local Linux x86-64, Python 3.12.16. Suíte existente da trilha
experiencial com 19 testes aprovados. A execução reservada levou 0,89 s e usou
pico de 17.844 KiB de RSS. O [JSON por semente](../results/skill-transfer.json)
contém os resultados pareados. SHA-256 do JSON
`49274abb59875ebc67ef63d3e40bc6b53a9bda82a7265820757235bdcdb250e3`.
