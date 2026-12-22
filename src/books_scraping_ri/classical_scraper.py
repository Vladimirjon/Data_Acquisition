"""M3: Deterministic selector-based HTML book extractor."""

import argparse
import csv
import io
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, Tag

from books_scraping_ri import crawler, downloader, sample

CSV_FIELDS = (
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
        has_quantity = any(char.isnumeric() for char in text) or re.search(r"\(\s*[^()\s]", text)
        raise FieldError("invalid_value" if has_quantity else "quantity_not_shown")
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
    # URL parsing strips embedded tabs and newlines before the result can be checked.
    if any(char.isspace() for char in src):
        raise FieldError("invalid_value")
    try:
        url = urljoin(source_url, src)
        parts = urlsplit(url)
        _ = parts.port  # Reading it raises ValueError when the port is malformed.
    except ValueError:
        raise FieldError("invalid_value") from None
    if parts.scheme != "https" or not parts.hostname or any(char.isspace() for char in url):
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


def _scraped_at() -> str:
    return datetime.now(UTC).strftime(crawler.DATE_FORMAT)


def _sample_ids(root: Path, manifest: dict[str, str]) -> set[str]:
    path = downloader._project_path(root, sample.SAMPLE_RELATIVE_PATH)
    rows = list(downloader._read_rows(path, sample.SAMPLE_COLUMNS))
    doc_ids = {row["doc_id"] for row in rows}
    half = sample.SAMPLE_SIZE // 2
    if (
        len(rows) != sample.SAMPLE_SIZE
        or [row["doc_id"] for row in rows] != sorted(doc_ids)
        or Counter(row["annotator"] for row in rows) != {"A": half, "B": half}
        or any(manifest.get(row["doc_id"]) != row["source_url"] for row in rows)
    ):
        raise ValueError("invalid sample")
    return doc_ids


def _extract_rows(
    root: Path, captures: tuple[downloader.Capture, ...], scraped_at: str
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rows = []
    field_errors = []
    for capture in captures:
        path = downloader._project_path(root, Path(capture.html_path))
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            continue
        if len(content) != capture.size or downloader._digest(content) != capture.sha256:
            continue
        values, errors = extract_book(content, capture.source_url)
        rows.append(
            dict(
                doc_id=capture.doc_id,
                source_url=capture.source_url,
                scraped_at=scraped_at,
                **values,
            )
        )
        field_errors.extend(
            {"doc_id": capture.doc_id, "field": field, "cause": errors[field]}
            for field in CSV_FIELDS[1:-2]
            if field in errors
        )
    return rows, field_errors


def _build_report(
    manifest: dict[str, str],
    rows: list[dict[str, str]],
    field_errors: list[dict[str, str]],
    scraped_at: str,
) -> dict:
    captured_ids = {row["doc_id"] for row in rows}
    missing = [doc_id for doc_id in manifest if doc_id not in captured_ids]
    book_ids: dict[str, list[str]] = {}
    for row in rows:
        if row["book_id"]:
            book_ids.setdefault(row["book_id"], []).append(row["doc_id"])
    return {
        "scraped_at": scraped_at,
        "counts": {
            "manifest": len(manifest),
            "rows": len(rows),
            "missing_captures": len(missing),
            "partial_rows": len({error["doc_id"] for error in field_errors}),
        },
        "null_counts": {field: sum(row[field] == "" for row in rows) for field in CSV_FIELDS[1:-2]},
        "missing_captures": missing,
        "field_errors": field_errors,
        "duplicate_book_ids": [
            {"book_id": book_id, "doc_ids": doc_ids}
            for book_id, doc_ids in book_ids.items()
            if len(doc_ids) > 1
        ],
    }


def _write_outputs(root: Path, rows: list[dict[str, str]], report: dict) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    processed = root / crawler.MANIFEST_PATH.parent
    downloader._atomic_write(processed / "books_classical.csv", output.getvalue().encode("utf-8"))
    report_json = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    downloader._atomic_write(processed / "classical_report.json", report_json.encode("utf-8"))


def _error(cause: str, code: int = 2) -> int:
    print(json.dumps({"error": cause}))
    return code


def extract_all(project_root: Path, *, exclude_sample: bool = False) -> int:
    """Extract current captures and print a JSON summary with the exit status."""
    scraped_at = _scraped_at()
    try:
        root = project_root.resolve()
        (root / downloader.LOG_PATH).stat()
        captures = downloader.load_current_captures(root)
        manifest = {
            row["doc_id"]: row["source_url"]
            for row in downloader._read_rows(root / crawler.MANIFEST_PATH, crawler.CSV_FIELDS)
        }
    except (OSError, csv.Error, ValueError, RuntimeError):
        return _error("invalid_input")

    if exclude_sample:
        try:
            excluded = _sample_ids(root, manifest)
        except (OSError, csv.Error, ValueError):
            return _error("invalid_sample")
        manifest = {doc_id: url for doc_id, url in manifest.items() if doc_id not in excluded}
        captures = tuple(capture for capture in captures if capture.doc_id in manifest)

    try:
        rows, field_errors = _extract_rows(root, captures, scraped_at)
    except (OSError, downloader.DownloadInputError):
        return _error("invalid_input")
    if not rows:
        return _error("no_current_captures")

    report = _build_report(manifest, rows, field_errors, scraped_at)
    if exclude_sample:
        print(json.dumps(report))
        return 0

    try:
        _write_outputs(root, rows, report)
    except OSError:
        return _error("write_error", 1)

    print(json.dumps({"counts": report["counts"]}))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract book fields from local captures.")
    parser.add_argument(
        "--exclude-sample", action="store_true", help="summarize outside the sample"
    )
    return extract_all(Path("."), exclude_sample=parser.parse_args().exclude_sample)


if __name__ == "__main__":
    raise SystemExit(main())
