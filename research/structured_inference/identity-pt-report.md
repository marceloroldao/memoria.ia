# Identidade registrada antes da admissão factual

Em 64 mundos sintéticos, com 16 moldes por mundo, a camada com catálogo
acertou **1.024/1.024** respostas pelo critério de estado, valor e testemunhos.
A camada anterior acertou 448/1.024 sobre os mesmos textos. A melhoria
inclui um catálogo fornecido externamente e duas formulações alternativas
de pergunta, além de um vocabulário explícito de verbos.

| Medida | Adaptador anterior | Com catálogo |
| --- | ---: | ---: |
| Respostas exatas | 448/1.024 | 1.024/1.024 |
| Respostas únicas indevidas | 256 | 0 |
| Ocorrências que viraram fatos apesar do rótulo de dúvida ou identidade pendente | 320 | 0 |
| Rótulos de ocorrência corretos | 1.024/1.728 | 1.728/1.728 |

## Identidade e alcance linguístico

- Os 64 nomes consultados com colisão por acento ficaram pendentes. Isso é
  uma decisão conservadora mesmo quando a grafia exata existe no catálogo:
  o mesmo texto pode ter sido produzido por perda do acento do outro nome.
  Os 64 acessos com código explícito obtiveram a resposta correta.
- Valor desconhecido, nome com acento removido e atualização por nome
  ambíguo ficam fora do índice de fatos. Quando há candidatos para o
  sujeito, os vínculos afetados podem ficar pendentes. Uma entidade nova
  só entra por identificação explícita. O ensaio não aprende identidades
  nem resolve automaticamente os homônimos.
- O caso com `provavelmente` produz dúvida. Um modificador desconhecido
  que não permite identificar o sujeito fica em quarentena, sem associação
  factual. Nesse caso o estado anterior pode continuar disponível: sem
  vínculo exato ou conjunto candidato, a camada não sabe qual estado
  bloquear. Isso ainda é uma limitação.
- O ganho em paráfrases vale para três verbos equivalentes registrados
  e duas reformulações explícitas da pergunta. Uma pergunta fora das
  formas suportadas sinaliza ausência de interpretação. Consultas
  históricas ficam fora dessa interface para evitar interpretá-las como
  pedidos pelo estado atual.

## Reprodução

O catálogo e os textos foram persistidos no BDR RC4 e reabertos. A
repetição reproduziu o JSON byte a byte. O hash registra classificações
e respostas completas de ambos os braços. As duas baterias anteriores
preservaram seus JSONs. Passaram 46 testes existentes e oito checagens
focadas de identidade, pendência e escopo. O núcleo e o adaptador
funcionaram sem LLM.

Usar o BDR RC4 do [protocolo](identity-pt-protocol.md), com seu módulo
Python e `src` no `PYTHONPATH`, e rodar da raiz:

```sh
python -m research.structured_inference.identity_pt_benchmark \
  --library /caminho/libbdr_atomic_c_api.so --output /tmp/identity-pt.json
cmp /tmp/identity-pt.json research/structured_inference/identity-pt-results.json
```

[Resultados por molde](identity-pt-results.json). A camada está em
pesquisa. Falta validar a gramática com textos produzidos independentemente
do gerador e comparar com RAG completo usando a mesma entrada.
