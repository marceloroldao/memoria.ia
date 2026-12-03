# A experiência como preferência revisável

O candidato com preferência moderada 4:1 **não passou o critério conjunto**.
Em 256 mundos com oito ações por política, ele melhorou o desempenho quando o
papel aprendido ainda era ótimo. Não recuperou desempenho quando o papel
ótimo mudou, frente à política Beta que também começa pela ação aprendida.

| Política | 0% compatível | 0% incompatível | 10% compatível | 10% incompatível | 25% compatível | 25% incompatível |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Beta sem experiência | 87,1% | 88,1% | 80,6% | 81,4% | 64,0% | 64,8% |
| Primeira ação pela experiência, depois Beta | 100,0% | 81,6% | 93,2% | 75,1% | 77,8% | 58,7% |
| Bayes com pesos iguais | 87,1% | 88,1% | 80,6% | 81,6% | 64,9% | 64,5% |
| Bayes com memória 4:1 | 100,0% | 81,6% | 95,8% | 74,3% | 85,2% | 57,1% |
| Bayes com memória 16:1 | 100,0% | 69,1% | 99,7% | 58,4% | 95,3% | 38,4% |

Percentual de ações ótimas latentes. Cada célula usa 2.048 ações. Os títulos de
coluna indicam a probabilidade de inversão da recompensa observada. O agente
não tem acesso a esse rótulo e calcula as atualizações dos três canais com a
mesma hipótese de 10%. Os mundos são os mesmos entre braços e os intervalos
reamostram mundos, não ações individuais.

## Resultado primário

Com inversão de 10%, a preferência 4:1 ganhou **2,6 p.p.** no compatível
(IC95% **1,4 a 3,8 p.p.**) frente à primeira ação por experiência seguida
de Beta. No incompatível perdeu **0,9 p.p.** (IC95% **−1,8 a 0,0 p.p.**).
O protocolo exigia ganho de pelo menos 2 p.p. no incompatível com limite
inferior positivo. O braço compatível passou o limite de preservação.

Com a mesma regra bayesiana e pesos iniciais iguais, o papel da memória fica
isolado. A preferência 4:1 ganhou **15,2 p.p.** no compatível
(IC95% 12,8 a 17,6 p.p.) e perdeu **7,4 p.p.** no incompatível
(IC95% −9,4 a −5,3 p.p.) com inversão de 10%. O primeiro gesto informado pela
origem foi ótimo nos 256 destinos compatíveis e subótimo nos 256 incompatíveis.
Todos os braços pagaram por essa escolha no orçamento de oito ações.

A preferência 16:1 elevou o acerto compatível, mas perdeu mais para a 4:1
quando a regra mudou. No incompatível a 10%, perdeu **15,9 p.p.**
(IC95% −17,9 a −13,9 p.p.). Sob a hipótese de recompensa usada pelo modelo,
uma evidência negativa reduz 16 para 16/9, ainda acima do peso de um papel
não testado. No determinístico isso custou exatamente uma tentativa adicional
por mundo incompatível. Com 25% de inversão e o contraste 4:1 contra Beta
orientado pela experiência, o resultado foi +7,4 p.p. no compatível e
−1,6 p.p. no incompatível. Esses dois efeitos são diagnósticos.

## Alcance e validação

O simulador oferece exatamente três papéis e um papel ótimo estacionário por
destino. Os grafos mudam, mas o extrator ordinal de papéis é fornecido.
O experimento mede o custo de uma preferência sem sinal prévio de
compatibilidade. Desempenho em ambientes com um sinal informativo ou
recompensas contínuas permanece em aberto.

Foram verificadas 7.680 reaberturas no destino, 256 na origem e 61.440
decisões sob renomeação bijetiva. O diário registrou somente ação e recompensa
observada. As duas execuções com BDR RC4 sob o filtro de rede produziram
JSON idêntico. A prova de conexão terminou por SIGSYS. Os 19 testes da
trilha experiencial passaram e o ensaio anterior conservou o JSON original
byte a byte. A representação não usa LLM.

## Reprodução

Usar o [protocolo congelado](skill-transfer-soft-prior-protocol.md), Python
3.12 e BDR RC4 nativo conforme as [instruções](../README.md). Com o BDR e
`src` no `PYTHONPATH`, rodar da raiz do repositório:

```sh
python -c 'from research.experiential_learning.experiments.run_regime_offline import main; main("research.experiential_learning.experiments.skill_transfer_soft_prior")' \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/skill-transfer-soft-prior.json
cmp /tmp/skill-transfer-soft-prior.json research/experiential_learning/results/skill-transfer-soft-prior.json
```

[Dados, recompensas observadas e intervalos](../results/skill-transfer-soft-prior.json).
A ordem dos eixos em `per_seed` é `seeds`, `cell_order`, `policy_order`,
`metric_order`. SHA-256 do JSON `47d8bf9feb69c402b411d1c72cdbb660c6c1de2074f68bc3c42e410c45d1dbba`.
