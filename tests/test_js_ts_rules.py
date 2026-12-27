"""Fase 6: regras por AST mais profundas de JavaScript e TypeScript."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.analyzers import ai, js_rules
from app.diff_review import analyze_diff, rule_catalog
from app.main import app
from app.services.repo_service import review_repository_zip

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    monkeypatch.setattr(ai, "is_configured", lambda: False)


def titles(code, language="javascript"):
    return [finding.title for finding in js_rules.analyze(code, language)]


@pytest.mark.parametrize("code, expected", [
    ("setTimeout('salvar()', 100);", "Timer executando texto como código"),
    ("const f = new Function('return 1');", "Execução dinâmica de código"),
    ("document.write(nome);", "HTML injetado sem sanitização"),
    ("el.insertAdjacentHTML('beforeend', nome);",
     "HTML injetado sem sanitização"),
    ("el.outerHTML = nome;", "HTML injetado sem sanitização"),
    ("localStorage.setItem('authToken', token);",
     "Segredo guardado no navegador"),
    ("const n = parseInt(valor);", "parseInt sem base"),
    ("if (total = 1) {}", "Atribuição dentro da condição"),
    ("dados.__proto__ = outro;", "Atribuição em __proto__"),
    ("fetch('/api').then((r) => r.json());",
     "Promise sem tratamento de erro"),
    ("itens.forEach(async (item) => { await salvar(item); });",
     "forEach com função assíncrona"),
    ("async function f(itens) { for (const i of itens) { await salvar(i); } }",
     "await dentro de laço"),
    ("debugger;", "Depuração esquecida no código"),
])
def test_javascript_ast_rules(code, expected):
    assert expected in titles(code)


@pytest.mark.parametrize("code, absent", [
    ("setTimeout(() => salvar(), 100);",
     "Timer executando texto como código"),
    ("el.innerHTML = '<b>fixo</b>';", "HTML injetado sem sanitização"),
    ("localStorage.setItem('tema', 'escuro');",
     "Segredo guardado no navegador"),
    ("const n = parseInt(valor, 10);", "parseInt sem base"),
    ("fetch('/api').then((r) => r.json()).catch(() => {});",
     "Promise sem tratamento de erro"),
    ("const p = fetch('/api').then((r) => r.json());",
     "Promise sem tratamento de erro"),
    ("async function f(itens) { await Promise.all(itens.map(salvar)); }",
     "await dentro de laço"),
    ("for (const i of itens) { itens.map(async () => { await salvar(i); }); }",
     "await dentro de laço"),
    ("if (total === 1) {}", "Atribuição dentro da condição"),
])
def test_javascript_ast_rules_do_not_fire_on_safe_code(code, absent):
    assert absent not in titles(code)


@pytest.mark.parametrize("code, expected", [
    ("const dados: any = resposta;", "Tipo any explícito"),
    ("const dados = resposta as any;", "Conversão para any"),
    ("const nome = valor as unknown as string;",
     "Conversão dupla de tipo"),
    ("const nome = usuario!.nome;", "Asserção de não nulo"),
    ("// @ts-ignore\nconst total = somar();",
     "Erro do TypeScript suprimido"),
    ("// @ts-nocheck\nconst total = somar();",
     "Erro do TypeScript suprimido"),
    ("export const Link = () => <a target=\"_blank\" href=\"/x\">oi</a>;",
     "Link _blank sem rel seguro"),
    (("export const Caixa = () => "
      "<div dangerouslySetInnerHTML={{ __html: nome }} />;"),
     "HTML injetado sem sanitização"),
])
def test_typescript_ast_rules(code, expected):
    assert expected in titles(code, "typescript")


def test_typescript_safe_code_and_jsx_with_types():
    code = (
        "interface Usuario { nome: string }\n"
        "export const Link = ({ usuario }: { usuario: Usuario }) => (\n"
        "  <a target=\"_blank\" rel=\"noopener noreferrer\" href=\"/x\">"
        "{usuario.nome}</a>\n"
        ");\n")
    assert titles(code, "typescript") == []


def test_as_any_is_one_finding_not_two():
    found = titles("const dados = resposta as any;", "typescript")
    assert found == ["Conversão para any"]


def test_typescript_language_through_api():
    response = client.post("/reviews", json={
        "language": "typescript",
        "code": "const dados: any = resposta;\n"})
    assert response.status_code == 200
    report = response.json()
    assert report["language"] == "typescript"
    assert "Tipo any explícito" in [
        finding["title"] for finding in report["findings"]]
    assert all(finding["file"] == "typescript"
               for finding in report["findings"])


def test_diff_js_ts_line_rules_are_scoped_by_extension():
    diff = (
        "diff --git a/src/app.ts b/src/app.ts\n"
        "--- a/src/app.ts\n+++ b/src/app.ts\n"
        "@@ -0,0 +1,3 @@\n"
        "+// @ts-ignore\n"
        "+const dados: any = resposta;\n"
        "+setTimeout('salvar()', 100);\n"
        "diff --git a/notas.py b/notas.py\n"
        "--- a/notas.py\n+++ b/notas.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+# @ts-ignore e const dados: any = resposta\n"
        "+texto = \"setTimeout('salvar()', 100)\"\n")
    report = analyze_diff(diff)
    by_file = {}
    for finding in report["findings"]:
        by_file.setdefault(finding["file"], []).append(finding["title"])
    assert "Erro do TypeScript suprimido" in by_file["src/app.ts"]
    assert "Tipo any explícito" in by_file["src/app.ts"]
    assert "Timer executando texto como código" in by_file["src/app.ts"]
    assert "Erro do TypeScript suprimido" not in by_file.get("notas.py", [])
    assert "Tipo any explícito" not in by_file.get("notas.py", [])


def test_rule_catalog_includes_js_ts_rules():
    catalog_titles = {rule["title"] for rule in rule_catalog()}
    assert "Timer executando texto como código" in catalog_titles
    assert "Tipo any explícito" in catalog_titles
    assert "Promise sem tratamento de erro" in catalog_titles
    assert "await dentro de laço" in catalog_titles


def test_repository_review_runs_ast_rules_without_duplicates():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.md", "# Projeto\n")
        archive.writestr(
            "src/app.tsx",
            "var total = 0;\n"
            "eval(codigo);\n"
            "const dados: any = resposta;\n"
            "fetch('/api').then((r) => r.json());\n")
        archive.writestr("src/app.test.tsx", "test('ok', () => {});\n")
    report = review_repository_zip(buffer.getvalue(), use_ai=False)
    found = [finding["title"] for finding in report["findings"]
             if finding["file"] == "src/app.tsx"]
    assert "Uso de var" in found
    assert "Tipo any explícito" in found
    assert "Promise sem tratamento de erro" in found
    # eval aparece na regra por linha e na AST com o mesmo título:
    # o relatório conta uma vez só.
    assert found.count("Execução dinâmica de código") == 1
    assert found.count("Tipo any explícito") == 1
