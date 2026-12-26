import io
import json

from app import cli
from app.diff_review import (
    analyze_diff,
    parse_unified_diff,
    redact_diff_for_ai,
    sanitize_ai_findings,
)

DIFF_RISCO = """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -10,3 +10,5 @@ def login(usuario):
     dados = buscar(usuario)
-    return dados
+    token = "ghp_1234567890abcdefghijklmnopqrstuv"
+    resultado = eval(dados["codigo"])
+    return resultado
diff --git a/tests/test_auth.py b/tests/test_auth.py
--- a/tests/test_auth.py
+++ b/tests/test_auth.py
@@ -1,2 +1,3 @@
 def test_login():
+    assert login("ana")
     assert True
"""

DIFF_LIMPO = """diff --git a/app/soma.py b/app/soma.py
--- a/app/soma.py
+++ b/app/soma.py
@@ -1,2 +1,2 @@
 def soma(a, b):
-    return a - b
+    return a + b
diff --git a/tests/test_soma.py b/tests/test_soma.py
--- a/tests/test_soma.py
+++ b/tests/test_soma.py
@@ -1,1 +1,2 @@
+def test_soma():
     assert soma(1, 2) == 3
"""


def test_parser_mapeia_linhas_adicionadas():
    files = parse_unified_diff(DIFF_RISCO)
    assert [f.path for f in files] == ["app/auth.py", "tests/test_auth.py"]
    assert [(line.number, line.content.strip()[:5])
            for line in files[0].added] == [(11, "token"), (12, "resul"),
                                            (13, "retur")]
    assert files[0].removed_count == 1


def test_parser_rename_binario_e_excluido():
    diff = """diff --git a/velho.py b/novo.py
similarity index 90%
rename from velho.py
rename to novo.py
diff --git a/logo.png b/logo.png
Binary files a/logo.png and b/logo.png differ
diff --git a/morto.py b/morto.py
deleted file mode 100644
--- a/morto.py
+++ /dev/null
@@ -1,1 +0,0 @@
-x = 1
"""
    files = parse_unified_diff(diff)
    assert [(f.path, f.status, f.binary) for f in files] == [
        ("novo.py", "renamed", False),
        ("logo.png", "modified", True),
        ("morto.py", "deleted", False),
    ]


def test_segredo_e_eval_bloqueiam_e_sao_redigidos():
    report = analyze_diff(DIFF_RISCO)
    assert report["verdict"] == "request_changes"
    assert report["blockers"] >= 2
    assert report["counts"]["critica"] >= 1
    assert "ghp_1234567890" not in json.dumps(report)
    assert "ghp_1234567890" not in report["markdown"]
    eval_finding = next(f for f in report["findings"]
                        if "Execução dinâmica" in f["title"])
    assert (eval_finding["file"], eval_finding["line"]) == ("app/auth.py", 12)


def test_diff_limpo_aprova():
    report = analyze_diff(DIFF_LIMPO)
    assert report["verdict"] == "approve"
    assert report["score"] == 100
    assert report["findings"] == []


def test_codigo_sem_teste_gera_comentario():
    diff = DIFF_LIMPO.split("diff --git a/tests")[0]
    report = analyze_diff(diff)
    assert report["verdict"] == "comment"
    assert report["findings"][0]["category"] == "testes"


def test_redacao_antes_da_ia():
    assert "ghp_1234567890" not in redact_diff_for_ai(DIFF_RISCO)


def test_ia_so_entra_em_linha_adicionada():
    files = parse_unified_diff(DIFF_RISCO)
    raw = [
        {"title": "ok", "category": "bug", "severity": "alta",
         "certainty": "confirmado", "file": "app/auth.py", "line": 12,
         "explanation": "e", "consequence": "c", "suggestion": "s"},
        {"title": "linha inventada", "category": "bug", "severity": "alta",
         "certainty": "possivel", "file": "app/auth.py", "line": 999,
         "explanation": "e", "consequence": "c", "suggestion": "s"},
        {"title": "arquivo inventado", "category": "bug", "severity": "alta",
         "certainty": "possivel", "file": "nao/existe.py", "line": 1,
         "explanation": "e", "consequence": "c", "suggestion": "s"},
    ]
    clean = sanitize_ai_findings(raw, files)
    assert len(clean) == 1
    assert clean[0].certainty == "possivel"  # IA nunca confirma sozinha
    assert clean[0].source == "ia"


def test_cli_reprova_com_bloqueio(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(DIFF_RISCO))
    assert cli.main(["review", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["verdict"] == "request_changes"


def test_cli_aprova_diff_limpo(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(DIFF_LIMPO))
    assert cli.main(["review"]) == 0
    assert "Aprovado" in capsys.readouterr().out


def test_cli_diff_invalido(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("não é um diff"))
    assert cli.main(["review"]) == 2


def _diff_com_linha(linha):
    return ("diff --git a/app/banco.py b/app/banco.py\n"
            "--- a/app/banco.py\n+++ b/app/banco.py\n"
            f"@@ -0,0 +1 @@\n+{linha}\n")


def test_sql_concatenado_dispara():
    for linha in (
            'cursor.execute("SELECT * FROM pedidos WHERE id = " + pedido_id)',
            'cursor.execute(f"SELECT * FROM pedidos WHERE id = {pedido_id}")',
            'cursor.execute("DELETE FROM pedidos WHERE id = %s" % pedido_id)',
            "db.query(`SELECT * FROM pedidos WHERE id = ${pedido_id}`)"):
        titles = [f["title"] for f in
                  analyze_diff(_diff_com_linha(linha))["findings"]]
        assert "SQL montado com concatenação" in titles, linha


def test_sql_parametrizado_nao_dispara():
    linha = 'cursor.execute("SELECT * FROM pedidos WHERE id = %s", (pedido_id,))'
    titles = [f["title"] for f in
              analyze_diff(_diff_com_linha(linha))["findings"]]
    assert "SQL montado com concatenação" not in titles
