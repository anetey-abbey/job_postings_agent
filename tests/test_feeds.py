import json

import pytest

from jobs import feeds

ASHBY = {
    "jobs": [
        {
            "jobUrl": "https://jobs.example/1",
            "title": "Data Engineer",
            "location": "Amsterdam",
            "address": {"postalAddress": {"addressCountry": "Netherlands"}},
            "descriptionPlain": "Build pipelines.",
            "publishedAt": "2026-12-01T09:00:00Z",
        },
        {"jobUrl": "https://jobs.example/2", "title": "Hidden", "isListed": False},
    ]
}


def test_ashby_feed_gives_the_listed_jobs():
    jobs = feeds.parse("ashby", json.dumps(ASHBY), "feed")
    assert [job.title for job in jobs] == ["Data Engineer"]
    assert jobs[0].location == "Amsterdam, Netherlands"
    assert jobs[0].text == "Build pipelines."


def test_feed_without_required_field_is_an_error():
    broken = {"jobs": [{"title": "Data Engineer"}]}
    with pytest.raises(feeds.FeedError):
        feeds.parse("ashby", json.dumps(broken), "feed")


def test_lever_date_in_milliseconds_becomes_iso_date():
    assert feeds.iso_date(1764579600000).startswith("2025-12-01")
