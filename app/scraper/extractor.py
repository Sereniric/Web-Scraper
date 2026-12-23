from bs4 import BeautifulSoup


def extract_books(html):
    soup = BeautifulSoup(html, "html.parser")

    books = soup.find_all("article", class_="product_pod")

    book_data = []

    for book in books:
        title = book.h3.a["title"]

        price = book.find(
            "p", class_="price_color"
        ).get_text(strip=True)

        availability = book.find(
            "p", class_="instock availability"
        ).get_text(strip=True)

        book_data.append({
            "title": title,
            "price": price,
            "availability": availability
        })

    return book_data
