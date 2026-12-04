CREATE TABLE IF NOT EXISTS boards (
    id     INTEGER PRIMARY KEY,
    name   TEXT NOT NULL,
    system TEXT NOT NULL,
    feed   TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS crawls (
    id         INTEGER PRIMARY KEY,
    board_id   INTEGER NOT NULL REFERENCES boards (id),
    fetched_at TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('ok', 'empty', 'error')),
    jobs_found INTEGER NOT NULL DEFAULT 0,
    raw_path   TEXT,
    error      TEXT
);

CREATE TABLE IF NOT EXISTS postings (
    id           INTEGER PRIMARY KEY,
    board_id     INTEGER NOT NULL REFERENCES boards (id),
    crawl_id     INTEGER NOT NULL REFERENCES crawls (id),
    url          TEXT NOT NULL UNIQUE,
    title        TEXT NOT NULL,
    location     TEXT NOT NULL,
    text         TEXT NOT NULL,
    text_hash    TEXT NOT NULL,
    published_at TEXT,
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    is_open      INTEGER NOT NULL DEFAULT 1,
    closed_at    TEXT
);

CREATE INDEX IF NOT EXISTS postings_board ON postings (board_id);
CREATE INDEX IF NOT EXISTS crawls_board ON crawls (board_id);

CREATE TABLE IF NOT EXISTS extractions (
    id                   INTEGER PRIMARY KEY,
    posting_id           INTEGER NOT NULL REFERENCES postings (id),
    text_hash            TEXT NOT NULL,
    model                TEXT NOT NULL,
    prompt_version       TEXT NOT NULL,
    status               TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    skills               TEXT,
    seniority            TEXT,
    min_years_experience INTEGER,
    error                TEXT,
    extracted_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS extractions_posting ON extractions (posting_id);

-- Each posting with the latest extraction of its current text.
CREATE VIEW IF NOT EXISTS jobs AS
SELECT
    postings.id,
    boards.name AS company,
    postings.title,
    postings.location,
    postings.url,
    postings.text,
    postings.published_at,
    postings.first_seen,
    postings.is_open,
    extractions.skills,
    extractions.seniority,
    extractions.min_years_experience
FROM postings
JOIN boards ON boards.id = postings.board_id
LEFT JOIN extractions ON extractions.id = (
    SELECT MAX(id) FROM extractions
    WHERE posting_id = postings.id AND text_hash = postings.text_hash AND status = 'ok'
);
