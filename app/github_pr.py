"""Integração com pull requests do GitHub (Fase 2).

Busca o diff de um PR pela API do GitHub, roda o motor de revisão da
Fase 1 (`app.diff_review`) sobre ele e monta os comentários inline no
formato de review do GitHub. Publicar é sempre um passo explícito:
`review_pull_request` só posta se `publish=True` for passado; o padrão
é dry-run (nada é enviado).

O token vem só de variável de ambiente (`GITHUB_TOKEN` ou `GH_TOKEN`),
nunca de argumento, arquivo versionado ou chat. Sem token, PRs públicos
funcionam (com o rate limit menor do acesso anônimo); PR privado sem
token/acesso retorna erro claro. Só biblioteca padrão: nenhuma
dependência nova.
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass

from app.diff_review import SEVERITIES, SEVERITY_LABEL, analyze_diff, build_report

DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_MAX_DIFF_BYTES = 1_000_000
DEFAULT_MAX_COMMENTS = 30
MAX_COMMENTS_LIMIT = 100

VERDICT_TO_EVENT = {
    "approve": "APPROVE",
    "comment": "COMMENT",
    "request_changes": "REQUEST_CHANGES",
}

_OWNER_REPO = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_URL_RE = re.compile(
    rf"^https?://(?:www\.)?github\.com/({_OWNER_REPO})/({_OWNER_REPO})"
    r"/pull/(\d+)(?:[/?#].*)?$")
_SHORT_RE = re.compile(rf"^({_OWNER_REPO})/({_OWNER_REPO})(?:#|/pull/|/)(\d+)$")


class GitHubError(Exception):
    """Erro tratável da integração; `status_code` é o HTTP sugerido na API."""

    status_code = 502


class InvalidPullRequestRef(GitHubError, ValueError):
    status_code = 422


class PullRequestNotFound(GitHubError):
    status_code = 404


class GitHubAccessError(GitHubError):
    status_code = 403


class GitHubRateLimitError(GitHubError):
    status_code = 429


class DiffTooLargeError(GitHubError):
    status_code = 413


@dataclass(frozen=True)
class PullRequestRef:
    owner: str
    repo: str
    number: int

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}/pull/{self.number}"

    def to_dict(self) -> dict:
        return {**asdict(self), "url": self.url}


def parse_pull_request_ref(value) -> PullRequestRef:
    """Aceita URL do PR, `owner/repo#123`, `owner/repo/123` ou um dict
    com owner/repo/number. Qualquer outra coisa é erro claro."""
    if isinstance(value, PullRequestRef):
        return value
    if isinstance(value, dict):
        try:
            owner, repo = str(value["owner"]), str(value["repo"])
            number = int(value["number"])
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidPullRequestRef(
                "Informe owner, repo e number do pull request.") from error
        return _validate(owner, repo, number)
    text = str(value or "").strip()
    match = _URL_RE.match(text) or _SHORT_RE.match(text)
    if not match:
        raise InvalidPullRequestRef(
            "Referência de PR inválida. Use a URL do pull request "
            "(https://github.com/owner/repo/pull/123) ou owner/repo#123.")
    return _validate(match.group(1), match.group(2), int(match.group(3)))


def _validate(owner: str, repo: str, number: int) -> PullRequestRef:
    repo = repo.removesuffix(".git")
    if (not re.fullmatch(_OWNER_REPO, owner)
            or not re.fullmatch(_OWNER_REPO, repo)
            or owner in {".", ".."} or repo in {".", ".."} or number <= 0):
        raise InvalidPullRequestRef(
            "Referência de PR inválida: owner/repo ou número fora do padrão.")
    return PullRequestRef(owner=owner, repo=repo, number=number)


class GitHubClient:
    """Cliente mínimo da API do GitHub, com transporte injetável p/ testes.

    `opener(request, timeout=...)` deve devolver um objeto com
    `read()`, `headers` e `status`, como `urllib.request.urlopen`.
    """

    def __init__(self, token: str | None = None, opener=None,
                 api_base: str = DEFAULT_API_BASE, timeout: float = 30,
                 max_diff_bytes: int = DEFAULT_MAX_DIFF_BYTES):
        self.token = token or None
        self.opener = opener or urllib.request.urlopen
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self.max_diff_bytes = max_diff_bytes

    @classmethod
    def from_env(cls, **kwargs) -> "GitHubClient":
        try:  # .env local, se python-dotenv estiver instalado
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
        api_base = os.getenv("GITHUB_API_URL", DEFAULT_API_BASE)
        raw_limit = os.getenv("GITHUB_PR_MAX_DIFF_BYTES", "")
        if raw_limit.isdigit() and int(raw_limit) > 0:
            kwargs.setdefault("max_diff_bytes", int(raw_limit))
        return cls(token=token, api_base=api_base, **kwargs)

    # -- HTTP ---------------------------------------------------------
    def _request(self, method: str, path: str, accept: str,
                 payload: dict | None = None) -> tuple[bytes, dict]:
        headers = {
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "code-review-ai",
        }
        data = None
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            f"{self.api_base}{path}", data=data, headers=headers,
            method=method)
        try:
            with self.opener(request, timeout=self.timeout) as response:
                return response.read(), dict(response.headers or {})
        except urllib.error.HTTPError as error:
            raise self._map_http_error(error) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise GitHubError(
                f"Falha de rede ao falar com o GitHub: {error}") from error

    def _map_http_error(self, error: urllib.error.HTTPError) -> GitHubError:
        headers = error.headers or {}
        detail = ""
        try:
            body = json.loads(error.read().decode("utf-8", "replace"))
            detail = str(body.get("message", ""))
        except (ValueError, AttributeError, OSError):
            # corpo de erro nem sempre é JSON
            detail = ""
        remaining = str(headers.get("X-RateLimit-Remaining", ""))
        if error.code == 429 or (error.code == 403 and remaining == "0"):
            reset = headers.get("X-RateLimit-Reset", "")
            hint = f" Tente de novo após o reset (epoch {reset})." if reset else ""
            token_hint = ("" if self.token else
                          " Sem token o limite é bem menor: defina "
                          "GITHUB_TOKEN no ambiente.")
            return GitHubRateLimitError(
                f"Rate limit do GitHub atingido.{hint}{token_hint}")
        if error.code == 404:
            if self.token:
                return PullRequestNotFound(
                    "Pull request não encontrado (ou o token não tem acesso "
                    "a este repositório). Confira owner/repo/número.")
            return PullRequestNotFound(
                "Pull request não encontrado. Se o repositório é privado, "
                "defina GITHUB_TOKEN no ambiente com acesso a ele.")
        if error.code in (401, 403):
            if self.token:
                return GitHubAccessError(
                    "GitHub recusou o acesso: token inválido, expirado ou "
                    "sem permissão para este repositório/PR."
                    + (f" Detalhe: {detail}" if detail else ""))
            return GitHubAccessError(
                "GitHub recusou o acesso sem token. Para PR privado (e "
                "para publicar a review), defina GITHUB_TOKEN no ambiente.")
        if error.code == 406:
            return DiffTooLargeError(
                "O GitHub não entregou o diff (provavelmente grande demais "
                "para a API). Divida o PR ou revise o diff localmente com "
                "`git diff | python -m app.cli review`.")
        if error.code == 422:
            return GitHubError(
                "GitHub rejeitou a requisição (422)"
                + (f": {detail}" if detail else "")
                + ". Causas comuns: aprovar o próprio PR, linha fora do "
                  "diff ou PR fechado/mergeado.")
        return GitHubError(
            f"GitHub respondeu HTTP {error.code}"
            + (f": {detail}" if detail else "") + ".")

    # -- Operações ----------------------------------------------------
    def fetch_diff(self, ref: PullRequestRef) -> str:
        path = (f"/repos/{urllib.parse.quote(ref.owner)}/"
                f"{urllib.parse.quote(ref.repo)}/pulls/{ref.number}")
        raw, headers = self._request(
            "GET", path, accept="application/vnd.github.diff")
        declared = headers.get("Content-Length", "")
        if declared.isdigit() and int(declared) > self.max_diff_bytes:
            raise DiffTooLargeError(self._too_large_message())
        if len(raw) > self.max_diff_bytes:
            raise DiffTooLargeError(self._too_large_message())
        return raw.decode("utf-8", "replace")

    def _too_large_message(self) -> str:
        return (f"Diff do PR acima do limite de {self.max_diff_bytes} bytes; "
                "nada foi revisado pela metade. Aumente "
                "GITHUB_PR_MAX_DIFF_BYTES ou divida o PR.")

    def publish_review(self, ref: PullRequestRef, event: str, body: str,
                       comments: list[dict]) -> dict:
        if not self.token:
            raise GitHubAccessError(
                "Publicar a review exige token: defina GITHUB_TOKEN no "
                "ambiente (permissão de escrita em pull requests). "
                "Sem publicar, o modo dry-run continua funcionando.")
        path = (f"/repos/{urllib.parse.quote(ref.owner)}/"
                f"{urllib.parse.quote(ref.repo)}/pulls/{ref.number}/reviews")
        raw, _ = self._request(
            "POST", path, accept="application/vnd.github+json",
            payload={"event": event, "body": body, "comments": comments})
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            data = {}
        return {"id": data.get("id"), "html_url": data.get("html_url"),
                "state": data.get("state")}


def build_inline_comments(findings: list[dict],
                          max_comments: int = DEFAULT_MAX_COMMENTS) -> dict:
    """Achados -> comentários inline do GitHub (path + line + side RIGHT).

    Só entra achado com arquivo e linha (linha adicionada, garantia do
    motor da Fase 1). Deduplica por arquivo/linha/título, ordena por
    severidade e corta no limite — o excedente e os achados sem linha
    são contados para aparecer no comentário-resumo, nunca somem.
    """
    if not 1 <= max_comments <= MAX_COMMENTS_LIMIT:
        raise InvalidPullRequestRef(
            f"max_comments deve ficar entre 1 e {MAX_COMMENTS_LIMIT}.")
    seen: set[tuple] = set()
    inline, summary_only = [], []
    ordered = sorted(
        findings,
        key=lambda f: (SEVERITIES.index(f["severity"])
                       if f.get("severity") in SEVERITIES else len(SEVERITIES),
                       f.get("file", ""), f.get("line") or 0))
    for finding in ordered:
        key = (finding.get("file"), finding.get("line"),
               re.sub(r"\W+", "", str(finding.get("title", "")).lower()))
        if key in seen:
            continue
        seen.add(key)
        if not finding.get("file") or not finding.get("line"):
            summary_only.append(finding)
            continue
        inline.append({
            "path": finding["file"],
            "line": int(finding["line"]),
            "side": "RIGHT",
            "body": _comment_body(finding),
        })
    omitted = max(0, len(inline) - max_comments)
    return {"comments": inline[:max_comments], "omitted": omitted,
            "summary_only": summary_only}


def _comment_body(finding: dict) -> str:
    severity = SEVERITY_LABEL.get(finding.get("severity"),
                                  str(finding.get("severity", "")))
    lines = [f"**[{severity}] {finding.get('title', 'Achado')}**", ""]
    if finding.get("explanation"):
        lines += [str(finding["explanation"]), ""]
    if finding.get("consequence"):
        lines += [f"**Consequência:** {finding['consequence']}", ""]
    if finding.get("suggestion"):
        lines += [f"**Sugestão:** {finding['suggestion']}"]
    if finding.get("example"):
        lines += ["", "Exemplo:", "", "```", str(finding["example"]), "```"]
    return "\n".join(lines).strip()


def build_review_body(report: dict, inline: dict) -> str:
    counts = report["counts"]
    lines = [
        "## Revisão de código",
        "",
        (f"**Nota:** {report['score']}/100 · **Bloqueios:** "
         f"{report['blockers']} · Achados: {counts['critica']} críticos, "
         f"{counts['alta']} altos, {counts['media']} médios, "
         f"{counts['baixa']} baixos em {len(report['files'])} arquivo(s)."),
    ]
    if report.get("ai_summary"):
        lines += ["", "### Resumo da IA", "", str(report["ai_summary"])]
    if not report["findings"]:
        lines += ["", "Nenhum problema encontrado nas linhas adicionadas."]
    if inline["summary_only"]:
        lines += ["", "### Achados sem linha específica", ""]
        for finding in inline["summary_only"]:
            severity = SEVERITY_LABEL.get(finding.get("severity"), "")
            lines.append(
                f"- **[{severity}] {finding.get('title', 'Achado')}** "
                f"(`{finding.get('file', '')}`): "
                f"{finding.get('suggestion', '')}")
    if inline["omitted"]:
        lines += ["", (f"_{inline['omitted']} comentário(s) inline "
                       "omitido(s) pelo limite configurado; os mais graves "
                       "foram priorizados._")]
    lines += ["", "---", "Gerado pelo Code Review AI."]
    return "\n".join(lines) + "\n"


def review_pull_request(reference, client: GitHubClient | None = None,
                        publish: bool = False,
                        max_comments: int = DEFAULT_MAX_COMMENTS,
                        analyzer=None) -> dict:
    """Revisa um PR pela URL/referência. Dry-run por padrão.

    `publish=True` é o único caminho que posta a review no GitHub.
    `analyzer(diff) -> report` permite plugar a IA opcional da Fase 1;
    o padrão é só o motor local.
    """
    ref = parse_pull_request_ref(reference)
    client = client or GitHubClient.from_env()
    diff = client.fetch_diff(ref)
    if diff.strip():
        report = (analyzer or analyze_diff)(diff)
    else:
        report = build_report([], [])
    inline = build_inline_comments(report["findings"], max_comments)
    event = VERDICT_TO_EVENT[report["verdict"]]
    body = build_review_body(report, inline)
    result = {
        "pull_request": ref.to_dict(),
        "dry_run": not publish,
        "published": False,
        "review_event": event,
        "review_body": body,
        "inline_comments": inline["comments"],
        "inline_omitted": inline["omitted"],
        "summary_only_findings": len(inline["summary_only"]),
        "report": report,
        "published_review": None,
    }
    if publish:
        result["published_review"] = client.publish_review(
            ref, event, body, inline["comments"])
        result["published"] = True
    return result
