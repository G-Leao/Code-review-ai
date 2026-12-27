"""Revisão de repositório inteiro a partir de um `.zip` (Fase 5).

O zip é dado não confiável: nada é extraído para o disco e nada do
projeto analisado é executado. A leitura acontece em memória, com
limites duros contra zip slip (caminho escapando da raiz), zip bomb
(descompactado gigante), symlink, arquivo criptografado e volume
absurdo de entradas. Pastas de dependência/build (`node_modules`,
`.git`, `.venv`, `dist`...) e binários ficam fora da análise e são
contados como ignorados no resumo — nunca somem em silêncio.

Cada arquivo de texto vira um `FileDiff` com todas as linhas, então as
mesmas regras da revisão de diff valem aqui, com arquivo e linha
exatos. O relatório sai agrupado por arquivo, com severidade, mais um
resumo do projeto (linguagens, testes, manifestos, README, licença,
CI).
"""
import io
import re
import stat
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.analyzers import js_rules
from app.diff_review import (
    SEVERITIES,
    SEVERITY_LABEL,
    VERDICT_LABEL,
    AddedLine,
    DiffFinding,
    FileDiff,
    analyze_files,
    build_report,
    filter_findings,
    redact,
)

# Limites duros de segurança. O zip comprimido tem teto próprio; o
# descompactado é conferido entrada a entrada durante a leitura, para
# uma bomba não estourar a memória antes de ser recusada.
MAX_ZIP_BYTES = 10_000_000          # zip comprimido (~10 MB)
MAX_UNCOMPRESSED_BYTES = 50_000_000  # soma descompactada (~50 MB)
MAX_ENTRIES = 2_000                 # entradas no zip
MAX_FILE_BYTES = 1_000_000          # arquivo individual analisado
MAX_ANALYZED_FILES = 500            # arquivos de texto analisados
MAX_FINDINGS = 500                  # achados no relatório
MAX_COMPRESSION_RATIO = 100         # descompactado/comprimido por arquivo

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt",
    "dist", "build", "out", "target", "coverage", ".idea", ".vscode",
    "vendor", ".terraform", "tmp", "temp",
}
BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".tiff",
    ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".jar",
    ".war", ".class", ".pyc", ".pyo", ".so", ".dll", ".dylib", ".exe",
    ".bin", ".dat", ".db", ".sqlite", ".sqlite3", ".mp3", ".mp4", ".mov",
    ".avi", ".wav", ".ogg", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".parquet", ".npy", ".npz", ".pkl", ".pickle", ".onnx", ".pt", ".pth",
}
TEXT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".java", ".go",
    ".rb", ".php", ".c", ".h", ".cpp", ".hpp", ".cs", ".rs", ".kt", ".kts",
    ".swift", ".sh", ".bash", ".zsh", ".ps1", ".sql", ".json", ".jsonc",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".md",
    ".markdown", ".txt", ".xml", ".gradle", ".properties", ".tf", ".dockerfile",
}
TEXT_FILENAMES = {
    "dockerfile", "makefile", "readme", "license", "licence", "copying",
    "notice", "authors", "changelog", ".gitignore", ".dockerignore",
    ".env.example", ".editorconfig", "requirements.txt", "gemfile",
    "rakefile", "procfile", "justfile", "vagrantfile",
}
LANGUAGE_BY_EXTENSION = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".vue": "Vue", ".svelte": "Svelte",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "CSS",
    ".java": "Java", ".go": "Go", ".rb": "Ruby", ".php": "PHP",
    ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++", ".cs": "C#",
    ".rs": "Rust", ".kt": "Kotlin", ".kts": "Kotlin", ".swift": "Swift",
    ".sh": "Shell", ".bash": "Shell", ".sql": "SQL",
}
MANIFESTS = {
    "pyproject.toml", "requirements.txt", "setup.py", "pipfile",
    "package.json", "composer.json", "gemfile", "go.mod", "cargo.toml",
    "pom.xml", "build.gradle", "build.gradle.kts", "dockerfile",
    "docker-compose.yml", "docker-compose.yaml", "compose.yml",
    "compose.yaml", "makefile", "tsconfig.json", ".github/workflows",
}
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class ZipReviewError(ValueError):
    """Zip recusado por segurança ou formato; `status_code` é o HTTP."""

    status_code = 422


