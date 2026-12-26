"""Fase 2: integração GitHub/PR, sempre com a API do GitHub mockada.

Nenhum teste faz rede real: o transporte HTTP é injetado no cliente.
"""
import io
import json
import urllib.error
from contextlib import contextmanager

from app import cli
from app.github_pr import (
    DiffTooLargeError,
    GitHubAccessError,
    GitHubClient,
    GitHubRateLimitError,
    InvalidPullRequestRef,
    PullRequestNotFound,
    build_inline_comments,
    parse_pull_request_ref,
    review_pull_request,
)

DIFF_RISCO = """diff --git a/app/auth.py b/app/auth.py
--- a/app/auth.py
+++ b/app/auth.py
@@ -10,2 +10,4 @@ def login(usuario):
     dados = buscar(usuario)
+    resultado = eval(dados["codigo"])
+    return resultado
diff --git a/tests/test_auth.py b/tests/test_auth.py
--- a/tests/test_auth.py
+++ b/tests/test_auth.py
@@ -1,1 +1,2 @@
+def test_login(): assert login("ana")
     assert True
"""

URL = "https://github.com/G-Leao/Code-review-ai/pull/1"


@contextmanager
def raises(error_type):
    try:
        yield
    except error_type:
        return
    raise AssertionError(f"esperava {error_type.__name__}")


