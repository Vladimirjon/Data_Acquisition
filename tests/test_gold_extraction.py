"""Checks of the human gold standard against its contract and the stored captures.

They catch slips such as truncated selections. They do not replace the human annotation and
never read the output of M3 or M4.
"""

import csv
import re
from pathlib import Path
from urllib.parse import urljoin

import pytest
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data/gold_standard/gold_extraction.csv"
SAMPLE = ROOT / "data/gold_standard/sample_50.csv"
COLUMNS = [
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
]
FORMATS = {
    "book_id": r"[0-9a-f]{16}",
    "price": r"\d+\.\d{2}",
    "currency": "GBP",
    "rating": "[1-5]",
    "available_stock": "[0-9]+",
    "number_of_reviews": "[0-9]+",
    "image_url": r"https://books\.toscrape\.com/media/\S+",
}
RATING_WORDS = ("One", "Two", "Three", "Four", "Five")


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def mismatches(row: dict[str, str], source_url: str) -> set[str]:
    """Return the fields whose value is not the complete one shown in the capture."""
    html = (ROOT / f"data/raw/books/{row['doc_id']}.html").read_bytes().decode("utf-8")
    soup = BeautifulSoup(html, "lxml")
    main = soup.select_one(".product_main")
    table = {th.get_text(): clean(th.find_next("td").get_text()) for th in soup.select("table th")}
    heading = soup.find(id="product_description")
    description = clean(heading.find_next("p").get_text()) if heading else ""
    rating = RATING_WORDS[int(row["rating"]) - 1]
    matches = {
        "book_id": row["book_id"] == table["UPC"],
        "title": row["title"] == clean(main.h1.get_text()),
        "category": row["category"] == clean(soup.select(".breadcrumb li")[2].get_text()),
        "description": row["description"] == description,
        "price": f"£{row['price']}" == clean(main.select_one(".price_color").get_text()),
        "currency": row["currency"] == "GBP" and "£" in main.get_text(),
        "rating": rating in main.select_one(".star-rating")["class"],
        "available_stock": f"({row['available_stock']} available)" in main.get_text(),
        "number_of_reviews": row["number_of_reviews"] == table["Number of reviews"],
        "image_url": row["image_url"]
        == urljoin(source_url, soup.select_one("#product_gallery img")["src"]),
    }
    return {field for field, equal in matches.items() if not equal}


def test_file_follows_the_contract() -> None:
    raw = GOLD.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in raw
    assert raw.decode("utf-8").splitlines()[0] == ",".join(COLUMNS)


def test_rows_are_the_sample_in_order() -> None:
    sample = [row["doc_id"] for row in read_rows(SAMPLE)]
    assert len(set(sample)) == 50
    assert [row["doc_id"] for row in read_rows(GOLD)] == sample


def test_values_follow_their_format() -> None:
    for row in read_rows(GOLD):
        assert None not in row and None not in row.values(), row["doc_id"]
        for field, pattern in FORMATS.items():
            assert re.fullmatch(pattern, row[field]), (row["doc_id"], field, row[field])
        for field in ("title", "category", "description"):
            assert row[field] == clean(row[field]), (row["doc_id"], field)
            assert row[field] or field == "description", (row["doc_id"], field)


def test_values_match_the_captures() -> None:
    urls = {row["doc_id"]: row["source_url"] for row in read_rows(SAMPLE)}
    found = {row["doc_id"]: mismatches(row, urls[row["doc_id"]]) for row in read_rows(GOLD)}
    assert {doc_id: fields for doc_id, fields in found.items() if fields} == {}


@pytest.mark.parametrize("field", COLUMNS[1:])
def test_an_altered_value_is_detected(field: str) -> None:
    sample, row = read_rows(SAMPLE)[0], read_rows(GOLD)[0]
    altered = str(int(row[field]) % 5 + 1) if field == "rating" else row[field][1:]
    assert mismatches({**row, field: altered}, sample["source_url"]) == {field}
