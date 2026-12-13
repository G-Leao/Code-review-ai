import pytest
from fastapi.testclient import TestClient

from app.analyzers import ai
from app.main import app
from app.schemas.review import AIResult, Finding

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)


def review(code):
    return client.post("/reviews", json={"code": code})


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_clean_code():
    assert review("x = 1").json()["score"] == 100


def test_mutable_default():
    body = review("def f(a=[]):\n    return a").json()
    assert body["score"] == 90
    assert body["findings"][0]["line"] == 1


def test_syntax_error():
    assert review("def (").json()["findings"][0]["severity"] == "critica"


@pytest.mark.parametrize("code", ["   ", "x" * 20_001])
def test_invalid_input(code):
    assert review(code).status_code == 422


def test_ai_is_sanitized(monkeypatch):
    fake = Finding(title="t", category="bug", severity="alta",
                   certainty="confirmado", line=99, explanation="e",
                   consequence="c", suggestion="s", example="")
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai, "analyze",
        lambda files: AIResult(findings=[fake], improved_code="x = 1"))
    finding = review("x = 1").json()["findings"][0]
    assert (finding["source"], finding["certainty"], finding["line"]) == ("ia", "possivel", None)


def test_ai_failure_keeps_static_report(monkeypatch):
    def broken(code):
        raise ValueError

    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "analyze", broken)
    assert review("eval('1')").json()["ai_status"] == "falhou"
