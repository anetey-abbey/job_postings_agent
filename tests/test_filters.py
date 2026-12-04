import pytest

from jobs.filters import in_netherlands, is_data_job


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Amsterdam", True),
        ("Zaandam, NL", True),
        ("Remote, Netherlands", True),
        ("'s-Hertogenbosch", True),
        ("Berlin, Germany", False),
        ("Bergen, NO", False),
        ("Remote", False),
    ],
)
def test_in_netherlands(location, expected):
    assert in_netherlands(location) is expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Senior Data Engineer", True),
        ("Machine Learning Engineer", True),
        ("AI Product Manager", True),
        ("Account Manager", False),
        ("Backend Developer", False),
    ],
)
def test_is_data_job(title, expected):
    assert is_data_job(title) is expected
