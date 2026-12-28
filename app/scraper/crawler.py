import hashlib
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from scraper.fetcher import fetch_url
from scraper.extractor import canonicalize_item, extract_items


@dataclass(frozen=True)
class CrawlResult:
    pages_scraped: int
    items_scraped: int
    errors_count: int
    status: str


def validate_url(url):
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL must be a non-empty string")

    parsed = urlsplit(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("URL must use http or https")
    if not parsed.hostname:
        raise ValueError("URL must include a hostname")
    if parsed.username or parsed.password:
        raise ValueError("URL must not include credentials")

    try:
        parsed.port
    except ValueError as exc:
        raise ValueError("URL has an invalid port") from exc

    path = parsed.path or "/"
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            parsed.query,
            "",
        )
    )


def get_next_page(html, current_url):
    soup = BeautifulSoup(html, "html.parser")

    next_link = soup.select_one(
        'a[rel~="next"], li.next a, a.next'
    )

    if next_link is None:
        for link in soup.find_all("a", href=True):
            link_text = link.get_text(" ", strip=True).lower()
            if link_text in {"next", "next page"}:
                next_link = link
                break

    if next_link is None:
        return None

    href = next_link.get("href")
    if not href:
        return None

    return validate_url(urljoin(current_url, href))


def resolve_category_url(html, current_url, category):
    try:
        return validate_url(category)
    except ValueError:
        pass

    target = normalize_category(category)
    if not target:
        raise ValueError("Category name cannot be empty")

    soup = BeautifulSoup(html, "html.parser")
    matches = set()

    for link in soup.find_all("a", href=True):
        labels = (
            link.get_text(" ", strip=True),
            link.get("title"),
            link.get("aria-label"),
        )
        if target not in {
            normalize_category(label) for label in labels
        }:
            continue

        try:
            resolved_url = validate_url(
                urljoin(current_url, link["href"])
            )
        except ValueError:
            continue
        matches.add(resolved_url)

    if not matches:
        raise ValueError(f"Category not found: {category}")
    return min(
        matches,
        key=lambda url: (
            "/page/" in urlsplit(url).path,
            len(urlsplit(url).path),
            len(url),
        ),
    )


def normalize_category(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().casefold().split())


def is_in_scope(url, start_url):
    candidate = urlsplit(url)
    base = urlsplit(start_url)
    return (
        candidate.hostname == base.hostname
        and candidate.port == base.port
    )


def crawl_url(
    start_url,
    repository,
    run_id,
    config,
    logger,
    category=None,
):
    current_url = validate_url(start_url)
    visited_urls = set()
    pages_scraped = 0
    items_scraped = 0
    errors_count = 0

    if category:
        try:
            category_url = validate_url(category)
        except ValueError:
            logger.info(
                "Resolving category %r from %s",
                category,
                current_url,
            )
            try:
                discovery = fetch_url(
                    current_url,
                    timeout=config.request_timeout,
                    user_agent=config.user_agent,
                )
                category_url = resolve_category_url(
                    discovery.html,
                    current_url,
                    category,
                )
            except (RuntimeError, ValueError, TypeError) as exc:
                errors_count += 1
                repository.record_error(
                    run_id,
                    current_url,
                    type(exc).__name__,
                    str(exc),
                )
                logger.error(
                    "Failed to resolve category %r from %s: %s",
                    category,
                    current_url,
                    exc,
                    exc_info=True,
                )
                return CrawlResult(
                    pages_scraped=0,
                    items_scraped=0,
                    errors_count=errors_count,
                    status="completed",
                )

        if config.same_domain and not is_in_scope(
            category_url,
            current_url,
        ):
            error = ValueError(
                "Category URL is outside the start domain"
            )
            errors_count += 1
            repository.record_error(
                run_id,
                current_url,
                type(error).__name__,
                str(error),
            )
            logger.error(
                "Category URL is outside the start domain: %s",
                category_url,
            )
            return CrawlResult(
                pages_scraped=0,
                items_scraped=0,
                errors_count=errors_count,
                status="completed",
            )

        current_url = category_url

    while current_url and pages_scraped < config.max_pages:
        if current_url in visited_urls:
            logger.warning("Already visited URL: %s", current_url)
            break

        visited_urls.add(current_url)

        try:
            fetch_result = fetch_url(
                current_url,
                timeout=config.request_timeout,
                user_agent=config.user_agent,
            )
        except (RuntimeError, ValueError, TypeError) as exc:
            errors_count += 1
            repository.record_error(
                run_id,
                current_url,
                type(exc).__name__,
                str(exc),
            )
            logger.error(
                "Failed to fetch page %s: %s",
                current_url,
                exc,
                exc_info=True,
            )
            break

        next_url = None
        try:
            next_url = get_next_page(
                fetch_result.html,
                current_url,
            )
        except (ValueError, TypeError) as exc:
            errors_count += 1
            repository.record_error(
                run_id,
                current_url,
                type(exc).__name__,
                str(exc),
            )
            logger.error(
                "Failed to discover next page from %s: %s",
                current_url,
                exc,
                exc_info=True,
            )

        extracted_items = []
        try:
            extracted_items = extract_items(fetch_result.html)
        except (ValueError, TypeError) as exc:
            errors_count += 1
            repository.record_error(
                run_id,
                current_url,
                type(exc).__name__,
                str(exc),
            )
            logger.error(
                "Failed to extract page %s: %s",
                current_url,
                exc,
                exc_info=True,
            )

        canonical_items = []
        for item in extracted_items:
            try:
                item_json, data_hash = canonicalize_item(item)
                canonical_items.append((item_json, data_hash))
            except (ValueError, TypeError) as exc:
                errors_count += 1
                repository.record_error(
                    run_id,
                    current_url,
                    type(exc).__name__,
                    str(exc),
                )
                logger.error(
                    "Invalid extracted item from %s: %s",
                    current_url,
                    exc,
                    exc_info=True,
                )

        content_hash = hashlib.sha256(
            fetch_result.html.encode("utf-8")
        ).hexdigest()
        page_id = repository.record_page(
            run_id,
            current_url,
            fetch_result.status_code,
            content_hash,
            len(canonical_items),
        )
        pages_scraped += 1

        inserted_items = 0
        for item_json, data_hash in canonical_items:
            if repository.record_item(
                run_id,
                page_id,
                current_url,
                item_json,
                data_hash,
            ):
                inserted_items += 1

        items_scraped += inserted_items
        logger.info(
            "Scraped page %d: %s (%d valid, %d new)",
            pages_scraped,
            current_url,
            len(canonical_items),
            inserted_items,
        )
        logger.info("Scraped page count: %d", pages_scraped)

        if next_url is None:
            break

        if config.same_domain and not is_in_scope(
            next_url,
            current_url,
        ):
            logger.warning(
                "Skipping external next URL: %s",
                next_url,
            )
            break

        current_url = next_url
        if config.delay_seconds:
            time.sleep(config.delay_seconds)

    if pages_scraped >= config.max_pages:
        logger.info(
            "Maximum page count reached: %d",
            config.max_pages,
        )

    return CrawlResult(
        pages_scraped=pages_scraped,
        items_scraped=items_scraped,
        errors_count=errors_count,
        status="completed",
    )
