import sqlite3
from pathlib import Path

from database.models import SCHEMA_SQL, ScrapeRunSummary, utc_now


class SQLiteRepository:
    def __init__(self, db_path):
        self.db_path = Path(db_path).expanduser()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(
            str(self.db_path),
            timeout=30,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 30000")
        self.connection.execute("PRAGMA journal_mode = WAL")
        self.connection.executescript(SCHEMA_SQL)
        self.connection.commit()

    def close(self):
        self.connection.close()

    def start_run(self, start_url):
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO scrape_runs (start_url, status, started_at)
                VALUES (?, 'running', ?)
                """,
                (start_url, utc_now()),
            )
            return cursor.lastrowid

    def record_page(
        self,
        run_id,
        url,
        status_code,
        content_hash,
        items_count,
    ):
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO scraped_pages (
                    run_id,
                    url,
                    status_code,
                    fetched_at,
                    content_hash,
                    items_count
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    url,
                    status_code,
                    utc_now(),
                    content_hash,
                    items_count,
                ),
            )
            return cursor.lastrowid

    def record_item(
        self,
        run_id,
        page_id,
        source_url,
        data_json,
        data_hash,
    ):
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO scraped_items (
                    run_id,
                    page_id,
                    source_url,
                    data_json,
                    data_hash,
                    scraped_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_url, data_hash) DO NOTHING
                """,
                (
                    run_id,
                    page_id,
                    source_url,
                    data_json,
                    data_hash,
                    utc_now(),
                ),
            )
            return cursor.rowcount == 1

    def record_error(self, run_id, page_url, error_type, message):
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO scrape_errors (
                    run_id,
                    page_url,
                    error_type,
                    message,
                    occurred_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    page_url,
                    error_type,
                    message,
                    utc_now(),
                ),
            )
            return cursor.lastrowid

    def finish_run(
        self,
        run_id,
        status,
        pages_scraped,
        items_scraped,
        errors_count,
    ):
        with self.connection:
            self.connection.execute(
                """
                UPDATE scrape_runs
                SET status = ?,
                    finished_at = ?,
                    pages_scraped = ?,
                    items_scraped = ?,
                    errors_count = ?
                WHERE id = ?
                """,
                (
                    status,
                    utc_now(),
                    pages_scraped,
                    items_scraped,
                    errors_count,
                    run_id,
                ),
            )

    def get_run_summary(self, run_id):
        row = self.connection.execute(
            """
            SELECT id,
                   start_url,
                   status,
                   started_at,
                   finished_at,
                   pages_scraped,
                   items_scraped,
                   errors_count
            FROM scrape_runs
            WHERE id = ?
            """,
            (run_id,),
        ).fetchone()
        if row is None:
            return None
        return ScrapeRunSummary(**dict(row))