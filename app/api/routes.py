from fastapi import APIRouter, HTTPException

from app.schemas.review import DiffReport, DiffReviewRequest, Report, ReviewRequest
from app.services.diff_service import review_diff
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
