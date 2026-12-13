"""Formato dos dados que entram e saem da API."""
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator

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


class AIResult(BaseModel):
    findings: list[Finding]
    improved_code: str


class ReviewRequest(BaseModel):
    code: str = Field(max_length=MAX_CODE_CHARS)

    @field_validator("code")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("O código está vazio.")
        return value


class Report(BaseModel):
    language: str
    score: int | None
    ai_status: str
    findings: list[Finding]
    improved_code: str | None