class ZipTooLargeError(ZipReviewError):
    status_code = 413


@dataclass
class RepoFile:
    path: str
    text: str
    lines: int


@dataclass
class ExtractedRepo:
    files: list[RepoFile] = field(default_factory=list)
    total_entries: int = 0
    skipped: Counter = field(default_factory=Counter)
    uncompressed_bytes: int = 0
    root: str = ""


def _safe_path(raw: str) -> str | None:
    """Normaliza o caminho da entrada ou devolve None se ele escapa.

    Recusa absoluto, letra de drive do Windows, `..` em qualquer
    posição e barra invertida (zip slip clássico em outro sistema).
    """
    name = raw.replace("\\", "/").strip()
    if not name or name.startswith("/") or _DRIVE_RE.match(name):
        return None
    parts = [part for part in PurePosixPath(name).parts
             if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    return "/".join(parts)


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    mode = info.external_attr >> 16
    return bool(mode) and stat.S_ISLNK(mode)


def _looks_binary(raw: bytes) -> bool:
    return b"\x00" in raw[:8192]


def _is_text_path(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    if name in TEXT_FILENAMES or name.startswith(".env"):
        return True
    suffix = PurePosixPath(name).suffix
    return suffix in TEXT_EXTENSIONS


def extract_zip(data: bytes) -> ExtractedRepo:
    """Lê o zip em memória aplicando todos os limites de segurança."""
    if len(data) > MAX_ZIP_BYTES:
        raise ZipTooLargeError(
            f"O zip passa de {MAX_ZIP_BYTES // 1_000_000} MB comprimido. "
            "Remova dependências e arquivos gerados (node_modules, dist) "
            "e tente de novo.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise ZipReviewError(
            "O arquivo enviado não é um zip válido.") from error
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ZipTooLargeError(
            f"O zip tem {len(infos)} entradas; o limite é {MAX_ENTRIES}. "
            "Envie só o código-fonte do projeto.")

    extracted = ExtractedRepo(total_entries=len(infos))
    # Zip do GitHub (zipball) e a maioria dos exports vêm com uma pasta
    # raiz única (owner-repo-sha/): ela sai dos caminhos do relatório.
    roots = {info.filename.replace("\\", "/").split("/", 1)[0]
             for info in infos if info.filename.strip("/")}
    if len(roots) == 1 and all("/" in info.filename.replace("\\", "/")
                               for info in infos if not info.is_dir()):
        extracted.root = roots.pop()

    for info in infos:
        if info.is_dir():
            continue
        path = _safe_path(info.filename)
        if path is None:
            extracted.skipped["caminho_inseguro"] += 1
            continue
        if extracted.root and path.startswith(extracted.root + "/"):
            path = path[len(extracted.root) + 1:]
        if info.flag_bits & 0x1:
            extracted.skipped["criptografado"] += 1
            continue
        if _is_symlink(info):
            extracted.skipped["symlink"] += 1
            continue
        parts = path.split("/")
        if any(part in SKIP_DIRS for part in parts[:-1]):
            extracted.skipped["dependencia_ou_build"] += 1
            continue
        suffix = PurePosixPath(path).suffix.lower()
        if suffix in BINARY_EXTENSIONS:
            extracted.skipped["binario"] += 1
            continue
        if info.file_size > MAX_FILE_BYTES:
            extracted.skipped["arquivo_grande"] += 1
            continue
        if (info.compress_size > 0
                and info.file_size / info.compress_size
                > MAX_COMPRESSION_RATIO
                and info.file_size > 100_000):
            raise ZipTooLargeError(
                "O zip tem taxa de compressão suspeita (possível zip "
                "bomb) e foi recusado.")
        extracted.uncompressed_bytes += info.file_size
        if extracted.uncompressed_bytes > MAX_UNCOMPRESSED_BYTES:
            raise ZipTooLargeError(
                "O conteúdo descompactado passa de "
                f"{MAX_UNCOMPRESSED_BYTES // 1_000_000} MB e foi recusado "
                "(proteção contra zip bomb).")
        if len(extracted.files) >= MAX_ANALYZED_FILES:
            extracted.skipped["limite_de_arquivos"] += 1
            continue
        if not _is_text_path(path):
            extracted.skipped["nao_texto"] += 1
            continue
        try:
            raw = archive.read(info)
        except (RuntimeError, zipfile.BadZipFile) as error:
            raise ZipReviewError(
                f"Não consegui ler '{path}' dentro do zip: {error}"
            ) from error
        if len(raw) != info.file_size or len(raw) > MAX_FILE_BYTES:
            raise ZipTooLargeError(
                "O zip declara um tamanho e entrega outro; recusado.")
        if _looks_binary(raw):
            extracted.skipped["binario"] += 1
            continue
        text = raw.decode("utf-8", "replace")
        extracted.files.append(RepoFile(
            path=path, text=text, lines=len(text.splitlines())))
    if not extracted.files:
        raise ZipReviewError(
            "Nenhum arquivo de código/texto analisável dentro do zip "
            "(dependências, binários e arquivos gerados ficam de fora).")
    extracted.files.sort(key=lambda item: item.path)
    return extracted


def _is_test_path(path: str) -> bool:
    lowered = path.lower()
    name = lowered.rsplit("/", 1)[-1]
    return ("test" in lowered or "spec" in lowered
            or "__tests__" in lowered or name.startswith("test_"))


def project_summary(repo: ExtractedRepo) -> dict:
    languages: Counter = Counter()
    language_lines: Counter = Counter()
    manifests: list[str] = []
    test_files = 0
    total_lines = 0
    paths = [item.path for item in repo.files]
    lowered = [path.lower() for path in paths]
    for item in repo.files:
        total_lines += item.lines
        language = LANGUAGE_BY_EXTENSION.get(
            PurePosixPath(item.path).suffix.lower())
        if language:
            languages[language] += 1
            language_lines[language] += item.lines
        name = item.path.rsplit("/", 1)[-1].lower()
        if name in MANIFESTS or ".github/workflows/" in item.path.lower():
            manifests.append(item.path)
        if _is_test_path(item.path):
            test_files += 1
    return {
        "files_analyzed": len(repo.files),
        "total_entries": repo.total_entries,
        "skipped": dict(sorted(repo.skipped.items())),
        "skipped_total": sum(repo.skipped.values()),
        "total_lines": total_lines,
        "languages": [
            {"language": language, "files": count,
             "lines": language_lines[language]}
            for language, count in languages.most_common()],
        "test_files": test_files,
        "manifests": sorted(set(manifests)),
        "has_readme": any(name.rsplit("/", 1)[-1].startswith("readme")
                          for name in lowered),
        "has_license": any(
            name.rsplit("/", 1)[-1].startswith(("license", "licence",
                                                "copying"))
            for name in lowered),
        "has_ci": any(".github/workflows/" in name for name in lowered),
        "has_tests": test_files > 0,
    }


def _to_file_diffs(repo: ExtractedRepo) -> list[FileDiff]:
    diffs = []
    for item in repo.files:
        diffs.append(FileDiff(
            old_path="", new_path=item.path, status="added",
            added=[AddedLine(number, line) for number, line in
                   enumerate(item.text.splitlines(), start=1)]))
    return diffs


def ai_context(repo: ExtractedRepo, summary: dict,
               max_chars: int = 60_000) -> str:
    """Contexto redigido e limitado para a IA opcional.

    `.env` nunca entra; segredo em qualquer linha sai redigido, igual
    à revisão de diff. Arquivos de código vêm primeiro.
    """
    header = (
        f"Arquivos analisados: {summary['files_analyzed']} · "
        f"Linhas: {summary['total_lines']} · "
        f"Linguagens: {', '.join(item['language'] for item in summary['languages']) or 'não identificadas'} · "
        f"Testes: {summary['test_files']} arquivo(s)\n")
    parts = [header]
    used = len(header)
    ordered = sorted(
        repo.files,
        key=lambda item: (PurePosixPath(item.path).suffix.lower()
                          not in LANGUAGE_BY_EXTENSION, item.path))
    for item in ordered:
        name = item.path.rsplit("/", 1)[-1].lower()
        if name == ".env" or name.startswith(".env."):
            continue
        block = f"\n<arquivo caminho=\"{item.path}\">\n" + "\n".join(
            f"{number}: {redact(line)}"
            for number, line in enumerate(item.text.splitlines(), 1)
        ) + "\n</arquivo>\n"
        if used + len(block) > max_chars:
            parts.append("\n[contexto truncado pelo limite de tamanho]\n")
            break
        parts.append(block)
        used += len(block)
    return "".join(parts)


JS_TS_LANGUAGES = {
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
}


def _ast_findings(repo: ExtractedRepo) -> list[DiffFinding]:
    """Regras por AST de JS/TS no conteúdo completo de cada arquivo.

    Os títulos coincidem com os das regras por linha quando o achado é
    o mesmo, então a deduplicação do relatório não conta duas vezes.
    """
    findings = []
    for item in repo.files:
        language = JS_TS_LANGUAGES.get(
            PurePosixPath(item.path).suffix.lower())
        if not language:
            continue
        lines = item.text.splitlines()
        for found in js_rules.analyze(item.text, language):
            snippet = ""
            if found.line and found.line <= len(lines):
                snippet = redact(lines[found.line - 1].strip())[:200]
            findings.append(DiffFinding(
                title=found.title, category=found.category,
                severity=found.severity, certainty=found.certainty,
                file=item.path, line=found.line,
                explanation=found.explanation,
                consequence=found.consequence,
                suggestion=found.suggestion, example=found.example,
                snippet=snippet))
    return findings


def analyze_repository(repo: ExtractedRepo,
                       extra_findings: list[DiffFinding] | None = None,
                       ai_status: str = "nao_configurada",
                       ai_summary: str | None = None,
                       project: str = "padrao",
                       settings: dict | None = None,
                       source: str = "zip",
                       reference: str = "") -> dict:
    """Relatório do repositório inteiro, agrupado por arquivo."""
    files = _to_file_diffs(repo)
    findings = analyze_files(files) + _ast_findings(repo)
    if extra_findings:
        findings += extra_findings
    findings, suppressed = filter_findings(findings, settings)
    findings.sort(key=lambda f: (SEVERITIES.index(f.severity),
                                 f.file, f.line or 0))
    truncated = max(0, len(findings) - MAX_FINDINGS)
    findings = findings[:MAX_FINDINGS]
    report = build_report(
        files, findings, ai_status=ai_status, ai_summary=ai_summary,
        project=project,
        min_severity=(settings or {}).get("min_severity", "baixa"),
        suppressed_findings=suppressed)
    summary = project_summary(repo)
    by_file: dict[str, dict] = {}
    for item in repo.files:
        by_file[item.path] = {
            "path": item.path, "lines": item.lines,
            "counts": dict.fromkeys(SEVERITIES, 0),
            "findings": 0, "worst_severity": None}
    for finding in report["findings"]:
        entry = by_file.setdefault(finding["file"], {
            "path": finding["file"], "lines": 0,
            "counts": dict.fromkeys(SEVERITIES, 0),
            "findings": 0, "worst_severity": None})
        entry["counts"][finding["severity"]] += 1
        entry["findings"] += 1
        worst = entry["worst_severity"]
        if worst is None or (SEVERITIES.index(finding["severity"])
                             < SEVERITIES.index(worst)):
            entry["worst_severity"] = finding["severity"]
    files_detail = sorted(
        by_file.values(),
        key=lambda entry: (-entry["counts"]["critica"],
                           -entry["counts"]["alta"],
                           -entry["findings"], entry["path"]))
    report.update({
        "source": source,
        "reference": reference,
        "project_summary": summary,
        "files_detail": files_detail,
        "findings_truncated": truncated,
    })
    report["markdown"] = repo_to_markdown(report)
    return report


def repo_to_markdown(report: dict) -> str:
    summary = report["project_summary"]
    counts = report["counts"]
    languages = ", ".join(
        f"{item['language']} ({item['files']} arquivo(s), "
        f"{item['lines']} linhas)" for item in summary["languages"])
    lines = [
        "# Revisão do repositório",
        "",
        (f"**Veredito:** {VERDICT_LABEL[report['verdict']]} · "
         f"**Nota:** {report['score']}/100 · "
         f"**Bloqueios:** {report['blockers']}"),
        "",
        "## Resumo do projeto",
        "",
        (f"- Arquivos analisados: {summary['files_analyzed']} de "
         f"{summary['total_entries']} entradas "
         f"({summary['skipped_total']} ignoradas: dependências, "
         "binários, gerados ou fora dos limites)"),
        f"- Linhas analisadas: {summary['total_lines']}",
        f"- Linguagens: {languages or 'não identificadas'}",
        f"- Arquivos de teste: {summary['test_files']}",
        (f"- README: {'sim' if summary['has_readme'] else 'não'} · "
         f"Licença: {'sim' if summary['has_license'] else 'não'} · "
         f"CI: {'sim' if summary['has_ci'] else 'não'}"),
    ]
    if summary["manifests"]:
        lines.append("- Manifestos/configuração: "
                     + ", ".join(f"`{item}`"
                                 for item in summary["manifests"]))
    if report.get("suppressed_findings"):
        lines += ["", (f"_{report['suppressed_findings']} achado(s) "
                       "suprimido(s) pela configuração do projeto._")]
    if report.get("findings_truncated"):
        lines += ["", (f"_{report['findings_truncated']} achado(s) fora "
                       f"do relatório pelo limite de {MAX_FINDINGS}._")]
    lines += [
        "",
        (f"Achados: {counts['critica']} críticos, {counts['alta']} altos, "
         f"{counts['media']} médios, {counts['baixa']} baixos."),
    ]
    if report.get("ai_summary"):
        lines += ["", "## Resumo da IA", "", report["ai_summary"]]
    if not report["findings"]:
        lines += ["", "Nenhum problema encontrado nos arquivos analisados."]
    current_file = None
    for finding in report["findings"]:
        if finding["file"] != current_file:
            current_file = finding["file"]
            lines += ["", f"## `{current_file}`"]
        location = (f"linha {finding['line']}" if finding["line"]
                    else "arquivo inteiro")
        lines += [
            "",
            f"### [{SEVERITY_LABEL[finding['severity']]}] {finding['title']}",
            "",
            (f"{location} · {finding['category']} · "
             f"{finding['certainty']} · fonte: {finding['source']}"),
            "",
            finding["explanation"],
            "",
            f"**Consequência:** {finding['consequence']}",
            "",
            f"**Sugestão:** {finding['suggestion']}",
        ]
        if finding["snippet"]:
            lines += ["", "```", finding["snippet"], "```"]
        if finding["example"]:
            lines += ["", "Exemplo:", "", "```", finding["example"], "```"]
    lines += ["", "---", "Gerado pelo Code Review AI."]
    return "\n".join(lines) + "\n"
