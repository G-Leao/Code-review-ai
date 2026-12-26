"""Uso no terminal e em CI:

    git diff | python -m app.cli review
    python -m app.cli review --diff mudancas.patch --format json

Código de saída 1 quando há achado na severidade de --fail-on ou acima,
para travar o pipeline; 2 para diff inválido.
"""
import argparse
import json
import sys
from pathlib import Path

from app.diff_review import SEVERITIES, analyze_diff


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
    args = parser.parse_args(argv)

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

    if args.fail_on == "never":
        return 0
    threshold = SEVERITIES.index(args.fail_on)
    blocked = any(report["counts"][severity]
                  for severity in SEVERITIES[:threshold + 1])
    return 1 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
