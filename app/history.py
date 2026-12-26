"""Histórico local de revisões e configuração por projeto (SQLite).

Banco local primeiro, sem dependência nova: o arquivo fica em
``data/code-review-history.sqlite3`` ou no caminho de
``CODE_REVIEW_HISTORY_DB``. O relatório salvo já nasce com os trechos
redigidos pelo motor de revisão; o diff bruto nunca é gravado.
"""
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_SETTINGS = {
    "min_severity": "baixa",
    "disabled_categories": [],
    "disabled_rules": [],
}


def db_path() -> Path:
    return Path(os.getenv(
        "CODE_REVIEW_HISTORY_DB", "data/code-review-history.sqlite3"))


def _connect() -> sqlite3.Connection:
    path = db_path()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            kind TEXT NOT NULL,
            project TEXT NOT NULL,
            title TEXT NOT NULL,
            reference TEXT NOT NULL DEFAULT '',
            verdict TEXT NOT NULL,
            score INTEGER NOT NULL,
            blockers INTEGER NOT NULL,
            findings_count INTEGER NOT NULL,
            search_text TEXT NOT NULL DEFAULT '',
            report_json TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_reviews_created
            ON reviews (created_at DESC);
        CREATE TABLE IF NOT EXISTS project_settings (
            project TEXT PRIMARY KEY,
            settings_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)
    return connection


def _search_text(title: str, project: str, reference: str,
                 report: dict) -> str:
    parts = [title, project, reference, report.get("verdict", "")]
    for finding in report.get("findings", []):
        parts += [finding.get("title", ""), finding.get("category", ""),
                  finding.get("file", ""), finding.get("severity", ""),
                  finding.get("snippet", ""), finding.get("explanation", "")]
    for file in report.get("files", []):
        parts.append(file.get("path", ""))
    return " ".join(parts).lower()


def save_review(kind: str, title: str, project: str, report: dict,
                reference: str = "") -> int:
    created_at = datetime.now(UTC).isoformat(timespec="seconds")
    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO reviews (created_at, kind, project, title, reference,
                                 verdict, score, blockers, findings_count,
                                 search_text, report_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (created_at, kind, project, title, reference,
             report.get("verdict", "comment"), int(report.get("score", 0)),
             int(report.get("blockers", 0)),
             len(report.get("findings", [])),
             _search_text(title, project, reference, report),
             json.dumps(report, ensure_ascii=False)))
        return int(cursor.lastrowid)


def _summary(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in (
        "id", "created_at", "kind", "project", "title", "reference",
        "verdict", "score", "blockers", "findings_count")}


def list_reviews(query: str = "", project: str = "", verdict: str = "",
                 limit: int = 50, offset: int = 0) -> dict:
    clauses, params = [], []
    if query.strip():
        clauses.append("search_text LIKE ?")
        params.append(f"%{query.strip().lower()}%")
    if project.strip():
        clauses.append("project = ?")
        params.append(project.strip())
    if verdict.strip():
        clauses.append("verdict = ?")
        params.append(verdict.strip())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _connect() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM reviews {where}", params).fetchone()[0]
        rows = connection.execute(
            f"SELECT * FROM reviews {where} "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            [*params, limit, offset]).fetchall()
    return {"total": int(total), "items": [_summary(row) for row in rows]}


def get_review(review_id: int) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
    if row is None:
        return None
    item = _summary(row)
    item["report"] = json.loads(row["report_json"])
    item["report"]["history_id"] = item["id"]
    return item


def delete_review(review_id: int) -> bool:
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM reviews WHERE id = ?", (review_id,))
        return cursor.rowcount > 0


def get_settings(project: str) -> dict:
    project = project.strip() or "padrao"
    with _connect() as connection:
        row = connection.execute(
            "SELECT settings_json FROM project_settings WHERE project = ?",
            (project,)).fetchone()
    settings = dict(DEFAULT_SETTINGS)
    if row is not None:
        settings.update(json.loads(row["settings_json"]))
    return {"project": project, **settings}


def save_settings(project: str, settings: dict) -> dict:
    project = project.strip() or "padrao"
    clean = {key: settings.get(key, DEFAULT_SETTINGS[key])
             for key in DEFAULT_SETTINGS}
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO project_settings (project, settings_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(project) DO UPDATE SET
                settings_json = excluded.settings_json,
                updated_at = excluded.updated_at
            """,
            (project, json.dumps(clean, ensure_ascii=False),
             datetime.now(UTC).isoformat(timespec="seconds")))
    return {"project": project, **clean}
