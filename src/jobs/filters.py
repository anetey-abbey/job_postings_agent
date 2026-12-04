import re
from pathlib import Path

from jobs.config import PLACES_FILE

COUNTRY_CODE = re.compile(r"\bNL\b")

DATA_TITLES = re.compile(
    r"data scien|machine learning|\bML\b|\bMLOps\b|\bAI\b|artificial intelligence|\bNLP\b|\bLLM|"
    r"deep learning|computer vision|data (platform )?engineer|analytics engineer|data anal[yi]|"
    r"applied scien|research (engineer|scientist)|\bGenAI\b|generative",
    re.IGNORECASE,
)


def load_places(path: Path = PLACES_FILE) -> re.Pattern:
    """Build one pattern from the place names in the file."""
    lines = [line.strip() for line in path.read_text().splitlines()]
    names = [re.escape(line) for line in lines if line and not line.startswith("#")]
    return re.compile(r"(?<!\w)(" + "|".join(names) + r")(?!\w)", re.IGNORECASE)


DUTCH_PLACES = load_places()


def in_netherlands(location: str) -> bool:
    """Return whether the location names a place in the Netherlands."""
    return bool(DUTCH_PLACES.search(location) or COUNTRY_CODE.search(location))


def is_data_job(title: str) -> bool:
    """Return whether the title is a data or AI job."""
    return bool(DATA_TITLES.search(title))
