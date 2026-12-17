# MCN | Continuidade de objetos após trocas

Experimento isolado de leitura. O MCN propõe qual observação anterior corresponde a cada observação nova. Nenhuma proposta altera o cadastro. O teste usa observações estruturadas, sem LLM ou treinamento.

Dois registros simulados devem concordar sobre o intervalo, o escopo e as trocas de responsável ou acessório entre pares disjuntos por atributo. As trocas referenciam apenas observações anteriores. A rotina projeta os atributos, confere o inventário e usa a regra existente de correspondência única nos dois sentidos. A cor pode mudar.

## Resultados sintéticos com dois carros

| Condição nas mesmas dez decisões com troca | Acertos | Erros | Abstenções |
|---|---:|---:|---:|
| Regra original | 0 | 6 | 4 |
| Controle com ocultação de atributos | 0 | 2 | 8 |
| Dois registros completos e corretos | 10 | 0 | 0 |
| Ambos omitem a troca e declaram cobertura completa | 0 | 6 | 4 |

Com registros corretos nos controles sem troca, houve seis acertos e duas abstenções. Em 12 condições de registros inválidos ou ausentes, a rotina se absteve nas 120 decisões. São variações dos mesmos casos.

## Extensão local com quatro carros

Dez planos por atributo, incluindo nenhuma troca, produzem 100 combinações. Os quatro carros têm o mesmo modelo e mudam de cor. Cada responsável e acessório é distinto. Com ordem embaralhada e registros corretos, as 400 associações foram corretas.

## Limite e decisão

Os dois registros vêm do mesmo gerador que simula as trocas. Identificadores diferentes não provam independência ou autenticidade. Uma omissão comum pode preservar o inventário e inverter a identidade. Manter a rotina experimental até testar uma evidência de identidade obtida separadamente, com omissões correlacionadas e atributos repetidos. Estes resultados não medem ganho no LongMemEval.

## Reprodução na raiz do repositório

```sh
python -m research.cognitive_navigator.mcn_object_history_transfer_probe
python -m research.cognitive_navigator.transfer_scale_probe
```

O [job estrutural](https://github.com/marceloroldao/memoria.ia/actions/runs/50164693648/job/154696649870) reproduziu o primeiro comando no commit 0392554. A extensão de quatro carros foi executada localmente.

Os três jobs passaram. Os dois arquivos internos do artefato do piloto coincidiram byte a byte com os do ciclo anterior. A rotina de trocas ainda não participa das respostas do piloto.
