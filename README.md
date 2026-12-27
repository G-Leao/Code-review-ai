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

> **Status:** projeto em desenvolvimento, com **demo pública no ar**: **[code-review-ai-rho.vercel.app](https://code-review-ai-rho.vercel.app)** — dá para testar a revisão direto pela tela, sem instalar nada. O uso principal continua sendo **local** (com histórico e publicação em PR); para exposição pública existe o **modo demo** (`CODE_REVIEW_DEMO_MODE=true`): rate limit por IP, limite de payload, publicação em PR desligada e histórico não compartilhado.

## Sobre o projeto

O **Code Review AI** é uma aplicação para analisar código-fonte, identificar possíveis problemas e ajudar desenvolvedores a escrever soluções mais seguras, organizadas e eficientes. Ele roda como uma API FastAPI com uma interface web simples servida pela própria aplicação (`app/static/index.html`).

A ferramenta combina duas abordagens complementares:

- **Análise estática:** regras programáticas e parsers identificam problemas verificáveis sem executar o código.
- **Análise com inteligência artificial:** o Google Gemini (opcional) faz uma revisão contextual, explica possíveis problemas e propõe uma versão melhorada do código.

A proposta não é apenas apontar erros, mas explicar por que eles representam um problema, quais consequências podem gerar e como corrigi-los.

> **Não basta encontrar o erro. É preciso entender por que ele existe e como evitá-lo novamente.**

## Exemplo real de revisão

Saída de verdade do motor (regras locais, sem IA) para um diff que
adiciona `app/pagamentos.py` com uma chave escrita no código (valor
falso, de exemplo), SQL concatenado, TLS desligado e `eval`:

```bash
git diff | python -m app.cli review   # saída 1: há bloqueios
```

````markdown
# Revisão de código

**Veredito:** Mudanças solicitadas · **Nota:** 0/100 · **Bloqueios:** 5

Achados: 2 críticos, 3 altos, 1 médios, 1 baixos em 1 arquivo(s).

## [Crítica] Possível credencial no código

`app/pagamentos.py:3` · seguranca · confirmado · fonte: estatica

A linha contém algo com formato de token ou chave privada.

**Consequência:** Quem tiver acesso ao repositório pode usar essa credencial.

**Sugestão:** Revogue a credencial, remova do histórico e use variável de ambiente.

```
[REDIGIDO]
```

## [Alta] SQL montado com concatenação

`app/pagamentos.py:6` · seguranca · possivel · fonte: estatica

...
cursor.execute("SELECT * FROM pedidos WHERE id = " + pedido_id)
...
````

O relatório completo desse exemplo tem 7 achados: os dois de segredo
na linha 3 (o trecho sai sempre como `[REDIGIDO]`, inclusive para a
IA), SQL concatenado (linha 6), verificação TLS desligada (linha 7),
`eval` (linha 8), argumento padrão mutável (linha 5) e código novo
sem teste correspondente. Query parametrizada
(`"... WHERE id = %s", (pedido_id,)`) não dispara a regra de SQL.

## A tela

A interface (`app/static/index.html`, servida em `/`) abre com o
título "Manda o código." e seis modos: **Código**, **Diff**, **Pull
request**, **Projeto (.zip)**, **Repositório** e **Histórico**. No topo ficam o projeto e a severidade
mínima, com o painel de regras do projeto; o relatório aparece
embaixo, com veredito, nota, contagem por severidade, arquivos
alterados, filtro e busca nos achados, e botões para copiar ou
baixar o Markdown. Não tenho captura de tela versionada neste
repositório — a forma de ver a tela é abrir a
[demo pública](https://code-review-ai-rho.vercel.app) ou rodar o
projeto localmente.

## Funcionalidades

### Linguagens suportadas

| Linguagem | Valor na API | Principais verificações |
| --- | --- | --- |
| Python | `python` | Bugs, segurança, exceções, PEP 8 e manutenção |
| HTML | `html` | Semântica, acessibilidade, estrutura e responsividade |
| CSS | `css` | Sintaxe, especificidade, duplicações e manutenção |
| JavaScript | `javascript` | Bugs, segurança, lógica e boas práticas |
| TypeScript | `typescript` | Regras de JavaScript, tipos e JSX |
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
- Erros de sintaxe, uso de `var` e comparações com coerção de tipos
  (`==` / `!=`).
- Execução dinâmica: `eval()`, `new Function` e timer com texto
  (`setTimeout`/`setInterval` recebendo string).
- HTML sem sanitização: `innerHTML`/`outerHTML` dinâmico,
  `insertAdjacentHTML`, `document.write` e `dangerouslySetInnerHTML`.
- Segredo guardado em `localStorage`/`sessionStorage`, atribuição em
  `__proto__` e link `target="_blank"` sem `rel` seguro.
- Promise solta sem `catch`, `forEach` com função assíncrona,
  `await` dentro de laço, atribuição dentro da condição,
  `parseInt` sem base, `catch` vazio e `debugger` esquecido.

**TypeScript** (mesmo módulo, gramática TSX com tipos e JSX)
- Todas as regras de JavaScript acima.
- Tipo `any` explícito, conversão `as any` e conversão dupla
  (`as unknown as ...`).
- Asserção de não nulo (`usuario!.nome`).
- Erro suprimido com `@ts-ignore` ou `@ts-nocheck`.

Na revisão de diff e de PR, as regras JS/TS que dá para reconhecer
por linha rodam só nos arquivos dessas linguagens. Na revisão de
repositório inteiro, as regras por AST rodam no conteúdo completo de
cada arquivo `.js`, `.jsx`, `.mjs`, `.cjs`, `.ts` e `.tsx`, sem
contar duas vezes o achado que a regra por linha já apontou.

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
│   ├── cli.py             # CLI: review, pr, zip e repo
│   ├── diff_review.py     # motor de revisão de diff (Fase 1)
│   ├── github_pr.py       # integração GitHub/PR (Fase 2, só biblioteca padrão)
│   ├── github_repo.py     # baixar repositório público como zip (Fase 5)
│   ├── repo_review.py     # revisão de repositório inteiro, zip seguro (Fase 5)
│   ├── history.py         # histórico local e config. por projeto (SQLite)
│   ├── limits.py          # rate limit por IP e limite de payload (demo)
│   ├── config.py          # limites, penalidades, modelo de IA e modo demo
│   └── main.py            # aplicação FastAPI; serve a interface em /
├── docs/
│   ├── PLANO.md           # plano de evolução em fases
│   ├── DEPLOY.md          # deploy gratuito da demo (Render)
│   └── CI.md              # workflow de CI (testes + ruff)
├── tests/                 # API, linguagens, diff, PR, histórico e demo
├── render.yaml            # Blueprint da demo no Render (plano free)
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

## Stack tecnológica

| Tecnologia | Aplicação |
| --- | --- |
| Python 3.12+ | Linguagem principal |
| FastAPI (`fastapi[standard]`) | API e interface servida em `/` |
| Pydantic | Validação e estruturação dos dados |
| Google Gemini (`google-genai`) | Análise contextual com IA (opcional) |
| Python AST | Análise estrutural de Python |
| Tree-sitter (+ gramáticas JavaScript e TypeScript) | Parsing de JavaScript e TypeScript |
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
| `CODE_REVIEW_DEMO_MODE` | Não | `true` liga o modo demo público: sem publicar em PR, sem histórico compartilhado, config. por projeto só leitura e rate limit padrão |
| `CODE_REVIEW_RATE_LIMIT_PER_MINUTE` | Não | Escritas por minuto por IP (0 = sem limite); na demo o padrão é 20 |
| `CODE_REVIEW_MAX_PAYLOAD_BYTES` | Não | Tamanho máximo do corpo da requisição em bytes (padrão: 1.000.000; acima disso, HTTP 413) |

Reinicie a aplicação após alterar o `.env`.

**Privacidade:** quando a IA está ativa, o código enviado para revisão é transmitido ao Google Gemini. Não envie código confidencial sem avaliar essa utilização.

### 5. Inicie a aplicação

```bash
fastapi dev app/main.py
```

- Interface web: http://127.0.0.1:8000
- Documentação interativa da API: http://127.0.0.1:8000/docs

### Demo pública

Coloquei a demo no ar em **[code-review-ai-rho.vercel.app](https://code-review-ai-rho.vercel.app)** — é a mesma
tela do projeto, para testar a revisão de código, diff, pull
request, projeto em .zip e repositório público sem instalar nada.

O `render.yaml` na raiz continua no repositório como alternativa de
deploy gratuito no Render (API + tela no mesmo serviço, health check
em `/health`, modo demo ligado). O passo a passo que eu sigo está em
[docs/DEPLOY.md](docs/DEPLOY.md), incluindo os limites honestos do
plano free do Render: cold start de cerca de um minuto depois de
dormir, disco efêmero e rate limit em memória. Sem `GEMINI_API_KEY`
no painel, a demo roda só com as regras locais.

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

### Revisar um projeto inteiro (.zip ou URL do GitHub)

```bash
python -m app.cli zip projeto.zip
python -m app.cli repo https://github.com/owner/repo
python -m app.cli repo owner/repo --ref main
```

Também pela tela (modos **Projeto (.zip)** e **Repositório**) e pela API:

```http
POST /reviews/zip          multipart: file=@projeto.zip, use_ai, project, save_history
POST /reviews/github-repo  { "url": "https://github.com/owner/repo", "ref": "main" }
```

O zip é lido **em memória**: nada é extraído para o disco e nada do
projeto é executado. Limites de segurança: até 10 MB comprimido,
50 MB descompactado, 2.000 entradas, 500 arquivos analisados e
1 MB por arquivo; caminho escapando da raiz (zip slip), symlink,
arquivo criptografado e taxa de compressão suspeita (zip bomb) são
recusados ou ignorados e contados no resumo. `node_modules`, `.git`,
`.venv`, `dist` e outros gerados, além de binários, ficam fora da
análise. Pela URL, só referência do GitHub é aceita e o download sai
da API oficial (zipball), com o mesmo teto de tamanho — não é um
buscador de URL qualquer.

O relatório traz o **resumo do projeto** (arquivos e linhas
analisados, linguagens, arquivos de teste, manifestos, README,
licença e CI) e os achados **agrupados por arquivo**, com severidade
e linha exata, usando as mesmas regras da revisão de diff. `.env`
versionado é achado crítico; `.env.example` é modelo e não é achado.
Com a IA configurada, ela recebe contexto redigido e limitado
(`.env` nunca entra) e devolve também um resumo executivo do projeto;
sem IA, o relatório local sai completo do mesmo jeito.

### Interface, histórico e configuração por projeto

A tela inicial tem seis modos — Código, Diff, Pull request,
Projeto (.zip), Repositório e Histórico. No modo Diff dá para colar o diff ou abrir um arquivo
`.diff`; no modo Pull request, colar a URL e revisar em modo de
leitura (nada é publicado). O relatório é navegável: veredito, nota,
contagem por severidade, arquivos alterados, filtro e busca nos
achados, e botões para copiar ou baixar o Markdown.

As revisões de diff, de PR e de repositório inteiro entram num histórico local em SQLite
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

A suíte tem 102 testes (`tests/test_api.py`, `tests/test_languages.py`, `tests/test_js_ts_rules.py`, `tests/test_diff_review.py`, `tests/test_github_pr.py`, `tests/test_github_pr_api.py`, `tests/test_history_api.py`, `tests/test_demo_limits.py` e `tests/test_repo_review.py`) e cobre, além da revisão de código colado: parser e regras de diff (incluindo SQL concatenado vs. parametrizado), parse de URL de PR, comentários inline, dry-run vs publicação, erros da API do GitHub (sempre mockada, sem rede real), histórico local com busca, configuração por projeto, os marcadores da tela, os limites da demo (rate limit 429 com `Retry-After`, payload 413, publicação e histórico desligados no modo demo) e a revisão de repositório inteiro (zip slip, symlink, zip bomb, limites, resumo do projeto, parse de URL de repositório e download mockado). Também cobre: disponibilidade da API, código limpo com nota 100, argumento padrão mutável, erro de sintaxe, entradas inválidas (vazia e acima do limite), sanitização dos achados da IA, continuidade do relatório quando a IA falha, regras de HTML/CSS/JavaScript/TypeScript (incluindo os casos seguros que não podem disparar, o escopo por extensão no diff e a AST no repositório inteiro sem duplicar achado) e integração de Front-end. Os testes simulam a IA: nenhuma chamada real ao Gemini é feita.

Lint com Ruff (dependência de desenvolvimento), com o conjunto de
regras explícito no `pyproject.toml`:

```bash
ruff check .
```

Os mesmos dois comandos rodam na CI — o workflow está em
[docs/CI.md](docs/CI.md) para eu criar em `.github/workflows/ci.yml`
pela interface do GitHub.

## Limitações atuais

- A análise estática depende das regras implementadas para cada linguagem (listadas acima); ela não cobre, por exemplo, outros idiomas além de Python/HTML/CSS/JavaScript/TypeScript.
- A IA pode produzir sugestões incorretas ou incompletas.
- A pontuação não representa uma auditoria completa de segurança.
- Não existe autenticação; o histórico é local e sem dono — quem tem acesso à máquina/servidor vê as revisões salvas. Por isso, exposição pública só no modo demo, que desliga histórico, publicação em PR e escrita de configuração, com rate limit por IP e limite de payload.
- O rate limit é em memória e por instância (zera ao reiniciar): suficiente para a demo gratuita, não é proteção de produção.
- A [demo pública](https://code-review-ai-rho.vercel.app) é para testar a ferramenta; o uso completo (histórico e publicação em PR) continua sendo local. O workflow de CI está pronto em [docs/CI.md](docs/CI.md), para eu criar pela interface do GitHub.

## Roadmap

- [ ] Expandir a cobertura de regras estáticas
- [ ] Melhorar a precisão das análises contextuais
- [ ] Comparação entre código original e melhorado na interface
- [x] Histórico de revisões
- [x] Suporte a projetos com múltiplos arquivos (zip e URL do GitHub)
- [x] Relatórios de qualidade exportáveis (Markdown pela tela)
- [x] Limitação de requisições e modo demo para uso público
- [ ] Autenticação (histórico com dono)
- [x] Demo pública no ar — [code-review-ai-rho.vercel.app](https://code-review-ai-rho.vercel.app)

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
