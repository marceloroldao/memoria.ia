# Previsão estrutural e adaptação

## Protocolo

A unidade experimental é uma sequência independente de 96 episódios. Em cada
episódio o agente recebe um prefixo de 1 a 6 endereços inteiros opacos, registra
sua previsão e só então o ambiente produz a continuação. A consequência recebe
uma linhagem distinta oferecida pela fonte sintética e é admitida explicitamente.
O BDR registra o prefixo original, inclusive posições repetidas, em um lote
`BATCH_SYNC` com confirmação da sequência durável. O modelo é uma projeção do
diário. Previsões e avaliações vão para um rastreio opcional separado.

As 32 sementes de avaliação são 1000–1031. Os cenários incluem padrão estável,
mudança e retorno determinísticos, mudança e retorno com ruído e sequência
uniforme sem padrão. Todos os controles veem a mesma consequência no mesmo
instante. O sorteio recebe o alfabeto de quatro saídas do ambiente como vantagem
explícita. O modelo adaptativo e a ablação cumulativa diferem no decaimento
temporal. O congelado recebe somente os primeiros 32 episódios. O controle de
última observação repete a consequência anterior para o prefixo da sessão.

A configuração experimental usa meia-vida de seis admissões, pelo menos duas
linhagens de suporte e dominância de massa de 58%. Uma linhagem distribui entre
resultados concorrentes um orçamento limitado pelo testemunho mais recente.
O zero emitido para chamadas à LLM decorre da ausência de qualquer modelo ou
cliente no caminho experimental. Um audit hook bloqueia e conta tentativas de
conexão e de resolução de endereços via sockets Python na execução do benchmark.

## Resultados

Acurácia abaixo é acertos divididos por todas as consultas, incluindo abstenções.

| Cenário | Adaptativo | Cumulativo | Congelado | Última observação | Aleatório |
| --- | ---: | ---: | ---: | ---: | ---: |
| Estável, 75% de padrão | 69,0% | 72,1% | 67,3% | 58,7% | 25,5% |
| Mudança e retorno, determinístico | 81,2% | 51,0% | 64,6% | 96,9% | 26,2% |
| Mudança e retorno, 20% de ruído | 59,0% | 25,4% | 51,1% | 65,0% | 26,1% |
| Uniforme, quatro alternativas | 0,8% | 0,7% | 0,7% | 24,7% | 24,4% |

- O adaptativo superou o cumulativo em 32/32 sementes em ambos os cenários de
  mudança. No determinístico, a mediana de adaptação foi 8 observações na mudança
  e 8 no retorno. Com ruído, as medianas foram 9,5 e 11. Mediu-se o primeiro
  início de quatro previsões seguidas para o resultado dominante, sem usar o
  resultado dominante no modelo.
- O determinístico começou a prever após duas observações. A última observação
  venceu o modelo adaptativo nos dois cenários de mudança por acurácia total.
  No cenário com ruído, o adaptativo teve 21,2% de previsões erradas e 19,9% de
  abstenções, contra 33,9% e 1,0% de última observação. No padrão estável, o
  controle cumulativo venceu a política adaptativa por 3,2 pontos percentuais.
- No cenário uniforme, o modelo adaptativo se absteve em 96,9% das consultas,
  errou em 2,3% e acertou em 0,8%. Sua precisão condicional foi 24/94.
- O BDR recuperou todos os registros e a mesma previsão nas 128 reaberturas.
  Um teste adicional reproduziu a projeção em um novo processo.
- A mediana de latência do modelo ficou entre 39 e 41 µs, com p95 entre 74 e
  77 µs. O benchmark completo usou 2,44 s de CPU e pico de RSS de 19.968 KiB.
  O armazenamento mediano subiu de aproximadamente 6,6 kB após 32 episódios
  para 13,2 kB após 64 e 19,7 kB após 96. CPU, RAM, armazenamento e latência
  refletem a máquina e as condições desta execução.

## Limites

O resultado demonstra adaptação estatística a uma continuação para o mesmo
prefixo. O retorno de um padrão ocorre após novas evidências, e o protocolo
preserva o passado para inspeção. O teste ainda não atribui o retorno a uma
vantagem causal da lembrança do padrão antigo, pois falta um controle de
reinicialização do modelo no momento da troca.

Cada execução repete um único prefixo. Renomear endereços testa a ausência de
regras para símbolos específicos, mas deixa em aberto a transferência entre
prefixos e ambientes. As linhagens são fornecidas pelo simulador, e independência
de fontes reais, mudança gradual, escalabilidade e concorrência de escritores
permanecem fora da validação. O próximo experimento deve intercalar contextos,
variar a duração e a frequência dos regimes e comparar contra reinício do modelo,
última observação e um estimador recente simples antes de avançar para habilidades.
