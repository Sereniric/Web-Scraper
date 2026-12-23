
from bs4 import BeautifulSoup
from urllib.parse import urljoin


def get_next_page(html, current_url):
    soup = BeautifulSoup(html, "html.parser")
    next_link = soup.select_one("li.next a")
    if next_link is None:
        return None

    href = next_link.get("href")
    if not href:
        return None

    next_url = urljoin(current_url, href)
    return next_url
