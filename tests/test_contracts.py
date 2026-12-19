"""Offline tests verifying data contracts, fixtures, and selectors."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import pytest
from bs4 import BeautifulSoup
from lxml import html as lxml_html

FIXTURES_DIR = Path(__file__).parent / "fixtures"
HTML_DIR = FIXTURES_DIR / "html"
ARTIFACTS_DIR = FIXTURES_DIR / "artifacts"

BOOK_PATH_RE = re.compile(r"^/catalogue/[^/]+_\d+/index\.html$")
RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
STOCK_RE = re.compile(r"\((\d+)\s+available\)")

ALLOWED_CRAWL_STATUSES = {
    "ok",
    "skipped_existing",
    "http_error",
    "timeout",
    "connection_error",
    "redirect_rejected",
    "non_html",
    "invalid_html",
    "blocked",
    "write_error",
}

EXPECTED_CSV_COLUMNS: dict[str, list[str]] = {
    "urls.csv": ["doc_id", "source_url", "catalogue_url", "discovered_at"],
    "crawl_log.csv": [
        "doc_id",
        "source_url",
        "final_url",
        "status",
        "http_status",
        "fetched_at",
        "elapsed_ms",
        "bytes",
        "html_path",
        "sha256",
        "error",
    ],
    "books_classical.csv": [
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
    ],
    "books_llm.csv": [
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
    ],
    "queries.csv": ["query_id", "query_text", "information_need"],
    "qrels_50.csv": ["query_id", "doc_id", "relevance"],
    "rankings_bm25_b50.csv": ["query_id", "doc_id", "rank", "score", "corpus", "model"],
}

EXPECTED_JSONL_KEYS: dict[str, set[str]] = {
    "llm_evidence.jsonl": {
        "doc_id",
        "model",
        "prompt_version",
        "validation_status",
        "retries",
        "latency_s",
        "input_tokens",
        "output_tokens",
        "evidence",
        "errors",
    },
    "books_enriched.jsonl": {
        "doc_id",
        "primary_topic",
        "secondary_topics",
        "keywords",
        "target_audience",
        "evidence",
        "validation_status",
        "errors",
    },
    "corpus_b50.jsonl": {"doc_id", "text"},
}


def normalize_book_url(base_url: str, href: str) -> str:
    """Resolve and normalize a book URL according to docs/data_dictionary.md §1."""
    parts = urlsplit(urljoin(base_url, href))
    host = (parts.hostname or "").lower()
    if host != "books.toscrape.com" or parts.port not in (None, 80, 443):
        raise ValueError(f"Invalid host or port: {parts.netloc}")
    if not BOOK_PATH_RE.match(parts.path):
        raise ValueError(f"Invalid book path: {parts.path}")
    return urlunsplit(("https", host, parts.path, "", ""))


def compute_doc_id(normalized_url: str) -> str:
    """Compute deterministic doc_id from a normalized UTF-8 book URL."""
    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:12]
    return f"book_{digest}"


def read_csv_rows(name: str) -> tuple[list[str], list[dict[str, str]]]:
    with (ARTIFACTS_DIR / name).open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def read_jsonl_rows(name: str) -> list[dict]:
    lines = (ARTIFACTS_DIR / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


def test_fixtures_are_utf8_and_lf() -> None:
    files = list(HTML_DIR.glob("*.html")) + list(ARTIFACTS_DIR.glob("*"))
    assert len(files) == 15
    for path in files:
        raw = path.read_bytes()
        assert b"\r" not in raw, f"{path.name} contains CR"
        raw.decode("utf-8")


def test_doc_id_algorithm_and_real_vector() -> None:
    real_url = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    assert compute_doc_id(real_url) == "book_8496bf8dba16"

    normalized = normalize_book_url(
        "http://BOOKS.TOSCRAPE.COM:80/catalogue/page-1.html",
        "a-light-in-the-attic_1000/index.html?ref=nav#top",
    )
    assert normalized == real_url

    with pytest.raises(ValueError):
        normalize_book_url(
            "https://books.toscrape.com/",
            "catalogue/category/books/mystery_3/index.html",
        )
    with pytest.raises(ValueError):
        normalize_book_url(
            "https://example.com/catalogue/page-1.html",
            "a-light-in-the-attic_1000/index.html",
        )
    with pytest.raises(ValueError):
        normalize_book_url(
            "https://books.toscrape.com:8443/catalogue/page-1.html",
            "a-light-in-the-attic_1000/index.html",
        )


def test_csv_and_jsonl_schemas() -> None:
    for filename, expected_cols in EXPECTED_CSV_COLUMNS.items():
        header, rows = read_csv_rows(filename)
        assert header == expected_cols, f"Column mismatch in {filename}"
        assert rows, f"{filename} must not be empty"

    for filename, expected_keys in EXPECTED_JSONL_KEYS.items():
        rows = read_jsonl_rows(filename)
        assert rows, f"{filename} must not be empty"
        for row in rows:
            assert set(row.keys()) == expected_keys, f"Key mismatch in {filename}"


def test_urls_and_crawl_log_coherence() -> None:
    _, url_rows = read_csv_rows("urls.csv")
    url_map = {row["doc_id"]: row["source_url"] for row in url_rows}
    assert len(url_map) == len(url_rows)
    for doc_id, source_url in url_map.items():
        assert compute_doc_id(normalize_book_url(source_url, "")) == doc_id

    _, log_rows = read_csv_rows("crawl_log.csv")
    last_status: dict[str, dict[str, str]] = {}
    for row in log_rows:
        assert row["doc_id"] in url_map
        assert row["source_url"] == url_map[row["doc_id"]]
        assert row["status"] in ALLOWED_CRAWL_STATUSES
        last_status[row["doc_id"]] = row

        if row["status"] == "ok":
            assert row["error"] == ""
        elif row["status"] == "skipped_existing":
            assert row["final_url"] == ""
            assert row["http_status"] == ""
            assert row["elapsed_ms"] == ""
            assert row["error"] == ""
        else:
            assert row["bytes"] == ""
            assert row["html_path"] == ""
            assert row["sha256"] == ""

        if row["status"] in {"ok", "skipped_existing"}:
            html_file = HTML_DIR / Path(row["html_path"]).name
            raw = html_file.read_bytes()
            assert int(row["bytes"]) == len(raw)
            assert row["sha256"] == hashlib.sha256(raw).hexdigest()

    assert set(last_status.keys()) == set(url_map.keys())
    assert all(r["status"] in {"ok", "skipped_existing"} for r in last_status.values())


def test_cross_artifact_references_and_null_vs_zero() -> None:
    _, url_rows = read_csv_rows("urls.csv")
    expected_ids = {row["doc_id"] for row in url_rows}

    _, classical_rows = read_csv_rows("books_classical.csv")
    _, llm_rows = read_csv_rows("books_llm.csv")
    assert {r["doc_id"] for r in classical_rows} == expected_ids
    assert {r["doc_id"] for r in llm_rows} == expected_ids

    # Distinguish empty ("") from observed zero ("0") and keep UPC as string.
    by_id = {r["doc_id"]: r for r in classical_rows}
    assert by_id["book_c6019083101c"]["book_id"] == "0011223344556677"
    assert by_id["book_c6019083101c"]["number_of_reviews"] == "0"
    assert by_id["book_214ad77593af"]["description"] == ""
    assert by_id["book_214ad77593af"]["number_of_reviews"] == "0"

    for jsonl_name in ("llm_evidence.jsonl", "books_enriched.jsonl", "corpus_b50.jsonl"):
        rows = read_jsonl_rows(jsonl_name)
        assert {r["doc_id"] for r in rows} == expected_ids

    _, query_rows = read_csv_rows("queries.csv")
    query_ids = {r["query_id"] for r in query_rows}
    _, qrel_rows = read_csv_rows("qrels_50.csv")
    for row in qrel_rows:
        assert row["query_id"] in query_ids
        assert row["doc_id"] in expected_ids
        assert row["relevance"] in {"0", "1", "2"}

    _, ranking_rows = read_csv_rows("rankings_bm25_b50.csv")
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in ranking_rows:
        assert row["query_id"] in query_ids
        assert row["doc_id"] in expected_ids
        assert row["corpus"] == "B50"
        assert row["model"] == "bm25"
        grouped.setdefault(row["query_id"], []).append(row)

    for qid, q_rows in grouped.items():
        ranks = [int(r["rank"]) for r in q_rows]
        assert ranks == list(range(1, len(q_rows) + 1)), f"Non-consecutive ranks for {qid}"
        ordered = sorted(q_rows, key=lambda r: (-float(r["score"]), r["doc_id"]))
        assert [r["doc_id"] for r in q_rows] == [r["doc_id"] for r in ordered]


def test_catalogue_selectors_discover_urls_and_pagination() -> None:
    page1_url = "https://books.toscrape.com/catalogue/page-1.html"
    page2_url = "https://books.toscrape.com/catalogue/page-2.html"

    soup1 = BeautifulSoup((HTML_DIR / "catalogue_page_1.html").read_bytes(), "lxml")
    next1 = soup1.select_one("li.next a")
    assert next1 is not None
    assert urljoin(page1_url, str(next1["href"])) == page2_url
    links1 = [
        normalize_book_url(page1_url, str(a["href"]))
        for a in soup1.select("article.product_pod a[title]")
    ]

    soup2 = BeautifulSoup((HTML_DIR / "catalogue_page_2.html").read_bytes(), "lxml")
    assert soup2.select_one("li.next a") is None
    links2 = [
        normalize_book_url(page2_url, str(a["href"]))
        for a in soup2.select("article.product_pod a[title]")
    ]

    _, url_rows = read_csv_rows("urls.csv")
    assert links1 + links2 == [row["source_url"] for row in url_rows]


def test_book_selectors_match_main_book_not_recently_viewed() -> None:
    _, classical_rows = read_csv_rows("books_classical.csv")
    for expected in classical_rows:
        raw = (HTML_DIR / f"{expected['doc_id']}.html").read_bytes()
        soup = BeautifulSoup(raw, "lxml")
        tree = lxml_html.fromstring(raw)

        product_main = soup.select_one(".product_main")
        assert product_main is not None

        title = product_main.select_one("h1").get_text(strip=True)
        price_text = product_main.select_one(".price_color").get_text(strip=True)
        currency = "GBP" if price_text.startswith("£") else ""
        price = price_text.lstrip("£")

        rating_classes = product_main.select_one(".star-rating")["class"]
        rating = str(next(RATING_WORDS[c] for c in rating_classes if c in RATING_WORDS))

        avail_text = product_main.select_one(".availability").get_text(" ", strip=True)
        stock_match = STOCK_RE.search(avail_text)
        available_stock = stock_match.group(1) if stock_match else ""

        category = soup.select_one("ul.breadcrumb li:nth-of-type(3) a").get_text(strip=True)
        desc_node = soup.select_one("#product_description + p")
        description = desc_node.get_text(strip=True) if desc_node else ""

        upc = tree.xpath("normalize-space(//table//tr[normalize-space(th)='UPC']/td)")
        reviews = tree.xpath(
            "normalize-space(//table//tr[normalize-space(th)='Number of reviews']/td)"
        )

        img_src = str(soup.select_one("#product_gallery img")["src"])
        image_url = urljoin(expected["source_url"], img_src)

        assert title == expected["title"]
        assert price == expected["price"]
        assert currency == expected["currency"]
        assert rating == expected["rating"]
        assert available_stock == expected["available_stock"]
        assert category == expected["category"]
        assert description == expected["description"]
        assert upc == expected["book_id"]
        assert reviews == expected["number_of_reviews"]
        assert image_url == expected["image_url"]

    # Explicitly confirm fixture 1 contains distracting recently-viewed items.
    soup_recent = BeautifulSoup((HTML_DIR / "book_c6019083101c.html").read_bytes(), "lxml")
    assert len(soup_recent.select(".price_color")) == 3
    assert len(soup_recent.select(".product_main .price_color")) == 1
