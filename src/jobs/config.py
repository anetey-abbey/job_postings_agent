import os
from pathlib import Path

import yaml
from pydantic import BaseModel

DATA_DIR = Path(os.environ.get("JOBS_DATA_DIR", "data"))
DB_PATH = DATA_DIR / "jobs.db"
RAW_DIR = DATA_DIR / "raw"
BOARDS_FILE = Path(os.environ.get("JOBS_BOARDS_FILE", "config/boards.yaml"))
PLACES_FILE = Path("config/dutch_places.txt")
ALIASES_FILE = Path("config/skill_aliases.yaml")


class Board(BaseModel):
    """A job board on a hiring system."""

    name: str
    system: str
    feed: str


def load_boards(path: Path = BOARDS_FILE) -> list[Board]:
    """Read the job boards from the YAML file."""
    entries = yaml.safe_load(path.read_text())
    return [Board(**entry) for entry in entries]
