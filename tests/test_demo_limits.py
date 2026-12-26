"""Limite de uso e modo demo da demo pública (Fase 4).

Tudo por variável de ambiente, lida a cada requisição — os testes
ligam e desligam com monkeypatch, sem reiniciar o app.
"""
import pytest
from fastapi.testclient import TestClient

from app import config, limits
from app.analyzers import ai
from app.main import app

client = TestClient(app)

DIFF = """diff --git a/app/exemplo.py b/app/exemplo.py
--- a/app/exemplo.py
+++ b/app/exemplo.py
@@ -0,0 +1 @@
+x = eval(entrada)
"""


@pytest.fixture(autouse=True)
def clean_state(monkeypatch, tmp_path):
    monkeypatch.setattr(ai, "is_configured", lambda: False)
    monkeypatch.setenv("CODE_REVIEW_HISTORY_DB", str(tmp_path / "h.sqlite3"))
    for name in ("CODE_REVIEW_DEMO_MODE",
                 "CODE_REVIEW_RATE_LIMIT_PER_MINUTE",
                 "CODE_REVIEW_MAX_PAYLOAD_BYTES"):
        monkeypatch.delenv(name, raising=False)
    limits.limiter.reset()
    yield
    limits.limiter.reset()


def review(ip="203.0.113.1"):
    return client.post("/reviews", json={"code": "x = 1"},
                       headers={"X-Forwarded-For": ip})


def test_health_continua_ok_na_demo(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_DEMO_MODE", "true")
    assert client.get("/health").json() == {"status": "ok"}


def test_rate_limit_retorna_429_com_retry_after(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "3")
    for _ in range(3):
        assert review().status_code == 200
    blocked = review()
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    # Outro IP não é afetado pelo limite de quem estourou.
    assert review(ip="203.0.113.2").status_code == 200


def test_health_e_tela_nao_contam_no_rate_limit(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "1")
    assert review().status_code == 200
    for _ in range(5):
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 200
    assert review().status_code == 429


def test_sem_limite_fora_da_demo_e_padrao_na_demo(monkeypatch):
    assert config.rate_limit_per_minute() == 0
    monkeypatch.setenv("CODE_REVIEW_DEMO_MODE", "true")
    assert config.rate_limit_per_minute() == \
        config.DEMO_RATE_LIMIT_PER_MINUTE
    monkeypatch.setenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "7")
    assert config.rate_limit_per_minute() == 7
    monkeypatch.setenv("CODE_REVIEW_RATE_LIMIT_PER_MINUTE", "abc")
    assert config.rate_limit_per_minute() == \
        config.DEMO_RATE_LIMIT_PER_MINUTE


def test_payload_grande_demais_retorna_413(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_MAX_PAYLOAD_BYTES", "100")
    big = client.post("/reviews", json={"code": "x = 1\n" * 100})
    assert big.status_code == 413
    assert review().status_code == 200


def test_demo_desliga_publicacao_em_pr(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_DEMO_MODE", "true")
    response = client.post(
        "/reviews/github-pr/publish",
        json={"url": "https://github.com/G-Leao/Code-review-ai/pull/1",
              "publish": True})
    assert response.status_code == 403
    assert "demo pública" in response.json()["detail"]


def test_demo_nao_grava_nem_compartilha_historico(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_DEMO_MODE", "true")
    body = client.post("/reviews/diff",
                       json={"diff": DIFF, "use_ai": False}).json()
    assert body["history_id"] is None
    assert client.get("/history").json() == {"total": 0, "items": []}
    assert client.get("/history/1").status_code == 404
    assert client.delete("/history/1").status_code == 404


def test_demo_configuracao_por_projeto_e_so_leitura(monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_DEMO_MODE", "true")
    settings = client.get("/projects/meu-projeto/settings").json()
    assert settings["min_severity"] == "baixa"
    response = client.put("/projects/meu-projeto/settings",
                          json={"min_severity": "alta"})
    assert response.status_code == 403


def test_fora_da_demo_historico_continua_salvando():
    body = client.post("/reviews/diff",
                       json={"diff": DIFF, "use_ai": False}).json()
    assert body["history_id"] is not None
    assert client.get("/history").json()["total"] == 1
