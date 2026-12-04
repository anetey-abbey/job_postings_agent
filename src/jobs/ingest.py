import hashlib
import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx

from jobs import feeds
from jobs.config import RAW_DIR, Board
from jobs.feeds import Job
from jobs.filters import in_netherlands, is_data_job

logger = logging.getLogger(__name__)


def utc_now() -> str:
    """Return the current UTC time as an ISO string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def ingest_board(
    db: sqlite3.Connection,
    board: Board,
    raw_dir: Path = RAW_DIR,
    now: Callable[[], str] = utc_now,
) -> int:
    """Fetch one board, store its jobs and return the crawl id."""
    board_id = save_board(db, board)
    fetched_at = now()

    try:
        raw = feeds.fetch(board.feed)
    except httpx.HTTPError as error:
        logger.warning("%s: request failed: %r", board.name, error)
        return save_crawl(db, board_id, fetched_at, "error", error=repr(error))

    raw_path = save_raw(raw_dir, board, fetched_at, raw)

    try:
        jobs = feeds.parse(board.system, raw, board.feed)
    except feeds.FeedError as error:
        logger.warning("%s: %s", board.name, error)
        return save_crawl(db, board_id, fetched_at, "error", raw_path=raw_path, error=str(error))

    if not jobs:
        logger.warning("%s: feed is empty", board.name)
        return save_crawl(db, board_id, fetched_at, "empty", raw_path=raw_path)

    jobs = [job for job in jobs if in_netherlands(job.location) and is_data_job(job.title)]
    crawl_id = save_crawl(db, board_id, fetched_at, "ok", raw_path=raw_path, jobs_found=len(jobs))
    for job in jobs:
        save_posting(db, board_id, crawl_id, fetched_at, job)
    close_missing_postings(db, board_id, fetched_at)
    db.commit()
    logger.info("%s: %d jobs", board.name, len(jobs))
    return crawl_id


def save_board(db: sqlite3.Connection, board: Board) -> int:
    """Insert or update the board and return its id."""
    db.execute(
        """
        INSERT INTO boards (name, system, feed) VALUES (?, ?, ?)
        ON CONFLICT (feed) DO UPDATE SET name = excluded.name, system = excluded.system
        """,
        (board.name, board.system, board.feed),
    )
    return db.execute("SELECT id FROM boards WHERE feed = ?", (board.feed,)).fetchone()["id"]


def save_raw(raw_dir: Path, board: Board, fetched_at: str, raw: str) -> str:
    """Write the raw feed to a file and return its path."""
    folder = raw_dir / board.system / board.name.lower().replace(" ", "-")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{fetched_at.replace(':', '')}.txt"
    path.write_text(raw)
    return str(path)


def save_crawl(
    db: sqlite3.Connection,
    board_id: int,
    fetched_at: str,
    status: str,
    raw_path: str | None = None,
    jobs_found: int = 0,
    error: str | None = None,
) -> int:
    """Record one fetch of a board and return its id."""
    cursor = db.execute(
        """
        INSERT INTO crawls (board_id, fetched_at, status, jobs_found, raw_path, error)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (board_id, fetched_at, status, jobs_found, raw_path, error),
    )
    db.commit()
    return cursor.lastrowid


def save_posting(
    db: sqlite3.Connection, board_id: int, crawl_id: int, fetched_at: str, job: Job
) -> None:
    """Insert the posting, or update it if the URL is known."""
    text_hash = hashlib.sha256(job.text.encode()).hexdigest()
    db.execute(
        """
        INSERT INTO postings (
            board_id, crawl_id, url, title, location, text, text_hash,
            published_at, first_seen, last_seen
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (url) DO UPDATE SET
            -- crawl_id points to the crawl that last changed the text.
            crawl_id = CASE
                WHEN postings.text_hash = excluded.text_hash THEN postings.crawl_id
                ELSE excluded.crawl_id
            END,
            title = excluded.title,
            location = excluded.location,
            text = excluded.text,
            text_hash = excluded.text_hash,
            last_seen = excluded.last_seen,
            is_open = 1,
            closed_at = NULL
        """,
        (
            board_id,
            crawl_id,
            job.url,
            job.title,
            job.location,
            job.text,
            text_hash,
            job.published_at,
            fetched_at,
            fetched_at,
        ),
    )


def close_missing_postings(db: sqlite3.Connection, board_id: int, fetched_at: str) -> None:
    """Close the postings that the feed no longer lists."""
    db.execute(
        """
        UPDATE postings SET is_open = 0, closed_at = ?
        WHERE board_id = ? AND is_open = 1 AND last_seen < ?
        """,
        (fetched_at, board_id, fetched_at),
    )
