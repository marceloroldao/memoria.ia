# MCN • Identidade e histórico de propriedades

## Contrato do experimento

O adaptador mcn_object_history.py associa observações aprovadas a uma chave composta pelo escopo, identificador estável do objeto e propriedade. O registro de identidades R7 já existente fornece as revisões dos vínculos. Um identificador primário precisa constar no registro como seu próprio destino. Um apelido só dá acesso de leitura com destino único e equivalência direta aceita pela visão conservadora. Cor, proximidade textual e uma proposta da V3 não criam identidade.

As revisões de cada propriedade são armazenadas em diário separado no BDR nativo. Cada revisão aponta para um registro com objeto, propriedade, valor, sequência e identificador de origem. A leitura confere o resumo criptográfico e os campos de proveniência. A sequência representa ordem de admissão. Não representa automaticamente a data do evento no mundo. As consultas históricas usam o registro de identidades válido na sequência consultada.

Este protótipo pressupõe um único escritor confiável, identificadores permanentes sem reciclagem e fontes previamente admitidas. A fonte é uma referência fornecida pelo chamador. O adaptador não autentica documentos externos nem infere identidade da conversa. O endereço é derivado do identificador e da propriedade. A consulta percorre o histórico da propriedade e não há garantia de tempo constante. Os arquivos do experimento não substituem o núcleo ou a memória treinada.

## Cenário sintético

| Sequência | Evento ou consulta | Comportamento esperado |
|---|---|---|
| 1 | Registrar dois veículos e apelidos independentes | Identidades distintas |
| 5 | Consultar cor antes da primeira observação | Propriedade desconhecida |
| 10 | Registrar verde nos dois veículos | Nenhuma fusão pela cor |
| 12 | Registrar Ana como proprietária do primeiro veículo | Propriedade independente |
| 19 | Consultar pelo apelido Kombi | Verde |
| 20 | Registrar preto no primeiro veículo | Segundo permanece verde |
| 30 | Confirmar preto por outra fonte | Três observações e uma mudança |
| 50 | Retirar o apelido Kombi | Apelido indisponível no presente e histórico preservado pelo ID |

O cenário inclui outro escopo com o mesmo identificador e cor azul. A gravação rejeita apelidos, retrocesso de sequência na mesma propriedade, conflitos de origem e conflitos na mesma sequência. A repetição do evento exato é idempotente.

## Reprodução

Na raiz do projeto, após instalação com o BDR nativo conforme o fluxo mcn-memory-first.yml, usar uma pasta nova. Cada comando roda em um processo separado.

```sh
python -m research.cognitive_navigator.mcn_object_history_probe
root=$(mktemp -d)
python -m research.cognitive_navigator.mcn_object_history_probe seed "$root"
python -m research.cognitive_navigator.mcn_object_history_probe reopen "$root"
```

A verificação local adicional comparou o resumo com a última cor, a primeira cor distinta em ordem inversa e a contagem de mudanças entre pares adjacentes, para todas as 3.279 sequências de uma a sete observações com três cores. Essa verificação foi em memória. O teste no BDR cobre o cenário da tabela.

```python
from itertools import product
from research.cognitive_navigator.mcn_object_history import summarize

count = 0
for n in range(1, 8):
    for chain in product(("verde", "preto", "azul"), repeat=n):
        out = summarize([dict(sequence=i, value=v) for i, v in enumerate(chain)])
        prior = next((v for v in reversed(chain) if v != chain[-1]), None)
        assert out["current"]["value"] == chain[-1]
        assert (out["previous"] or {}).get("value") == prior
        assert out["changes"] == sum(a != b for a, b in zip(chain, chain[1:]))
        count += 1
assert count == 3279
```

## Verificação no BDR

[Execução nativa 154503388698](https://github.com/marceloroldao/memoria.ia/actions/runs/50109795134/job/154503388698), commit 56820dd. Os 190 testes preexistentes do trabalho nativo passaram. Em seguida, a gravação e a reabertura em dois processos Python também passaram, incluindo as verificações de separação por escopo, veículo e propriedade, retirada do apelido e manutenção do histórico. A reabertura é em outro processo no mesmo sistema de arquivos. Não simula queda de energia, perda de disco ou restauração em outro servidor.

Os trabalhos estrutural e de diagnóstico também passaram. Os arquivos blind.json e review.json do diagnóstico de 108 perguntas foram idênticos byte a byte aos da execução 50108645895. O adaptador não participa dessas respostas. Esse resultado verifica preservação do diagnóstico, sem demonstrar melhoria no LongMemEval.
