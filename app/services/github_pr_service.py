"""Revisão de PR do GitHub: diff da API + motor da Fase 1 (com IA opcional).

Publicar continua sendo decisão explícita de quem chama: `publish`
nasce False e só o endpoint/flag de publicação passa True.
"""
from app.github_pr import DEFAULT_MAX_COMMENTS, review_pull_request
from app.services.diff_service import review_diff


def review_github_pr(reference, publish: bool = False, use_ai: bool = True,
                     max_comments: int = DEFAULT_MAX_COMMENTS,
                     project: str = "padrao",
                     settings: dict | None = None) -> dict:
    return review_pull_request(
        reference,
        publish=publish,
        max_comments=max_comments,
        analyzer=lambda diff: review_diff(
            diff, use_ai=use_ai, project=project, settings=settings),
    )
