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

## Sobre o projeto

O **Code Review AI** é uma aplicação desenvolvida para analisar código-fonte, identificar possíveis problemas e ajudar desenvolvedores a escrever soluções mais seguras, organizadas e eficientes.

A ferramenta combina duas abordagens complementares:

- **Análise estática:** utiliza regras programáticas e ferramentas de parsing para identificar problemas verificáveis sem executar o código.
- **Análise com inteligência artificial:** utiliza o Google Gemini para realizar uma revisão contextual, explicar possíveis problemas e propor versões melhoradas do código.

O projeto foi desenvolvido com foco em qualidade de software, segurança, legibilidade e aprendizado contínuo.

A proposta não é apenas apontar erros, mas explicar por que eles representam um problema, quais consequências podem gerar e como corrigi-los.

> **Não basta encontrar o erro. É preciso entender por que ele existe e como evitá-lo novamente.**

---

## Funcionalidades

### Análise de código em múltiplas linguagens

Atualmente, a aplicação permite revisar:

| Linguagem | Principais verificações |
|---|---|
| Python | Bugs, segurança, exceções, PEP 8 e manutenção |
| HTML | Semântica, acessibilidade, estrutura e responsividade |
| CSS | Sintaxe, especificidade, duplicações e manutenção |
| JavaScript | Bugs, segurança, lógica e boas práticas |
| Front-end | Integração entre HTML, CSS e JavaScript |

### Análise estática

O sistema possui mecanismos específicos para cada linguagem.

**Python**
- Identificação de argumentos padrão mutáveis.
- Detecção de uso de `eval()` e `exec()`.
- Identificação de exceções genéricas.
- Detecção de funções excessivamente longas.
- Verificação de convenções de nomenclatura.
- Identificação de erros de sintaxe.

**HTML**
- Identificação de imagens sem atributo `alt`.
- Verificação do idioma declarado no documento.
- Identificação de IDs duplicados.
- Verificação da hierarquia de títulos.
- Identificação da ausência de meta viewport.
- Verificação da presença de título da página.

**CSS**
- Identificação de erros de sintaxe.
- Verificação de chaves desbalanceadas.
- Detecção de seletores repetidos.
- Identificação de propriedades duplicadas.
- Detecção do uso de `!important`.

**JavaScript**
- Identificação do uso de `var`.
- Verificação de comparações com coerção de tipos.
- Detecção do uso de `eval()`.
- Identificação de possíveis vulnerabilidades relacionadas a `innerHTML`.
- Detecção de blocos `catch` vazios.
- Identificação de erros de sintaxe.

### Análise integrada de Front-end

Um dos diferenciais do projeto é a possibilidade de analisar três arquivos em conjunto:

- `index.html`
- `style.css`
- `script.js`

Além das verificações individuais, o sistema procura inconsistências entre os arquivos:

- Referências a arquivos que não foram enviados.
- Arquivos CSS ou JavaScript não vinculados ao HTML.
- Seletores CSS sem elementos correspondentes.
- Seletores JavaScript que não encontram elementos no HTML.

Isso permite identificar problemas que poderiam passar despercebidos em uma análise isolada.

### Inteligência artificial com Google Gemini

Quando configurada, a integração com Gemini complementa a análise estática.

A IA pode:

- Analisar a estrutura e a lógica do código.
- Identificar possíveis problemas não cobertos pelas regras estáticas.
- Avaliar organização e manutenção.
- Explicar consequências dos problemas encontrados.
- Sugerir correções contextualizadas.
- Gerar uma versão melhorada do código.

A integração é opcional. Sem uma chave de API configurada, o sistema continua funcionando utilizando exclusivamente a análise estática.

### Relatório de qualidade

Cada revisão gera um relatório estruturado contendo:

- Nota geral de qualidade.
- Pontuação por categoria.
- Quantidade de erros críticos.
- Classificação por gravidade.
- Nível de certeza do problema.
- Arquivo e linha correspondentes.
- Trecho de código relacionado.
- Explicação do problema.
- Consequência potencial.
- Sugestão de correção.
- Exemplo de implementação.

Os problemas são classificados em quatro níveis:

