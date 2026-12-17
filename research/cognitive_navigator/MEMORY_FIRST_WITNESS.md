# MCN | Conferência de identidade por uma marca estável

Experimento local na camada de pesquisa. A rotina consulta uma fonte externa simulada por escopo, instante, observação e origem. Uma leitura faltante gera uma lista de consultas pendentes. Somente propostas já admitidas pelo reconciliador de transferências podem passar. Nenhuma identidade é gravada. O sistema hospedeiro deve garantir autenticidade, independência e estabilidade das marcas.

## Dois veículos

Na repetição dos dez casos de troca, as duas fontes omitiram o mesmo evento. O reconciliador anterior errou seis vezes e se absteve quatro. O sensor simulado vetou os seis erros. As outras quatro decisões continuaram suspensas por inventário incompatível, sem consulta ao sensor. Com relatos e marcas corretos, houve dez acertos. Sem troca, seis acertos e duas abstenções.

Nove variações de falha de leitura nas mesmas dez decisões geraram 90 abstenções. Inverter as marcas posteriores com relatos corretos suspendeu dez decisões. Inverter as marcas e omitir a troca simultaneamente reproduziu seis erros e quatro abstenções. Os dados são sintéticos e a marca está vinculada ao objeto por construção. O teste não demonstra independência em dados reais.

## Quatro veículos

Doze cenários com quatro veículos do mesmo modelo, marcas e atributos distintos. Em cada cenário, ambos os relatos omitem uma troca conjunta de responsável e acessório entre dois veículos. O teste percorre os planos de pares disjuntos e cada opção de par omitido.

| Método | Acertos | Erros | Abstenções |
|---|---:|---:|---:|
| Reconciliador anterior | 24 | 24 | 0 |
| Veto do grupo inteiro, padrão | 0 | 0 | 48 |
| Veto por associação, isolate=True | 24 | 0 | 24 |
| Relatos corrigidos pelo simulador | 48 | 0 | 0 |

A opção seletiva exige inventário completo, marcas únicas e o mesmo conjunto de marcas nos dois momentos. Só isola divergências entre pares. A correção dos relatos é um controle experimental externo. A rotina não reconstrói a troca omitida.

## Reprodução na raiz do repositório

```sh
python -m research.cognitive_navigator.continuity_witness_probe
python -m research.cognitive_navigator.continuity_witness_scale
python -m research.cognitive_navigator.mcn_object_history_transfer_probe
python -m research.cognitive_navigator.transfer_scale_probe
```

Sem integração ao leitor do LongMemEval. O próximo teste deve medir a disponibilidade de evidência independente em conversas reais antes de avaliar o efeito nas respostas.
