from scraper.fetcher import fetch_url
from scraper.extractor import extract_books

url = "https://books.toscrape.com/"

html = fetch_url(url)
books = extract_books(html)

for book in books:
    print(book)