| Gravidade | Descrição |
|---|---|
| Crítica | Problemas que comprometem a execução do código |
| Alta | Problemas relevantes de segurança ou estrutura |
| Média | Problemas que podem gerar comportamentos inesperados |
| Baixa | Melhorias de qualidade e boas práticas |

Também existe uma classificação por certeza:

- **Confirmado:** problema identificado diretamente por uma regra.
- **Possível:** risco que depende do contexto.
- **Estilo:** recomendação de qualidade ou padronização.

### Sistema de pontuação

A aplicação utiliza um sistema de penalidades para calcular a qualidade do código com base nos problemas encontrados pela análise estática.

| Gravidade | Penalidade |
|---|---:|
| Crítica | -30 |
| Alta | -20 |
| Média | -10 |
| Baixa | -3 |

A pontuação possui limite mínimo de zero.

Quando um erro crítico de sintaxe é identificado, a nota geral não é calculada.

**Importante:** a pontuação representa as verificações implementadas, não uma garantia absoluta de qualidade ou ausência de vulnerabilidades.

---

## Arquitetura

O projeto utiliza uma arquitetura modular, separando a API, os serviços de revisão, os analisadores e os modelos de dados.

```mermaid
flowchart TD
    U[Desenvolvedor] --> UI[Interface Web]
    UI --> API[FastAPI]
    API --> ROUTES[API Routes]
    ROUTES --> SERVICE[Review Service]
    SERVICE --> STATIC[Análise Estática]
    SERVICE --> AI[Google Gemini]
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
│
├── app/
│   ├── analyzers/
│   │   ├── ai.py
│   │   ├── common.py
│   │   ├── css_rules.py
│   │   ├── frontend.py
│   │   ├── html_rules.py
│   │   ├── js_rules.py
│   │   └── static.py
│   │
│   ├── api/
│   │   └── routes.py
│   │
│   ├── schemas/
│   │   └── review.py
│   │
│   ├── services/
│   │   └── review.py
│   │
│   ├── static/
│   │   └── index.html
│   │
│   ├── config.py
│   └── main.py
│
├── tests/
│   ├── test_api.py
│   └── test_languages.py
│
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```

---

## Stack tecnológica

| Tecnologia | Aplicação |
|---|---|
| Python 3.12+ | Linguagem principal |
| FastAPI | Construção da API |
| Pydantic | Validação e estruturação dos dados |
| Google Gemini | Análise contextual com IA |
| Python AST | Análise estrutural de Python |
| Tree-sitter | Parsing de JavaScript |
| tinycss2 | Parsing e análise de CSS |
| HTMLParser | Análise estrutural de HTML |
| Pytest | Testes automatizados |
| Ruff | Qualidade e padronização do código |
| HTML, CSS e JavaScript | Interface web |

---

## Decisões de engenharia

O projeto foi desenvolvido considerando algumas decisões importantes:

**1. Separação de responsabilidades**

Os analisadores não dependem diretamente da API. Cada módulo possui uma responsabilidade específica, facilitando manutenção e expansão para novas regras.

**2. Análise sem execução do código**

O analisador Python utiliza AST para examinar a estrutura do código sem executá-lo.

**3. IA como complemento**

A inteligência artificial não substitui as regras estáticas. Cada abordagem possui sua própria origem no relatório.

**4. Validação das respostas da IA**

Os resultados gerados pelo Gemini passam por validação e sanitização antes de serem incorporados ao relatório. Linhas inválidas são descartadas e a IA não pode declarar um problema como confirmado.

**5. Tolerância a falhas externas**

Se a API do Gemini falhar ou atingir seu limite de utilização, a aplicação mantém o relatório produzido pela análise estática.

**6. Limitação de entrada**

Cada arquivo possui um limite de 20.000 caracteres, com validação de conteúdo vazio.

**7. Segurança na interface**

O conteúdo dos relatórios é inserido utilizando `textContent`, evitando interpretar diretamente o conteúdo analisado como HTML.

---

## Executando localmente

### Pré-requisitos

- Python 3.12 ou superior.
- pip.
- Git.

### 1. Clone o repositório

```bash
git clone URL_DO_REPOSITORIO
cd Code-review-ai
```

