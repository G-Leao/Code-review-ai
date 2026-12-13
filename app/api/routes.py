from fastapi import APIRouter

from app.schemas.review import Report, ReviewRequest
from app.services.review import review_code

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/reviews")
def create_review(request: ReviewRequest) -> Report:
    return review_code(request.sources(), request.language.value)
