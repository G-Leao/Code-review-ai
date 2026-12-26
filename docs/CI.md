# CI — testes e lint a cada push e pull request

Eu rodo a suíte de testes e o ruff localmente com os mesmos comandos
da CI:

```bash
python -m pip install -e ".[dev]"
ruff check .
pytest
```

Para a CI rodar sozinha no GitHub, eu crio o arquivo
`.github/workflows/ci.yml` pela interface do GitHub (repositório →
**Actions** → **New workflow** → **set up a workflow yourself**, ou
**Add file** → **Create new file** com o caminho
`.github/workflows/ci.yml`) e colo o conteúdo abaixo:

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  testes-e-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
      - name: Instalar dependências
        run: python -m pip install -e ".[dev]"
      - name: Lint (ruff)
        run: ruff check .
      - name: Testes (pytest)
        run: pytest
```

O conjunto de regras do ruff fica explícito no `pyproject.toml`
(`[tool.ruff.lint]`), então uma atualização do ruff não muda o que a
CI cobra sem eu decidir. Os testes não fazem rede real: GitHub e
Gemini são mockados, e nenhuma chave é necessária na CI.