### 2. Crie um ambiente virtual

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Instale as dependências

```bash
python -m pip install -e ".[dev]"
```

### 4. Execute os testes

```bash
pytest
```

### 5. Inicie a aplicação

```bash
fastapi dev app/main.py
```

A aplicação estará disponível em:

```text
http://127.0.0.1:8000
```

A documentação interativa da API estará disponível em:

```text
http://127.0.0.1:8000/docs
```

---

## Configurando a inteligência artificial

A integração com Google Gemini é opcional.

Crie um arquivo `.env` na raiz do projeto, utilizando `.env.example` como referência.

```env
GEMINI_API_KEY=sua_chave_aqui
AI_MODEL=gemini-3.8-flash
```

Após configurar a chave, reinicie a aplicação.

Sem a chave, o Code Review AI continua funcionando normalmente com os analisadores estáticos.

**Privacidade:** quando a integração com IA está ativa, o código enviado para revisão é transmitido ao Google Gemini. Não envie código confidencial sem avaliar essa utilização.

---

## API

### Verificação de disponibilidade

```http
GET /health
```

Resposta:

```json
{
  "status": "ok"
}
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

O endpoint retorna um relatório contendo pontuação, problemas identificados, sugestões e, quando disponível, código melhorado.

---

## Testes

O projeto possui testes automatizados com Pytest, cobrindo:

- Disponibilidade da API.
- Análise de código sem problemas.
- Identificação de argumentos padrão mutáveis.
- Detecção de erros de sintaxe.
- Validação de entradas inválidas.
- Sanitização de resultados gerados pela IA.
- Continuidade da análise quando a IA falha.
- Verificações específicas de Python, HTML, CSS e JavaScript.
- Integração entre arquivos de Front-end.

Execute todos os testes com:

```bash
pytest
```

---

## Limitações atuais

O Code Review AI está em desenvolvimento e possui algumas limitações:

- A análise estática depende das regras implementadas para cada linguagem.
- A IA pode produzir sugestões incorretas ou incompletas.
- A pontuação não representa uma auditoria completa de segurança.
- Não existe autenticação ou limitação de requisições.
- A aplicação foi projetada para uso local, não para exposição pública sem proteções adicionais.

---
## Desenvolvimento e execução

### Executando localmente

Crie um ambiente virtual, instale as dependências e inicie a aplicação:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Instale as dependências:

```bash
python -m pip install -e ".[dev]"
```

Execute os testes:

```bash
pytest
```

Inicie o servidor:

```bash
fastapi dev app/main.py
```

A documentação interativa da API estará disponível em:

`http://127.0.0.1:8000/docs`

Utilize o endpoint `POST /reviews` para realizar uma análise.

### Configuração da inteligência artificial

A integração com Google Gemini é opcional.

1. Copie `.env.example` para `.env`.
2. Configure sua variável `GEMINI_API_KEY`.
3. Reinicie a aplicação.

**Privacidade:** quando a IA está habilitada, o código enviado para análise é transmitido ao Google Gemini.

### Estrutura de manutenção

| Arquivo | Responsabilidade |
|---|---|
| `app/config.py` | Limites e penalidades |
| `app/analyzers/static.py` | Regras de análise estática |
| `app/analyzers/ai.py` | Prompt e integração com IA |
| `app/services/review.py` | Pontuação e fluxo de revisão |
| `app/api/routes.py` | Endpoints da API |
| `app/schemas/review.py` | Estrutura dos relatórios |

### Segurança e limitações

O projeto foi desenvolvido inicialmente para execução local.

Atualmente, não possui autenticação de usuários nem limitação de requisições. Portanto, não deve ser exposto publicamente sem a implementação de mecanismos adicionais de segurança.
## Roadmap

Possíveis evoluções do projeto:

- Expandir a cobertura de regras estáticas.
- Melhorar a precisão das análises contextuais.
- Implementar comparação entre código original e melhorado.
- Adicionar histórico de revisões.
- Suportar projetos com múltiplos arquivos e estruturas maiores.
- Expandir os relatórios de qualidade.
- Implementar autenticação e gerenciamento de usuários.
- Evoluir a experiência de revisão para fluxos de desenvolvimento reais.

---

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
