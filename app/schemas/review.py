"""Formato dos dados que entram e saem da API."""
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.config import MAX_CODE_CHARS, MAX_DIFF_CHARS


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
    TYPESCRIPT = "typescript"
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


ProjectName = Annotated[str, Field(min_length=1, max_length=80)]


class DiffReviewRequest(BaseModel):
    diff: Annotated[str, Field(min_length=1, max_length=MAX_DIFF_CHARS)]
    use_ai: bool = True
    project: ProjectName = "padrao"
    title: Annotated[str, Field(max_length=160)] = ""
    save_history: bool = True


class DiffFileSummary(BaseModel):
    path: str
    status: str
    binary: bool
    added_lines: int
    removed_lines: int


class DiffReport(BaseModel):
    verdict: Literal["approve", "comment", "request_changes"]
    score: int
    blockers: int
    counts: dict[str, int]
    ai_status: str
    ai_summary: str | None
    files: list[DiffFileSummary]
    findings: list[Finding]
    markdown: str
    project: str = "padrao"
    min_severity: str = "baixa"
    suppressed_findings: int = 0
    history_id: int | None = None


class GitHubPrReviewRequest(BaseModel):
    """PR pela URL ou por owner/repo/number. Nunca publica: para postar
    a review existe o endpoint separado, com confirmação explícita."""

    model_config = {"extra": "forbid"}

    url: str | None = None
    owner: str | None = None
    repo: str | None = None
    number: int | None = None
    use_ai: bool = True
    max_comments: Annotated[int, Field(ge=1, le=100)] = 30
    project: ProjectName = "padrao"
    save_history: bool = True

    @model_validator(mode="after")
    def exactly_one_reference(self):
        by_parts = [self.owner, self.repo, self.number]
        if bool(self.url) == all(part is not None for part in by_parts):
            raise ValueError(
                "Informe a url do PR ou owner, repo e number (só um jeito).")
        if any(part is not None for part in by_parts) and not all(
                part is not None for part in by_parts):
            raise ValueError("owner, repo e number vão juntos.")
        return self

    def reference(self):
        if self.url:
            return self.url
        return {"owner": self.owner, "repo": self.repo,
                "number": self.number}


class GitHubPrPublishRequest(GitHubPrReviewRequest):
    """Publicação é opt-in duplo: endpoint próprio + publish=true."""

    publish: Literal[True]


class PullRequestInfo(BaseModel):
    owner: str
    repo: str
    number: int
    url: str


class InlineComment(BaseModel):
    path: str
    line: int
    side: Literal["RIGHT"] = "RIGHT"
    body: str


class PublishedReview(BaseModel):
    id: int | None = None
    html_url: str | None = None
    state: str | None = None


class GitHubPrReport(BaseModel):
    pull_request: PullRequestInfo
    dry_run: bool
    published: bool
    review_event: Literal["APPROVE", "COMMENT", "REQUEST_CHANGES"]
    review_body: str
    inline_comments: list[InlineComment]
    inline_omitted: int
    summary_only_findings: int
    report: DiffReport
    published_review: PublishedReview | None = None
    history_id: int | None = None


class ProjectSettings(BaseModel):
    project: str
    min_severity: Severity = Severity.BAIXA
    disabled_categories: list[Annotated[str, Field(max_length=40)]] = []
    disabled_rules: list[Annotated[str, Field(max_length=80)]] = []


class ProjectSettingsUpdate(BaseModel):
    min_severity: Severity = Severity.BAIXA
    disabled_categories: list[Annotated[str, Field(max_length=40)]] = []
    disabled_rules: list[Annotated[str, Field(max_length=80)]] = []


class RuleInfo(BaseModel):
    id: str
    title: str
    category: str
    severity: Severity


class HistoryItem(BaseModel):
    id: int
    created_at: str
    kind: str
    project: str
    title: str
    reference: str
    verdict: str
    score: int
    blockers: int
    findings_count: int


class HistoryPage(BaseModel):
    total: int
    items: list[HistoryItem]


class HistoryDetail(HistoryItem):
    report: DiffReport


class RepositorySummary(BaseModel):
    files_analyzed: int
    total_entries: int
    skipped: dict[str, int] = {}
    skipped_total: int = 0
    total_lines: int
    languages: list[dict] = []
    test_files: int = 0
    manifests: list[str] = []
    has_readme: bool = False
    has_license: bool = False
    has_ci: bool = False
    has_tests: bool = False


class RepositoryFileDetail(BaseModel):
    path: str
    lines: int
    counts: dict[str, int]
    findings: int
    worst_severity: Severity | None = None


class RepositoryInfo(BaseModel):
    owner: str
    repo: str
    ref: str | None = None
    url: str


class RepositoryReport(DiffReport):
    """Relatório de repositório inteiro (zip ou GitHub)."""

    source: str = "zip"
    reference: str = ""
    project_summary: RepositorySummary
    files_detail: list[RepositoryFileDetail] = []
    findings_truncated: int = 0
    repository: RepositoryInfo | None = None


class GitHubRepositoryReviewRequest(BaseModel):
    """Repositório público pela URL ou owner/repo. Só leitura."""

    model_config = {"extra": "forbid"}

    url: str | None = None
    owner: str | None = None
    repo: str | None = None
    ref: Annotated[str, Field(max_length=200)] = ""
    use_ai: bool = True
    project: ProjectName = "padrao"
    save_history: bool = True

    @model_validator(mode="after")
    def exactly_one_reference(self):
        by_parts = [self.owner, self.repo]
        if bool(self.url) == all(part is not None for part in by_parts):
            raise ValueError(
                "Informe a url do repositório ou owner e repo "
                "(só um jeito).")
        if any(part is not None for part in by_parts) and not all(
                part is not None for part in by_parts):
            raise ValueError("owner e repo vão juntos.")
        return self

    def reference(self):
        if self.url:
            return self.url
        return {"owner": self.owner, "repo": self.repo}
