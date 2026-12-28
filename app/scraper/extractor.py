import hashlib
import json

from bs4 import BeautifulSoup


def extract_items(html):
    if not isinstance(html, str) or not html.strip():
        raise ValueError("HTML content is empty")

    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    content_root = soup.find("main") or soup.find("body") or soup
    text = " ".join(content_root.stripped_strings)

    if not title and not text:
        return []

    return [{"title": title, "text": text}]


def canonicalize_item(item):
    if not isinstance(item, dict):
        raise ValueError("Extracted item must be a dictionary")

    try:
        item_json = json.dumps(
            item,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("Extracted item is not valid JSON") from exc

    if not any(
        isinstance(value, str) and value.strip()
        for value in item.values()
    ):
        raise ValueError("Extracted item has no non-empty string value")

    data_hash = hashlib.sha256(item_json.encode("utf-8")).hexdigest()
    return item_json, data_hash
