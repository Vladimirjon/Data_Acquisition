"""Offline tests for the M3 classical extractor."""

import csv
from pathlib import Path

import pytest

from books_scraping_ri.classical_scraper import extract_book

FIXTURES_DIR = Path(__file__).parent / "fixtures"
SOURCE_URL = "https://books.toscrape.com/catalogue/lanterns-of-the-north_101/index.html"
PAGE = (FIXTURES_DIR / "html" / "book_c6019083101c.html").read_text(encoding="utf-8")
MAIN_FIELDS = {"title", "price", "currency", "rating", "available_stock"}
TABLE_FIELDS = {"book_id", "number_of_reviews"}

with (FIXTURES_DIR / "artifacts" / "books_classical.csv").open(
    encoding="utf-8", newline=""
) as file:
    EXPECTED_ROWS = list(csv.DictReader(file))


def extract_changed(*changes: tuple[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Extract the first fixture after replacing the first occurrence of each text."""
    page = PAGE
    for old, new in changes:
        assert old in page
        page = page.replace(old, new, 1)
    return extract_book(page.encode("utf-8"), SOURCE_URL)


def assert_only_changed(result: tuple[dict, dict], changed: dict, causes: dict) -> None:
    baseline, _ = extract_book(PAGE.encode("utf-8"), SOURCE_URL)
    assert result == (baseline | changed, causes)


@pytest.mark.parametrize("row", EXPECTED_ROWS, ids=lambda row: row["doc_id"])
def test_fixtures_match_contract_artifact(row: dict[str, str]) -> None:
    content = (FIXTURES_DIR / "html" / f"{row['doc_id']}.html").read_bytes()
    values, errors = extract_book(content, row["source_url"])
    assert values == {field: row[field] for field in values}
    assert list(values) == list(row)[1:11]
    assert errors == {}


@pytest.mark.parametrize(
    ("old", "new", "fields", "cause"),
    [
        ('class="product_main"', 'class="other"', MAIN_FIELDS, "missing_container"),
        ('id="product_gallery"', 'id="other"', {"image_url"}, "missing_container"),
        ('class="breadcrumb"', 'class="other"', {"category"}, "missing_container"),
        ("<h1>Lanterns of the North</h1>", "", {"title"}, "missing_element"),
        ("h1>Lanterns of the North</h1", "h1> &nbsp; </h1", {"title"}, "empty_value"),
        ("<h1>", "<h1>Other</h1><h1>", {"title"}, "ambiguous"),
        ("<th>UPC</th>", "<th>Code</th>", {"book_id"}, "missing_element"),
        ("<td>0011223344556677</td>", "", {"book_id"}, "missing_element"),
        ("<td>0011223344556677</td>", "<td></td>", {"book_id"}, "empty_value"),
        ("<tr><th>UPC", "<tr><th>UPC</th><td>1</td></tr><tr><th>UPC", {"book_id"}, "ambiguous"),
        ("<p>Field", "<div></div><p>Field", {"description"}, "missing_element"),
        ('id="product_description"', 'id="other"', {"description"}, "missing_element"),
        ('src="../../media/cache/aa/bb/lanterns.jpg"', "", {"image_url"}, "empty_value"),
        ("star-rating Four", "star-rating", {"rating"}, "invalid_value"),
        ("star-rating Four", "star-rating Six", {"rating"}, "invalid_value"),
        ("star-rating Four", "star-rating Four Five", {"rating"}, "invalid_value"),
        ("<td>0</td>", "<td>many</td>", {"number_of_reviews"}, "invalid_value"),
        ("<td>0</td>", "<td>-1</td>", {"number_of_reviews"}, "invalid_value"),
        ("<td>0</td>", "<td>\u0663</td>", {"number_of_reviews"}, "invalid_value"),
    ],
)
def test_failed_fields_are_isolated(old: str, new: str, fields: set[str], cause: str) -> None:
    result = extract_changed((old, new))
    assert_only_changed(result, dict.fromkeys(fields, ""), dict.fromkeys(fields, cause))


def test_missing_table_only_affects_its_fields() -> None:
    start, rest = PAGE.split("<table", 1)
    page = start + rest.split("</table>", 1)[1]
    result = extract_book(page.encode("utf-8"), SOURCE_URL)
    causes = dict.fromkeys(TABLE_FIELDS, "missing_container")
    assert_only_changed(result, dict.fromkeys(TABLE_FIELDS, ""), causes)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('<li><a href="../../index.html">Home</a></li>', ""),
        ("<li><a", "<li>Extra</li><li><a"),
        (">Books</a>", ">Music</a>"),
    ],
)
def test_changed_breadcrumb_is_rejected(old: str, new: str) -> None:
    result = extract_changed((old, new))
    assert_only_changed(result, {"category": ""}, {"category": "unexpected_structure"})


@pytest.mark.parametrize(
    ("text", "price", "currency"),
    [
        ("£0.00", "0.00", "GBP"),
        ("£&nbsp;1,234.5", "1234.50", "GBP"),
        ("£20", "20.00", "GBP"),
        ("$24.50", "24.50", ""),
        ("24.50", "24.50", ""),
    ],
)
def test_valid_prices(text: str, price: str, currency: str) -> None:
    result = extract_changed(("£24.50", text))
    causes = {} if currency else {"currency": "invalid_value"}
    assert_only_changed(result, {"price": price, "currency": currency}, causes)


@pytest.mark.parametrize(
    "text",
    [
        "-£5.00",
        "£-5.00",
        "\u22125.00",
        "£5.001",
        "£24,50",
        "£0,500",
        "£1,23.00",
        "Â£24.50",
        "£1 £2",
        "NaN",
        "Free",
    ],
)
def test_invalid_prices_are_not_repaired(text: str) -> None:
    result = extract_changed(("£24.50", text))
    fields = ("price", "currency")
    causes = dict.fromkeys(fields, "invalid_value")
    assert_only_changed(result, dict.fromkeys(fields, ""), causes)


@pytest.mark.parametrize(
    ("text", "stock", "cause"),
    [
        ("In stock (0 available)", "0", None),
        ("\n  In stock\n (3   available) ", "3", None),
        ("In stock", "", "quantity_not_shown"),
        ("Out of stock", "", "quantity_not_shown"),
        ("In stock ()", "", "quantity_not_shown"),
        ("In stock (five available)", "", "invalid_value"),
        ("In stock (1,000 available)", "", "invalid_value"),
        ("In stock (-3 available)", "", "invalid_value"),
        ("In stock (½ available)", "", "invalid_value"),
    ],
)
def test_stock_distinguishes_zero_from_unknown(text: str, stock: str, cause: str | None) -> None:
    result = extract_changed(("In stock (15 available)", text))
    causes = {"available_stock": cause} if cause else {}
    assert_only_changed(result, {"available_stock": stock}, causes)


@pytest.mark.parametrize(
    ("src", "expected", "cause"),
    [
        ("//cdn.example.org/a.jpg", "https://cdn.example.org/a.jpg", None),
        ("/media/a.jpg", "https://books.toscrape.com/media/a.jpg", None),
        ("  ", "", "empty_value"),
        ("http://books.toscrape.com/a.jpg", "", "invalid_value"),
        ("data:image/png;base64,AAAA", "", "invalid_value"),
        ("https://[bad/a.jpg", "", "invalid_value"),
        ("https://books.toscrape.com:abc/a.jpg", "", "invalid_value"),
        ("https://foo bar/a.jpg", "", "invalid_value"),
        ("https://foo\u00a0bar/a.jpg", "", "invalid_value"),
        ("https://foo\u000bbar/a.jpg", "", "invalid_value"),
        ("/media/a b.jpg", "", "invalid_value"),
        ("/media/a\tb.jpg", "", "invalid_value"),
        (" \u00a0/media/a.jpg\t ", "https://books.toscrape.com/media/a.jpg", None),
    ],
)
def test_image_url_is_absolute_https_or_empty(src: str, expected: str, cause: str | None) -> None:
    result = extract_changed(("../../media/cache/aa/bb/lanterns.jpg", src))
    assert_only_changed(result, {"image_url": expected}, {"image_url": cause} if cause else {})


def test_text_is_clean_and_complete() -> None:
    body = (
        "A <b>bo</b>ld&nbsp;start<br>next\r\n line &lt;tag&gt; "
        "<!-- hidden -->日本 🙂 e\u0301 ...more"
    )
    title = "Long title " * 200
    values, errors = extract_changed(("<p>Field", f"<p>{body} Field"), ("<h1>", f"<h1>{title}"))
    assert values["description"] == (
        "A bold start next line <tag> 日本 🙂 e\u0301 ...more Field journal describing "
        "coastal lighthouses, winter ferries, and quiet northern harbors."
    )
    assert values["title"] == title + "Lanterns of the North"
    assert errors == {}


def test_huge_numbers_do_not_break_the_book() -> None:
    digits = "9" * 5000
    result = extract_changed(
        ("(15 available)", f"(00{digits} available)"),
        ("<td>0</td>", f"<td>{digits}</td>"),
        ("£24.50", f"£{digits}.5"),
    )
    changed = {"available_stock": digits, "number_of_reviews": digits, "price": f"{digits}.50"}
    assert_only_changed(result, changed, {})


def test_outer_table_does_not_duplicate_information_rows() -> None:
    result = extract_changed(
        ('<table class="table table-striped">', "<table><tr><td><table>"),
        ("</table>", "</table></td></tr></table>"),
    )
    assert_only_changed(result, {}, {})


def test_labels_are_compared_after_cleaning() -> None:
    result = extract_changed(
        ("<th>UPC</th>", "<th> UPC\n</th>"), ("<th>Number of", "<th>Number<br>of")
    )
    assert_only_changed(result, {}, {})
    _, errors = extract_changed(
        ('id="product_description"', ""), ("Product Description", "Product<br>Description")
    )
    assert errors == {"description": "missing_element"}


def test_encoding_is_strict_utf8_with_optional_bom() -> None:
    baseline = extract_book(PAGE.encode("utf-8"), SOURCE_URL)
    assert extract_book(PAGE.encode("utf-8-sig"), SOURCE_URL) == baseline
    assert extract_changed(('charset="utf-8"', 'charset="iso-8859-1"')) == baseline
    values, errors = extract_book(PAGE.encode("latin-1"), SOURCE_URL)
    assert set(values.values()) == {""}
    assert set(errors.values()) == {"invalid_encoding"}
    assert set(errors) == set(values)


@pytest.mark.parametrize("content", [b"", b"<html></html>", b"not html"])
def test_unrelated_content_never_raises(content: bytes) -> None:
    values, errors = extract_book(content, SOURCE_URL)
    assert set(values.values()) == {""}
    assert errors == dict.fromkeys(set(values) - {"description"}, "missing_container")
