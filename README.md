# Code Review AI

## Rodar
    python -m venv .venv
    .venv\Scripts\Activate.ps1      # Linux/macOS: source .venv/bin/activate
    python -m pip install -e ".[dev]"
    pytest
    fastapi dev app/main.py

Abra http://127.0.0.1:8000/docs e use POST /reviews.

## IA (opcional, paga por uso)
Copie `.env.example` para `.env` e preencha `ANTHROPIC_API_KEY`.
Com a IA ativa, o código enviado é transmitido à Anthropic.

## Onde mexer
- Limites e penalidades: `app/config.py`
- Regras: `app/analyzers/static.py`
- Prompt e provedor: `app/analyzers/ai.py`
- Nota e fluxo: `app/services/review.py`
- Endpoints: `app/api/routes.py`
- Formato do relatório: `app/schemas/review.py`

Uso local apenas: não há autenticação nem limite de requisições.
