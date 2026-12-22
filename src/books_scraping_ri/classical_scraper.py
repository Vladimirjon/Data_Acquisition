"""M3: Deterministic selector-based HTML book extractor."""

import re
import unicodedata
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

RATINGS = {"One": "1", "Two": "2", "Three": "3", "Four": "4", "Five": "5"}
# [0-9] instead of \d: \d also matches non-ASCII digits.
PRICE_RE = re.compile(r"([^0-9\s]?)\s*([0-9]+|[1-9][0-9]{0,2}(?:,[0-9]{3})+)(\.[0-9]{1,2})?")
STOCK_RE = re.compile(r"[^0-9()]*\(([0-9]+) available\)")
INTEGER_RE = re.compile(r"[0-9]+")


class FieldError(Exception):
    """Carries the fixed cause reported for a field that could not be extracted."""


def _only(elements: list[Tag], missing: str) -> Tag:
    if not elements:
        raise FieldError(missing)
    if len(elements) > 1:
        raise FieldError("ambiguous")
    return elements[0]


def _within(soup: BeautifulSoup, container: str, selector: str) -> Tag:
    parent = _only(soup.select(container), "missing_container")
    return _only(parent.select(selector), "missing_element")


def _clean(element: Tag) -> str:
    for line_break in element.find_all("br"):
        line_break.replace_with(" ")
    return " ".join(element.get_text().split())


def _text(element: Tag) -> str:
    text = _clean(element)
    if not text:
        raise FieldError("empty_value")
    return text


def _integer(digits: str) -> str:
    # Text only: int() raises on more than 4300 digits.
    return digits.lstrip("0") or "0"


def _table_text(soup: BeautifulSoup, header: str) -> str:
    if not soup.select_one("table"):
        raise FieldError("missing_container")
    rows = [
        row
        for row in soup.select("table tr")
        if any(_clean(cell) == header for cell in row.find_all("th", recursive=False))
    ]
    row = _only(rows, "missing_element")
    return _text(_only(row.find_all("td", recursive=False), "missing_element"))


def _title(soup: BeautifulSoup) -> str:
    return _text(_within(soup, ".product_main", "h1"))


def _category(soup: BeautifulSoup) -> str:
    breadcrumb = _only(soup.select("ul.breadcrumb"), "missing_container")
    levels = breadcrumb.find_all("li", recursive=False)
    if len(levels) != 4 or _clean(levels[1]) != "Books":
        raise FieldError("unexpected_structure")
    return _text(_only(levels[2].select("a"), "missing_element"))


def _description(soup: BeautifulSoup) -> str:
    headings = soup.select("#product_description")
    if not headings:
        # A visible heading without the expected id is a template change, not an absence.
        if any(_clean(heading) == "Product Description" for heading in soup.select("h2")):
            raise FieldError("missing_element")
        return ""  # Legitimate absence: the only empty value without a cause.
    paragraph = _only(headings, "missing_element").find_next_sibling()
    if paragraph is None or paragraph.name != "p":
        raise FieldError("missing_element")
    return _text(paragraph)


def _price_parts(soup: BeautifulSoup) -> tuple[str, str]:
    match = PRICE_RE.fullmatch(_text(_within(soup, ".product_main", ".price_color")))
    if not match:
        raise FieldError("invalid_value")
    symbol, units, cents = match.groups()
    # A sign such as U+2212 must not be mistaken for a currency symbol.
    if symbol and unicodedata.category(symbol) != "Sc":
        raise FieldError("invalid_value")
    return symbol, _integer(units.replace(",", "")) + (cents or ".").ljust(3, "0")


def _price(soup: BeautifulSoup) -> str:
    return _price_parts(soup)[1]


def _currency(soup: BeautifulSoup) -> str:
    if _price_parts(soup)[0] != "£":
        raise FieldError("invalid_value")
    return "GBP"


def _rating(soup: BeautifulSoup) -> str:
    classes = _within(soup, ".product_main", ".star-rating")["class"]
    values = {RATINGS[name] for name in classes if name in RATINGS}
    if len(values) != 1:
        raise FieldError("invalid_value")
    return values.pop()


def _available_stock(soup: BeautifulSoup) -> str:
    text = _text(_within(soup, ".product_main", ".availability"))
    match = STOCK_RE.fullmatch(text)
    if not match:
        has_digits = any(char.isnumeric() for char in text)
        raise FieldError("invalid_value" if has_digits else "quantity_not_shown")
    return _integer(match[1])


def _number_of_reviews(soup: BeautifulSoup) -> str:
    text = _table_text(soup, "Number of reviews")
    if not INTEGER_RE.fullmatch(text):
        raise FieldError("invalid_value")
    return _integer(text)


def _image_url(soup: BeautifulSoup, source_url: str) -> str:
    src = str(_within(soup, "#product_gallery", "img").get("src", "")).strip()
    if not src:
        raise FieldError("empty_value")
    try:
        url = urljoin(source_url, src)
        parts = urlsplit(url)
        _ = parts.port  # Reading it raises ValueError when the port is malformed.
    except ValueError:
        raise FieldError("invalid_value") from None
    if parts.scheme != "https" or not parts.hostname or " " in parts.netloc:
        raise FieldError("invalid_value")
    return url


def extract_book(content: bytes, source_url: str) -> tuple[dict[str, str], dict[str, str]]:
    """Return the ten extracted fields as CSV text and the cause of each failed field."""
    extractors: dict[str, Callable[[BeautifulSoup], str]] = {
        "book_id": lambda soup: _table_text(soup, "UPC"),
        "title": _title,
        "category": _category,
        "description": _description,
        "price": _price,
        "currency": _currency,
        "rating": _rating,
        "available_stock": _available_stock,
        "number_of_reviews": _number_of_reviews,
        "image_url": lambda soup: _image_url(soup, source_url),
    }
    values = dict.fromkeys(extractors, "")
    try:
        soup = BeautifulSoup(content.decode("utf-8-sig"), "lxml")
    except UnicodeDecodeError:
        return values, dict.fromkeys(extractors, "invalid_encoding")
    errors = {}
    for field, extract in extractors.items():
        try:
            values[field] = extract(soup)
        except FieldError as error:
            errors[field] = str(error)
    return values, errors
