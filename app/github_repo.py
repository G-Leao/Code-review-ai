"""Baixar um repositório público do GitHub como zip para revisar.

Só aceita referência do GitHub (URL ou `owner/repo`), então não vira
um buscador de URL qualquer (SSRF): o download sai sempre da API do
GitHub (`/repos/{owner}/{repo}/zipball/{ref}`), com teto de tamanho
durante a leitura. O token, quando existe no ambiente, só aumenta o
rate limit e permite repositório privado ao qual ele já tem acesso —
nunca vem de argumento nem do chat.
"""
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from app.github_pr import (
    DEFAULT_API_BASE,
    GitHubAccessError,
    GitHubError,
    GitHubRateLimitError,
    InvalidPullRequestRef,
    PullRequestNotFound,
)
from app.repo_review import MAX_ZIP_BYTES, ZipTooLargeError

_OWNER_REPO = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
_URL_RE = re.compile(
    rf"^https?://(?:www\.)?github\.com/({_OWNER_REPO})/({_OWNER_REPO})"
    r"(?:\.git)?(?:/tree/([^\s?#]+))?/?(?:[?#].*)?$")
_SHORT_RE = re.compile(rf"^({_OWNER_REPO})/({_OWNER_REPO})(?:\.git)?$")
_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-/]*$")


@dataclass(frozen=True)
class RepositoryRef:
    owner: str
    repo: str
    ref: str = ""

    @property
    def url(self) -> str:
        base = f"https://github.com/{self.owner}/{self.repo}"
        return f"{base}/tree/{self.ref}" if self.ref else base

    def to_dict(self) -> dict:
        return {"owner": self.owner, "repo": self.repo,
                "ref": self.ref or None, "url": self.url}


def parse_repository_ref(value, ref: str = "") -> RepositoryRef:
    """Aceita URL do repositório, `owner/repo` ou dict owner/repo."""
    if isinstance(value, RepositoryRef):
        return value
    found_ref = (ref or "").strip()
    if isinstance(value, dict):
        try:
            owner, repo = str(value["owner"]), str(value["repo"])
        except (KeyError, TypeError) as error:
            raise InvalidPullRequestRef(
                "Informe owner e repo do repositório.") from error
        found_ref = found_ref or str(value.get("ref") or "")
    else:
        text = str(value or "").strip()
        match = _URL_RE.match(text)
        if match:
            owner, repo = match.group(1), match.group(2)
            found_ref = found_ref or (match.group(3) or "")
        elif match := _SHORT_RE.match(text):
            owner, repo = match.group(1), match.group(2)
        else:
            raise InvalidPullRequestRef(
                "Referência de repositório inválida. Use a URL "
                "(https://github.com/owner/repo) ou owner/repo.")
    repo = repo.removesuffix(".git")
    found_ref = urllib.parse.unquote(found_ref).strip("/")
    if (not re.fullmatch(_OWNER_REPO, owner)
            or not re.fullmatch(_OWNER_REPO, repo)
            or owner in {".", ".."} or repo in {".", ".."}
            or (found_ref and (not _REF_RE.match(found_ref)
                               or ".." in found_ref))):
        raise InvalidPullRequestRef(
            "Referência de repositório inválida: owner/repo/ref fora "
            "do padrão.")
    return RepositoryRef(owner=owner, repo=repo, ref=found_ref)


class RepositoryNotFound(PullRequestNotFound):
    pass


def fetch_repository_zip(ref: RepositoryRef, token: str | None = None,
                         opener=None, api_base: str = DEFAULT_API_BASE,
                         timeout: float = 60,
                         max_bytes: int = MAX_ZIP_BYTES) -> bytes:
    """Baixa o zipball com teto de tamanho; nunca segue para fora do
    GitHub além do redirect oficial da API (codeload)."""
    if token is None:
        token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    path = (f"/repos/{urllib.parse.quote(ref.owner)}/"
            f"{urllib.parse.quote(ref.repo)}/zipball")
    if ref.ref:
        path += "/" + urllib.parse.quote(ref.ref, safe="/")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "code-review-ai",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{api_base.rstrip('/')}{path}", headers=headers, method="GET")
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=timeout) as response:
            declared = (response.headers or {}).get("Content-Length", "")
            if str(declared).isdigit() and int(declared) > max_bytes:
                raise ZipTooLargeError(_too_large(max_bytes))
            data = response.read(max_bytes + 1)
    except urllib.error.HTTPError as error:
        raise _map_error(error, bool(token)) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GitHubError(
            f"Falha de rede ao falar com o GitHub: {error}") from error
    if len(data) > max_bytes:
        raise ZipTooLargeError(_too_large(max_bytes))
    return data


def _too_large(max_bytes: int) -> str:
    return (f"O repositório passa de {max_bytes // 1_000_000} MB em zip. "
            "Envie um zip só com o código-fonte ou revise um PR/diff.")


def _map_error(error: urllib.error.HTTPError,
               has_token: bool) -> GitHubError:
    headers = error.headers or {}
    remaining = str(headers.get("X-RateLimit-Remaining", ""))
    if error.code == 429 or (error.code == 403 and remaining == "0"):
        hint = ("" if has_token else
                " Sem token o limite é bem menor: defina GITHUB_TOKEN "
                "no ambiente.")
        return GitHubRateLimitError(
            f"Rate limit do GitHub atingido.{hint}")
    if error.code == 404:
        if has_token:
            return RepositoryNotFound(
                "Repositório ou ref não encontrado (ou o token não tem "
                "acesso a ele). Confira owner/repo e a branch/tag.")
        return RepositoryNotFound(
            "Repositório ou ref não encontrado. Se ele é privado, "
            "defina GITHUB_TOKEN no ambiente com acesso a ele.")
    if error.code in (401, 403):
        return GitHubAccessError(
            "GitHub recusou o acesso ao repositório: token inválido, "
            "expirado ou sem permissão." if has_token else
            "GitHub recusou o acesso sem token. Para repositório "
            "privado, defina GITHUB_TOKEN no ambiente.")
    return GitHubError(f"GitHub respondeu HTTP {error.code}.")
