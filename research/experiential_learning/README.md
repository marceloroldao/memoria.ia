# Aprendizagem experiencial na Memoria.ia

Este laboratório testa se a experiência observada melhora a previsão de continuações
estruturais. O primeiro recorte começa com memória vazia e percorre previsão,
observação da consequência, comparação e admissão explícita. Ele precede os
experimentos de seleção de ações, formação de habilidades e transferência.

- [Auditoria do core, R1–R14 e histórico](reports/audit.md)
- [Protocolo, resultados e limitações](reports/prediction.md)
- [Resultados JSON](results/prediction.json)
- [Curvas de aprendizagem](results/learning_curve.svg) e [CSV](results/learning_curve.csv)

## Reprodução

Use Linux, Python 3.12, Git, CMake, compilador C++ e cabeçalhos de zlib.
Execute na raiz deste repositório com um ambiente Python ativo.

```bash
git clone --depth 1 --branch v1.2.0-rc4 https://github.com/marceloroldao/resolutive-DB.git ../bdr-rc4
test "$(git -C ../bdr-rc4 rev-parse HEAD)" = 317882a00f041fc1568ff986af8016b09453f21a
python -m pip install ../bdr-rc4 'pytest>=8,<10'
cmake -S ../bdr-rc4/experimental/api_v86 -B ../bdr-build -DCMAKE_BUILD_TYPE=Release
cmake --build ../bdr-build --parallel 2 --target bdr_atomic_c_api_shared
export BDR_ATOMIC_LIBRARY="$(realpath ../bdr-build/libbdr_atomic_c_api.so)"
python -m pytest -q research/experiential_learning/experiments
python -m research.experiential_learning.experiments.benchmark \
  --library "$BDR_ATOMIC_LIBRARY" \
  --output /tmp/experiential-prediction.json \
  --curve /tmp/experiential-curve.csv \
  --trace /tmp/experiential-trace.jsonl
```

Para reproduzir o gráfico, instale `matplotlib==3.10.8` e execute:

```bash
python -m research.experiential_learning.experiments.plot_curve \
  --curve /tmp/experiential-curve.csv --output /tmp/experiential-curve.svg
```

Para a baseline da aplicação, instale `.[product,test]` em um checkout de
`a26c8d1d1fedd2aa3a9506d9879577993bde22e3` usando as
[restrições de dependência](baselines/requirements.txt) e rode:

```bash
env -u ALL_PROXY -u all_proxy -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy \
  BDR_ATOMIC_LIBRARY="$BDR_ATOMIC_LIBRARY" python -m pytest -q -rs
```

A remoção dos proxies se aplica ao processo de teste local. O GitHub Actions
executa os testes experimentais e publica JSON, CSV e rastreio como artefatos.
