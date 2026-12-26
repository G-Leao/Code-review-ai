# Deploy da demo pública (Render, plano gratuito)

Eu deixo a demo pronta para subir no plano gratuito do Render: a API e
a tela rodam no mesmo serviço, sem cartão e sem custo. O arquivo
`render.yaml` na raiz já descreve o serviço inteiro (Blueprint), então
o deploy é conectar o repositório e aplicar.

## O que eu configuro na demo

- `CODE_REVIEW_DEMO_MODE=true` — modo demo ligado:
  - publicar review em PR fica desligado (`POST /reviews/github-pr/publish`
    responde 403); revisar PR continua sendo só leitura;
  - o histórico não é gravado nem compartilhado entre visitantes
    (`GET /history` volta vazio) e a configuração por projeto é só
    leitura, sempre no padrão;
  - rate limit padrão de 20 escritas por minuto por IP.
- `CODE_REVIEW_RATE_LIMIT_PER_MINUTE=20` — o limite acima, explícito.
  Estourar o limite responde 429 com `Retry-After`. Abrir a tela e o
  `/health` não contam.
- `CODE_REVIEW_MAX_PAYLOAD_BYTES=1000000` — corpo de requisição maior
  que isso responde 413. Os limites de caracteres do código (20 mil
  por arquivo) e do diff (200 mil) continuam valendo por cima.
- Sem `GEMINI_API_KEY`, a demo roda só com as regras locais — que é o
  comportamento que eu quero mostrar sem gastar cota de IA com
  visitante. Se um dia eu quiser a IA na demo, preencho a chave no
  painel do Render (Environment), nunca no repositório, sabendo que
  cada revisão de visitante consome a minha cota e que o código
  enviado vai para o Gemini.

## Passo a passo que eu sigo

1. Entro no Render com a minha conta do GitHub.
2. Clico em **New +** → **Blueprint** e escolho este repositório
   (`G-Leao/Code-review-ai`), na branch `main`.
3. O Render lê o `render.yaml` e mostra o serviço `code-review-ai`
   no plano **free**, com build `pip install .`, start
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT` e health check
   em `/health`. Confiro e clico em **Apply**.
4. Ele pede o valor de `GEMINI_API_KEY` (marcada como `sync: false`).
   Deixo em branco para a demo rodar só com regras locais.
5. Espero o primeiro deploy terminar e abro a URL `*.onrender.com`
   que o painel mostra: a tela abre em `/`, a documentação da API em
   `/docs` e o health check em `/health` responde `{"status": "ok"}`.
6. Testo como visitante: colo um diff no modo Diff, confiro o
   relatório, e confirmo que o Histórico volta vazio e que publicar
   em PR não é oferecido pela tela (e a API responde 403).
7. Com a URL no ar, eu atualizo o README e o About do repositório com
   o link da demo. Antes disso eu não anuncio URL nenhuma, porque ela
   só existe depois deste deploy.

## Limites honestos do plano gratuito

- **Cold start:** o serviço dorme depois de uns 15 minutos sem
  visitas e a primeira abertura seguinte leva cerca de um minuto.
  Antes de mostrar a demo para alguém, eu abro a URL uma vez para
  acordar o serviço.
- **Disco efêmero:** o que for gravado em arquivo some quando o
  serviço dorme, reinicia ou recebe deploy novo. É outro motivo para
  o histórico ficar desligado na demo: ele é uma função do uso local.
- **Rate limit em memória, por instância:** o contador vive no
  processo e zera quando o serviço reinicia. Para uma demo com uma
  instância só, isso basta; não é proteção de produção.
- **Sem autenticação:** quem tem o link usa a demo dentro dos limites
  acima. Nada de dado pessoal é guardado: sem histórico, sem conta e,
  sem chave do Gemini, sem enviar código para fora.

## Rodar igual à demo na minha máquina

```bash
CODE_REVIEW_DEMO_MODE=true uvicorn app.main:app --port 8000
```

Com isso eu vejo exatamente o comportamento público: rate limit de 20
escritas/min por IP, publicação em PR desligada e histórico vazio.
