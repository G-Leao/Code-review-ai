"""Configurações. Mude aqui limites e pontuação."""
import os

from dotenv import load_dotenv

load_dotenv()  # lê o arquivo .env, se existir

MAX_CODE_CHARS = 20_000
MAX_FUNCTION_LINES = 30
AI_TIMEOUT_SECONDS = 60
AI_MODEL = os.getenv("AI_MODEL", "claude-sonnet-5-5")

# Pontos descontados por problema
PENALTIES = {"critica": 30, "alta": 20, "media": 10, "baixa": 3}
