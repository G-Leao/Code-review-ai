"""Endpoints de PR do GitHub: dry-run nunca publica; publish é explícito.

A chamada ao GitHub é mockada na borda da rota — sem rede real.
"""
from fastapi.testclient import TestClient

from app.api import routes
from app.github_pr import PullRequestNotFound
from app.main import app

client = TestClient(app)


import pytest


@pytest.fixture(autouse=True)
def history_db(tmp_path, monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_HISTORY_DB", str(tmp_path / "h.sqlite3"))
URL = "https://github.com/G-Leao/Code-review-ai/pull/1"


def fake_result(publish):
    return {
        "pull_request": {"owner": "G-Leao", "repo": "Code-review-ai",
                         "number": 1, "url": URL},
        "dry_run": not publish,
        "published": publish,
        "review_event": "COMMENT",
        "review_body": "resumo",
        "inline_comments": [{"path": "a.py", "line": 2, "side": "RIGHT",
                             "body": "**[Alta] Problema**"}],
        "inline_omitted": 0,
        "summary_only_findings": 0,
        "report": {"verdict": "comment", "score": 90, "blockers": 0,
                   "counts": {"critica": 0, "alta": 0, "media": 1,
                              "baixa": 0},
                   "ai_status": "nao_configurada", "ai_summary": None,
                   "files": [], "findings": [], "markdown": "# Revisão\n"},
        "published_review": ({"id": 42, "html_url": URL, "state": "COMMENTED"}
                             if publish else None),
    }


def test_endpoint_dry_run_nao_publica(monkeypatch):
    calls = []
    monkeypatch.setattr(
        routes, "review_github_pr",
        lambda ref, publish, use_ai, max_comments, **kwargs:
            calls.append(publish) or fake_result(publish))
    response = client.post("/reviews/github-pr", json={"url": URL})
    assert response.status_code == 200
    assert response.json()["dry_run"] is True
    assert response.json()["published"] is False
    assert calls == [False]
    # publish=true no endpoint de dry-run é rejeitado, não ignorado
    response = client.post("/reviews/github-pr",
                           json={"url": URL, "publish": True})
    assert response.status_code == 422
    assert calls == [False]


def test_endpoint_publish_exige_confirmacao(monkeypatch):
    calls = []
    monkeypatch.setattr(
        routes, "review_github_pr",
        lambda ref, publish, use_ai, max_comments, **kwargs:
            calls.append(publish) or fake_result(publish))
    assert client.post("/reviews/github-pr/publish",
                       json={"url": URL}).status_code == 422
    response = client.post(
        "/reviews/github-pr/publish",
        json={"owner": "G-Leao", "repo": "Code-review-ai", "number": 1,
              "publish": True})
    assert response.status_code == 200
    assert response.json()["published"] is True
    assert response.json()["published_review"]["id"] == 42
    assert calls == [True]


def test_referencia_invalida_e_erro_do_github(monkeypatch):
    assert client.post("/reviews/github-pr", json={}).status_code == 422
    assert client.post(
        "/reviews/github-pr",
        json={"url": URL, "owner": "a", "repo": "b",
              "number": 1}).status_code == 422

    def not_found(ref, publish, use_ai, max_comments, **kwargs):
        raise PullRequestNotFound("Pull request não encontrado.")

    monkeypatch.setattr(routes, "review_github_pr", not_found)
    response = client.post("/reviews/github-pr", json={"url": URL})
    assert response.status_code == 404
