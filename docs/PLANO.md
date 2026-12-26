# Plano de evolução — Code Review AI de verdade

Hoje o projeto revisa código colado (Python e front-end) com regras
estáticas e Gemini opcional. O plano abaixo transforma ele num revisor
de pull requests, em etapas com merge entre cada uma.

## Fase 1 — Núcleo de revisão de diff (esta entrega)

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

## Fase 2 — Integração com GitHub

- Revisar um PR pela URL: buscar o diff pela API do GitHub com token
  lido de variável de ambiente (nunca do código nem do chat).
- Publicar a revisão no PR: comentário-resumo e comentários inline nas
  linhas dos achados, com o veredito como review do GitHub.
- Modo CI: workflow de exemplo que roda a CLI em cada PR.

## Fase 3 — Interface e histórico

- Tela web para colar diff ou URL de PR e ver o relatório navegável.
- Histórico de revisões com busca (banco local primeiro).
- Configuração de regras e severidade mínima por projeto.

## Fase 4 — Qualidade e demo no ar

- CI verde (testes + ruff), remover `code_review_ai.egg-info/` do repo,
  corrigir o topic `phyton` para `python` no About.
- Deploy gratuito da API + tela, com demo pública e limite de uso.
- README com exemplos reais de revisão e capturas da tela.

## Fase 5 — Escala

- Mais linguagens nas regras (TypeScript, Java, Go) e regras por AST
  também no diff, usando o conteúdo completo dos arquivos alterados.
- Provedores de IA intercambiáveis atrás da mesma interface.
- Sugestões aplicáveis (patch) para os achados seguros.
