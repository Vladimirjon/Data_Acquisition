"""M6 end-to-end and transform tests; anonymous synthetic captures, no network."""

import csv
import hashlib
import json
from pathlib import Path

import pytest

from books_scraping_ri import classical_scraper, corpus, crawler, downloader, sample

DATE = "2026-01-15T14:20:00Z"
HTML = """<html><head><title>not body</title></head><body><nav>Home</nav>
<h1>Atlas 2025</h1><p>Maps &amp; stories</p><a href="https://private.invalid">Human link</a>
<p class="price_color">£2.10</p><table>
<tr><th>UPC</th><td>0012345</td></tr><tr><th>Tax</th><td>£0.00</td></tr>
<tr><th>Price (excl. tax)</th><td>£2.10</td></tr>
<tr><th>Product Type</th><td>Books</td></tr></table>
<div hidden><p>secret hidden</p></div><p style="DISPLAY: none !important;">hidden style</p>
<script>hidden script</script><style>hidden style</style><noscript>hidden ns</noscript>
<template>hidden template</template><p>In stock (0 available)</p></body></html>"""
EXPECTED_A = "Home Atlas 2025 Maps & stories Human link Product Type Books In stock (0 available)"


def write_csv(path: Path, fields: tuple, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_enriched(root: Path, rows: list[dict]) -> None:
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
    (root / "data/processed/books_enriched.jsonl").write_bytes(data)
    report = {"artifact_sha256": {"books_enriched.jsonl": hashlib.sha256(data).hexdigest()}}
    (root / "data/processed/llm_run_report.json").write_text(
        json.dumps(report) + "\n", encoding="utf-8", newline="\n"
    )


def enrich(doc_id: str, status: str) -> dict:
    row = {
        "doc_id": doc_id,
        "model": "test-model",
        "prompt_version": "test-v1",
        "retries": 0,
        "latency_s": None,
        "input_tokens": None,
        "output_tokens": None,
        "primary_topic": None,
        "secondary_topics": [],
        "keywords": [],
        "target_audience": None,
        "validation_status": status,
        "errors": [],
        "evidence": {},
    }
    if status == "valid":
        return row
    if status == "partial":
        row.update(
            primary_topic="maps",
            secondary_topics=["stories", "maps"],
            keywords=["maps"],
            evidence={
                field: [
                    {"value": value, "quote": value, "source_field": "description"}
                    for value in values
                ]
                for field, values in {
                    "primary_topic": ["maps"],
                    "secondary_topics": ["stories", "maps"],
                    "keywords": ["maps"],
                }.items()
            },
            errors=["target_audience: unsupported_value"],
        )
    else:
        row["errors"] = ["execution_error"]
    return row


@pytest.fixture
def dataset(tmp_path: Path):
    root = tmp_path
    manifest, log, classical = [], [], []
    captures = {}
    for i in range(53):
        url = f"https://books.toscrape.com/catalogue/fixture_{i}/index.html"
        doc_id = crawler.compute_doc_id(url)
        manifest.append(
            {
                "doc_id": doc_id,
                "source_url": url,
                "catalogue_url": "https://books.toscrape.com/",
                "discovered_at": DATE,
            }
        )
        if i == 52:  # discovered but never captured
            continue
        page = HTML if i != 0 else "<html><body hidden><p>Not visible</p></body></html>"
        blob = page.encode()
        path = downloader._capture_path(doc_id)
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(blob)
        captures[doc_id] = url
        log.append(
            {
                "doc_id": doc_id,
                "source_url": url,
                "final_url": url,
                "status": "ok",
                "http_status": "200",
                "fetched_at": DATE,
                "elapsed_ms": "1",
                "bytes": str(len(blob)),
                "html_path": path.as_posix(),
                "sha256": hashlib.sha256(blob).hexdigest(),
                "error": "",
            }
        )
        if i != 0:  # valid capture without a row M3
            classical.append(
                {
                    **dict.fromkeys(classical_scraper.CSV_FIELDS, ""),
                    "doc_id": doc_id,
                    "source_url": url,
                    "book_id": "0012345",
                    "title": "Atlas 2025",
                    "category": "Travel",
                    "description": "Maps & stories ...more",
                    "price": "2.10",
                    "currency": "GBP",
                    "number_of_reviews": "0",
                    "scraped_at": DATE,
                }
            )
    selected = [*captures][:50]
    write_csv(root / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest)
    write_csv(root / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    write_csv(root / "data/processed/books_classical.csv", classical_scraper.CSV_FIELDS, classical)
    write_csv(
        root / sample.SAMPLE_RELATIVE_PATH,
        sample.SAMPLE_COLUMNS,
        [
            {"doc_id": doc_id, "source_url": captures[doc_id], "annotator": "A" if i < 25 else "B"}
            for i, doc_id in enumerate(selected)
        ],
    )
    statuses = ("partial", "invalid", "error", "valid")
    enriched = [enrich(doc_id, statuses[i % 4]) for i, doc_id in enumerate(selected)]
    write_enriched(root, enriched)
    return root, captures, selected, enriched


def read_corpus(root: Path, key: str) -> dict[str, str]:
    path = root / f"data/processed/corpus_{key}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert all(set(row) == {"doc_id", "text"} for row in rows)
    assert [row["doc_id"] for row in rows] == sorted({row["doc_id"] for row in rows})
    return {row["doc_id"]: row["text"] for row in rows}


def outputs(root: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in (root / "data/processed").glob("corpus_*")}


def test_transform_visible_exact():
    assert corpus.extract_visible_text(HTML) == EXPECTED_A
    assert (
        corpus.extract_visible_text('<body style="visibility: hidden"><p>hidden</p></body>') == ""
    )


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ({}, ""),
        (
            {"title": " N/A\u00a0", "category": "0", "description": "A ... fragment ...more"},
            "N/A 0 A ... fragment",
        ),
        ({"title": "A\tB", "description": "ends ..."}, "A B ends ..."),
    ],
)
def test_selective_text(row, expected):
    assert corpus.build_selective_text(row) == expected


