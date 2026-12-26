<div align="center">

# CODE REVIEW AI

### Write better code. Understand every mistake. Improve continuously.

**Uma ferramenta inteligente de revisão de código que combina análise estática e inteligência artificial para identificar problemas, avaliar qualidade e sugerir melhorias.**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google_Gemini-AI-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

</div>

---

> **Status:** projeto em desenvolvimento, pensado para **uso local**. Não há demo pública publicada neste repositório. Não possui autenticação nem limitação de requisições, portanto não deve ser exposto publicamente sem proteções adicionais.

## Sobre o projeto

O **Code Review AI** é uma aplicação para analisar código-fonte, identificar possíveis problemas e ajudar desenvolvedores a escrever soluções mais seguras, organizadas e eficientes. Ele roda como uma API FastAPI com uma interface web simples servida pela própria aplicação (`app/static/index.html`).

A ferramenta combina duas abordagens complementares:

- **Análise estática:** regras programáticas e parsers identificam problemas verificáveis sem executar o código.
- **Análise com inteligência artificial:** o Google Gemini (opcional) faz uma revisão contextual, explica possíveis problemas e propõe uma versão melhorada do código.

A proposta não é apenas apontar erros, mas explicar por que eles representam um problema, quais consequências podem gerar e como corrigi-los.

> **Não basta encontrar o erro. É preciso entender por que ele existe e como evitá-lo novamente.**

## Funcionalidades

### Linguagens suportadas

| Linguagem | Valor na API | Principais verificações |
| --- | --- | --- |
| Python | `python` | Bugs, segurança, exceções, PEP 8 e manutenção |
| HTML | `html` | Semântica, acessibilidade, estrutura e responsividade |
| CSS | `css` | Sintaxe, especificidade, duplicações e manutenção |
| JavaScript | `javascript` | Bugs, segurança, lógica e boas práticas |
| Front-end (HTML + CSS + JS juntos) | `frontend` | Verificações individuais + integração entre os arquivos |

### Análise estática (regras implementadas)

**Python** (`app/analyzers/static.py`, via AST, sem executar o código)
- Argumentos padrão mutáveis.
- Uso de `eval()` e `exec()`.
- Tratamento de exceção genérico.
- Funções excessivamente longas (limite configurável em `app/config.py`).
- Nomes fora do padrão PEP 8.
- Erros de sintaxe.

**HTML** (`app/analyzers/html_rules.py`, via `HTMLParser`)
- Imagens sem atributo `alt`.
- Documento sem idioma declarado (`lang`).
- IDs duplicados.
- Saltos na hierarquia de títulos.
- Ausência de meta viewport.
- Ausência de `<title>`.

**CSS** (`app/analyzers/css_rules.py`, via tinycss2)
- Erros de sintaxe e chaves desbalanceadas.
- Seletores repetidos.
- Propriedades repetidas no mesmo bloco.
- Uso de `!important`.

**JavaScript** (`app/analyzers/js_rules.py`, via Tree-sitter)
- Erros de sintaxe.
- Uso de `var`.
- Comparações com coerção de tipos (`==` / `!=`).
- Uso de `eval()`.
- `innerHTML` com valor dinâmico.
- Blocos `catch` vazios.

### Análise integrada de Front-end

No modo `frontend`, os três arquivos são analisados em conjunto (`app/analyzers/frontend.py`). Além das verificações individuais, o sistema procura inconsistências entre eles:

- Referências a arquivos que não foram enviados.
- Arquivos CSS ou JavaScript não vinculados ao HTML.
- Seletores CSS sem elementos correspondentes no HTML.
- Seletores JavaScript que não encontram elementos no HTML.

### Inteligência artificial com Google Gemini (opcional)

Quando `GEMINI_API_KEY` está configurada, o Gemini (`app/analyzers/ai.py`) complementa a análise estática: revisa estrutura e lógica, aponta problemas não cobertos pelas regras, explica consequências, sugere correções e gera uma versão melhorada do código (`improved_code`).

Garantias implementadas no fluxo (`app/services/review.py`):

- A IA **nunca** pode declarar um achado como "confirmado" — é rebaixado para "possível".
- Linhas fora do arquivo enviado são descartadas (viram `null`).
- Se a IA falhar ou atingir o limite (HTTP 429), o relatório estático é mantido e o campo `ai_status` indica o que aconteceu: `nao_configurada`, `concluida`, `limite` ou `falhou`.
- O código enviado é tratado como dado não confiável no prompt (instruções dentro do código devem ser ignoradas).

