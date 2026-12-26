from fastapi import APIRouter, HTTPException

from app.github_pr import GitHubError
from app.schemas.review import (
    DiffReport,
    DiffReviewRequest,
    GitHubPrPublishRequest,
    GitHubPrReport,
    GitHubPrReviewRequest,
    Report,
    ReviewRequest,
)
from app.services.diff_service import review_diff
from app.services.github_pr_service import review_github_pr
from app.services.review import review_code

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/reviews")
def create_review(request: ReviewRequest) -> Report:
    return review_code(request.sources(), request.language.value)


@router.post("/reviews/diff")
def create_diff_review(request: DiffReviewRequest) -> DiffReport:
    try:
        return DiffReport(**review_diff(request.diff, use_ai=request.use_ai))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/reviews/github-pr")
def create_github_pr_review(request: GitHubPrReviewRequest) -> GitHubPrReport:
    """Dry-run: revisa o PR e devolve o que seria postado. Não publica."""
    return _github_pr(request, publish=False)


@router.post("/reviews/github-pr/publish")
def publish_github_pr_review(
        request: GitHubPrPublishRequest) -> GitHubPrReport:
    """Publica a review e os comentários inline no PR (exige publish=true
    e GITHUB_TOKEN no ambiente do servidor)."""
    return _github_pr(request, publish=True)


def _github_pr(request: GitHubPrReviewRequest, publish: bool) -> GitHubPrReport:
    try:
        result = review_github_pr(request.reference(), publish=publish,
                                  use_ai=request.use_ai,
                                  max_comments=request.max_comments)
    except GitHubError as error:
        raise HTTPException(status_code=error.status_code,
                            detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return GitHubPrReport(**result)
