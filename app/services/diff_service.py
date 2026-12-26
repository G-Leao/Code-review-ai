"""Revisão de diff: regras locais sempre, IA opcional por cima.

A IA recebe o diff com segredos redigidos e os achados dela só entram
se apontarem para uma linha realmente adicionada. Qualquer falha da IA
mantém o relatório local, igual à revisão de código colado.

A configuração do projeto (severidade mínima, categorias e regras
desligadas) filtra os achados no fim, contando os suprimidos.
"""
import logging

from app import diff_review
from app.analyzers import ai

logger = logging.getLogger(__name__)


def review_diff(diff_text: str, use_ai: bool = True,
                project: str = "padrao",
                settings: dict | None = None) -> dict:
    files = diff_review.parse_unified_diff(diff_text)
    if not files:
        raise ValueError("Nenhum arquivo encontrado no diff.")
    findings = diff_review.analyze_files(files)
    status, summary = "nao_configurada", None
    if use_ai and ai.is_configured():
        try:
            result = ai.analyze_diff(diff_review.redact_diff_for_ai(diff_text))
            raw = [finding.model_dump() for finding in result.findings]
            findings += diff_review.sanitize_ai_findings(raw, files)
            summary, status = result.improved_code, "concluida"
        except Exception as error:  # noqa: BLE001 - falha externa mantém o relatório
            code = getattr(error, "code", None) or getattr(error, "status_code", None)
            logger.warning("Falha na IA: %s %s %s", type(error).__name__, code, error)
            status = "limite" if code == 429 else "falhou"
    findings, suppressed = diff_review.filter_findings(findings, settings)
    return diff_review.build_report(
        files, findings, ai_status=status, ai_summary=summary,
        project=project,
        min_severity=(settings or {}).get("min_severity", "baixa"),
        suppressed_findings=suppressed)
