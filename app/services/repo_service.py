"""Revisão de repositório inteiro: zip enviado ou URL do GitHub.

Regras locais sempre; IA opcional por cima, recebendo só contexto
redigido e limitado, com os achados dela validados contra arquivo e
linha reais. Nada do projeto analisado é executado nem gravado em
disco: o zip vive em memória durante a revisão.
"""
import logging

from app import repo_review
from app.analyzers import ai
from app.diff_review import sanitize_ai_findings
from app.github_repo import fetch_repository_zip, parse_repository_ref

logger = logging.getLogger(__name__)


def review_repository_zip(data: bytes, use_ai: bool = True,
                          project: str = "padrao",
                          settings: dict | None = None,
                          source: str = "zip",
                          reference: str = "") -> dict:
    repo = repo_review.extract_zip(data)
    summary = repo_review.project_summary(repo)
    extra, status, ai_summary = [], "nao_configurada", None
    if use_ai and ai.is_configured():
        try:
            result = ai.analyze_repository(
                repo_review.ai_context(repo, summary))
            raw = [finding.model_dump() for finding in result.findings]
            extra = sanitize_ai_findings(
                raw, repo_review._to_file_diffs(repo))
            ai_summary, status = result.improved_code, "concluida"
        except Exception as error:  # noqa: BLE001 - falha externa mantém o relatório
            code = getattr(error, "code", None) or getattr(
                error, "status_code", None)
            logger.warning("Falha na IA: %s %s %s",
                           type(error).__name__, code, error)
            status = "limite" if code == 429 else "falhou"
    return repo_review.analyze_repository(
        repo, extra_findings=extra, ai_status=status,
        ai_summary=ai_summary, project=project, settings=settings,
        source=source, reference=reference)


def review_github_repository(reference, ref: str = "",
                             use_ai: bool = True,
                             project: str = "padrao",
                             settings: dict | None = None,
                             fetcher=None) -> dict:
    parsed = parse_repository_ref(reference, ref=ref)
    data = (fetcher(parsed) if fetcher
            else fetch_repository_zip(parsed))
    report = review_repository_zip(
        data, use_ai=use_ai, project=project, settings=settings,
        source="github", reference=parsed.url)
    report["repository"] = parsed.to_dict()
    return report