class FakeResponse:
    def __init__(self, body: bytes, headers: dict | None = None):
        self._body = body
        self.headers = headers or {}
        self.status = 200

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeGitHub:
    """Opener falso: registra requisições e responde da fila."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def http_error(code, message="erro", headers=None):
    return urllib.error.HTTPError(
        "https://api.github.com/x", code, message, headers or {},
        io.BytesIO(json.dumps({"message": message}).encode()))


def client_with(fake, **kwargs):
    kwargs.setdefault("token", "token-de-teste")
    return GitHubClient(opener=fake, **kwargs)


# -- Parse da referência ------------------------------------------------

def test_parse_url_e_formatos_curtos():
    esperado = ("G-Leao", "Code-review-ai", 1)
    for valor in [URL, URL + "/files", URL + "?diff=split#discussion",
                  "G-Leao/Code-review-ai#1", "G-Leao/Code-review-ai/1",
                  {"owner": "G-Leao", "repo": "Code-review-ai", "number": 1}]:
        ref = parse_pull_request_ref(valor)
        assert (ref.owner, ref.repo, ref.number) == esperado
        assert ref.url == URL


def test_parse_invalido():
    for valor in ["", "https://github.com/G-Leao/Code-review-ai",
                  "https://gitlab.com/a/b/pull/1", "owner/repo#0",
                  "owner/repo#abc", "../repo#1", {"owner": "a"}]:
        with raises(InvalidPullRequestRef):
            parse_pull_request_ref(valor)


# -- Dry-run vs publish ---------------------------------------------------

def test_dry_run_nao_posta_nada():
    fake = FakeGitHub([FakeResponse(DIFF_RISCO.encode())])
    result = review_pull_request(URL, client=client_with(fake))
    assert result["dry_run"] is True and result["published"] is False
    assert result["report"]["verdict"] == "request_changes"
    assert result["review_event"] == "REQUEST_CHANGES"
    assert len(fake.requests) == 1  # só o GET do diff
    request = fake.requests[0]
    assert request.get_method() == "GET"
    assert request.full_url.endswith("/repos/G-Leao/Code-review-ai/pulls/1")
    assert request.headers["Accept"] == "application/vnd.github.diff"
    assert request.headers["Authorization"] == "Bearer token-de-teste"


def test_publish_posta_review_com_inline():
    fake = FakeGitHub([
        FakeResponse(DIFF_RISCO.encode()),
        FakeResponse(json.dumps(
            {"id": 42, "html_url": URL + "#pullrequestreview-42",
             "state": "CHANGES_REQUESTED"}).encode()),
    ])
    result = review_pull_request(URL, client=client_with(fake), publish=True)
    assert result["published"] is True and result["dry_run"] is False
    assert result["published_review"]["id"] == 42
    post = fake.requests[1]
    assert post.get_method() == "POST"
    assert post.full_url.endswith("/pulls/1/reviews")
    payload = json.loads(post.data)
    assert payload["event"] == "REQUEST_CHANGES"
    assert payload["body"]
    inline = {(c["path"], c["line"], c["side"]) for c in payload["comments"]}
    assert ("app/auth.py", 11, "RIGHT") in inline
    eval_comment = next(c for c in payload["comments"]
                        if c["path"] == "app/auth.py")
    assert "Alta" in eval_comment["body"] or "Crítica" in eval_comment["body"]
    assert "Sugestão:" in eval_comment["body"]


def test_sem_token_pr_publico_revisa_mas_nao_publica():
    fake = FakeGitHub([FakeResponse(DIFF_RISCO.encode())])
    result = review_pull_request(URL, client=GitHubClient(opener=fake))
    assert result["published"] is False
    assert "Authorization" not in fake.requests[0].headers

    fake = FakeGitHub([FakeResponse(DIFF_RISCO.encode())])
    with raises(GitHubAccessError):
        review_pull_request(URL, client=GitHubClient(opener=fake),
                            publish=True)
    assert len(fake.requests) == 1  # nem tentou o POST


def test_diff_vazio_aprova_sem_comentarios():
    fake = FakeGitHub([FakeResponse(b"")])
    result = review_pull_request(URL, client=client_with(fake))
    assert result["report"]["verdict"] == "approve"
    assert result["review_event"] == "APPROVE"
    assert result["inline_comments"] == []


# -- Comentários inline: dedupe, limite, sem linha -------------------------

def _finding(file="a.py", line=1, severity="alta", title="Problema"):
    return {"file": file, "line": line, "severity": severity, "title": title,
            "explanation": "e", "consequence": "c", "suggestion": "s",
            "example": ""}


def test_inline_deduplica_limita_e_prioriza_severidade():
    findings = [_finding(line=i, severity="baixa", title=f"Baixo {i}")
                for i in range(1, 6)]
    findings.append(_finding(line=99, severity="critica", title="Grave"))
    findings.append(_finding(line=99, severity="critica", title="Grave"))
    findings.append(_finding(line=None, title="Sem linha"))
    inline = build_inline_comments(findings, max_comments=3)
    assert len(inline["comments"]) == 3
    assert inline["comments"][0]["line"] == 99  # crítica primeiro
    assert inline["omitted"] == 3  # 6 únicos com linha - 3 publicados
    assert [f["title"] for f in inline["summary_only"]] == ["Sem linha"]
    assert all(c["side"] == "RIGHT" for c in inline["comments"])
    with raises(InvalidPullRequestRef):
        build_inline_comments(findings, max_comments=0)


# -- Erros ------------------------------------------------------------------

def test_pr_inexistente_e_privado_sem_token():
    fake = FakeGitHub([http_error(404, "Not Found")])
    with raises(PullRequestNotFound):
        review_pull_request(URL, client=GitHubClient(opener=fake))
    try:
        review_pull_request(
            URL, client=GitHubClient(
                opener=FakeGitHub([http_error(404, "Not Found")])))
    except PullRequestNotFound as error:
        assert "GITHUB_TOKEN" in str(error)
        assert error.status_code == 404


def test_rate_limit():
    headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "123"}
    fake = FakeGitHub([http_error(403, "API rate limit exceeded", headers)])
    with raises(GitHubRateLimitError):
        review_pull_request(URL, client=GitHubClient(opener=fake))
    fake = FakeGitHub([http_error(429, "Too Many Requests")])
    with raises(GitHubRateLimitError):
        review_pull_request(URL, client=client_with(fake))


def test_token_invalido_e_diff_grande():
    fake = FakeGitHub([http_error(401, "Bad credentials")])
    with raises(GitHubAccessError):
        review_pull_request(URL, client=client_with(fake))

    fake = FakeGitHub([FakeResponse(b"x" * 100)])
    with raises(DiffTooLargeError):
        review_pull_request(URL, client=client_with(fake, max_diff_bytes=10))

    fake = FakeGitHub([http_error(406, "diff too large")])
    with raises(DiffTooLargeError):
        review_pull_request(URL, client=client_with(fake))


# -- CLI ----------------------------------------------------------------------

def test_cli_pr_dry_run_e_publish():
    calls = []
    original = cli.review_pull_request

    def fake_review(reference, publish=False, max_comments=30):
        calls.append((reference, publish, max_comments))
        return {"published": publish, "review_event": "COMMENT",
                "inline_comments": [],
                "report": {"markdown": "# Revisão\n",
                           "counts": {"critica": 0, "alta": 0,
                                      "media": 1, "baixa": 0}}}

    cli.review_pull_request = fake_review
    try:
        assert cli.main(["pr", URL]) == 0
        assert calls[-1] == (URL, False, 30)  # dry-run por padrão
        assert cli.main(["pr", "G-Leao/Code-review-ai#1", "--publish",
                         "--max-comments", "5"]) == 0
        assert calls[-1] == ("G-Leao/Code-review-ai#1", True, 5)
    finally:
        cli.review_pull_request = original


def test_cli_pr_erro_retorna_2():
    original = cli.review_pull_request

    def broken(reference, publish=False, max_comments=30):
        raise InvalidPullRequestRef("URL inválida")

    cli.review_pull_request = broken
    try:
        assert cli.main(["pr", "lixo"]) == 2
    finally:
        cli.review_pull_request = original
