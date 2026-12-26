"""Fase 3: histórico local com busca e configuração por projeto."""
import pytest
from fastapi.testclient import TestClient

from app.analyzers import ai
from app.main import app

client = TestClient(app)

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,1 +1,3 @@
 x = 1
+print("debug")  # TODO remover
+valor = eval(entrada)
"""


@pytest.fixture(autouse=True)
def isolated_history(tmp_path, monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_HISTORY_DB",
                       str(tmp_path / "history.sqlite3"))
    monkeypatch.setattr(ai, "is_configured", lambda: False)


def review_diff(**extra):
    return client.post("/reviews/diff",
                       json={"diff": DIFF, "use_ai": False, **extra})


def test_diff_review_entra_no_historico_com_busca():
    response = review_diff(project="meu-projeto", title="feat de teste")
    assert response.status_code == 200
    body = response.json()
    assert body["history_id"] == 1
    assert body["project"] == "meu-projeto"

    page = client.get("/history", params={"q": "eval"}).json()
    assert page["total"] == 1
    assert page["items"][0]["title"] == "feat de teste"
    assert client.get("/history", params={"q": "nada-aqui"}).json()["total"] == 0
    assert client.get(
        "/history", params={"project": "outro"}).json()["total"] == 0
    assert client.get(
        "/history", params={"verdict": "approve"}).json()["total"] == 0

    detail = client.get("/history/1").json()
    assert detail["report"]["history_id"] == 1
    assert detail["report"]["findings"]

    assert client.delete("/history/1").json() == {"deleted": True}
    assert client.get("/history/1").status_code == 404
    assert client.delete("/history/1").status_code == 404


def test_save_history_false_nao_grava():
    body = review_diff(save_history=False).json()
    assert body["history_id"] is None
    assert client.get("/history").json()["total"] == 0


def test_configuracao_do_projeto_filtra_e_conta_suprimidos():
    saved = client.put("/projects/meu-projeto/settings", json={
        "min_severity": "alta",
        "disabled_categories": [],
        "disabled_rules": [],
    }).json()
    assert saved["min_severity"] == "alta"
    assert client.get(
        "/projects/meu-projeto/settings").json()["min_severity"] == "alta"
    # projeto sem configuração nasce com o padrão
    assert client.get(
        "/projects/novo/settings").json()["min_severity"] == "baixa"

    body = review_diff(project="meu-projeto").json()
    severities = {finding["severity"] for finding in body["findings"]}
    assert severities <= {"critica", "alta"}
    assert body["suppressed_findings"] >= 1
    assert "suprimido" in body["markdown"]

    client.put("/projects/meu-projeto/settings", json={
        "min_severity": "baixa",
        "disabled_categories": ["seguranca"],
        "disabled_rules": ["pendencia-marcada-no-codigo"],
    })
    body = review_diff(project="meu-projeto").json()
    titles = [finding["title"] for finding in body["findings"]]
    assert "Execução dinâmica de código" not in titles
    assert "Pendência marcada no código" not in titles


def test_catalogo_de_regras():
    rules = client.get("/rules").json()
    ids = {rule["id"] for rule in rules}
    assert "execucao-dinamica-de-codigo" in ids
    assert "codigo-alterado-sem-teste-correspondente" in ids
    assert all(rule["category"] and rule["severity"] for rule in rules)


def test_tela_tem_diff_pr_e_historico():
    html = client.get("/").text
    for marker in ("Pull request", "Histórico de revisões",
                   "Configurar regras", "/reviews/diff",
                   "/reviews/github-pr", "/history"):
        assert marker in html
