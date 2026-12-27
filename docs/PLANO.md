# Plano de evolução — Code Review AI de verdade

Hoje o projeto revisa código colado (Python e front-end) com regras
estáticas e Gemini opcional. O plano abaixo transforma ele num revisor
de pull requests, em etapas com merge entre cada uma.

## Fase 1 — Núcleo de revisão de diff (concluída, PR #1)

- Parser de diff unificado (`git diff`/PR): arquivos novos, excluídos,
  renomeados e binários, com o número exato de cada linha adicionada.
- Regras locais só nas linhas adicionadas: segredos e tokens (redigidos
  no relatório), `eval`/`exec`, shell sem isolamento, SQL concatenado,
  XSS, TLS desligado, desserialização insegura, `.env` versionado,
  código sem teste correspondente e mais.
- Veredito de revisor: aprovado, aprovado com comentários ou mudanças
  solicitadas, com nota, contagem por severidade e bloqueios.
- Relatório em Markdown pronto para colar num PR.
- IA opcional por cima: recebe o diff com segredos redigidos e os
  achados dela só entram se apontarem para linha realmente adicionada.
- API `POST /reviews/diff` e CLI para terminal/CI
  (`git diff | python -m app.cli review`, saída 1 com bloqueio).

## Fase 2 — Integração com GitHub (concluída, PR #2)

- Revisar um PR pela URL (ou `owner/repo#numero`): buscar o diff pela
  API do GitHub com token lido de variável de ambiente
  (`GITHUB_TOKEN`, nunca do código nem do chat). Sem token, PR público
  funciona; PR privado/sem acesso e rate limit retornam erro claro.
- Comentários inline mapeados para arquivo + linha adicionada
  (severidade e sugestão), deduplicados e com limite configurável;
  achados sem linha vão para o comentário-resumo.
- Publicar a revisão no PR só sob comando explícito: `--publish` na
  CLI ou `POST /reviews/github-pr/publish` com `publish: true`.
  Revisar é dry-run por padrão — nada é postado automaticamente.
  O veredito vira o evento da review (APPROVE / COMMENT /
  REQUEST_CHANGES).
- Modo CI: workflow de exemplo no README (o arquivo
  `.github/workflows/code-review.yml` é criado manualmente no GitHub).

## Fase 3 — Interface e histórico (concluída, PR #3)

- Tela web com modos Código, Diff, Pull request e Histórico: colar diff
  (ou abrir arquivo `.diff`) ou URL de PR e ver o relatório navegável,
  com filtro por severidade, busca nos achados, arquivos alterados,
  copiar/baixar o relatório em Markdown. A tela revisa PR só em modo de
  leitura; publicar continua sendo comando explícito na CLI/API.
- Histórico de revisões de diff/PR em SQLite local
  (`data/code-review-history.sqlite3`, configurável por
  `CODE_REVIEW_HISTORY_DB`), com busca por texto, projeto e veredito,
  abertura do relatório salvo e exclusão. O diff bruto não é gravado;
  os trechos salvos já nascem redigidos. Dá para não salvar com
  `save_history: false`.
- Configuração por projeto: severidade mínima, categorias e regras
  desligadas (`GET/PUT /projects/{projeto}/settings`, catálogo em
  `GET /rules`). Achado suprimido pela configuração é contado no
  relatório, nunca some em silêncio.

## Fase 4 — Qualidade e demo no ar (concluída, PR #4)

- Ruff limpo no repositório inteiro, com o conjunto de regras
  explícito no `pyproject.toml`; workflow de CI (testes + ruff)
  pronto em `docs/CI.md` para eu criar em `.github/workflows/ci.yml`
  pela interface do GitHub.
- `code_review_ai.egg-info/` fora do repositório e `*.egg-info/` no
  `.gitignore`; topic `phyton` → `python` no About eu corrijo pela
  interface (engrenagem ao lado de About).
