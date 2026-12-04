import asyncio
import json
import logging
import os
import random
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mlflow
from mlflow.genai import make_judge
from mlflow.genai.scorers import scorer
from openai import OpenAI

from jobs import agent, prompts
from jobs.extract import MODEL, PROMPT_VERSION, Extraction, extract

logger = logging.getLogger(__name__)

LABELS_FILE = Path("eval/labels.jsonl")
QUESTIONS_FILE = Path("eval/questions.jsonl")
JUDGE_MODEL = os.environ.get("JOBS_JUDGE_MODEL", "gpt-5.5")
WORKERS = 8
AGENT_PROMPTS = ("plan", "check", "answer", "correctness", "groundedness")

CORRECTNESS = prompts.load("correctness")

GROUNDEDNESS = prompts.load("groundedness")

# More questions at the same time slow the agent down and distort the latency.
os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "3")


def read_jsonl(path: Path) -> list[dict]:
    """Read a file with one JSON object per line."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def draft_labels(db: sqlite3.Connection, client: OpenAI, count: int = 50, seed: int = 0) -> None:
    """Draft labels for a random sample of postings, to be corrected by hand."""
    postings = db.execute(
        "SELECT url, title, text FROM postings WHERE is_open = 1 ORDER BY id"
    ).fetchall()
    sample = random.Random(seed).sample(postings, count)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        labels = pool.map(lambda p: extract(client, p["title"], p["text"], JUDGE_MODEL), sample)
        lines = [
            json.dumps({"url": posting["url"], "title": posting["title"], **label.model_dump()})
            for posting, label in zip(sample, labels, strict=True)
        ]
    LABELS_FILE.write_text("\n".join(lines) + "\n")
    logger.info("Wrote %d draft labels to %s", count, LABELS_FILE)


def evaluate_extraction(db: sqlite3.Connection, client: OpenAI) -> dict[str, float]:
    """Extract the labelled postings again and compare the result with the labels."""
    labels = read_jsonl(LABELS_FILE)
    postings = [
        db.execute("SELECT title, text FROM postings WHERE url = ?", (label["url"],)).fetchone()
        for label in labels
    ]
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        predictions = list(pool.map(lambda p: extract(client, p["title"], p["text"]), postings))
    metrics = extraction_metrics(labels, predictions)
    with mlflow.start_run(run_name="extraction"):
        mlflow.log_params(
            {"model": MODEL, "prompt_version": PROMPT_VERSION, "postings": len(labels)}
        )
        mlflow.log_metrics(metrics)
    return metrics


def extraction_metrics(labels: list[dict], predictions: list[Extraction]) -> dict[str, float]:
    """Score the predictions: skills by F1, seniority by macro F1 and years by exact match."""
    correct = predicted = expected = years = 0
    for label, prediction in zip(labels, predictions, strict=True):
        correct += len(set(label["skills"]) & set(prediction.skills))
        predicted += len(set(prediction.skills))
        expected += len(set(label["skills"]))
        years += label["min_years_experience"] == prediction.min_years_experience
    precision = correct / predicted if predicted else 0.0
    recall = correct / expected if expected else 0.0
    f1 = 2 * precision * recall / (precision + recall) if correct else 0.0
    return {
        "skills_precision": precision,
        "skills_recall": recall,
        "skills_f1": f1,
        "seniority_macro_f1": macro_f1(
            [label["seniority"] for label in labels],
            [prediction.seniority for prediction in predictions],
        ),
        "min_years_exact_match": years / len(labels),
    }


def macro_f1(expected: list[str], predicted: list[str]) -> float:
    """Return the F1 score per class, averaged over the classes."""
    pairs = list(zip(expected, predicted, strict=True))
    scores = []
    for name in set(expected) | set(predicted):
        correct = sum(e == name and p == name for e, p in pairs)
        total = expected.count(name) + predicted.count(name)
        scores.append(2 * correct / total)
    return sum(scores) / len(scores)


def evaluate_agent(db: sqlite3.Connection, use_check: bool) -> dict[str, float]:
    """Ask the agent every question and score the answers with an LLM judge."""
    judge = f"openai:/{JUDGE_MODEL}"
    scorers = [
        make_judge(
            name="correctness", instructions=CORRECTNESS, model=judge, feedback_value_type=bool
        ),
        make_judge(
            name="groundedness", instructions=GROUNDEDNESS, model=judge, feedback_value_type=bool
        ),
        seconds,
    ]

    def predict(question: str) -> dict:
        started = time.monotonic()
        state = asyncio.run(agent.ask(question, use_check))
        return {
            "answer": state["answer"],
            "tool_calls": agent.tool_calls(state),
            "seconds": time.monotonic() - started,
        }

    with mlflow.start_run(run_name="agent with check" if use_check else "agent without check"):
        mlflow.log_params({"model": MODEL, "judge_model": JUDGE_MODEL, "use_check": use_check})
        mlflow.log_params({f"prompt_{name}": prompts.version(name) for name in AGENT_PROMPTS})
        result = mlflow.genai.evaluate(data=questions(db), predict_fn=predict, scorers=scorers)
    return result.metrics


def questions(db: sqlite3.Connection) -> list[dict]:
    """Read the questions and look up the expected result of each in the database."""
    rows = []
    for item in read_jsonl(QUESTIONS_FILE):
        expected = item.get("expected") or json.dumps(
            [dict(row) for row in db.execute(item["sql"])]
        )
        rows.append(
            {
                "inputs": {"question": item["question"]},
                "expectations": {"expected_result": expected},
            }
        )
    return rows


@scorer(aggregations=["median"])
def seconds(outputs: dict) -> float:
    """Report how long the agent took."""
    return outputs["seconds"]
