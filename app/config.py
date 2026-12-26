"""Configurações. Mude aqui limites e pontuação.

Os limites de uso da demo pública são lidos do ambiente a cada
requisição (funções abaixo), para dar para ajustar no painel do
deploy — ou nos testes — sem reiniciar o processo.
"""
import os

from dotenv import load_dotenv

load_dotenv()

MAX_CODE_CHARS = 20_000  # por arquivo
MAX_DIFF_CHARS = 200_000  # diff inteiro de um pull request
MAX_FUNCTION_LINES = 30
AI_TIMEOUT_SECONDS = 60
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.8-flash")
PENALTIES = {"critica": 30, "alta": 20, "media": 10, "baixa": 3}

# Padrões da demo pública (ver docs/DEPLOY.md).
DEMO_RATE_LIMIT_PER_MINUTE = 20
DEFAULT_MAX_PAYLOAD_BYTES = 1_000_000


def demo_mode() -> bool:
    """CODE_REVIEW_DEMO_MODE=true liga o modo demo público.

    No modo demo: publicar review em PR fica desligado, o histórico
    compartilhado não é gravado nem lido e a configuração por projeto
    é só leitura (padrão). Ver app/api/routes.py.
    """
    return os.getenv("CODE_REVIEW_DEMO_MODE", "").strip().lower() in (
        "1", "true", "yes", "on")


def rate_limit_per_minute() -> int:
    """Requisições de escrita por minuto e por IP (0 = sem limite).

    CODE_REVIEW_RATE_LIMIT_PER_MINUTE manda quando está definida.
    Sem ela, o modo demo usa DEMO_RATE_LIMIT_PER_MINUTE e o uso
    local fica sem limite.
    """
    raw = os.getenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "").strip()
    if raw:
        try:
            return max(0, int(raw))
        except ValueError:
            pass  # valor inválido cai no padrão abaixo
    return DEMO_RATE_LIMIT_PER_MINUTE if demo_mode() else 0


def max_payload_bytes() -> int:
    """Tamanho máximo do corpo da requisição, em bytes.

    CODE_REVIEW_MAX_PAYLOAD_BYTES manda quando está definida e é
    positiva; senão vale DEFAULT_MAX_PAYLOAD_BYTES. Os limites de
    caracteres do código/diff (schemas) continuam valendo por cima.
    """
    raw = os.getenv("CODE_REVIEW_MAX_PAYLOAD_BYTES", "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            value = 0
        if value > 0:
            return value
    return DEFAULT_MAX_PAYLOAD_BYTES
