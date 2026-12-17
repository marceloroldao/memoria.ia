# MCN • Aprendizagem incremental de referências v2

## O que mudou

O estado experimental v2 preserva as cinco regras da v1 e armazena mais cinco. A entrada de treino é um episódio sintético com um nome declarado no inventário e duas mensagens do usuário na mesma sessão. A primeira contém o nome completo. A seguinte começa com marcador, uma palavra do nome e um verbo de ligação admitido. A posição da palavra repetida indica qual extremidade do nome copiar. O código define essa família de transformações. A associação específica entre marcador e lado vem das observações.

Cada marcador novo precisa de três palavras copiadas distintas no mesmo lado. Uma palavra repetida não aumenta o apoio mesmo com outro adjetivo. Evidência para lados incompatíveis suspende a nova regra. A política v1 não é reescrita. A origem fica registrada por hashes dos pares normalizados. Contextos com mais de um nome no treino são rejeitados. No uso, nomes concorrentes declarados impedem a proposta. Um inventário incompleto ainda pode levar a associações falsas.

| Marcador novo | Posição aprendida | Exemplo de transferência |
|---|---|---|
| these | Final | outdoor cameras → these cameras |
| my | Final | indoor plants → my plants |
| esses | Início | painéis solares → esses painéis |
| aqueles | Início | discos rígidos → aqueles discos |
| minhas | Início | bicicletas elétricas → minhas bicicletas |

## Medições sintéticas

| Casos | v1 | v2 |
|---|---:|---:|
| Regressão nos 12 pares vistos anteriormente | 5 | 10 |
| 15 nomes reservados com os cinco marcadores novos | 0 | 15 |
| Cinco construções fora do repertório | 0 | 0 |

Os 12 pares orientaram a escolha dos marcadores. Os 15 nomes reservados foram criados para exercitar os novos padrões. O placar não estima acurácia em linguagem natural aberta. A v2 ainda não resolve as flexões de número pendentes. Passaram 45 controles relativos a nomes concorrentes, sessões diferentes e fonte do assistente. A verificação de persistência serializou e restaurou o estado a cada episódio, rejeitou uma alteração no apoio e conferiu a restauração em processo separado. As comparações são de referências, sem geração de respostas ou ajuste neural.

## Reprodução

O arquivo mcn_reference_v2.json ocupa 6.051 bytes. SHA-256 63f7b60de974d9c550386cef212136375321e1a8873472f650620ab01392f9a4. O carregamento confere a versão anterior, o checksum interno, as regras derivadas e a reconstrução a partir dos episódios versionados. A persistência é em arquivo Git. Não houve gravação na memória principal ou no BDR. A opção train cria o arquivo somente se ele não existir.

Na raiz do repositório executar em processos separados.

```sh
python -m research.cognitive_navigator.mcn_reference_memory
python -m research.cognitive_navigator.reference_transfer_probe
python -m research.cognitive_navigator.mcn_reference_growth
python -m research.cognitive_navigator.reference_growth_probe
```

## Cobertura em conversas

A medição de cobertura procura marcador novo, palavra e verbo admitido nas mensagens de usuário dos dois contextos congelados. É uma contagem de oportunidades, sem afirmar que exista vínculo correto. A verificação de referência com inventário declarado continua limitada às listas de compra incompletas do diagnóstico anterior. Nenhuma hipótese substitui respostas ou autoriza cálculos.

Na [execução 50105743257](https://github.com/marceloroldao/memoria.ia/actions/runs/50105743257), revisão 68c5088, os testes estruturais, BDR nativo e piloto passaram. Artefato SHA-256 671742722bc8ac0d887c4b9e2e0c29e881a53c6ec9af593566ff735582a6d848.

Na seleção densa, houve 23 ocorrências em 18 de 108 perguntas (21 my e duas these). No MCN, 21 ocorrências em 16 de 108 perguntas, todas my. Os contextos podem se sobrepor. As duas seleções da única pergunta que atingiu o teste com inventário produziram a mesma ligação da v1. Removidos os campos novos, os 216 registros coincidiram com a execução anterior. Não foi demonstrado ganho de qualidade no LongMemEval. Em verificação adicional local, 25 ordens dos mesmos 15 episódios produziram o mesmo arquivo byte a byte.
