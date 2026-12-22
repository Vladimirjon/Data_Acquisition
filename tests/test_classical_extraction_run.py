import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

from books_scraping_ri import classical_scraper, crawler, downloader, sample

FIXTURES = Path(__file__).parent / "fixtures"
PROCESSED = Path("data/processed")
OUTPUT = PROCESSED / "books_classical.csv"
REPORT = PROCESSED / "classical_report.json"
STAMP = "2026-01-17T10:00:00Z"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def capture_path(root, doc_id):
    return root / downloader.BOOKS_PATH / f"{doc_id}.html"


def write_capture(root, log, entry, content):
    path = capture_path(root, entry["doc_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    url = entry["source_url"]
    log.append(
        dict(
            doc_id=entry["doc_id"],
            source_url=url,
            final_url=url,
            status="ok",
            http_status="200",
            fetched_at=STAMP,
            elapsed_ms=1,
            bytes=len(content),
            html_path=path.relative_to(root).as_posix(),
            sha256=hashlib.sha256(content).hexdigest(),
            error="",
        )
    )


@pytest.fixture
def project(tmp_path, monkeypatch):
    manifest = list(reversed(read_csv(FIXTURES / "artifacts" / "urls.csv")))
    log = []
    for entry in reversed(manifest):
        content = (FIXTURES / "html" / f"{entry['doc_id']}.html").read_bytes()
        write_capture(tmp_path, log, entry, content)
    write_csv(tmp_path / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest)
    write_csv(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    monkeypatch.setattr(classical_scraper, "_scraped_at", lambda: STAMP)
    return manifest, log


def counts(manifest, rows, missing=0, partial=0):
    return dict(manifest=manifest, rows=rows, missing_captures=missing, partial_rows=partial)


def report(root):
    return json.loads((root / REPORT).read_text(encoding="utf-8"))


def test_extracts_fixture_rows_in_manifest_order_and_is_byte_stable(tmp_path, project, capsys):
    assert classical_scraper.extract_all(tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == {"counts": counts(4, 4)}
    expected = list(reversed(read_csv(FIXTURES / "artifacts" / OUTPUT.name)))
    for row in expected:
        row["scraped_at"] = STAMP
    assert read_csv(tmp_path / OUTPUT) == expected
    assert report(tmp_path) == {
        "scraped_at": STAMP,
        "counts": counts(4, 4),
        "null_counts": {
            "book_id": 0,
            "title": 0,
            "category": 0,
            "description": 1,
            "price": 0,
            "currency": 0,
            "rating": 0,
            "available_stock": 0,
            "number_of_reviews": 0,
            "image_url": 0,
        },
        "missing_captures": [],
        "field_errors": [],
        "duplicate_book_ids": [],
    }
    paths = [tmp_path / OUTPUT, tmp_path / REPORT]
    before = [path.read_bytes() for path in paths]
    for content in before:
        content.decode("utf-8")
        assert not content.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in content
        assert content.endswith(b"\n")
    assert before[0].splitlines()[0].decode("utf-8") == ",".join(classical_scraper.CSV_FIELDS)
    assert classical_scraper.extract_all(tmp_path) == 0
    assert [path.read_bytes() for path in paths] == before


def test_missing_and_altered_captures_are_reported(tmp_path, project, capsys):
    manifest, _ = project
    altered, missing = (entry["doc_id"] for entry in manifest[:2])
    path = capture_path(tmp_path, altered)
    content = path.read_bytes()
    path.write_bytes(b"!" + content[1:])
    capture_path(tmp_path, missing).unlink()
    assert classical_scraper.extract_all(tmp_path) == 0
    assert json.loads(capsys.readouterr().out) == {"counts": counts(4, 2, 2)}
    assert report(tmp_path)["missing_captures"] == [altered, missing]
    assert [row["doc_id"] for row in read_csv(tmp_path / OUTPUT)] == [
        entry["doc_id"] for entry in manifest[2:]
    ]


@pytest.mark.parametrize("prefix", [b"!", b"!!"], ids=["same-size", "different-size"])
def test_capture_changed_after_loading_is_reported(tmp_path, project, monkeypatch, prefix):
    manifest, _ = project
    altered = manifest[0]["doc_id"]
    load_current_captures = downloader.load_current_captures

    def load_then_alter(root):
        captures = load_current_captures(root)
        path = capture_path(root, altered)
        content = path.read_bytes()
        path.write_bytes(prefix + content[1:])
        return captures

    monkeypatch.setattr(downloader, "load_current_captures", load_then_alter)
    assert classical_scraper.extract_all(tmp_path) == 0
    assert [row["doc_id"] for row in read_csv(tmp_path / OUTPUT)] == [
        entry["doc_id"] for entry in manifest[1:]
    ]
    assert report(tmp_path)["missing_captures"] == [altered]


def test_duplicate_upc_keeps_rows_and_ignores_empty_upcs(tmp_path, project):
    manifest, log = project
    original = capture_path(tmp_path, manifest[0]["doc_id"]).read_bytes()
    write_capture(tmp_path, log, manifest[1], original)
    for entry in manifest[2:]:
        write_capture(tmp_path, log, entry, b"\xff")
    write_csv(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    assert classical_scraper.extract_all(tmp_path) == 0
    rows = read_csv(tmp_path / OUTPUT)
    assert len(rows) == 4
    assert rows[0]["book_id"] == rows[1]["book_id"] == "ff00ee11dd22cc34"
    assert rows[2]["book_id"] == rows[3]["book_id"] == ""
    assert report(tmp_path)["duplicate_book_ids"] == [
        {"book_id": rows[0]["book_id"], "doc_ids": [rows[0]["doc_id"], rows[1]["doc_id"]]}
    ]


def test_partial_row_preserves_other_fields_and_reports_cause(tmp_path, project):
    manifest, log = project
    entry = manifest[-1]
    content = capture_path(tmp_path, entry["doc_id"]).read_bytes()
    assert b"(15 available)" in content
    write_capture(tmp_path, log, entry, content.replace(b"(15 available)", b""))
    write_csv(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    assert classical_scraper.extract_all(tmp_path) == 0
    row = read_csv(tmp_path / OUTPUT)[-1]
    assert row["title"] == "Lanterns of the North"
    assert row["available_stock"] == ""
    result = report(tmp_path)
    assert result["counts"] == counts(4, 4, partial=1)
    assert result["null_counts"]["available_stock"] == 1
    assert result["field_errors"] == [
        {"doc_id": entry["doc_id"], "field": "available_stock", "cause": "quantity_not_shown"}
    ]


@pytest.mark.parametrize("artifact", [crawler.MANIFEST_PATH, downloader.LOG_PATH])
@pytest.mark.parametrize("damage", [None, b"", b"bad,header\n"])
def test_invalid_input_does_not_write(tmp_path, project, capsys, artifact, damage):
    path = tmp_path / artifact
    if damage is None:
        path.unlink()
    else:
        path.write_bytes(damage)
    assert classical_scraper.extract_all(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert not (tmp_path / OUTPUT).exists()
    assert not (tmp_path / REPORT).exists()


def test_duplicate_manifest_id_is_invalid(tmp_path, project, capsys):
    manifest, _ = project
    write_csv(tmp_path / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest + manifest[:1])
    assert classical_scraper.extract_all(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert not (tmp_path / OUTPUT).exists()
    assert not (tmp_path / REPORT).exists()


def previous_outputs(root):
    for path in (OUTPUT, REPORT):
        (root / path).write_bytes(b"previous\n")


def test_header_only_log_preserves_previous_outputs(tmp_path, project, capsys):
    previous_outputs(tmp_path)
    write_csv(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, [])
    assert classical_scraper.extract_all(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "no_current_captures"}
    assert (tmp_path / OUTPUT).read_bytes() == (tmp_path / REPORT).read_bytes() == b"previous\n"


@pytest.fixture
def sample_rows(tmp_path, project):
    manifest, _ = project
    extra = []
    for index in range(49):
        url = f"https://books.toscrape.com/catalogue/synthetic_{index + 200}/index.html"
        extra.append(
            dict(
                doc_id=crawler.compute_doc_id(url),
                source_url=url,
                catalogue_url=manifest[0]["catalogue_url"],
                discovered_at=STAMP,
            )
        )
    write_csv(tmp_path / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest + extra)
    entries = sorted(manifest[:2] + extra[:48], key=lambda entry: entry["doc_id"])
    rows = [
        dict(
            doc_id=entry["doc_id"], source_url=entry["source_url"], annotator="A" if i < 25 else "B"
        )
        for i, entry in enumerate(entries)
    ]
    write_csv(tmp_path / sample.SAMPLE_RELATIVE_PATH, sample.SAMPLE_COLUMNS, rows)
    return rows


def test_exclude_sample_cli_only_extracts_outside_sample(
    tmp_path, project, sample_rows, monkeypatch, capsys
):
    previous_outputs(tmp_path)
    manifest, _ = project
    extracted = []
    extract_book = classical_scraper.extract_book

    def record_extraction(content, url):
        extracted.append(url)
        return extract_book(content, url)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["classical_scraper", "--exclude-sample"])
    monkeypatch.setattr(classical_scraper, "extract_book", record_extraction)
    assert classical_scraper.main() == 0
    assert json.loads(capsys.readouterr().out) == {
        "scraped_at": STAMP,
        "counts": counts(3, 2, 1),
        "null_counts": {
            "book_id": 0,
            "title": 0,
            "category": 0,
            "description": 1,
            "price": 0,
            "currency": 0,
            "rating": 0,
            "available_stock": 0,
            "number_of_reviews": 0,
            "image_url": 0,
        },
        "missing_captures": [read_csv(tmp_path / crawler.MANIFEST_PATH)[-1]["doc_id"]],
        "field_errors": [],
        "duplicate_book_ids": [],
    }
    assert extracted == [entry["source_url"] for entry in manifest[2:]]
    assert (tmp_path / OUTPUT).read_bytes() == (tmp_path / REPORT).read_bytes() == b"previous\n"


def test_excluding_sample_can_leave_no_current_captures(tmp_path, project, sample_rows, capsys):
    manifest, _ = project
    for entry in manifest[2:]:
        capture_path(tmp_path, entry["doc_id"]).unlink()
    assert classical_scraper.extract_all(tmp_path, exclude_sample=True) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "no_current_captures"}
    assert not (tmp_path / OUTPUT).exists()
    assert not (tmp_path / REPORT).exists()


@pytest.mark.parametrize(
    "damage", ["missing", "header", "short", "duplicate", "id", "url", "balance", "order"]
)
def test_rejects_invalid_sample(tmp_path, sample_rows, capsys, damage):
    path = tmp_path / sample.SAMPLE_RELATIVE_PATH
    if damage == "missing":
        path.unlink()
    elif damage == "header":
        path.write_bytes(b"bad,header\n")
    else:
        if damage == "short":
            sample_rows.pop()
        elif damage == "duplicate":
            sample_rows[0] = sample_rows[1]
        elif damage == "id":
            sample_rows[0]["doc_id"] = "book_unknown"
        elif damage == "url":
            sample_rows[0]["source_url"] = sample_rows[1]["source_url"]
        elif damage == "order":
            sample_rows[0], sample_rows[1] = sample_rows[1], sample_rows[0]
        else:
            sample_rows[0]["annotator"] = "B"
        write_csv(path, sample.SAMPLE_COLUMNS, sample_rows)
    assert classical_scraper.extract_all(tmp_path, exclude_sample=True) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_sample"}
    assert not (tmp_path / OUTPUT).exists()
    assert not (tmp_path / REPORT).exists()


@pytest.mark.parametrize("failed", [OUTPUT, REPORT])
def test_write_failure_preserves_affected_file(tmp_path, project, monkeypatch, capsys, failed):
    previous_outputs(tmp_path)
    replace = downloader.os.replace

    def fail_replace(source, destination):
        if destination == tmp_path / failed:
            raise OSError("private error details")
        replace(source, destination)

    monkeypatch.setattr(downloader.os, "replace", fail_replace)
    assert classical_scraper.extract_all(tmp_path) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "write_error"}
    assert (tmp_path / REPORT).read_bytes() == b"previous\n"
    if failed == OUTPUT:
        assert (tmp_path / OUTPUT).read_bytes() == b"previous\n"
    else:
        assert len(read_csv(tmp_path / OUTPUT)) == 4
