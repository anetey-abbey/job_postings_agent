import asyncio
import logging
import subprocess
import time

import typer
from dotenv import load_dotenv

from jobs import status as report
from jobs.config import DATA_DIR, DB_PATH, load_boards
from jobs.db import connect
from jobs.ingest import ingest_board

# The LLM libraries are imported inside the commands: the Azure image does not install them.

app = typer.Typer(no_args_is_help=True)
logger = logging.getLogger(__name__)

PAUSE_SECONDS = 1
QUIET_LOGGERS = ("httpx", "httpx2")


@app.callback()
def main() -> None:
    """Collect job postings and answer questions about them."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", force=True
    )
    for noisy in QUIET_LOGGERS:
        logging.getLogger(noisy).setLevel(logging.WARNING)
    load_dotenv()


@app.command()
def ingest(board: str | None = None) -> None:
    """Fetch all boards, or one board by name."""
    db = connect()
    boards = [item for item in load_boards() if board in (None, item.name)]
    if not boards:
        logger.warning("No board named %s", board)
    for item in boards:
        ingest_board(db, item)
        time.sleep(PAUSE_SECONDS)
    logger.info("Boards by last crawl: %s", report.crawl_counts(db))


@app.command()
def pull(account: str) -> None:
    """Download the database that the Azure job collected. Replaces the local database."""
    DATA_DIR.mkdir(exist_ok=True)
    subprocess.run(
        ["az", "storage", "file", "download", "--account-name", account, "--share-name", "data"]
        + ["--path", "jobs.db", "--dest", str(DB_PATH), "--output", "none"],
        check=True,
    )
    logger.info("Downloaded %s", DB_PATH)


@app.command()
def extract(limit: int | None = None) -> None:
    """Extract skills, seniority and years of experience for new or changed postings."""
    from openai import OpenAI

    from jobs.extract import extract_new_postings

    extract_new_postings(connect(), OpenAI(), limit)


@app.command()
def mcp() -> None:
    """Start the MCP server on standard input and output."""
    from jobs.mcp_server import server

    server.run()


@app.command()
def ask(question: str, check: bool = True) -> None:
    """Answer a question about the job market."""
    from jobs import agent

    agent.enable_tracing()
    result = asyncio.run(agent.ask(question, use_check=check))
    typer.echo(result["answer"])


@app.command()
def draft_labels(count: int = 50) -> None:
    """Draft the evaluation labels with a stronger model. Correct them by hand afterwards."""
    from openai import OpenAI

    from jobs import evaluate as evaluation

    evaluation.draft_labels(connect(), OpenAI(), count)


@app.command()
def evaluate() -> None:
    """Score the extraction and the agent, and log the results to MLflow."""
    from openai import OpenAI

    from jobs import agent
    from jobs import evaluate as evaluation

    agent.enable_tracing()
    db = connect()
    typer.echo(f"Extraction: {evaluation.evaluate_extraction(db, OpenAI())}")
    for use_check in (False, True):
        typer.echo(f"Agent, check={use_check}: {evaluation.evaluate_agent(db, use_check)}")


@app.command()
def status() -> None:
    """Show the crawls and postings per status."""
    db = connect()
    typer.echo(f"Boards by last crawl: {report.crawl_counts(db)}")
    typer.echo(f"Postings: {report.posting_counts(db)}")
    typer.echo(f"Extractions: {report.extraction_counts(db)}")
    for failed in report.failed_boards(db):
        typer.echo(f"  {failed['name']}: {failed['status']} {failed['error'] or ''}")
