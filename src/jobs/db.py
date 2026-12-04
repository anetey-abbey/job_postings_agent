import sqlite3
from pathlib import Path

from jobs.config import DB_PATH

SCHEMA = Path(__file__).with_name("schema.sql").read_text()


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    """Open the database and create the tables if they are missing."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db
