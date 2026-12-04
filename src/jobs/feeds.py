import html
import json
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, ValidationError

HEADERS = {"User-Agent": "job-postings-agent"}
TEAMTAILOR = "{https://teamtailor.com/locations}"


class Job(BaseModel):
    """A job as read from a feed."""

    url: str
    title: str
    location: str
    text: str
    published_at: str | None = None


class FeedError(Exception):
    """A feed does not have the expected format."""


def fetch(feed: str) -> str:
    """Download a feed and return its text."""
    response = httpx.get(feed, headers=HEADERS, timeout=30, follow_redirects=True)
    response.raise_for_status()
    return response.text


def parse(system: str, raw: str, feed: str) -> list[Job]:
    """Read the jobs from a feed, or raise FeedError if its format is unexpected."""
    try:
        return PARSERS[system](raw, feed)
    except (KeyError, TypeError, ValueError, ET.ParseError, ValidationError) as error:
        raise FeedError(f"unexpected {system} feed: {error!r}") from error


def parse_ashby(raw: str, feed: str) -> list[Job]:
    """Read the jobs from an Ashby feed."""
    jobs = []
    for entry in json.loads(raw)["jobs"]:
        if not entry.get("isListed", True):
            continue
        address = (entry.get("address") or {}).get("postalAddress") or {}
        places = [entry.get("location")]
        places += [place.get("location") for place in entry.get("secondaryLocations") or []]
        places.append(address.get("addressCountry"))
        jobs.append(
            Job(
                url=entry["jobUrl"],
                title=entry["title"],
                location=join(places),
                text=entry.get("descriptionPlain") or plain_text(entry.get("descriptionHtml")),
                published_at=entry.get("publishedAt"),
            )
        )
    return jobs


def parse_greenhouse(raw: str, feed: str) -> list[Job]:
    """Read the jobs from a Greenhouse feed."""
    jobs = []
    for entry in json.loads(raw)["jobs"]:
        places = [entry["location"]["name"]]
        places += [office.get("location") for office in entry.get("offices") or []]
        jobs.append(
            Job(
                url=entry["absolute_url"],
                title=entry["title"],
                location=join(places),
                text=plain_text(html.unescape(entry.get("content") or "")),
                published_at=entry.get("first_published"),
            )
        )
    return jobs


def parse_lever(raw: str, feed: str) -> list[Job]:
    """Read the jobs from a Lever feed."""
    jobs = []
    for entry in json.loads(raw):
        categories = entry.get("categories") or {}
        places = [categories.get("location"), *(categories.get("allLocations") or [])]
        places.append(entry.get("country"))
        sections = [entry.get("descriptionPlain")]
        sections += [f"{item['text']} {plain_text(item['content'])}" for item in entry["lists"]]
        sections.append(entry.get("additionalPlain"))
        jobs.append(
            Job(
                url=entry["hostedUrl"],
                title=entry["text"],
                location=join(places),
                text=" ".join(" ".join(filter(None, sections)).split()),
                published_at=iso_date(entry.get("createdAt")),
            )
        )
    return jobs


def parse_recruitee(raw: str, feed: str) -> list[Job]:
    """Read the jobs from a Recruitee feed."""
    jobs = []
    for entry in json.loads(raw)["offers"]:
        if entry.get("status", "published") != "published":
            continue
        places = [entry.get("location"), entry.get("city"), entry.get("country")]
        description = f"{entry.get('description') or ''} {entry.get('requirements') or ''}"
        jobs.append(
            Job(
                url=entry["careers_url"],
                title=entry["title"],
                location=join(places),
                text=plain_text(description),
                published_at=entry.get("published_at"),
            )
        )
    return jobs


def parse_personio(raw: str, feed: str) -> list[Job]:
    """Read the jobs from a Personio feed."""
    site = feed.split("/xml")[0]
    jobs = []
    for position in ET.fromstring(raw.encode()).iter("position"):
        places = [position.findtext("office")]
        places += [office.text for office in position.findall("additionalOffices/office")]
        sections = [
            f"{section.findtext('name')}: {plain_text(section.findtext('value'))}"
            for section in position.findall("jobDescriptions/jobDescription")
        ]
        jobs.append(
            Job(
                url=f"{site}/job/{position.findtext('id')}",
                title=position.findtext("name"),
                location=join(places),
                text=" ".join(sections),
                published_at=position.findtext("createdAt"),
            )
        )
    return jobs


def parse_teamtailor(raw: str, feed: str) -> list[Job]:
    """Read the jobs from a Teamtailor feed."""
    jobs = []
    for item in ET.fromstring(raw.encode()).iter("item"):
        places = []
        for location in item.iter(f"{TEAMTAILOR}location"):
            places += [
                location.findtext(f"{TEAMTAILOR}city"),
                location.findtext(f"{TEAMTAILOR}country"),
            ]
        jobs.append(
            Job(
                url=item.findtext("link"),
                title=item.findtext("title"),
                location=join(places),
                text=plain_text(html.unescape(item.findtext("description") or "")),
                published_at=item.findtext("pubDate"),
            )
        )
    return jobs


def iso_date(milliseconds: int | None) -> str | None:
    """Convert a timestamp in milliseconds to an ISO date."""
    if milliseconds is None:
        return None
    return datetime.fromtimestamp(milliseconds / 1000, UTC).isoformat(timespec="seconds")


def plain_text(markup: str | None) -> str:
    """Remove HTML tags and extra whitespace."""
    return " ".join(BeautifulSoup(markup or "", "html.parser").get_text(" ").split())


def join(places: list[str | None]) -> str:
    """Join the unique places into one location."""
    unique = dict.fromkeys(place.strip() for place in places if place and place.strip())
    return ", ".join(unique)


PARSERS = {
    "ashby": parse_ashby,
    "greenhouse": parse_greenhouse,
    "lever": parse_lever,
    "recruitee": parse_recruitee,
    "personio": parse_personio,
    "teamtailor": parse_teamtailor,
}