Sem a chave, o sistema funciona normalmente apenas com a análise estática.

### Relatório de qualidade

Cada revisão retorna um relatório estruturado (`app/schemas/review.py`) com:

- Nota geral de qualidade (`score`) e pontuação por categoria (`category_scores`).
- Status da IA (`ai_status`).
- Lista de achados (`findings`), cada um com título, categoria, gravidade, certeza, arquivo, linha, trecho de código, explicação, consequência, sugestão, exemplo e origem (`estatica` ou `ia`).
- Código melhorado (`improved_code`), quando a IA está ativa e conclui.

Gravidades: **crítica** (compromete a execução), **alta** (segurança/estrutura), **média** (comportamento inesperado) e **baixa** (qualidade/boas práticas). Certezas: **confirmado** (regra direta), **possível** (depende de contexto) e **estilo** (padronização).

### Sistema de pontuação

A nota parte de 100 e perde pontos **apenas pelos achados da análise estática** (os da IA não penalizam):

| Gravidade | Penalidade |
| --- | ---: |
| Crítica | -30 |
| Alta | -20 |
| Média | -10 |
| Baixa | -3 |

A pontuação tem limite mínimo de zero. Quando há um achado crítico (ex.: erro de sintaxe), a nota geral e as notas por categoria não são calculadas (`null`).

**Importante:** a pontuação representa as verificações implementadas, não uma garantia absoluta de qualidade ou ausência de vulnerabilidades.

## Arquitetura

```mermaid
flowchart TD
    U[Desenvolvedor] --> UI[Interface Web<br/>app/static/index.html]
    UI --> API[FastAPI<br/>app/main.py]
    API --> ROUTES[API Routes<br/>app/api/routes.py]
    ROUTES --> SERVICE[Review Service<br/>app/services/review.py]
    SERVICE --> STATIC[Análise Estática]
    SERVICE --> AI[Google Gemini<br/>app/analyzers/ai.py]
    STATIC --> PY[Python AST]
    STATIC --> WEB[HTML / CSS / JavaScript]
    AI --> REPORT[Relatório Estruturado]
    PY --> REPORT
    WEB --> REPORT
    REPORT --> UI
```

### Estrutura do projeto

