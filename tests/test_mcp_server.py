import sqlite3

import pytest

from jobs import mcp_server
from jobs.db import connect


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "jobs.db"
    db = connect(path)
    db.execute("INSERT INTO boards (id, name, system, feed) VALUES (1, 'Acme', 'ashby', 'f')")
    db.execute("INSERT INTO crawls (id, board_id, fetched_at, status) VALUES (1, 1, 'now', 'ok')")
    for number, skills in enumerate(['["python", "sql"]', '["python"]'], start=1):
        db.execute(
            "INSERT INTO postings (id, board_id, crawl_id, url, title, location, text, text_hash,"
            " first_seen, last_seen) VALUES (?, 1, 1, ?, 'Data Engineer', 'Amsterdam', 't', 'h',"
            " 'now', 'now')",
            (number, f"https://acme.example/{number}"),
        )
        db.execute(
            "INSERT INTO extractions (posting_id, text_hash, model, prompt_version, status, skills,"
            " seniority, extracted_at) VALUES (?, 'h', 'm', 'v1', 'ok', ?, 'junior', 'now')",
            (number, skills),
        )
    db.commit()
    monkeypatch.setattr(mcp_server, "DB_PATH", path)


def test_count_by_skill_counts_postings(database):
    result = mcp_server.count_by("skill")
    assert result["total_postings"] == 2
    assert result["counts"][0] == {"value": "python", "postings": 2}


def test_search_filters_on_skill(database):
    assert [job["id"] for job in mcp_server.search_jobs(skill="sql")] == [1]


def test_database_is_read_only(database):
    with pytest.raises(sqlite3.OperationalError):
        mcp_server.read_only_database().execute("DELETE FROM postings")
