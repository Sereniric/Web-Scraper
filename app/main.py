from scraper.fetcher import fetch_url
from scraper.extractor import extract_books
from scraper.crawler import crawl_books

url = input("Enter the URL to scrape: ")

books = crawl_books(url)

for book in books:
    print(book)