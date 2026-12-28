from dataclasses import dataclass
from datetime import datetime, timezone


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS scrape_runs (
    id INTEGER PRIMARY KEY,
    start_url TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('running', 'completed', 'failed')
    ),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    pages_scraped INTEGER NOT NULL DEFAULT 0,
    items_scraped INTEGER NOT NULL DEFAULT 0,
    errors_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS scraped_pages (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    status_code INTEGER,
    fetched_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    items_count INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES scrape_runs(id),
    UNIQUE (run_id, url)
);

CREATE TABLE IF NOT EXISTS scraped_items (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL,
    page_id INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    data_json TEXT NOT NULL,
    data_hash TEXT NOT NULL,
    scraped_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES scrape_runs(id),
    FOREIGN KEY (page_id) REFERENCES scraped_pages(id),
    UNIQUE (source_url, data_hash)
);

CREATE TABLE IF NOT EXISTS scrape_errors (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL,
    page_url TEXT,
    error_type TEXT NOT NULL,
    message TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES scrape_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_scraped_pages_run
ON scraped_pages(run_id);

CREATE INDEX IF NOT EXISTS idx_scraped_items_run
ON scraped_items(run_id);

CREATE INDEX IF NOT EXISTS idx_scrape_errors_run
ON scrape_errors(run_id);
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ScrapeRunSummary:
    id: int
    start_url: str
    status: str
    started_at: str
    finished_at: str | None
    pages_scraped: int
    items_scraped: int
    errors_count: int