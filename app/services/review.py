"""Coordena a revisão: análise estática, IA e notas."""
import ast
import logging

from app.analyzers import ai, css_rules, frontend, html_rules, js_rules, static
from app.config import PENALTIES
from app.schemas.review import Certainty, Finding, Report, Severity

logger = logging.getLogger(__name__)

# Categorias que as regras estáticas realmente verificam
COVERAGE = {
    "python": ["bug", "seguranca", "boas_praticas", "manutencao", "semantica"],
    "html": ["acessibilidade", "estrutura", "semantica", "responsividade"],
    "css": ["estrutura", "manutencao", "especificidade"],
    "javascript": ["bug", "seguranca", "boas_praticas", "desempenho", "manutencao"],
    "typescript": ["bug", "seguranca", "boas_praticas", "desempenho", "manutencao"],
}


def analyze_python(code: str) -> list[Finding]:
    try:
        found = static.analyze(ast.parse(code))
    except SyntaxError as error:
        found = [Finding(
            title="Erro de sintaxe", category="bug", severity=Severity.CRITICA,
            certainty=Certainty.CONFIRMADO, line=error.lineno,
            explanation=error.msg, consequence="O código não será executado.",
            suggestion="Corrija a sintaxe nessa linha.", example="")]
    return [f.model_copy(update={"file": "python"}) for f in found]


ANALYZERS = {"python": analyze_python, "html": html_rules.analyze,
             "css": css_rules.analyze, "javascript": js_rules.analyze,
             "typescript": js_rules.analyze_typescript}


def sanitize(finding: Finding, files: dict[str, str]) -> Finding:
    """Não confia cegamente na IA."""
    file = finding.file if finding.file in files else ""
    if len(files) == 1:
        file = next(iter(files))
    changes = {"source": "ia", "file": file}
    if finding.certainty == Certainty.CONFIRMADO:
        changes["certainty"] = Certainty.POSSIVEL
    total = len(files.get(file, "").splitlines())
    if finding.line is not None and not 1 <= finding.line <= total:
        changes["line"] = None
    return finding.model_copy(update=changes)


def add_snippet(finding: Finding, files: dict[str, str]) -> Finding:
    lines = files.get(finding.file, "").splitlines()
    valid = finding.line and finding.line <= len(lines)
    snippet = lines[finding.line - 1].strip()[:200] if valid else ""
    return finding.model_copy(update={"snippet": snippet})


def review_code(files: dict[str, str], language: str) -> Report:
    files = {k: v for k, v in files.items() if v.strip()}
    findings = [f for key, code in files.items() for f in ANALYZERS[key](code)]
    covered = [c for key in files for c in COVERAGE[key]]
    if language == "frontend":
        findings += frontend.analyze(files)
        if "html" in files:
            covered.append("integracao")
    broken = any(f.severity == Severity.CRITICA for f in findings)
    improved, status = None, "nao_configurada"
    if ai.is_configured():
        try:
            result = ai.analyze(files)
            findings += [sanitize(f, files) for f in result.findings]
            improved, status = result.improved_code, "concluida"
        except Exception as error:  # noqa: BLE001 - falha externa mantém o relatório
            code = getattr(error, "code", None) or getattr(error, "status_code", None)
            logger.warning("Falha na IA: %s %s %s", type(error).__name__, code, error)
            status = "limite" if code == 429 else "falhou"

    local = [f for f in findings if f.source == "estatica"]

    def score(items):
        return max(0, 100 - sum(PENALTIES[f.severity] for f in items))

    categories = dict.fromkeys(f.category for f in findings)
    if not broken:
        categories |= {c: score([f for f in local if f.category == c]) for c in covered}
    order = list(Severity)
    findings = sorted((add_snippet(f, files) for f in findings),
                      key=lambda f: order.index(f.severity))
    return Report(language=language, score=None if broken else score(local),
                  category_scores=categories, ai_status=status,
                  findings=findings, improved_code=improved)
