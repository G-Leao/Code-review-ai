"""Uso no terminal e em CI:

    git diff | python -m app.cli review
    python -m app.cli review --diff mudancas.patch --format json
    python -m app.cli pr https://github.com/owner/repo/pull/123
    python -m app.cli pr owner/repo#123 --publish   # só posta com a flag
    python -m app.cli zip projeto.zip
    python -m app.cli repo https://github.com/owner/repo

Sem --publish, o comando `pr` é dry-run: busca o diff, revisa e mostra
o que seria postado, sem enviar nada ao GitHub. O token (obrigatório
para PR privado e para publicar) vem de GITHUB_TOKEN no ambiente.

Código de saída 1 quando há achado na severidade de --fail-on ou acima,
para travar o pipeline; 2 para diff inválido.
"""
import argparse
import json
import sys
from pathlib import Path

from app.diff_review import SEVERITIES, analyze_diff
from app.github_pr import DEFAULT_MAX_COMMENTS, GitHubError, review_pull_request
from app.repo_review import ZipReviewError
from app.services.repo_service import (
    review_github_repository,
    review_repository_zip,
)


def _report_options(parser) -> None:
    parser.add_argument("--format", choices=["markdown", "json"],
                        default="markdown")
    parser.add_argument("--fail-on", choices=[*SEVERITIES, "never"],
                        default="alta",
                        help="Severidade mínima que reprova (padrão: alta)")
    parser.add_argument("--output", help="Grava o relatório neste arquivo")
    parser.add_argument("--no-ai", action="store_true",
                        help="Não usa a IA opcional, só as regras locais")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="code-review-ai")
    sub = parser.add_subparsers(dest="command", required=True)
    review = sub.add_parser("review", help="Revisa um diff unificado")
    review.add_argument("--diff", default="-",
                        help="Arquivo .patch/.diff, ou - para stdin (padrão)")
    review.add_argument("--format", choices=["markdown", "json"],
                        default="markdown")
    review.add_argument("--fail-on", choices=[*SEVERITIES, "never"],
                        default="alta",
                        help="Severidade mínima que reprova (padrão: alta)")
    review.add_argument("--output", help="Grava o relatório neste arquivo")

    pr = sub.add_parser("pr", help="Revisa um pull request do GitHub pela URL")
    pr.add_argument("reference",
                    help="URL do PR ou owner/repo#numero")
    pr.add_argument("--publish", action="store_true",
                    help="Publica a review e os comentários inline no PR "
                         "(sem a flag é dry-run: nada é postado)")
    pr.add_argument("--max-comments", type=int, default=DEFAULT_MAX_COMMENTS,
                    help="Limite de comentários inline (padrão: %(default)s)")
    pr.add_argument("--format", choices=["markdown", "json"],
                    default="markdown")
    pr.add_argument("--fail-on", choices=[*SEVERITIES, "never"],
                    default="alta",
                    help="Severidade mínima que reprova (padrão: alta)")
    pr.add_argument("--output", help="Grava o relatório neste arquivo")
    zip_cmd = sub.add_parser(
        "zip", help="Revisa um projeto inteiro enviado como .zip")
    zip_cmd.add_argument("archive", help="Arquivo .zip do projeto")
    _report_options(zip_cmd)

    repo_cmd = sub.add_parser(
        "repo", help="Revisa um repositório público do GitHub pela URL")
    repo_cmd.add_argument("reference",
                          help="URL do repositório ou owner/repo")
    repo_cmd.add_argument("--ref", default="",
                          help="Branch, tag ou commit (padrão: branch principal)")
    _report_options(repo_cmd)

    args = parser.parse_args(argv)

    if args.command == "pr":
        return _review_pr(args)
    if args.command in ("zip", "repo"):
        return _review_repository(args)

    try:
        text = (sys.stdin.read() if args.diff == "-"
                else Path(args.diff).read_text(encoding="utf-8"))
        report = analyze_diff(text)
    except (OSError, ValueError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 2

    rendered = (json.dumps(report, ensure_ascii=False, indent=2)
                if args.format == "json" else report["markdown"])
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)

    return _exit_code(report, args.fail_on)


def _exit_code(report: dict, fail_on: str) -> int:
    if fail_on == "never":
        return 0
    threshold = SEVERITIES.index(fail_on)
    blocked = any(report["counts"][severity]
                  for severity in SEVERITIES[:threshold + 1])
    return 1 if blocked else 0


def _review_pr(args) -> int:
    try:
        result = review_pull_request(args.reference, publish=args.publish,
                                     max_comments=args.max_comments)
    except (GitHubError, ValueError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 2
    report = result["report"]
    if args.format == "json":
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
    else:
        mode = ("publicada no PR" if result["published"]
                else "dry-run: nada foi postado (use --publish para postar)")
        rendered = (
            f"{report['markdown']}\n"
            f"Review do GitHub: {result['review_event']} · "
            f"{len(result['inline_comments'])} comentário(s) inline · "
            f"{mode}.\n")
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return _exit_code(report, args.fail_on)



def _review_repository(args) -> int:
    try:
        if args.command == "zip":
            data = Path(args.archive).read_bytes()
            report = review_repository_zip(
                data, use_ai=not args.no_ai, reference=args.archive)
        else:
            report = review_github_repository(
                args.reference, ref=args.ref, use_ai=not args.no_ai)
    except (OSError, ValueError, GitHubError, ZipReviewError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 2
    rendered = (json.dumps(report, ensure_ascii=False, indent=2)
                if args.format == "json" else report["markdown"])
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return _exit_code(report, args.fail_on)


if __name__ == "__main__":
    raise SystemExit(main())
