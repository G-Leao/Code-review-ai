from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app import config, history
from app.diff_review import rule_catalog
from app.github_pr import GitHubError
from app.schemas.review import (
    DiffReport,
    DiffReviewRequest,
    GitHubPrPublishRequest,
    GitHubPrReport,
    GitHubPrReviewRequest,
    HistoryDetail,
    HistoryPage,
    ProjectSettings,
    ProjectSettingsUpdate,
    Report,
    ReviewRequest,
    RuleInfo,
)
from app.services.diff_service import review_diff
from app.services.github_pr_service import review_github_pr
from app.services.review import review_code

router = APIRouter()

DEMO_PUBLISH_DETAIL = (
    "Publicar review em PR fica desligado na demo pública. "
    "Rode o projeto localmente (ou pela CLI) para publicar.")
DEMO_SETTINGS_DETAIL = (
    "A configuração por projeto é só leitura na demo pública.")


def _demo() -> bool:
    return config.demo_mode()


def _settings(project: str) -> dict:
    """Configuração do projeto; na demo, sempre o padrão."""
    if _demo():
        return {"project": project, **history.DEFAULT_SETTINGS}
    return history.get_settings(project)


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/reviews")
def create_review(request: ReviewRequest) -> Report:
    return review_code(request.sources(), request.language.value)


@router.post("/reviews/diff")
def create_diff_review(request: DiffReviewRequest) -> DiffReport:
    project = request.project.strip() or "padrao"
    settings = _settings(project)
    try:
        result = review_diff(request.diff, use_ai=request.use_ai,
                             project=project, settings=settings)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if request.save_history and not _demo():
        title = request.title.strip() or _diff_title(result)
        result["history_id"] = history.save_review(
            "diff", title, project, result)
    return DiffReport(**result)


def _diff_title(result: dict) -> str:
    files = result.get("files") or []
    if len(files) == 1:
        return f"Diff de {files[0]['path']}"
    return f"Diff com {len(files)} arquivos"


@router.post("/reviews/github-pr")
def create_github_pr_review(request: GitHubPrReviewRequest) -> GitHubPrReport:
    """Dry-run: revisa o PR e devolve o que seria postado. Não publica."""
    return _github_pr(request, publish=False)


@router.post("/reviews/github-pr/publish")
def publish_github_pr_review(
        request: GitHubPrPublishRequest) -> GitHubPrReport:
    """Publica a review e os comentários inline no PR (exige publish=true
    e GITHUB_TOKEN no ambiente do servidor). Na demo pública fica
    desligado: visitante não publica nada em nome do servidor."""
    if _demo():
        raise HTTPException(status_code=403, detail=DEMO_PUBLISH_DETAIL)
    return _github_pr(request, publish=True)


def _github_pr(request: GitHubPrReviewRequest, publish: bool) -> GitHubPrReport:
    project = request.project.strip() or "padrao"
    settings = _settings(project)
    try:
        result = review_github_pr(request.reference(), publish=publish,
                                  use_ai=request.use_ai,
                                  max_comments=request.max_comments,
                                  project=project, settings=settings)
    except GitHubError as error:
        raise HTTPException(status_code=error.status_code,
                            detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if request.save_history and not _demo():
        pull = result["pull_request"]
        title = f"{pull['owner']}/{pull['repo']}#{pull['number']}"
        result["history_id"] = history.save_review(
            "github_pr", title, project, result["report"],
            reference=pull["url"])
        result["report"]["history_id"] = result["history_id"]
    return GitHubPrReport(**result)


@router.get("/rules")
def list_rules() -> list[RuleInfo]:
    """Catálogo de regras configuráveis por projeto."""
    return [RuleInfo(**rule) for rule in rule_catalog()]


@router.get("/projects/{project}/settings")
def get_project_settings(project: str) -> ProjectSettings:
    if _demo():
        # Sem banco compartilhado na demo: todo mundo vê o padrão.
        return ProjectSettings(project=project.strip() or "padrao")
    return ProjectSettings(**history.get_settings(project))


@router.put("/projects/{project}/settings")
def update_project_settings(project: str,
                            request: ProjectSettingsUpdate) -> ProjectSettings:
    if _demo():
        raise HTTPException(status_code=403, detail=DEMO_SETTINGS_DETAIL)
    saved = history.save_settings(project, {
        "min_severity": request.min_severity.value,
        "disabled_categories": request.disabled_categories,
        "disabled_rules": request.disabled_rules,
    })
    return ProjectSettings(**saved)


@router.get("/history")
def list_history(
        q: str = "", project: str = "", verdict: str = "",
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0) -> HistoryPage:
    if _demo():
        # Histórico é local e pessoal; na demo ele não é compartilhado.
        return HistoryPage(total=0, items=[])
    return HistoryPage(**history.list_reviews(
        query=q, project=project, verdict=verdict,
        limit=limit, offset=offset))


@router.get("/history/{review_id}")
def get_history(review_id: int) -> HistoryDetail:
    item = None if _demo() else history.get_review(review_id)
    if item is None:
        raise HTTPException(status_code=404,
                            detail="Revisão não encontrada no histórico.")
    return HistoryDetail(**item)


@router.delete("/history/{review_id}")
def delete_history(review_id: int) -> dict[str, bool]:
    if _demo() or not history.delete_review(review_id):
        raise HTTPException(status_code=404,
                            detail="Revisão não encontrada no histórico.")
    return {"deleted": True}
