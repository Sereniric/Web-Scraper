
import time
from urllib.parse import urlparse

from scraper.fetcher import fetch_url
from scraper.extractor import extract_books


def get_next_page(html, current_url):
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    soup = BeautifulSoup(html, "html.parser")

    next_link = soup.select_one("li.next a")

    if next_link is None:
        return None

    href = next_link.get("href")
    if not href:
        return None

    return urljoin(current_url, href)

def crawl_books(start_url):
    all_books = []
    visited_urls = set()

    current_url = start_url
    base_domain = urlparse(start_url).netloc

    while current_url:

        # Prevent duplicate visits
        if current_url in visited_urls:
            print("Already visited:", current_url)
            break

        # Restrict crawling to the starting domain
        if urlparse(current_url).netloc != base_domain:
            print("External URL rejected:", current_url)
            break

        visited_urls.add(current_url)

        print("Crawling:", current_url)

        try:
            # Fetch webpage
            html = fetch_url(current_url)

            # Extract books
            books = extract_books(html)

            all_books.extend(books)

            print(f"Extracted {len(books)} books")

            # Discover next page
            next_url = get_next_page(html, current_url)

        except Exception as e:
            print(f"Failed to crawl {current_url}: {e}")
            break

        # Stop if no next page exists
        if next_url is None:
            break

        current_url = next_url

        # Respectful delay
        time.sleep(1)

    return all_books
