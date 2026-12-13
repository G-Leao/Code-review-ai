"""Formato dos dados que entram e saem da API."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.config import MAX_CODE_CHARS


class Severity(StrEnum):
    CRITICA = "critica"
    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"


class Certainty(StrEnum):
    CONFIRMADO = "confirmado"
    POSSIVEL = "possivel"
    ESTILO = "estilo"


class Finding(BaseModel):
    title: str
    category: str
    severity: Severity
    certainty: Certainty
    line: int | None
    explanation: str
    consequence: str
    suggestion: str
    example: str
    source: str = "estatica"
    file: str = ""
    snippet: str = ""


class AIResult(BaseModel):
    findings: list[Finding]
    improved_code: str


class Language(StrEnum):
    PYTHON = "python"
    HTML = "html"
    CSS = "css"
    JAVASCRIPT = "javascript"
    FRONTEND = "frontend"


Code = Annotated[str, Field(max_length=MAX_CODE_CHARS)]


class ReviewRequest(BaseModel):
    language: Language = Language.PYTHON
    code: Code = ""
    files: dict[Literal["html", "css", "javascript"], Code] = {}

    @model_validator(mode="after")
    def has_code(self):
        if not any(text.strip() for text in self.sources().values()):
            raise ValueError("O código está vazio.")
        return self

    def sources(self) -> dict[str, str]:
        if self.language == Language.FRONTEND:
            return dict(self.files)
        return {self.language.value: self.code}


class Report(BaseModel):
    language: str
    score: int | None
    category_scores: dict[str, int | None] = {}
    ai_status: str
    findings: list[Finding]
    improved_code: str | None
