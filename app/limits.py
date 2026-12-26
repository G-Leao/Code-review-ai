"""Limite de uso para a demo pública: rate limit por IP e payload.

Rate limit em memória, janela deslizante de 60 segundos, contando só
requisições de escrita (POST/PUT/DELETE) — abrir a tela e o /health
não contam. É por instância: no plano gratuito roda uma instância só,
e o contador zera quando o serviço dorme ou reinicia. Isso é
suficiente para uma demo; não é uma proteção de produção.

O IP vem do primeiro endereço de X-Forwarded-For quando o cabeçalho
existe (atrás do proxy do Render é ele que traz o IP real do
visitante); sem o cabeçalho, vale o IP da conexão.
"""
import math
import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app import config
from app.repo_review import MAX_ZIP_BYTES

WINDOW_SECONDS = 60.0
WRITE_METHODS = {"POST", "PUT", "DELETE"}


class RateLimiter:
    """Janela deslizante por chave (IP), segura para threads."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int,
              now: float | None = None) -> float | None:
        """Registra a requisição; devolve None se pode passar.

        Se estourou o limite, devolve quantos segundos faltam para
        liberar (para o cabeçalho Retry-After) e não registra.
        """
        moment = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and moment - hits[0] >= WINDOW_SECONDS:
                hits.popleft()
            if len(hits) >= limit:
                return max(1.0, WINDOW_SECONDS - (moment - hits[0]))
            hits.append(moment)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded.strip():
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "desconhecido"


class UsageLimitMiddleware(BaseHTTPMiddleware):
    """Payload grande demais vira 413; escrita demais vira 429."""

    async def dispatch(self, request: Request, call_next):
        if request.method in WRITE_METHODS:
            declared = request.headers.get("content-length", "")
            # Upload de zip tem teto próprio (o do motor de revisão,
            # mais a folga do multipart); o resto segue no payload.
            ceiling = (MAX_ZIP_BYTES + 1_000_000
                       if request.url.path == "/reviews/zip"
                       else config.max_payload_bytes())
            if declared.isdigit() and int(declared) > ceiling:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Requisição grande demais para "
                                       "esta instância."})
            limit = config.rate_limit_per_minute()
            if limit > 0:
                wait = limiter.check(client_ip(request), limit)
                if wait is not None:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Muitas revisões em pouco "
                                           "tempo. Aguarde um pouco e "
                                           "tente de novo."},
                        headers={"Retry-After": str(math.ceil(wait))})
        return await call_next(request)
