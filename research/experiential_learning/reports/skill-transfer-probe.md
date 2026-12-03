# Uma sonda no destino reduz a transferência negativa?

Em 256 mundos reservados, cada política recebeu oito ações no destino. Uma
sonda custou a primeira delas. A cada rodada, o grafo e os IDs mudaram,
enquanto o papel ótimo no destino permaneceu fixo. A comparação mede ações
ótimas latentes. As políticas recebem apenas a recompensa observada, que
pode ter sido invertida, e o relatório de dados inclui os dois desfechos.

| Política | Compatível sem ruído | Incompatível sem ruído | Compatível com ruído | Incompatível com ruído |
| --- | ---: | ---: | ---: | ---: |
| Transferência fixa | 2.048/2.048 (100%) | 0/2.048 (0%) | 2.048/2.048 (100%) | 0/2.048 (0%) |
| Sonda única com experiência | 2.048/2.048 (100%) | 903/2.048 (44,1%) | 1.922/2.048 (93,8%) | 833/2.048 (40,7%) |
| Sonda única sem experiência | 1.222/2.048 (59,7%) | 1.319/2.048 (64,4%) | 1.159/2.048 (56,6%) | 1.228/2.048 (60,0%) |
| Busca adaptativa sem experiência | 1.774/2.048 (86,6%) | 1.805/2.048 (88,1%) | 1.644/2.048 (80,3%) | 1.718/2.048 (83,9%) |
| Sonda com experiência e busca adaptativa | 2.048/2.048 (100%) | 1.665/2.048 (81,3%) | 1.919/2.048 (93,7%) | 1.563/2.048 (76,3%) |

O critério principal sem ruído passou. Quando a regra mudou, a sonda
recuperou **44,1 p.p.** frente à transferência fixa (IC95% pareado de
38,6 a 49,6 p.p.). Preservou os 100% no cenário compatível. Mesmo com
a recuperação, perdeu para a sonda sem experiência e para a busca
adaptativa sem experiência quando a regra mudou.

Combinar a primeira ação informada pela experiência com revisão contínua
preservou a vantagem compatível e reduziu a desvantagem incompatível.
Contra a busca adaptativa sem experiência, obteve +13,4 p.p. na condição
compatível sem ruído (IC95% 12,2 a 14,6 p.p.) e −6,8 p.p. na incompatível
(IC95% −7,6 a −6,1 p.p.). Com ruído, os efeitos foram +13,4 p.p.
(IC95% 10,8 a 16,1 p.p.) e −7,6 p.p. (IC95% −9,4 a −5,8 p.p.).
A primeira ação baseada na origem nunca foi ótima no cenário incompatível,
e essa ação conta no orçamento de todos os braços.

Sob inversão de recompensa em 10% das tentativas, a sonda única vetou
incorretamente o papel aprendido em 18/256 destinos compatíveis e manteve
o papel incorreto em 18/256 incompatíveis. A diferença da sonda única
frente à transferência fixa no compatível com ruído foi −6,2 p.p.
(IC95% −8,9 a −3,4 p.p.). Nas rodadas 2–8 do incompatível sem ruído,
a sonda única acertou 50,4% das ações. O resultado é coerente com excluir
a ação que falhou e escolher entre as duas que restam.

## Reprodução e alcance

Os 40.960 registros de destino e os 1.536 registros de origem contêm
ações executadas e recompensas observadas. Foram verificadas 5.120
reaberturas de destino no meio do episódio, 256 reaberturas de origem e
40.960 verificações de renomeação. Repetições produziram JSON idêntico.
A suíte experiencial passou 19 testes e o [piloto anterior](skill-transfer.md)
produziu seu JSON original byte a byte após a extração do aprendiz comum.
A prova de socket terminou com SIGSYS e as execuções usaram o mesmo filtro.

O papel é derivado de uma representação ordinal fornecida. O destino tem
três ações e um papel ótimo fixo durante oito rodadas. Não há sinal
prévio de compatibilidade e a sonda pode errar sob ruído. Os dados não
sustentam fazer da sonda única um veto definitivo no núcleo.

Usar o [protocolo congelado](skill-transfer-probe-protocol.md), Python
3.12 e BDR RC4 nativo compilado conforme as [instruções](../README.md).
Com o BDR e `src` no `PYTHONPATH`, rodar da raiz do repositório:

```sh
python -c 'from research.experiential_learning.experiments.run_regime_offline import main; main("research.experiential_learning.experiments.skill_transfer_probe")' \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/skill-transfer-probe.json
cmp /tmp/skill-transfer-probe.json research/experiential_learning/results/skill-transfer-probe.json
```

[Dados e intervalos](../results/skill-transfer-probe.json). Em `per_seed`,
a ordem dos eixos é `seeds`, `cell_order`, `policy_order`, `metric_order`.
