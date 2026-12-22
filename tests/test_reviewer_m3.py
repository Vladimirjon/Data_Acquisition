"""Independent offline M3 reviewer checks using fabricated product pages."""

import csv
import hashlib
import json
import socket
from html import escape

import pytest

from books_scraping_ri import classical_scraper, crawler, downloader

SOURCE = "https://books.toscrape.com/catalogue/reviewer-book_201/index.html"
STAMP = "2026-12-22T08:00:00Z"
FIELDS = (
    "doc_id",
    "book_id",
    "title",
    "category",
    "description",
    "price",
    "currency",
    "rating",
    "available_stock",
    "number_of_reviews",
    "image_url",
    "source_url",
    "scraped_at",
)
EXPECTED = {
    "book_id": "000782",
    "title": "Reviewer Book",
    "category": "Science & Technology",
    "description": "A field guide & notebook.",
    "price": "12.30",
    "currency": "GBP",
    "rating": "5",
    "available_stock": "0",
    "number_of_reviews": "0",
    "image_url": "https://books.toscrape.com/media/reviewer/cover.jpg",
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("M3 review must not use the network")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def page(
    *,
    title="Reviewer Book",
    price="£12.3",
    rating='<p class="star-rating Five"></p>',
    stock="In stock (0 available)",
    description='<div id="product_description"><h2>Product Description</h2></div>'
    "<p>A field guide &amp; notebook.</p>",
    image="../../media/reviewer/cover.jpg",
    main_class="product_main",
    title_tag="h1",
    gallery_id="product_gallery",
):
    # The unrelated catalogue item intentionally appears before the main book.
    return (
        "<!doctype html><html><head><meta charset='utf-8'></head><body>"
        '<article class="product_pod"><h1>Unrelated title</h1>'
        '<p class="price_color">£99.99</p><p class="star-rating One"></p>'
        '<p class="availability">In stock (7 available)</p>'
        '<img src="/other.jpg"></article>'
        '<ul class="breadcrumb"><li><a>Home</a></li><li><a>Books</a></li>'
        "<li><a>Science &amp; Technology</a></li><li>Current book</li></ul>"
        f'<div id="{gallery_id}"><img src="{escape(image, quote=True)}"></div>'
        f'<div class="{main_class}"><{title_tag}>{escape(title)}</{title_tag}>'
        f'<p class="price_color">{escape(price)}</p>{rating}'
        f'<p class="availability">{escape(stock)}</p></div>'
        f"{description}"
        "<table><tr><th>Number of reviews</th><td>0</td></tr>"
        "<tr><th>Price (incl. tax)</th><td>£12.30</td></tr>"
        "<tr><th>UPC</th><td>000782</td></tr></table></body></html>"
    ).encode()


def extract(**kwargs):
    return classical_scraper.extract_book(page(**kwargs), SOURCE)


def test_scopes_main_product_and_preserves_upc_as_text():
    values, errors = extract()
    assert values == EXPECTED
    assert errors == {}


@pytest.mark.parametrize(
    ("displayed", "price", "currency", "errors"),
    [
        ("£ 73.4", "73.40", "GBP", {}),
        ("£0", "0.00", "GBP", {}),
        ("£2,345.67", "2345.67", "GBP", {}),
        ("€8.25", "8.25", "", {"currency": "invalid_value"}),
        ("8.2", "8.20", "", {"currency": "invalid_value"}),
        ("£12,34", "", "", {"price": "invalid_value", "currency": "invalid_value"}),
        ("£0.001", "", "", {"price": "invalid_value", "currency": "invalid_value"}),
    ],
)
def test_price_and_currency_are_independent(displayed, price, currency, errors):
    values, actual_errors = extract(price=displayed)
    assert values == EXPECTED | {"price": price, "currency": currency}
    assert actual_errors == errors


def test_long_unicode_title_and_literal_description_are_not_truncated():
    title = "Crónicas de José — 日本語 " * 35 + "Final e\u0301"
    description = (
        '<div id="product_description"><h2>Product Description</h2></div>'
        "<p>  Ciénaga&nbsp;&amp; <em>río</em><br>日本語 — e\u0301  ...more </p>"
    )
    values, errors = extract(title=title, description=description)
    assert values == EXPECTED | {
        "title": title,
        "description": "Ciénaga & río 日本語 — e\u0301 ...more",
    }
    assert errors == {}


def test_absent_optional_description_is_not_an_error():
    values, errors = extract(description="")
    assert values == EXPECTED | {"description": ""}
    assert errors == {}


def test_visible_description_heading_with_changed_id_is_a_reportable_error():
    values, errors = extract(
        description='<div id="details"><h2>Product Description</h2></div><p>Text</p>'
    )
    assert values == EXPECTED | {"description": ""}
    assert errors == {"description": "missing_element"}


@pytest.mark.parametrize(
    ("rating", "expected", "cause"),
    [
        ("", "", "missing_element"),
        ('<p class="star-rating"></p>', "", "invalid_value"),
        ('<p class="star-rating Five Two"></p>', "", "invalid_value"),
        ('<p class="star-rating Three"></p>', "3", None),
    ],
)
def test_rating_missing_or_ambiguous_does_not_touch_other_fields(rating, expected, cause):
    values, errors = extract(rating=rating)
    assert values == EXPECTED | {"rating": expected}
    assert errors == ({"rating": cause} if cause else {})


@pytest.mark.parametrize(
    ("stock", "expected", "cause"),
    [
        ("In stock (0 available)", "0", None),
        ("Out of stock", "", "quantity_not_shown"),
        ("In stock (11 available)", "11", None),
        ("In stock (eleven available)", "", "invalid_value"),
    ],
)
def test_unknown_stock_is_not_zero(stock, expected, cause):
    values, errors = extract(stock=stock)
    assert values == EXPECTED | {"available_stock": expected}
    assert errors == ({"available_stock": cause} if cause else {})


@pytest.mark.parametrize(
    ("src", "expected", "cause"),
    [
        ("../covers/review.jpg", "https://books.toscrape.com/catalogue/covers/review.jpg", None),
        ("//images.example.org/review.png", "https://images.example.org/review.png", None),
        ("http://images.example.org/review.png", "", "invalid_value"),
        ("../../media/my cover.png", "", "invalid_value"),
        ("", "", "empty_value"),
    ],
)
def test_cover_uses_document_url_without_network(src, expected, cause):
    values, errors = extract(image=src)
    assert values == EXPECTED | {"image_url": expected}
    assert errors == ({"image_url": cause} if cause else {})


def test_template_changes_do_not_fall_back_to_unrelated_items():
    values, errors = extract(main_class="new-main", gallery_id="new-gallery")
    missing = ("title", "price", "currency", "rating", "available_stock", "image_url")
    assert values == EXPECTED | dict.fromkeys(missing, "")
    assert errors == dict.fromkeys(missing, "missing_container")


def test_title_tag_change_only_invalidates_title():
    values, errors = extract(title_tag="h2")
    assert values == EXPECTED | {"title": ""}
    assert errors == {"title": "missing_element"}


def test_invalid_utf8_preserves_schema_and_isolates_all_fields():
    values, errors = classical_scraper.extract_book(b"\xff" + page(), SOURCE)
    assert values == dict.fromkeys(EXPECTED, "")
    assert errors == dict.fromkeys(EXPECTED, "invalid_encoding")


def write_rows(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def stage_capture(root, index, content):
    url = f"https://books.toscrape.com/catalogue/reviewer-book_{index}/index.html"
    doc_id = crawler.compute_doc_id(url)
    relative = downloader.BOOKS_PATH / f"{doc_id}.html"
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    manifest = {
        "doc_id": doc_id,
        "source_url": url,
        "catalogue_url": "https://books.toscrape.com/",
        "discovered_at": STAMP,
    }
    log = {
        "doc_id": doc_id,
        "source_url": url,
        "final_url": url,
        "status": "ok",
        "http_status": "200",
        "fetched_at": STAMP,
        "elapsed_ms": "12",
        "bytes": str(len(content)),
        "html_path": relative.as_posix(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "error": "",
    }
    return manifest, log


def test_end_to_end_verified_partial_duplicate_and_tampered_captures(tmp_path, monkeypatch):
    first, log1 = stage_capture(tmp_path, 203, page(title="First", description=""))
    second, log2 = stage_capture(tmp_path, 201, page(title="Second", rating=""))
    third, log3 = stage_capture(tmp_path, 202, page(title="Third"))
    write_rows(tmp_path / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, [first, second, third])
    write_rows(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, [log3, log2, log1])

    corrupt = tmp_path / log3["html_path"]
    original = corrupt.read_bytes()
    changed = original.replace(b"Third", b"Other", 1)
    assert len(changed) == len(original) and changed != original
    corrupt.write_bytes(changed)
    monkeypatch.setattr(classical_scraper, "_scraped_at", lambda: STAMP)

    assert classical_scraper.extract_all(tmp_path) == 0
    output = tmp_path / "data/processed/books_classical.csv"
    report_path = tmp_path / "data/processed/classical_report.json"
    with output.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert tuple(reader.fieldnames) == FIELDS
        rows = list(reader)
    assert [row["doc_id"] for row in rows] == [first["doc_id"], second["doc_id"]]
    assert [row["source_url"] for row in rows] == [first["source_url"], second["source_url"]]
    assert [row["title"] for row in rows] == ["First", "Second"]
    assert [row["book_id"] for row in rows] == ["000782", "000782"]
    assert [row["description"] for row in rows] == ["", EXPECTED["description"]]
    assert [row["rating"] for row in rows] == ["5", ""]
    assert all(row["available_stock"] == row["number_of_reviews"] == "0" for row in rows)
    assert all(row["scraped_at"] == STAMP for row in rows)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["counts"] == {
        "manifest": 3,
        "rows": 2,
        "missing_captures": 1,
        "partial_rows": 1,
    }
    assert report["missing_captures"] == [third["doc_id"]]
    assert report["field_errors"] == [
        {"doc_id": second["doc_id"], "field": "rating", "cause": "missing_element"}
    ]
    assert report["null_counts"] == dict.fromkeys(EXPECTED, 0) | {
        "description": 1,
        "rating": 1,
    }
    assert report["duplicate_book_ids"] == [
        {"book_id": "000782", "doc_ids": [first["doc_id"], second["doc_id"]]}
    ]
    for path in (output, report_path):
        content = path.read_bytes()
        assert content.endswith(b"\n") and b"\r" not in content
        assert not content.startswith(b"\xef\xbb\xbf")
        content.decode("utf-8")

    before = [path.read_bytes() for path in (output, report_path)]
    assert classical_scraper.extract_all(tmp_path) == 0
    assert [path.read_bytes() for path in (output, report_path)] == before
