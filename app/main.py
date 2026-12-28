import argparse
import sqlite3
from pathlib import Path

from core.config import ScraperConfig
from core.logger import configure_logger
from database.repo import SQLiteRepository
from scraper.crawler import crawl_url, validate_url


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Scrape pages from a URL into SQLite."
    )
    parser.add_argument(
        "url",
        nargs="?",
        help="HTTP(S) URL to scrape; prompts when omitted",
    )
    parser.add_argument(
        "--category",
        help="Category name to find or category URL to scrape",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    try:
        config = ScraperConfig.from_env()
    except ValueError as exc:
        logger = configure_logger(Path("data/scraper.log"))
        logger.error(
            "Invalid scraper configuration: %s",
            exc,
            exc_info=True,
        )
        return 1

    logger = configure_logger(config.log_path)
    url = args.url or input("Enter the URL to scrape: ")

    try:
        normalized_url = validate_url(url)
    except ValueError as exc:
        logger.error(
            "Invalid start URL %r: %s",
            url,
            exc,
            exc_info=True,
        )
        return 1

    repository = None
    run_id = None
    try:
        repository = SQLiteRepository(config.database_path)
        run_id = repository.start_run(normalized_url)
        logger.info(
            "Starting scrape run %d: %s",
            run_id,
            normalized_url,
        )

        result = crawl_url(
            normalized_url,
            repository,
            run_id,
            config,
            logger,
            category=args.category,
        )
        repository.finish_run(
            run_id,
            result.status,
            result.pages_scraped,
            result.items_scraped,
            result.errors_count,
        )

        summary = repository.get_run_summary(run_id)
        logger.info(
            "Scrape complete: %d pages, %d items, %d errors",
            summary.pages_scraped,
            summary.items_scraped,
            summary.errors_count,
        )
        print(
            "Scrape complete: "
            f"{summary.pages_scraped} pages, "
            f"{summary.items_scraped} items, "
            f"{summary.errors_count} errors"
        )
        return 0

    except (sqlite3.Error, OSError, ValueError) as exc:
        logger.error(
            "Scrape run failed: %s",
            exc,
            exc_info=True,
        )
        if repository is not None and run_id is not None:
            try:
                repository.finish_run(
                    run_id,
                    "failed",
                    0,
                    0,
                    0,
                )
            except sqlite3.Error as db_exc:
                logger.error(
                    "Failed to mark scrape run as failed: %s",
                    db_exc,
                    exc_info=True,
                )
        return 1

    finally:
        if repository is not None:
            repository.close()


if __name__ == "__main__":
    raise SystemExit(main())
