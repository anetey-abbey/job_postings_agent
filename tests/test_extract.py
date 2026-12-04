from jobs.evaluate import extraction_metrics
from jobs.extract import Extraction, normalise


def test_normalise_gives_each_skill_one_name():
    assert normalise(["Apache Spark", "spark", "k8s", " Python "]) == [
        "spark",
        "kubernetes",
        "python",
    ]


def test_metrics_for_a_partly_correct_extraction():
    labels = [{"skills": ["python", "sql"], "seniority": "junior", "min_years_experience": 2}]
    predictions = [
        Extraction(skills=["python", "azure"], seniority="junior", min_years_experience=None)
    ]
    metrics = extraction_metrics(labels, predictions)
    assert metrics["skills_precision"] == 0.5
    assert metrics["skills_recall"] == 0.5
    assert metrics["skills_f1"] == 0.5
    assert metrics["seniority_macro_f1"] == 1.0
    assert metrics["min_years_exact_match"] == 0.0