```text
Code-review-ai/
├── app/
│   ├── analyzers/
│   │   ├── ai.py          # única parte que conhece o provedor de IA (Gemini)
│   │   ├── common.py
│   │   ├── css_rules.py
│   │   ├── frontend.py    # integração HTML + CSS + JS
│   │   ├── html_rules.py
│   │   ├── js_rules.py
│   │   └── static.py      # regras de Python (AST)
│   ├── api/
│   │   └── routes.py      # GET /health, POST /reviews
│   ├── schemas/
│   │   └── review.py      # ReviewRequest, Report, Finding
│   ├── services/
│   │   └── review.py      # fluxo de revisão, pontuação e sanitização da IA
│   ├── static/
│   │   └── index.html     # interface web
│   ├── cli.py             # CLI: review (diff local) e pr (GitHub, dry-run/--publish)
│   ├── diff_review.py     # motor de revisão de diff (Fase 1)
│   ├── github_pr.py       # integração GitHub/PR (Fase 2, só biblioteca padrão)
│   ├── config.py          # limites, penalidades e modelo de IA
│   └── main.py            # aplicação FastAPI; serve a interface em /
├── tests/
│   ├── test_api.py
│   └── test_languages.py
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

> Observação: a pasta `code_review_ai.egg-info/` está versionada no repositório; ela é gerada pela instalação em modo editável e normalmente não precisa ser commitada (vale adicioná-la ao `.gitignore`).

## Stack tecnológica

| Tecnologia | Aplicação |
| --- | --- |
| Python 3.12+ | Linguagem principal |
| FastAPI (`fastapi[standard]`) | API e interface servida em `/` |
| Pydantic | Validação e estruturação dos dados |
| Google Gemini (`google-genai`) | Análise contextual com IA (opcional) |
| Python AST | Análise estrutural de Python |
| Tree-sitter (+ gramática JavaScript) | Parsing de JavaScript |
| tinycss2 | Parsing e análise de CSS |
| HTMLParser (biblioteca padrão) | Análise estrutural de HTML |
| python-dotenv | Leitura do `.env` |
| Pytest / Ruff | Testes e qualidade de código (dependências de desenvolvimento) |
| HTML, CSS e JavaScript | Interface web (arquivo único) |

Dependências declaradas em `pyproject.toml`; não há `package.json` nem etapa de build de frontend.

## Decisões de engenharia

1. **Separação de responsabilidades** — os analisadores não dependem da API; cada módulo tem uma responsabilidade específica.
2. **Análise sem execução** — Python é examinado via AST, sem rodar o código enviado.
3. **IA como complemento** — a IA não substitui as regras estáticas, não penaliza a nota e cada achado carrega sua origem.
4. **Validação das respostas da IA** — achados do Gemini são sanitizados antes de entrar no relatório (certeza rebaixada, linhas inválidas descartadas).
5. **Tolerância a falhas externas** — se o Gemini falhar ou limitar, o relatório estático é entregue mesmo assim.
6. **Limitação de entrada** — cada arquivo tem limite de 20.000 caracteres (`MAX_CODE_CHARS` em `app/config.py`), com validação de conteúdo vazio (HTTP 422).
7. **Segurança na interface** — o conteúdo dos relatórios é inserido com `textContent`, sem interpretar o código analisado como HTML.

## Como rodar

**Pré-requisitos:** Python 3.12 ou superior, pip e Git.

### 1. Clone o repositório

```bash
git clone https://github.com/G-Leao/Code-review-ai.git
cd Code-review-ai
```

### 2. Crie e ative um ambiente virtual

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Instale as dependências

```bash
python -m pip install -e ".[dev]"
```

O extra `[dev]` inclui `pytest` e `ruff`. Para rodar só a aplicação, `python -m pip install -e .` é suficiente.

### 4. (Opcional) Configure a IA

Copie `.env.example` para `.env` e preencha as variáveis (somente os nomes):

| Variável | Obrigatória? | Para que serve |
| --- | --- | --- |
| `GEMINI_API_KEY` | Não | Habilita a análise com Google Gemini; sem ela, só roda a análise estática |
| `AI_MODEL` | Não | Modelo do Gemini a usar (há um padrão definido em `app/config.py`) |
| `GITHUB_TOKEN` | Não | Revisar PR privado e publicar review no GitHub; sem ele, só PR público em dry-run |

Reinicie a aplicação após alterar o `.env`.

**Privacidade:** quando a IA está ativa, o código enviado para revisão é transmitido ao Google Gemini. Não envie código confidencial sem avaliar essa utilização.

### 5. Inicie a aplicação

```bash
fastapi dev app/main.py
```

- Interface web: http://127.0.0.1:8000
- Documentação interativa da API: http://127.0.0.1:8000/docs

## API

### Verificação de disponibilidade

```http
GET /health
```

Resposta:

```json
{ "status": "ok" }
```

### Criar uma revisão

```http
POST /reviews
Content-Type: application/json
```

Exemplo para Python:

```json
{
  "language": "python",
  "code": "def add(item, lista=[]):\n    lista.append(item)\n    return lista"
}
```

Exemplo para Front-end:

```json
{
  "language": "frontend",
  "files": {
    "html": "<html lang=\"pt-BR\"><body><h1>Olá</h1></body></html>",
    "css": "h1 { color: blue; }",
    "javascript": "console.log('Olá');"
  }
}
```

Resposta (formato resumido):

```json
{
  "language": "python",
  "score": 90,
  "category_scores": { "bug": 90 },
  "ai_status": "nao_configurada",
  "findings": [
    {
      "title": "Argumento padrão mutável em add",
      "category": "bug",
      "severity": "media",
      "certainty": "confirmado",
      "line": 1,
      "explanation": "...",
      "consequence": "...",
      "suggestion": "...",
      "example": "...",
      "source": "estatica",
      "file": "python",
      "snippet": "def add(item, lista=[]):"
    }
  ],
  "improved_code": null
}
```

Entradas vazias ou acima de 20.000 caracteres por arquivo retornam HTTP 422.

### Revisar um diff ou um pull request do GitHub

```bash
git diff | python -m app.cli review          # diff local, saída 1 com bloqueio
python -m app.cli pr https://github.com/owner/repo/pull/123   # dry-run
python -m app.cli pr owner/repo#123 --publish                  # posta a review
```

Revisar um PR é **dry-run por padrão**: busca o diff pela API do GitHub,
roda as regras nas linhas adicionadas e mostra o veredito e os
comentários inline que seriam postados, sem enviar nada. Só `--publish`
(CLI) ou o endpoint de publicação postam a review no PR. O token vem de
`GITHUB_TOKEN` no ambiente — nunca do código; sem token, PR público
funciona (rate limit menor) e PR privado retorna erro claro.

```http
POST /reviews/github-pr            { "url": "https://github.com/owner/repo/pull/123" }
POST /reviews/github-pr/publish    { "url": "...", "publish": true }
POST /reviews/diff                 { "diff": "<diff unificado>", "use_ai": true }
```

Também aceita `{ "owner": "...", "repo": "...", "number": 123 }` no lugar
da URL. Os comentários inline são deduplicados, priorizados por
severidade e limitados por `max_comments` (padrão 30); o excedente e os
achados sem linha específica aparecem no comentário-resumo.

### Interface, histórico e configuração por projeto

A tela inicial tem quatro modos — Código, Diff, Pull request e
Histórico. No modo Diff dá para colar o diff ou abrir um arquivo
`.diff`; no modo Pull request, colar a URL e revisar em modo de
leitura (nada é publicado). O relatório é navegável: veredito, nota,
contagem por severidade, arquivos alterados, filtro e busca nos
achados, e botões para copiar ou baixar o Markdown.

As revisões de diff e de PR entram num histórico local em SQLite
(`data/code-review-history.sqlite3`, caminho configurável por
`CODE_REVIEW_HISTORY_DB`), com busca por texto, projeto e veredito.
O diff bruto não é gravado e os trechos salvos já nascem redigidos;
para não salvar uma revisão, envie `save_history: false`.

Cada projeto tem configuração própria de severidade mínima,
categorias e regras desligadas. Achado suprimido pela configuração é
contado no relatório, nunca some em silêncio.

```http
GET    /rules
GET    /projects/{projeto}/settings
PUT    /projects/{projeto}/settings  { "min_severity": "alta", "disabled_categories": [], "disabled_rules": [] }
GET    /history?q=eval&project=meu-projeto&verdict=request_changes
GET    /history/{id}
DELETE /history/{id}
```

#### Exemplo de CI (criar manualmente em `.github/workflows/code-review.yml`)

```yaml
name: Code Review AI
on: pull_request
permissions:
  contents: read
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install .
      - run: python -m app.cli pr "${{ github.event.pull_request.html_url }}" --publish
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

