"""Fase 5: revisão de repositório inteiro por zip e URL do GitHub."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import repo_review
from app.github_repo import (
    fetch_repository_zip,
    parse_repository_ref,
)
from app.main import app
from app.repo_review import ZipReviewError, ZipTooLargeError, extract_zip
from app.services.repo_service import (
    review_github_repository,
    review_repository_zip,
)

client = TestClient(app)


def make_zip(files: dict[str, str | bytes], root: str = "") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(root + name, content)
    return buffer.getvalue()


PROJECT = {
    "README.md": "# Projeto\n",
    "LICENSE": "MIT\n",
    "pyproject.toml": "[project]\nname = 'x'\n",
    "app/main.py": "import os\n\ndef run(cmd):\n    os.system(cmd)\n",
    "app/util.py": "def soma(a, b):\n    return a + b\n",
    "tests/test_util.py": "def test_soma():\n    assert True\n",
    ".env.example": "API_KEY=\n",
    "node_modules/lib/index.js": "eval(x)\n",
    "logo.png": b"\x89PNG\r\n\x1a\n\x00\x00",
    ".github/workflows/ci.yml": "name: CI\n",
}


def test_zip_review_groups_findings_by_file_with_summary():
    report = review_repository_zip(make_zip(PROJECT), use_ai=False)
    assert report["source"] == "zip"
    summary = report["project_summary"]
    assert summary["has_readme"] and summary["has_license"]
    assert summary["has_ci"] and summary["has_tests"]
    assert summary["test_files"] == 1
    assert summary["skipped"]["dependencia_ou_build"] == 1
    assert summary["skipped"]["binario"] == 1
    languages = {item["language"] for item in summary["languages"]}
    assert "Python" in languages
    titles = [finding["title"] for finding in report["findings"]]
    assert "Comando de shell sem isolamento" in titles
    # .env.example é modelo, não segredo; node_modules fica fora.
    assert "Arquivo de ambiente no repositório" not in titles
    assert all("node_modules" not in finding["file"]
               for finding in report["findings"])
    detail = {item["path"]: item for item in report["files_detail"]}
    assert detail["app/main.py"]["counts"]["alta"] == 1
    assert detail["app/main.py"]["worst_severity"] == "alta"
    assert "## Resumo do projeto" in report["markdown"]
    assert "## `app/main.py`" in report["markdown"]


def test_github_zipball_root_folder_is_stripped():
    report = review_repository_zip(
        make_zip(PROJECT, root="dono-projeto-abc123/"), use_ai=False)
    paths = {item["path"] for item in report["files_detail"]}
    assert "app/main.py" in paths
    assert not any(path.startswith("dono-projeto") for path in paths)


def test_zip_slip_and_absolute_paths_are_skipped():
    data = make_zip({
        "../fora.py": "eval(x)\n",
        "/absoluto.py": "eval(x)\n",
        "..\\windows.py": "eval(x)\n",
        "ok.py": "x = 1\n",
    })
    repo = extract_zip(data)
    assert [item.path for item in repo.files] == ["ok.py"]
    assert repo.skipped["caminho_inseguro"] == 3


def test_symlink_is_skipped():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("link.py")
        info.external_attr = 0o120777 << 16
        archive.writestr(info, "/etc/passwd")
        archive.writestr("ok.py", "x = 1\n")
    repo = extract_zip(buffer.getvalue())
    assert [item.path for item in repo.files] == ["ok.py"]
    assert repo.skipped["symlink"] == 1


def test_zip_bomb_ratio_is_refused(monkeypatch):
    monkeypatch.setattr(repo_review, "MAX_COMPRESSION_RATIO", 2)
    data = make_zip({"grande.py": "# " + "a" * 200_000 + "\n"})
    with pytest.raises(ZipTooLargeError):
        extract_zip(data)


def test_too_many_entries_and_invalid_zip_are_refused(monkeypatch):
    monkeypatch.setattr(repo_review, "MAX_ENTRIES", 2)
    with pytest.raises(ZipTooLargeError):
        extract_zip(make_zip({"a.py": "x=1\n", "b.py": "x=2\n",
                              "c.py": "x=3\n"}))
    with pytest.raises(ZipReviewError):
        extract_zip(b"isto nao e um zip")


def test_oversized_zip_is_refused(monkeypatch):
    monkeypatch.setattr(repo_review, "MAX_ZIP_BYTES", 10)
    with pytest.raises(ZipTooLargeError):
        extract_zip(make_zip({"a.py": "x = 1\n"}))


def test_env_file_is_critical_and_secret_never_leaks():
    secret = "ghp_" + "A" * 30
    report = review_repository_zip(make_zip({
        ".env": f"TOKEN={secret}\n",
        "app.py": f"API_KEY = '{secret}'\n",
    }), use_ai=False)
    assert report["counts"]["critica"] >= 2
    assert secret not in report["markdown"]
    assert secret not in str(report["findings"])


def test_ai_context_redacts_and_skips_env():
    repo = extract_zip(make_zip({
        ".env": "TOKEN=segredo-real\n",
        "app.py": "password = 'minha-senha'\n",
    }))
    context = repo_review.ai_context(
        repo, repo_review.project_summary(repo))
    assert "segredo-real" not in context
    assert "minha-senha" not in context
    assert "[REDIGIDO]" in context


def test_parse_repository_ref_accepts_url_short_and_tree():
    ref = parse_repository_ref("https://github.com/dono/projeto")
    assert (ref.owner, ref.repo, ref.ref) == ("dono", "projeto", "")
    ref = parse_repository_ref("dono/projeto.git")
    assert ref.repo == "projeto"
    ref = parse_repository_ref(
        "https://github.com/dono/projeto/tree/feature/login")
    assert ref.ref == "feature/login"
    with pytest.raises(ValueError):
        parse_repository_ref("https://exemplo.com/dono/projeto")
    with pytest.raises(ValueError):
        parse_repository_ref("https://github.com/dono/projeto/pull/3")


class FakeResponse:
    def __init__(self, data: bytes):
        self._data = data
        self.headers = {"Content-Length": str(len(data))}

    def read(self, size=-1):
        return self._data[:size] if size >= 0 else self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_fetch_repository_zip_uses_github_api_and_limits_size():
    seen = {}

    def opener(request, timeout=None):
        seen["url"] = request.full_url
        return FakeResponse(make_zip(PROJECT))

    ref = parse_repository_ref("dono/projeto", ref="main")
    data = fetch_repository_zip(ref, token=None, opener=opener)
    assert seen["url"] == (
        "https://api.github.com/repos/dono/projeto/zipball/main")
    assert extract_zip(data).files

    with pytest.raises(ZipTooLargeError):
        fetch_repository_zip(
            ref, token=None,
            opener=lambda request, timeout=None: FakeResponse(b"x" * 50),
            max_bytes=10)


def test_review_github_repository_with_injected_fetcher():
    report = review_github_repository(
        "https://github.com/dono/projeto", use_ai=False,
        fetcher=lambda ref: make_zip(PROJECT, root="dono-projeto-abc/"))
    assert report["source"] == "github"
    assert report["repository"]["owner"] == "dono"
    assert report["project_summary"]["files_analyzed"] >= 5


def test_zip_endpoint_and_github_repo_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("CODE_REVIEW_HISTORY_DB",
                       str(tmp_path / "history.sqlite3"))
    response = client.post(
        "/reviews/zip",
        files={"file": ("projeto.zip", make_zip(PROJECT),
                        "application/zip")},
        data={"use_ai": "false", "save_history": "true"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["project_summary"]["has_readme"] is True
    assert body["history_id"] is not None
    assert body["files_detail"]

    bad = client.post(
        "/reviews/zip",
        files={"file": ("x.zip", b"nao e zip", "application/zip")},
        data={"use_ai": "false"})
    assert bad.status_code == 422

    invalid = client.post("/reviews/github-repo", json={
        "url": "https://exemplo.com/dono/projeto", "use_ai": False})
    assert invalid.status_code == 422