- Limite de uso para exposição pública: rate limit por IP
  (`CODE_REVIEW_RATE_LIMIT_PER_MINUTE`, padrão 20/min na demo),
  limite de tamanho de payload (`CODE_REVIEW_MAX_PAYLOAD_BYTES`) e
  modo demo (`CODE_REVIEW_DEMO_MODE`) que desliga publicar em PR, o
  histórico compartilhado e a escrita de configuração por projeto.
- Deploy gratuito pronto: `render.yaml` (Blueprint free, health
  check em `/health`) e passo a passo em `docs/DEPLOY.md`. Depois
  coloquei a demo pública no ar em
  [code-review-ai-rho.vercel.app](https://code-review-ai-rho.vercel.app); sem chave do
  Gemini ela roda só com as regras locais.
- README com exemplo real de revisão (saída de verdade do motor) e a
  descrição da tela, sem prometer captura que não existe.

## Fase 5 — Repositório inteiro: zip e URL (esta entrega)

- Upload de `.zip` do projeto (`POST /reviews/zip`, tela e CLI
  `python -m app.cli zip projeto.zip`): leitura em memória, sem
  extrair para o disco e sem executar nada do projeto. Limites duros
  contra zip slip (caminho absoluto, `..`, barra invertida), zip bomb
  (teto comprimido/descompactado, taxa de compressão, número de
  entradas), symlink e arquivo criptografado. `node_modules`, `.git`,
  `.venv`, `dist` e afins, binários e arquivos grandes ficam fora e
  são contados como ignorados no resumo.
- Repositório público pela URL (`POST /reviews/github-repo`, tela e
  CLI `python -m app.cli repo https://github.com/owner/repo`): só
  referência do GitHub é aceita, o download sai da API oficial
  (zipball, com branch/tag/commit opcional) com teto de tamanho
  durante a leitura. Token só do ambiente, para rate limit maior ou
  repositório privado ao qual ele já tem acesso.
- As mesmas regras da revisão de diff rodam no repositório inteiro,
  com arquivo e linha exatos; `.env` versionado é crítico e
  `.env.example` é modelo, não achado. Relatório agrupado por
  arquivo, com severidade e pior severidade por arquivo, mais o
  resumo do projeto: arquivos/linhas analisados, linguagens, testes,
  manifestos, README, licença e CI.
- IA opcional por cima com contexto redigido e limitado (`.env`
  nunca entra, segredo sai como `[REDIGIDO]`), achados validados
  contra arquivo e linha reais e resumo executivo do projeto.
- Histórico local também para essas revisões (fora da demo).

## Fase 6: regras JS/TS mais profundas (esta entrega)

- TypeScript como linguagem própria na API e na tela, com a
  gramática TSX do Tree-sitter: tipos e JSX no mesmo arquivo.
- Regras por AST novas em JavaScript e TypeScript: execução dinâmica
  (`new Function`, timer com texto), HTML sem sanitização
  (`outerHTML`, `insertAdjacentHTML`, `document.write`,
  `dangerouslySetInnerHTML`), segredo em `localStorage`/
  `sessionStorage`, `__proto__`, link `_blank` sem `rel` seguro,
  promise solta sem `catch`, `forEach` assíncrono, `await` em laço,
  atribuição em condição, `parseInt` sem base e `debugger`.
- Regras próprias de TypeScript: `any` explícito, `as any`,
  conversão dupla, asserção de não nulo e `@ts-ignore`/`@ts-nocheck`.
- No diff e no PR, as regras JS/TS reconhecíveis por linha rodam só
  nos arquivos dessas linguagens. No repositório inteiro, a AST roda
  no conteúdo completo de cada arquivo JS/TS e a deduplicação evita
  contar duas vezes o mesmo achado.
- Catálogo de regras configuráveis atualizado com as regras novas e
  versão 0.6.0.

## Próximos passos possíveis

- Mais linguagens nas regras (Java, Go) e AST no diff com o conteúdo
  completo dos arquivos alterados do PR.
- Provedores de IA intercambiáveis atrás da mesma interface.
- Sugestões aplicáveis (patch) para os achados seguros.
