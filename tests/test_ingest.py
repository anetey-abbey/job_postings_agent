import json

import pytest

from jobs import feeds
from jobs.config import Board
from jobs.db import connect
from jobs.ingest import ingest_board

BOARD = Board(name="Acme", system="ashby", feed="https://example.com/acme")


def ashby_feed(*jobs):
    entries = [
        {
            "jobUrl": f"https://example.com/acme/{number}",
            "title": title,
            "location": location,
            "descriptionPlain": "Build pipelines.",
        }
        for number, title, location in jobs
    ]
    return json.dumps({"jobs": entries})


@pytest.fixture
def db(tmp_path):
    return connect(tmp_path / "jobs.db")


@pytest.fixture
def ingest(db, tmp_path, monkeypatch):
    def run(day, raw):
        monkeypatch.setattr(feeds, "fetch", lambda feed: raw)
        now = f"2026-12-{day:02}T06:00:00+00:00"
        return ingest_board(db, BOARD, tmp_path, now=lambda: now)

    return run


def last_crawl(db):
    return db.execute("SELECT * FROM crawls ORDER BY id DESC LIMIT 1").fetchone()


def postings(db):
    return db.execute("SELECT * FROM postings ORDER BY url").fetchall()


def test_keeps_dutch_data_jobs_only(db, ingest):
    ingest(
        1,
        ashby_feed(
            (1, "Data Engineer", "Amsterdam"),
            (2, "Data Engineer", "Berlin"),
            (3, "Account Manager", "Amsterdam"),
        ),
    )

    assert last_crawl(db)["status"] == "ok"
    assert [row["url"] for row in postings(db)] == ["https://example.com/acme/1"]


def test_missing_job_is_closed(db, ingest):
    ingest(1, ashby_feed((1, "Data Engineer", "Amsterdam"), (2, "Data Scientist", "Utrecht")))
    ingest(2, ashby_feed((1, "Data Engineer", "Amsterdam")))

    assert [row["is_open"] for row in postings(db)] == [1, 0]


def test_empty_feed_closes_nothing(db, ingest):
    ingest(1, ashby_feed((1, "Data Engineer", "Amsterdam")))
    ingest(2, ashby_feed())

    assert last_crawl(db)["status"] == "empty"
    assert postings(db)[0]["is_open"] == 1


def test_unexpected_feed_is_an_error(db, ingest):
    ingest(1, ashby_feed((1, "Data Engineer", "Amsterdam")))
    ingest(2, "<html>Maintenance</html>")

    assert last_crawl(db)["status"] == "error"
    assert postings(db)[0]["is_open"] == 1