## Testes

```bash
pytest
```

A suíte (`tests/test_api.py`, `tests/test_languages.py`, `tests/test_diff_review.py`, `tests/test_github_pr.py`, `tests/test_github_pr_api.py` e `tests/test_history_api.py`) cobre, além da revisão de código colado: parser e regras de diff, parse de URL de PR, comentários inline, dry-run vs publicação, erros da API do GitHub (sempre mockada, sem rede real), histórico local com busca, configuração por projeto e os marcadores da tela. Também cobre: disponibilidade da API, código limpo com nota 100, argumento padrão mutável, erro de sintaxe, entradas inválidas (vazia e acima do limite), sanitização dos achados da IA, continuidade do relatório quando a IA falha, regras de HTML/CSS/JavaScript e integração de Front-end. Os testes simulam a IA — nenhuma chamada real ao Gemini é feita.

Lint com Ruff (dependência de desenvolvimento):

```bash
ruff check .
```

## Limitações atuais

- A análise estática depende das regras implementadas para cada linguagem (listadas acima); ela não cobre, por exemplo, outros idiomas além de Python/HTML/CSS/JavaScript.
- A IA pode produzir sugestões incorretas ou incompletas.
- A pontuação não representa uma auditoria completa de segurança.
- Não existe autenticação nem limitação de requisições; o histórico é local e sem dono — quem tem acesso à máquina/servidor vê as revisões salvas.
- A aplicação foi projetada para uso local, não para exposição pública sem proteções adicionais.
- Não há CI configurada nem demo pública neste repositório.

## Roadmap

- [ ] Expandir a cobertura de regras estáticas
- [ ] Melhorar a precisão das análises contextuais
- [ ] Comparação entre código original e melhorado na interface
- [x] Histórico de revisões
- [ ] Suporte a projetos com múltiplos arquivos e estruturas maiores
- [x] Relatórios de qualidade exportáveis (Markdown pela tela)
- [ ] Autenticação e limitação de requisições para uso público

## Licença

Licença MIT — veja o arquivo `LICENSE`.

## Autor

**Gustavo Leão**

Estudante de Engenharia de Software e desenvolvedor interessado em arquitetura de software, inteligência artificial, automação e qualidade de código.

- GitHub: [@G-Leao](https://github.com/G-Leao)
- LinkedIn: [Gustavo Leão](https://linkedin.com/in/Gustavo-leaodev)

---

<div align="center">

**CODE REVIEW AI**

*Understand your code. Improve your engineering.*

</div>