def test_semantic_order_and_fallback():
    row = enrich("fixture", "partial")
    assert corpus.build_enriched_text("Base", row) == "Base maps stories maps maps"
    for state in ("invalid", "error", "valid"):
        assert corpus.build_enriched_text("Base", enrich("fixture", state)) == "Base"
    row["evidence"]["secondary_topics"].reverse()
    with pytest.raises(ValueError):
        corpus.build_enriched_text("Base", row)


def test_real_entrypoint_and_reports(dataset, capsys):
    root, captures, selected, _ = dataset
    before = {path: path.read_bytes() for path in (root / "data").rglob("*") if path.is_file()}
    assert corpus.main(["--project-root", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["universe"]["sample"] == 50
    a, b, a50, b50, c50 = (read_corpus(root, key) for key in corpus.CORPUS_KEYS)
    assert set(a) == set(b) == set(captures)
    assert set(a50) == set(b50) == set(c50) == set(selected)
    assert all(a50[key] == a[key] and b50[key] == b[key] for key in selected)
    assert a[selected[0]] == b[selected[0]] == ""
    assert c50[selected[0]] == "maps stories maps maps"
    assert a[selected[1]] == EXPECTED_A
    assert b[selected[1]] == c50[selected[1]] == "Atlas 2025 Travel Maps & stories"
    assert c50[selected[2]] == b50[selected[2]]
    metadata = read_csv(root / "data/processed/corpus_metadata.csv")
    assert list(metadata[0]) == list(corpus.METADATA_FIELDS)
    meta = {row["doc_id"]: row for row in metadata}
    assert set(meta) == set(captures)
    assert meta[selected[0]]["number_of_reviews"] == meta[selected[0]]["price"] == ""
    assert meta[selected[1]]["number_of_reviews"] == "0" and meta[selected[1]]["price"] == "2.10"
    report = json.loads(outputs(root)["corpus_report.json"])
    assert report["universe"]["capture_coverage"] == 52 / 53
    assert report["universe"]["missing_classical_rows"] == 1
    assert all(report["identity_checks"].values())
    stats = report["corpora"]["b"]
    assert stats["empty_texts"] == 1 and stats["null_texts"] == 0
    assert stats["duplicate_texts"] == 50 and stats["duplicate_doc_ids"] == 0
    assert stats["length_words"]["min"] == 0 and stats["length_words"]["max"] == 6
    assert stats["length_words"]["median"] == 6
    assert stats["length_words"]["mean"] == 51 * 6 / 52
    assert stats["length_words"]["distribution"] == {"0": 1, "1-100": 51, "101-500": 0, ">500": 0}
    assert report["classical_null_counts"]["number_of_reviews"] == 1
    assert report["enrichment_status_counts"] == {
        "valid": 12,
        "partial": 13,
        "invalid": 13,
        "error": 12,
    }
    assert report["enrichment_fallback_count"] == 37
    initial = outputs(root)
    for name, digest in report["artifact_sha256"].items():
        assert hashlib.sha256(initial[name]).hexdigest() == digest
    assert corpus.main(["--project-root", str(root)]) == 0
    assert outputs(root) == initial
    assert all(path.read_bytes() == content for path, content in before.items())


@pytest.mark.parametrize(
    "failure",
    [
        "tampered",
        "duplicate_classical",
        "alien_classical",
        "bad_sample",
        "duplicate_enriched",
        "incomplete_enriched",
        "bad_evidence",
        "bad_partial",
        "bad_hash",
        "invalid_utf8",
    ],
)
def test_invalid_inputs_leave_outputs_unchanged(dataset, failure):
    root, _, selected, enriched = dataset
    corpus.build_corpora(root)
    initial = outputs(root)
    if failure in {"tampered", "invalid_utf8"}:
        path = root / downloader._capture_path(selected[0])
        path.write_bytes(b"modified" if failure == "tampered" else b"\xff")
        # In the encoding test even a matching hash cannot make non-UTF-8 valid.
        if failure == "invalid_utf8":
            rows = read_csv(root / downloader.LOG_PATH)
            row = next(row for row in rows if row["doc_id"] == selected[0])
            row.update(bytes="1", sha256=hashlib.sha256(b"\xff").hexdigest())
            write_csv(root / downloader.LOG_PATH, downloader.LOG_FIELDS, rows)
    elif failure in {"duplicate_classical", "alien_classical"}:
        path = root / "data/processed/books_classical.csv"
        rows = read_csv(path)
        rows.append(rows[0].copy())
        if failure == "alien_classical":
            rows[-1]["doc_id"] = "book_000000000000"
        write_csv(path, classical_scraper.CSV_FIELDS, rows)
    elif failure == "bad_sample":
        path = root / sample.SAMPLE_RELATIVE_PATH
        rows = read_csv(path)
        rows[1] = rows[0].copy()
        write_csv(path, sample.SAMPLE_COLUMNS, rows)
    elif failure == "bad_hash":
        (root / "data/processed/books_enriched.jsonl").write_bytes(b"bad")
    else:
        if failure == "duplicate_enriched":
            enriched.append(enriched[0])
        elif failure == "incomplete_enriched":
            enriched.pop()
        elif failure == "bad_evidence":
            enriched[0]["evidence"]["primary_topic"][0]["value"] = "unsupported"
        elif failure == "bad_partial":
            enriched[0]["errors"] = []
        write_enriched(root, enriched)
    assert corpus.main(["--project-root", str(root)]) == 2
    assert outputs(root) == initial


def test_staging_failure_does_not_publish(dataset, monkeypatch):
    root, _, _, _ = dataset
    corpus.build_corpora(root)
    initial = outputs(root)
    original = Path.write_bytes

    def broken_write(path, content):
        if path.name == "corpus_b.jsonl":
            raise OSError("secret path")
        return original(path, content)

    monkeypatch.setattr(Path, "write_bytes", broken_write)
    assert corpus.main(["--project-root", str(root)]) == 1
    assert outputs(root) == initial


def test_hidden_metadata_header_never_leaks_value():
    html = (
        "<body><table><tr><th hidden>UPC:</th><td>hidden0001</td></tr>"
        "<tr><th>Useful</th><td>Visible label</td></tr></table></body>"
    )
    assert corpus.extract_visible_text(html) == "Useful Visible label"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("price", "NaN"),
        ("price", "12.5"),
        ("currency", "£"),
        ("rating", "6"),
        ("available_stock", "-1"),
        ("number_of_reviews", "N/A"),
        ("image_url", "../cover.png"),
        ("scraped_at", "yesterday"),
    ],
)
def test_classical_contract_invalid_metadata_is_rejected(dataset, field, value):
    root, _, _, _ = dataset
    path = root / "data/processed/books_classical.csv"
    rows = read_csv(path)
    rows[0][field] = value
    write_csv(path, classical_scraper.CSV_FIELDS, rows)
    assert corpus.main(["--project-root", str(root)]) == 2
    assert not outputs(root)
