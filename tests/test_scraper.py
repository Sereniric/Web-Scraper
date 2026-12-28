import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from core.config import ScraperConfig
from database.repo import SQLiteRepository
from scraper.crawler import (
    crawl_url,
    get_next_page,
    resolve_category_url,
    validate_url,
)
from scraper.extractor import canonicalize_item, extract_items
from scraper.fetcher import FetchResult, fetch_url


class ScraperTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "scraper.db"
        self.repository = SQLiteRepository(self.db_path)
        self.logger = logging.getLogger("scraper-test")
        self.logger.handlers.clear()
        self.logger.addHandler(logging.NullHandler())
        self.logger.setLevel(logging.INFO)
        self.config = ScraperConfig(
            database_path=self.db_path,
            log_path=Path(self.temp_dir.name) / "scraper.log",
            max_pages=10,
            delay_seconds=0,
            request_timeout=1,
            same_domain=True,
        )

    def tearDown(self):
        self.repository.close()
        self.temp_dir.cleanup()

    def test_validate_url_accepts_http_and_rejects_invalid_url(self):
        self.assertEqual(
            validate_url("HTTPS://Example.COM/path"),
            "https://example.com/path",
        )
        with self.assertRaises(ValueError):
            validate_url("example.com")
        with self.assertRaises(ValueError):
            validate_url("ftp://example.com")

    def test_fetch_url_sends_configured_user_agent(self):
        response = Mock()
        response.text = "<html></html>"
        response.status_code = 200

        with patch(
            "scraper.fetcher.requests.get",
            return_value=response,
        ) as mock_get:
            result = fetch_url(
                "https://example.com/",
                timeout=1,
                user_agent="Test-Scraper/1.0",
            )

        mock_get.assert_called_once_with(
            "https://example.com/",
            timeout=1,
            headers={"User-Agent": "Test-Scraper/1.0"},
        )
        self.assertEqual(result.status_code, 200)

    def test_get_next_page_resolves_relative_link(self):
        html = '<a rel="next" href="/page-2">Next</a>'
        self.assertEqual(
            get_next_page(html, "https://example.com/page-1"),
            "https://example.com/page-2",
        )

    def test_resolve_category_url_matches_category_name(self):
        html = '<a href="/category/travel">Travel</a>'
        self.assertEqual(
            resolve_category_url(
                html,
                "https://example.com/",
                "travel",
            ),
            "https://example.com/category/travel",
        )

    def test_resolve_category_url_prefers_category_root(self):
        html = (
            '<a href="/tag/inspirational/">Inspirational</a>'
            '<a href="/tag/inspirational/page/1/">Inspirational</a>'
        )
        self.assertEqual(
            resolve_category_url(
                html,
                "https://example.com/",
                "inspirational",
            ),
            "https://example.com/tag/inspirational/",
        )

    def test_extract_items_returns_generic_page_data(self):
        html = (
            "<html><head><title>Example</title></head>"
            "<body><main>Useful text</main></body></html>"
        )
        self.assertEqual(
            extract_items(html),
            [{"title": "Example", "text": "Useful text"}],
        )

    def test_crawl_url_follows_multiple_pages(self):
        html_pages = {
            "https://example.com/": FetchResult(
                '<html><body><main>First</main>'
                '<a rel="next" href="/page-2">Next</a></body></html>',
                200,
            ),
            "https://example.com/page-2": FetchResult(
                "<html><body><main>Second</main></body></html>",
                200,
            ),
        }
        run_id = self.repository.start_run("https://example.com/")

        with patch(
            "scraper.crawler.fetch_url",
            side_effect=lambda url, timeout, user_agent: html_pages[url],
        ):
            result = crawl_url(
                "https://example.com/",
                self.repository,
                run_id,
                self.config,
                self.logger,
            )

        self.assertEqual(result.pages_scraped, 2)
        self.assertEqual(result.items_scraped, 2)
        self.assertEqual(result.errors_count, 0)
        self.assertEqual(
            self.repository.connection.execute(
                "SELECT COUNT(*) FROM scraped_pages"
            ).fetchone()[0],
            2,
        )

    def test_crawl_url_resolves_category_and_follows_pages(self):
        html_pages = {
            "https://example.com/": FetchResult(
                '<html><body><a href="/category/travel">Travel</a>'
                "</body></html>",
                200,
            ),
            "https://example.com/category/travel": FetchResult(
                '<html><body><main>Travel first</main>'
                '<a rel="next" href="/category/travel/page-2">'
                "Next</a></body></html>",
                200,
            ),
            "https://example.com/category/travel/page-2": FetchResult(
                "<html><body><main>Travel second</main></body></html>",
                200,
            ),
        }
        run_id = self.repository.start_run("https://example.com/")

        with patch(
            "scraper.crawler.fetch_url",
            side_effect=lambda url, timeout, user_agent: html_pages[url],
        ) as mock_fetch:
            result = crawl_url(
                "https://example.com/",
                self.repository,
                run_id,
                self.config,
                self.logger,
                category="Travel",
            )

        self.assertEqual(result.pages_scraped, 2)
        self.assertEqual(result.items_scraped, 2)
        self.assertEqual(result.errors_count, 0)
        self.assertEqual(mock_fetch.call_count, 3)

    def test_crawl_url_respects_page_limit(self):
        html_pages = {
            "https://example.com/": FetchResult(
                '<html><body><main>First</main>'
                '<a rel="next" href="/page-2">Next</a></body></html>',
                200,
            ),
            "https://example.com/page-2": FetchResult(
                '<html><body><main>Second</main>'
                '<a rel="next" href="/page-3">Next</a></body></html>',
                200,
            ),
            "https://example.com/page-3": FetchResult(
                "<html><body><main>Third</main></body></html>",
                200,
            ),
        }
        run_id = self.repository.start_run("https://example.com/")
        limited_config = ScraperConfig(
            database_path=self.db_path,
            log_path=self.config.log_path,
            max_pages=2,
            delay_seconds=0,
            request_timeout=1,
            same_domain=True,
        )

        with patch(
            "scraper.crawler.fetch_url",
            side_effect=lambda url, timeout, user_agent: html_pages[url],
        ) as mock_fetch:
            result = crawl_url(
                "https://example.com/",
                self.repository,
                run_id,
                limited_config,
                self.logger,
            )

        self.assertEqual(result.pages_scraped, 2)
        self.assertEqual(mock_fetch.call_count, 2)

    def test_repository_deduplicates_identical_items(self):
        run_id = self.repository.start_run("https://example.com/")
        page_id = self.repository.record_page(
            run_id,
            "https://example.com/",
            200,
            "content-hash",
            1,
        )
        item_json, data_hash = canonicalize_item(
            {"title": "Example", "text": "Text"}
        )

        self.assertTrue(
            self.repository.record_item(
                run_id,
                page_id,
                "https://example.com/",
                item_json,
                data_hash,
            )
        )
        self.assertFalse(
            self.repository.record_item(
                run_id,
                page_id,
                "https://example.com/",
                item_json,
                data_hash,
            )
        )

    def test_page_error_is_recorded_and_crawl_continues(self):
        html_pages = {
            "https://example.com/": FetchResult(
                '<html><body><main>First</main>'
                '<a rel="next" href="/page-2">Next</a></body></html>',
                200,
            ),
            "https://example.com/page-2": FetchResult(
                "<html><body><main>Second</main></body></html>",
                200,
            ),
        }
        run_id = self.repository.start_run("https://example.com/")

        with patch(
            "scraper.crawler.fetch_url",
            side_effect=lambda url, timeout, user_agent: html_pages[url],
        ), patch(
            "scraper.crawler.extract_items",
            side_effect=[
                ValueError("invalid extraction"),
                [{"title": "Second", "text": "Second"}],
            ],
        ):
            result = crawl_url(
                "https://example.com/",
                self.repository,
                run_id,
                self.config,
                self.logger,
            )

        self.assertEqual(result.pages_scraped, 2)
        self.assertEqual(result.items_scraped, 1)
        self.assertEqual(result.errors_count, 1)
        self.assertEqual(
            self.repository.connection.execute(
                "SELECT COUNT(*) FROM scrape_errors"
            ).fetchone()[0],
            1,
        )


if __name__ == "__main__":
    unittest.main()
