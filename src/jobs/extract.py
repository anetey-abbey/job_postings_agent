import json
import logging
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import yaml
from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from jobs import prompts
from jobs.config import ALIASES_FILE
from jobs.ingest import utc_now

logger = logging.getLogger(__name__)

MODEL = os.environ.get("JOBS_MODEL", "gpt-5.4-mini")
PROMPT = prompts.load("extract")
WORKERS = 8


class Extraction(BaseModel):
    """The fields read from one posting."""

    skills: list[str]
    seniority: Literal["intern", "junior", "medior", "senior", "lead", "unknown"]
    min_years_experience: int | None


def extract(client: OpenAI, title: str, text: str, model: str = MODEL) -> Extraction:
    """Ask the model for the fields of one posting."""
    response = client.responses.parse(
        model=model,
        instructions=PROMPT,
        input=f"<posting>\nTitle: {title}\n\n{text}\n</posting>",
        text_format=Extraction,
    )
    extraction = response.output_parsed
    extraction.skills = normalise(extraction.skills)
    return extraction


def load_aliases(path: Path = ALIASES_FILE) -> dict[str, str]:
    """Read the skill names from the YAML file, as a mapping from each spelling to its name."""
    names = yaml.safe_load(path.read_text())
    return {spelling: name for name, spellings in names.items() for spelling in spellings}


ALIASES = load_aliases()
PROMPT_VERSION = prompts.version("extract")


def normalise(skills: list[str]) -> list[str]:
    """Write each skill in lower case under one name, without duplicates."""
    names = [skill.strip().lower() for skill in skills]
    return list(dict.fromkeys(ALIASES.get(name, name) for name in names))


def extract_new_postings(db: sqlite3.Connection, client: OpenAI, limit: int | None = None) -> None:
    """Extract every open posting that has no extraction for its current text."""
    postings = pending_postings(db, limit)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = pool.map(lambda posting: try_extract(client, posting), postings)
        for posting, result in zip(postings, results, strict=True):
            save_extraction(db, posting, result)
    logger.info("Extracted %d postings", len(postings))


def pending_postings(db: sqlite3.Connection, limit: int | None = None) -> list[sqlite3.Row]:
    """Select the open postings without a successful extraction of their current text."""
    return db.execute(
        """
        SELECT id, title, text, text_hash FROM postings
        WHERE is_open = 1 AND NOT EXISTS (
            SELECT 1 FROM extractions
            WHERE posting_id = postings.id
              AND text_hash = postings.text_hash
              AND model = ?
              AND prompt_version = ?
              AND status = 'ok'
        )
        ORDER BY id
        LIMIT ?
        """,
        (MODEL, PROMPT_VERSION, -1 if limit is None else limit),
    ).fetchall()


def try_extract(client: OpenAI, posting: sqlite3.Row) -> Extraction | str:
    """Return the extraction, or the error message if it failed."""
    try:
        return extract(client, posting["title"], posting["text"])
    except (OpenAIError, ValidationError) as error:
        logger.warning("Posting %d: extraction failed: %r", posting["id"], error)
        return repr(error)


def save_extraction(db: sqlite3.Connection, posting: sqlite3.Row, result: Extraction | str) -> None:
    """Store the extraction or the failure, with the text, model and prompt it came from."""
    failed = isinstance(result, str)
    db.execute(
        """
        INSERT INTO extractions (
            posting_id, text_hash, model, prompt_version, status,
            skills, seniority, min_years_experience, error, extracted_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            posting["id"],
            posting["text_hash"],
            MODEL,
            PROMPT_VERSION,
            "failed" if failed else "ok",
            None if failed else json.dumps(result.skills),
            None if failed else result.seniority,
            None if failed else result.min_years_experience,
            result if failed else None,
            utc_now(),
        ),
    )
    db.commit()
