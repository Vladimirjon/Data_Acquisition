"""Offline tests verifying data contracts, fixtures, and selectors."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import pytest
from bs4 import BeautifulSoup
from lxml import html as lxml_html

FIXTURES_DIR = Path(__file__).parent / "fixtures"
HTML_DIR = FIXTURES_DIR / "html"
ARTIFACTS_DIR = FIXTURES_DIR / "artifacts"

BOOK_URL = "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
ENRICHED_FIELDS = {
    "primary_topic": str,
    "secondary_topics": list,
    "keywords": list,
    "target_audience": str,
}
CAPTURE_FIELDS = ("html_path", "bytes", "sha256")
CAPTURE_STATUSES = {"ok", "skipped_existing"}
VALIDATION_STATUSES = {"valid", "partial", "invalid", "error"}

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
    "sample_50.csv": ["doc_id", "source_url", "annotator"],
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
    "corpus_c50.jsonl": {"doc_id", "text"},
}


def normalize_book_url(base_url: str, href: str) -> str:
    """Resolve and normalize a book URL according to docs/data_dictionary.md §1."""
    parts = urlsplit(urljoin(base_url, href))
    host = (parts.hostname or "").lower()
    default_ports = {"http": 80, "https": 443}
    if parts.scheme not in default_ports:
        raise ValueError(f"Invalid scheme: {parts.scheme}")
    if host != "books.toscrape.com" or parts.port not in (None, default_ports[parts.scheme]):
        raise ValueError(f"Invalid host or port: {parts.netloc}")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Credentials are not allowed")
    for key, _ in parse_qsl(parts.query, keep_blank_values=True):
        if not (key.startswith("utm_") or key in {"gclid", "fbclid"}):
            raise ValueError(f"Unexpected query parameter: {key}")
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
    assert files
    for path in files:
        raw = path.read_bytes()
        assert b"\r" not in raw, f"{path.name} contains CR"
        assert not raw.startswith(b"\xef\xbb\xbf")
        assert raw.endswith(b"\n")
        raw.decode("utf-8")


def test_doc_id_algorithm_and_real_vector() -> None:
    assert compute_doc_id(BOOK_URL) == "book_8496bf8dba16"


@pytest.mark.parametrize(
    ("base", "href"),
    [
        (BOOK_URL, "#top"),
        (BOOK_URL, "?utm_source=news&utm_medium=&gclid=abc&fbclid=def#top"),
        (BOOK_URL, "https://BOOKS.TOSCRAPE.COM:443/catalogue/a-light-in-the-attic_1000/index.html"),
        (
            "http://books.toscrape.com:80/catalogue/page-1.html",
            "a-light-in-the-attic_1000/index.html",
        ),
        ("http://books.toscrape.com/catalogue/page-1.html", "a-light-in-the-attic_1000/index.html"),
    ],
)
def test_normalize_book_url_accepts_local_variants(base: str, href: str) -> None:
    assert normalize_book_url(base, href) == BOOK_URL


@pytest.mark.parametrize(
    "url",
    [
        BOOK_URL.replace("https:", "ftp:"),
        BOOK_URL.replace("https:", "http:").replace(".com/", ".com:443/"),
        BOOK_URL.replace(".com/", ".com:80/"),
        BOOK_URL.replace(".com/", ".com:8443/"),
        BOOK_URL.replace(".com/", ".com:invalid/"),
        BOOK_URL.replace("://", "://user:pass@"),
        BOOK_URL.replace("://", "://user@"),
        BOOK_URL + "?id=2",
        BOOK_URL + "?id=",
        BOOK_URL + "?id",
        BOOK_URL + "?utm_source=news&id=&fbclid=123",
        BOOK_URL + "?ref=nav",
        BOOK_URL.replace("books.toscrape.com", "example.com"),
        "https://books.toscrape.com/catalogue/category/books/mystery_3/index.html",
    ],
)
def test_normalize_book_url_rejects_invalid_inputs(url: str) -> None:
    with pytest.raises(ValueError):
        compute_doc_id(normalize_book_url(BOOK_URL, url))


def test_normalize_book_url_preserves_path_case() -> None:
    capitalized = BOOK_URL.replace("a-light", "A-light")
    assert normalize_book_url(BOOK_URL, capitalized + "#top") == capitalized


def assert_unique(rows: list[dict], *fields: str) -> None:
    keys = [tuple(row[field] for field in fields) for row in rows]
    assert len(set(keys)) == len(keys), f"Duplicate key: {fields}"


def test_unique_keys() -> None:
    for filename in EXPECTED_CSV_COLUMNS:
        _, rows = read_csv_rows(filename)
        if filename == "urls.csv":
            assert_unique(rows, "source_url")
        if filename == "queries.csv":
            assert_unique(rows, "query_id")
        elif filename == "qrels_50.csv":
            assert_unique(rows, "query_id", "doc_id")
        elif filename.startswith("rankings_"):
            assert_unique(rows, "query_id", "corpus", "model", "rank")
            assert_unique(rows, "query_id", "corpus", "model", "doc_id")
        elif filename != "crawl_log.csv":
            assert_unique(rows, "doc_id")
    for filename in EXPECTED_JSONL_KEYS:
        assert_unique(read_jsonl_rows(filename), "doc_id")


def test_duplicate_llm_row_is_rejected() -> None:
    _, rows = read_csv_rows("books_llm.csv")
    with pytest.raises(AssertionError, match="Duplicate key"):
        assert_unique([*rows, rows[0].copy()], "doc_id")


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


def capture_matches(row: dict[str, str], html_dir: Path) -> bool:
    path = html_dir / Path(row["html_path"]).name
    if not path.is_file():
        return False
    raw = path.read_bytes()
    return len(raw) == int(row["bytes"]) and hashlib.sha256(raw).hexdigest() == row["sha256"]


def current_captures(rows: list[dict[str, str]], html_dir: Path = HTML_DIR) -> set[str]:
    latest = {row["doc_id"]: row for row in rows if row["status"] in CAPTURE_STATUSES}
    return {doc_id for doc_id, row in latest.items() if capture_matches(row, html_dir)}


def assert_reuse_is_backed(rows: list[dict[str, str]]) -> None:
    latest_ok = {}
    for row in rows:
        doc_id = row["doc_id"]
        if row["status"] == "ok":
            latest_ok[doc_id] = row
        elif row["status"] == "skipped_existing":
            previous = latest_ok.get(doc_id)
            assert previous is not None, f"Missing previous ok: {doc_id}"
            for field in CAPTURE_FIELDS:
                assert row[field] == previous[field], f"Mismatched previous ok: {field}"


def test_urls_and_crawl_log_coherence() -> None:
    _, url_rows = read_csv_rows("urls.csv")
    url_map = {row["doc_id"]: row["source_url"] for row in url_rows}
    for doc_id, source_url in url_map.items():
        assert compute_doc_id(normalize_book_url(source_url, "")) == doc_id

    _, log_rows = read_csv_rows("crawl_log.csv")
    assert_reuse_is_backed(log_rows)
    assert {row["doc_id"] for row in log_rows} == set(url_map)
    for row in log_rows:
        assert row["doc_id"] in url_map
        assert row["source_url"] == url_map[row["doc_id"]]
        assert row["status"] in ALLOWED_CRAWL_STATUSES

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

        if row["status"] in CAPTURE_STATUSES:
            assert row["html_path"] == f"data/raw/books/{row['doc_id']}.html"
            assert capture_matches(row, HTML_DIR)


def test_crawl_timing_follows_cp1() -> None:
    _, rows = read_csv_rows("crawl_log.csv")
    requests = [row for row in rows if row["status"] != "skipped_existing"]
    finish = None
    for row in requests:
        start = datetime.fromisoformat(row["fetched_at"])
        if finish is not None:
            assert start - finish >= timedelta(seconds=1)
        if row["status"] == "timeout":
            assert row["elapsed_ms"] == "10000"
        finish = start + timedelta(milliseconds=int(row["elapsed_ms"]))

    initial_timeout, first_ok = requests[:2]
    assert initial_timeout["doc_id"] == first_ok["doc_id"]
    assert (initial_timeout["status"], first_ok["status"]) == ("timeout", "ok")
    assert datetime.fromisoformat(first_ok["fetched_at"]) - datetime.fromisoformat(
        initial_timeout["fetched_at"]
    ) == timedelta(seconds=12)

    update = requests[-3:]
    times = [datetime.fromisoformat(row["fetched_at"]) for row in update]
    assert {row["status"] for row in update} == {"timeout"}
    assert {row["doc_id"] for row in update} == {"book_c6019083101c"}
    assert times[1] - times[0] == timedelta(seconds=12)
    assert times[2] - times[1] == timedelta(seconds=14)


@pytest.mark.parametrize("field", [None, *CAPTURE_FIELDS])
def test_skipped_existing_requires_latest_ok(field: str | None) -> None:
    _, rows = read_csv_rows("crawl_log.csv")
    skip = next(row for row in rows if row["status"] == "skipped_existing")
    previous = next(
        row for row in rows if row["status"] == "ok" and row["doc_id"] == skip["doc_id"]
    )
    if field is None:
        with pytest.raises(AssertionError, match="Missing previous ok"):
            assert_reuse_is_backed([skip, previous])
    else:
        different_ok = {**previous, field: "different"}
        with pytest.raises(AssertionError, match="Mismatched previous ok"):
            assert_reuse_is_backed([previous, different_ok, skip])


@pytest.mark.parametrize("field", ["html_path", "bytes", "sha256"])
def test_invalid_latest_capture_does_not_fall_back(field: str) -> None:
    _, rows = read_csv_rows("crawl_log.csv")
    previous = next(row for row in rows if row["status"] == "ok")
    bad_values = {"html_path": "missing.html", "bytes": "0", "sha256": "0" * 64}
    doc_id = previous["doc_id"]
    assert doc_id in current_captures([previous])
    assert doc_id not in current_captures([previous, {**previous, field: bad_values[field]}])


def test_cross_artifact_references_and_null_vs_zero() -> None:
    _, url_rows = read_csv_rows("urls.csv")
    urls = {row["doc_id"]: row["source_url"] for row in url_rows}
    _, sample = read_csv_rows("sample_50.csv")
    sample_ids = [row["doc_id"] for row in sample]
    expected_ids = set(sample_ids)
    assert len(urls) == 4
    assert len(sample_ids) == 3
    assert sample_ids == sorted(sample_ids)
    assert expected_ids < urls.keys()
    for row in sample:
        assert row["source_url"] == urls[row["doc_id"]]
        assert row["annotator"] in {"A", "B"}

    _, classical_rows = read_csv_rows("books_classical.csv")
    _, llm_rows = read_csv_rows("books_llm.csv")
    _, log_rows = read_csv_rows("crawl_log.csv")
    classical_ids = {row["doc_id"] for row in classical_rows}
    assert classical_ids == current_captures(log_rows)
    last_attempt = {row["doc_id"]: row["status"] for row in log_rows}
    assert last_attempt["book_c6019083101c"] == "timeout"
    assert "book_c6019083101c" in classical_ids
    assert {row["doc_id"] for row in llm_rows} == expected_ids

    # Distinguish empty ("") from observed zero ("0") and keep UPC as string.
    by_id = {r["doc_id"]: r for r in classical_rows}
    assert by_id["book_c6019083101c"]["book_id"] == "0011223344556677"
    assert by_id["book_c6019083101c"]["number_of_reviews"] == "0"
    assert by_id["book_214ad77593af"]["description"] == ""
    assert by_id["book_214ad77593af"]["number_of_reviews"] == "0"

    for jsonl_name in EXPECTED_JSONL_KEYS:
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


def test_literal_extraction_retains_unsupported_value() -> None:
    _, literal = read_csv_rows("books_llm.csv")
    rows = {row["doc_id"]: row for row in literal}
    statuses = set()
    for row in read_jsonl_rows("llm_evidence.jsonl"):
        status = row["validation_status"]
        statuses.add(status)
        assert status in VALIDATION_STATUSES
        assert set(row["evidence"]) == set(EXPECTED_CSV_COLUMNS["books_llm.csv"][1:11])
        unsupported = [
            (field, item["value"])
            for field, item in row["evidence"].items()
            if item["supports_value"] is False
        ]
        if unsupported:
            assert status == "partial"
            assert row["errors"]
            for field, value in unsupported:
                assert rows[row["doc_id"]][field] == str(value)
    assert statuses == {"valid", "partial"}


def test_enriched_evidence_quotes_support_values() -> None:
    _, books = read_csv_rows("books_classical.csv")
    by_id = {row["doc_id"]: row for row in books}
    expected_status = {
        "book_c6019083101c": "valid",
        "book_214ad77593af": "valid",
        "book_bcff2507e9a5": "partial",
    }
    for row in read_jsonl_rows("books_enriched.jsonl"):
        doc_id = row["doc_id"]
        assert row["validation_status"] == expected_status[doc_id]
        assert isinstance(row["errors"], list)
        assert all(isinstance(error, str) and error for error in row["errors"])
        assert bool(row["errors"]) == (row["validation_status"] == "partial")
        assert set(row["evidence"]) == {field for field in ENRICHED_FIELDS if row[field]}
        for field, field_type in ENRICHED_FIELDS.items():
            value = row[field]
            assert isinstance(value, field_type) or (field_type is str and value is None)
            if field_type is str and value is not None:
                assert value.strip()
            if not value:
                continue
            values = value if field_type is list else [value]
            evidence = row["evidence"][field]
            assert isinstance(evidence, list)
            assert [item["value"] for item in evidence] == values
            for item in evidence:
                assert set(item) == {"value", "quote", "source_field"}
                assert item["source_field"] in {"title", "description"}
                assert isinstance(item["quote"], str) and item["quote"].strip()
                assert item["quote"] in by_id[doc_id][item["source_field"]]
                # These fixtures use literal terms as their semantic values.
                assert item["value"] and item["value"] in item["quote"]
        if doc_id == "book_214ad77593af":
            assert [row[field] for field in ENRICHED_FIELDS] == [None, [], [], None]
        if row["validation_status"] == "partial":
            assert row["evidence"]
            assert row["target_audience"] is None
            assert row["errors"] == ["target_audience: no evidence for children"]


def enriched_text(base_text: str, row: dict) -> str:
    if row["validation_status"] in {"invalid", "error"}:
        return base_text
    parts = [base_text] if base_text else []
    for field in ENRICHED_FIELDS:
        value = row[field]
        if isinstance(value, list):
            parts.extend(value)
        elif value:
            parts.append(value)
    return " ".join(parts)


def test_c50_extends_b50_in_fixed_order() -> None:
    base = {row["doc_id"]: row["text"] for row in read_jsonl_rows("corpus_b50.jsonl")}
    actual = {row["doc_id"]: row["text"] for row in read_jsonl_rows("corpus_c50.jsonl")}
    rows = read_jsonl_rows("books_enriched.jsonl")
    assert actual == {row["doc_id"]: enriched_text(base[row["doc_id"]], row) for row in rows}
    assert actual["book_214ad77593af"] == base["book_214ad77593af"]
    assert actual["book_bcff2507e9a5"] == (
        "Café & Étoiles: L’Étude Fiction Chronique d’un café littéraire "
        "— «Étoiles d’hiver» et carnets d’astronomie à Québec. "
        "astronomie Étoiles d’hiver café littéraire Québec"
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("valid", "Base Topic First Second One Two Students"),
        ("partial", "Base Topic First Second One Two Students"),
        ("invalid", "Base"),
        ("error", "Base"),
    ],
)
def test_c50_status_and_concatenation(status: str, expected: str) -> None:
    row = {
        "target_audience": "Students",
        "keywords": ["One", "Two"],
        "secondary_topics": ["First", "Second"],
        "primary_topic": "Topic",
        "validation_status": status,
    }
    assert enriched_text("Base", row) == expected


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
