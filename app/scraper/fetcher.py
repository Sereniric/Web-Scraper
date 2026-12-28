
from dataclasses import dataclass

import requests


@dataclass(frozen=True)
class FetchResult:
    html: str
    status_code: int


def fetch_url(
    url,
    timeout=10,
    user_agent="Web-Scraper/1.0",
):
    try:
        response = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": user_agent},
        )
        response.raise_for_status()
        return FetchResult(
            html=response.text,
            status_code=response.status_code,
        )

    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Fetching failed: {e}") from e
