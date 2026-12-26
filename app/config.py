"""Configurações. Mude aqui limites e pontuação."""
import os

from dotenv import load_dotenv

load_dotenv()

MAX_CODE_CHARS = 20_000  # por arquivo
MAX_DIFF_CHARS = 200_000  # diff inteiro de um pull request
MAX_FUNCTION_LINES = 30
AI_TIMEOUT_SECONDS = 60
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.8-flash")
PENALTIES = {"critica": 30, "alta": 20, "media": 10, "baixa": 3}
