import json
import sqlite3
from typing import Literal

from mcp.server.mcpserver import MCPServer

from jobs.config import DB_PATH

server = MCPServer(
    "job-market",
    instructions="Read-only access to Dutch data and AI job postings and their extracted fields.",
)

SUMMARY_COLUMNS = "id, company, title, location, seniority, min_years_experience, skills, url"
COUNT_FIELDS = {
    "skill": "skill.value",
    "seniority": "jobs.seniority",
    "company": "jobs.company",
}


def read_only_database() -> sqlite3.Connection:
    """Open the database in read-only mode."""
    db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def as_job(row: sqlite3.Row) -> dict:
    """Convert a row to a dictionary, with the skills as a list."""
    job = dict(row)
    job["skills"] = json.loads(job["skills"] or "[]")
    return job


def filters(
    query: str, seniority: str | None, skill: str | None, company: str | None, open_only: bool
) -> tuple[str, list]:
    """Build the WHERE clause and its parameters for the shared filters."""
    conditions = ["1 = 1"]
    parameters: list = []
    if query:
        conditions.append("(jobs.title LIKE ? OR jobs.text LIKE ?)")
        parameters += [f"%{query}%", f"%{query}%"]
    if seniority:
        conditions.append("jobs.seniority = ?")
        parameters.append(seniority.lower())
    if skill:
        conditions.append("EXISTS (SELECT 1 FROM json_each(jobs.skills) WHERE value = ?)")
        parameters.append(skill.lower())
    if company:
        conditions.append("jobs.company LIKE ?")
        parameters.append(f"%{company}%")
    if open_only:
        conditions.append("jobs.is_open = 1")
    return " AND ".join(conditions), parameters


@server.tool()
def search_jobs(
    query: str = "",
    seniority: str | None = None,
    skill: str | None = None,
    company: str | None = None,
    open_only: bool = True,
    limit: int = 20,
) -> list[dict]:
    """Find postings by skill, seniority, company and a phrase in the title or text.

    Use skill for a technology, such as python, sql or kubernetes.
    Seniority is one of: intern, junior, medior, senior, lead, unknown.
    Use query only for a phrase that is not a skill, a seniority or a company.
    """
    where, parameters = filters(query, seniority, skill, company, open_only)
    rows = read_only_database().execute(
        f"SELECT {SUMMARY_COLUMNS} FROM jobs WHERE {where} ORDER BY jobs.id LIMIT ?",
        [*parameters, limit],
    )
    return [as_job(row) for row in rows]


@server.tool()
def get_job(job_id: int) -> dict | None:
    """Return one posting with its full text and extracted fields."""
    row = read_only_database().execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return as_job(row) if row else None


@server.tool()
def count_by(
    field: Literal["skill", "seniority", "company"],
    query: str = "",
    seniority: str | None = None,
    skill: str | None = None,
    company: str | None = None,
    open_only: bool = True,
    limit: int = 20,
) -> dict:
    """Count postings per skill, seniority or company, with the same filters as search_jobs.

    The result also holds the total number of postings that match the filters.
    To count postings with two skills, filter on one skill and count per skill.
    """
    where, parameters = filters(query, seniority, skill, company, open_only)
    source = "jobs, json_each(jobs.skills) AS skill" if field == "skill" else "jobs"
    db = read_only_database()
    total = db.execute(f"SELECT COUNT(*) FROM jobs WHERE {where}", parameters).fetchone()[0]
    rows = db.execute(
        f"""
        SELECT {COUNT_FIELDS[field]} AS value, COUNT(*) AS postings
        FROM {source}
        WHERE {where}
        GROUP BY value
        ORDER BY postings DESC, value
        LIMIT ?
        """,
        [*parameters, limit],
    )
    return {"total_postings": total, "counts": [dict(row) for row in rows]}


if __name__ == "__main__":
    server.run()
