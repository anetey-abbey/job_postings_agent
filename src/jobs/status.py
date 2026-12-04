import sqlite3


def crawl_counts(db: sqlite3.Connection) -> dict[str, int]:
    """Count the boards by the status of their last crawl."""
    rows = db.execute(
        """
        SELECT status, COUNT(*) AS boards
        FROM crawls
        WHERE id IN (SELECT MAX(id) FROM crawls GROUP BY board_id)
        GROUP BY status
        """
    )
    return {row["status"]: row["boards"] for row in rows}


def posting_counts(db: sqlite3.Connection) -> dict[str, int]:
    """Count the open and closed postings."""
    row = db.execute(
        """
        SELECT COALESCE(SUM(is_open), 0) AS open, COUNT(*) - COALESCE(SUM(is_open), 0) AS closed
        FROM postings
        """
    ).fetchone()
    return {"open": row["open"], "closed": row["closed"]}


def failed_boards(db: sqlite3.Connection) -> list[dict]:
    """List the boards whose last crawl was not ok."""
    rows = db.execute(
        """
        SELECT boards.name, crawls.status, crawls.error
        FROM crawls
        JOIN boards ON boards.id = crawls.board_id
        WHERE crawls.id IN (SELECT MAX(id) FROM crawls GROUP BY board_id)
          AND crawls.status != 'ok'
        ORDER BY boards.name
        """
    )
    return [dict(row) for row in rows]


def extraction_counts(db: sqlite3.Connection) -> dict[str, int]:
    """Count the extractions by status."""
    rows = db.execute("SELECT status, COUNT(*) AS extractions FROM extractions GROUP BY status")
    return {row["status"]: row["extractions"] for row in rows}
