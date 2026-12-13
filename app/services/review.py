"""Coordena a revisão: análise estática, IA e nota."""
import ast
import logging

import anthropic

from app.analyzers import ai, static
from app.config import PENALTIES
from app.schemas.review import Certainty, Finding, Report, Severity

logger = logging.getLogger(__name__)


def syntax_finding(error: SyntaxError) -> Finding:
    return Finding(
        title="Erro de sintaxe", category="bug", severity=Severity.CRITICA,
        certainty=Certainty.CONFIRMADO, line=error.lineno,
        explanation=error.msg, consequence="O código não será executado.",
        suggestion="Corrija a sintaxe nessa linha e envie de novo.", example="",
    )


def calculate_score(findings: list[Finding]) -> int:
    # Só a análise estática pesa na nota: mesmo código, mesma nota.
    lost = sum(PENALTIES[f.severity] for f in findings if f.source == "estatica")
    return max(0, 100 - lost)


def sanitize(finding: Finding, total_lines: int) -> Finding:
    """Não confia cegamente na IA."""
    changes: dict = {"source": "ia"}
    if finding.certainty == Certainty.CONFIRMADO:
        changes["certainty"] = Certainty.POSSIVEL
    if finding.line is not None and not 1 <= finding.line <= total_lines:
        changes["line"] = None
    return finding.model_copy(update=changes)


def review_code(code: str) -> Report:
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        findings = [syntax_finding(error)]
        return Report(language="python (com erro de sintaxe) ou não suportada",
                      score=None, ai_status="nao_executada",
                      findings=findings, improved_code=None)

    findings = static.analyze(tree)
    improved_code = None
    ai_status = "nao_configurada"
    if ai.is_configured():
        try:
            result = ai.analyze(code)
            total = len(code.splitlines())
            findings += [sanitize(f, total) for f in result.findings]
            improved_code = result.improved_code
            ai_status = "concluida"
        except (anthropic.AnthropicError, ValueError) as error:
            logger.warning("Falha na IA: %s", type(error).__name__)
            ai_status = "falhou"

    order = list(Severity)
    findings.sort(key=lambda f: order.index(f.severity))
    return Report(language="python", score=calculate_score(findings),
                  ai_status=ai_status, findings=findings,
                  improved_code=improved_code)
