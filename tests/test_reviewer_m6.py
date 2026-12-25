"""Independent offline M6 reviewer tests based on the specification and data dictionary."""

import csv
import hashlib
import json
import socket
from pathlib import Path

import pytest

from books_scraping_ri import classical_scraper, corpus, crawler, downloader, sample

STAMP = "2026-12-23T10:00:00Z"
PROCESSED = Path("data/processed")
OUTPUTS = (
    "corpus_a.jsonl",
    "corpus_b.jsonl",
    "corpus_a50.jsonl",
    "corpus_b50.jsonl",
    "corpus_c50.jsonl",
    "corpus_metadata.csv",
    "corpus_report.json",
)
META_FIELDS = (
    "doc_id",
    "price",
    "currency",
    "rating",
    "available_stock",
    "number_of_reviews",
    "image_url",
    "source_url",
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("M6 reviewer tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_enriched(root: Path, rows: list[dict], *, update_report: bool = True) -> None:
    payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
    (root / PROCESSED / "books_enriched.jsonl").write_bytes(payload)
    if update_report:
        report = {"artifact_sha256": {"books_enriched.jsonl": hashlib.sha256(payload).hexdigest()}}
        (root / PROCESSED / "llm_run_report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
        )


def ev(value: str, quote: str = "literal quote", source_field: str = "description") -> dict:
    return {"value": value, "quote": quote, "source_field": source_field}


def enriched_row(doc_id: str, status: str = "valid", **overrides) -> dict:
    base = {
        "doc_id": doc_id,
        "model": "local-llm:1b",
        "prompt_version": "enrich-v3",
        "retries": 0,
        "latency_s": 0.5,
        "input_tokens": 120,
        "output_tokens": 30,
        "primary_topic": None,
        "secondary_topics": [],
        "keywords": [],
        "target_audience": None,
        "evidence": {},
        "validation_status": status,
        "errors": [],
    }
    return base | overrides


def build_project(root: Path) -> dict:
    items = sorted(
        (crawler.compute_doc_id(url), url)
        for i in range(52)
        for url in (f"https://books.toscrape.com/catalogue/harbor-item_{i + 1}/index.html",)
    )
    manifest, log, classical, sample_rows, enriched, html_files = [], [], [], [], [], []
    sentinels: dict[str, dict[str, str]] = {}

    for i, (doc_id, url) in enumerate(items):
        upc, price = f"UPC9900{i:02d}", f"47.{i:02d}"
        image_url = f"https://books.toscrape.com/media/cache/rev_{i:02d}.jpg"
        html = (
            f"<!doctype html><html><body><nav><a href='https://books.toscrape.com/n/{i}'>Nav</a>"
            f"</nav><div class='product_main'><h1>Book {i}</h1>"
            f"<p class='price_color'>£{price}</p><p class='availability'>In stock (5 available)</p>"
            f"</div><p>Notes for volume {i}.</p><table><tr><th>UPC</th><td>{upc}</td></tr>"
            f"<tr><th>Price (incl. tax)</th><td>£{price}</td></tr></table></body></html>"
        ).encode()
        rel = downloader._capture_path(doc_id)
        html_path = root / rel
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_bytes(html)
        html_files.append(html_path)
        sentinels[doc_id] = {"upc": upc, "price": price, "url": url, "image_url": image_url}

        manifest.append(
            {
                "doc_id": doc_id,
                "source_url": url,
                "catalogue_url": "https://books.toscrape.com/",
                "discovered_at": STAMP,
            }
        )
        log.append(
            {
                "doc_id": doc_id,
                "source_url": url,
                "final_url": url,
                "status": "ok",
                "http_status": "200",
                "fetched_at": STAMP,
                "elapsed_ms": "15",
                "bytes": str(len(html)),
                "html_path": rel.as_posix(),
                "sha256": hashlib.sha256(html).hexdigest(),
                "error": "",
            }
        )

        # B50 word counts (0..49): 0, 2, 2, 45x4, 105, 505 -> sum=794, mean=15.88, median=4
        if i == 0:
            title, category, desc = "", "", ""
        elif i in (1, 2):
            title, category, desc = "Twin", "", "Entry"
        elif i == 48:
            title, category, desc = "Long", "Sea", " ".join(f"w{k}" for k in range(103))
        elif i == 49:
            title, category, desc = "Epic", "Sea", " ".join(f"z{k}" for k in range(503))
        else:
            title, category, desc = (
                (f"Volume {i}", "Guides", "field") if i < 50 else (f"Extra {i}", "Notes", "out")
            )

        miss = i == 1
        classical.append(
            {
                "doc_id": doc_id,
                "book_id": upc,
                "title": title,
                "category": category,
                "description": desc,
                "price": "" if miss else price,
                "currency": "" if miss else "GBP",
                "rating": "" if miss else "4",
                "available_stock": "" if miss else ("0" if i == 0 else "5"),
                "number_of_reviews": "" if miss else ("0" if i == 0 else "2"),
                "image_url": "" if miss else image_url,
                "source_url": url,
                "scraped_at": STAMP,
            }
        )

        if i < 50:
            sample_rows.append(
                {"doc_id": doc_id, "source_url": url, "annotator": "A" if i < 25 else "B"}
            )
            if i == 0:
                enriched.append(enriched_row(doc_id, "valid"))
            elif i == 1:
                enriched.append(enriched_row(doc_id, "invalid", errors=["invalid_json"]))
            elif i == 2:
                enriched.append(enriched_row(doc_id, "error", errors=["timeout"]))
            elif i == 3:
                enriched.append(
                    enriched_row(
                        doc_id,
                        "partial",
                        primary_topic="harbors",
                        keywords=["alpha", "beta"],
                        evidence={
                            "primary_topic": [ev("harbors", "harbors quote", "title")],
                            "keywords": [ev("alpha", "a quote"), ev("beta", "b quote")],
                        },
                        errors=["target_audience: unsupported"],
                    )
                )
            else:
                topic = f"topic{i}"
                enriched.append(
                    enriched_row(
                        doc_id,
                        "valid",
                        primary_topic=topic,
                        evidence={"primary_topic": [ev(topic, f"{topic} quote")]},
                    )
                )

    write_csv(root / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest)
    write_csv(root / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    write_csv(root / sample.SAMPLE_RELATIVE_PATH, sample.SAMPLE_COLUMNS, sample_rows)
    write_csv(root / PROCESSED / "books_classical.csv", classical_scraper.CSV_FIELDS, classical)
    write_enriched(root, enriched)
    return {
        "all_ids": [d for d, _ in items],
        "sample_ids": [d for d, _ in items[:50]],
        "enriched": enriched,
        "classical": classical,
        "sample": sample_rows,
        "html_files": html_files,
        "sentinels": sentinels,
    }


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def snap(root: Path) -> dict[str, bytes]:
    return {name: (root / PROCESSED / name).read_bytes() for name in OUTPUTS}


def assert_no_outputs(root: Path) -> None:
    assert not any((root / PROCESSED / name).exists() for name in OUTPUTS)


def test_corpus_a_visible_text_rules():
    html = (
        "<!doctype html><html><body>"
        '<nav><a href="https://books.toscrape.com/home">Home</a> / '
        '<a href="/catalog">Catalog</a></nav>'
        "<script>var hidden_js = 123;</script><style>.x { display: block; }</style>"
        "<noscript>No JS</noscript><template>Tpl</template><p hidden>Hidden attr</p>"
        '<div style="display: none">Hidden disp</div>'
        '<span style="visibility:hidden">Hidden vis</span>'
        '<h1>Harbor Atlas 1984</h1><p class="price_color">£19.50</p>'
        '<p class="availability">In stock (7 available)</p>'
        "<p>Chapter 3 maps 42 islands &amp; "
        '<a href="https://example.invalid/r">reef charts</a> here.</p>'
        '<img src="https://example.invalid/cover.png" alt="Cover alt">'
        "<table><tr><th>UPC</th><td>9988776655</td></tr>"
        "<tr><th>Price (excl. tax)</th><td>£18.00</td></tr>"
        "<tr><th>Price (incl. tax)</th><td>£19.50</td></tr>"
        "<tr><th>Tax</th><td>£1.50</td></tr>"
        "<tr><th>Availability</th><td>In stock (7 available)</td></tr></table></body></html>"
    )
    expected = (
        "Home / Catalog Harbor Atlas 1984 In stock (7 available) "
        "Chapter 3 maps 42 islands & reef charts here. Availability In stock (7 available)"
    )
    assert corpus.extract_visible_text(html) == expected


def test_corpus_b_selective_text_rules():
    row = {"title": "  0  ", "category": "N/A", "description": "Wait... still here\u00a0...more  "}
    assert corpus.build_selective_text(row) == "0 N/A Wait... still here"
    assert corpus.build_selective_text({"title": "", "category": "", "description": ""}) == ""


def test_corpus_c_enriched_text_order_repetitions_and_no_quotes():
    row = enriched_row(
        "book_000000000001",
        "valid",
        primary_topic="navigation",
        secondary_topics=["islands", "navigation"],
        keywords=["reef", "reef", "charts"],
        target_audience="sailors",
        evidence={
            "primary_topic": [ev("navigation", "UNIQUE_QUOTE_1", "title")],
            "secondary_topics": [
                ev("islands", "UNIQUE_QUOTE_2"),
                ev("navigation", "UNIQUE_QUOTE_3"),
            ],
            "keywords": [
                ev("reef", "UNIQUE_QUOTE_4"),
                ev("reef", "UNIQUE_QUOTE_5"),
                ev("charts", "UNIQUE_QUOTE_6"),
            ],
            "target_audience": [ev("sailors", "UNIQUE_QUOTE_7")],
        },
    )
    text = corpus.build_enriched_text("Harbor Atlas", row)
    assert text == "Harbor Atlas navigation islands navigation reef reef charts sailors"
    assert "UNIQUE_QUOTE" not in text


def test_corpus_c50_fallback_matches_b50_byte_for_byte(tmp_path):
    info = build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    b50 = {
        json.loads(ln)["doc_id"]: ln
        for ln in (tmp_path / PROCESSED / "corpus_b50.jsonl").read_bytes().splitlines()
    }
    c50 = {
        json.loads(ln)["doc_id"]: ln
        for ln in (tmp_path / PROCESSED / "corpus_c50.jsonl").read_bytes().splitlines()
    }
    # 0: valid without attributes, 1: invalid, 2: error.
    for idx in (0, 1, 2):
        assert c50[info["sample_ids"][idx]] == b50[info["sample_ids"][idx]]


def test_identity_subsets_empty_and_duplicate_texts_preserved(tmp_path):
    info = build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    for name, expected_ids in (
        ("corpus_a.jsonl", info["all_ids"]),
        ("corpus_b.jsonl", info["all_ids"]),
        ("corpus_a50.jsonl", info["sample_ids"]),
        ("corpus_b50.jsonl", info["sample_ids"]),
        ("corpus_c50.jsonl", info["sample_ids"]),
    ):
        assert [r["doc_id"] for r in read_jsonl(tmp_path / PROCESSED / name)] == expected_ids

    for full_name, sub_name in (
        ("corpus_a.jsonl", "corpus_a50.jsonl"),
        ("corpus_b.jsonl", "corpus_b50.jsonl"),
    ):
        full_lines = set((tmp_path / PROCESSED / full_name).read_bytes().splitlines())
        sub_lines = set((tmp_path / PROCESSED / sub_name).read_bytes().splitlines())
        assert sub_lines <= full_lines

    b50_map = {
        r["doc_id"]: r["text"] for r in read_jsonl(tmp_path / PROCESSED / "corpus_b50.jsonl")
    }
    assert b50_map[info["sample_ids"][0]] == ""
    assert b50_map[info["sample_ids"][1]] == b50_map[info["sample_ids"][2]] == "Twin Entry"


def test_metadata_csv_distinguishes_zero_and_empty_without_text_leakage(tmp_path):
    info = build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    with (tmp_path / PROCESSED / "corpus_metadata.csv").open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert tuple(reader.fieldnames) == META_FIELDS
        meta = {row["doc_id"]: row for row in reader}

    assert meta[info["sample_ids"][0]]["available_stock"] == "0"
    assert meta[info["sample_ids"][0]]["number_of_reviews"] == "0"
    empty_row = meta[info["sample_ids"][1]]
    assert (
        empty_row["price"] == empty_row["available_stock"] == empty_row["number_of_reviews"] == ""
    )
    assert empty_row["source_url"] == info["sentinels"][info["sample_ids"][1]]["url"]

    for name in OUTPUTS[:5]:
        for row in read_jsonl(tmp_path / PROCESSED / name):
            s = info["sentinels"][row["doc_id"]]
            assert all(
                tok not in row["text"] for tok in (s["upc"], s["price"], s["url"], s["image_url"])
            )


def test_report_hand_calculated_metrics_and_sha256(tmp_path):
    build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    report = json.loads((tmp_path / PROCESSED / "corpus_report.json").read_text(encoding="utf-8"))
    # b50: 1 empty (0), 2 identical 2-word texts (1 duplicate), 45x4w, 1x105w, 1x505w -> sum 794.
    b50 = report["corpora"]["b50"]
    assert b50["empty_texts"] == 1
    assert b50["duplicate_texts"] == 1
    assert b50["length_words"] == {
        "min": 0,
        "max": 505,
        "mean": 15.88,
        "median": 4.0,
        "distribution": {"0": 1, "1-100": 47, "101-500": 1, ">500": 1},
    }
    hashes = report["artifact_sha256"]
    assert set(hashes) == set(OUTPUTS[:6])
    for name, expected in hashes.items():
        assert hashlib.sha256((tmp_path / PROCESSED / name).read_bytes()).hexdigest() == expected


def test_two_runs_are_identical_and_inputs_unchanged(tmp_path):
    info = build_project(tmp_path)
    inputs = [
        tmp_path / crawler.MANIFEST_PATH,
        tmp_path / downloader.LOG_PATH,
        tmp_path / sample.SAMPLE_RELATIVE_PATH,
        tmp_path / PROCESSED / "books_classical.csv",
        tmp_path / PROCESSED / "books_enriched.jsonl",
        tmp_path / PROCESSED / "llm_run_report.json",
        *info["html_files"],
    ]
    before = {p: p.read_bytes() for p in inputs}
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    first = snap(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    assert snap(tmp_path) == first
    assert {p: p.read_bytes() for p in inputs} == before


def test_m4_hash_mismatch_only_fails_with_code_2(tmp_path):
    info = build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    prior = snap(tmp_path)
    info["enriched"][0]["model"] = "local-llm:2b"
    write_enriched(tmp_path, info["enriched"], update_report=False)
    assert corpus.main(["--project-root", str(tmp_path)]) == 2
    assert snap(tmp_path) == prior


def test_capture_reread_detects_post_verification_change(tmp_path, monkeypatch):
    build_project(tmp_path)
    real_load = downloader.load_current_captures

    def tamper_after_verify(project_root: Path):
        captures = real_load(project_root)
        target = project_root / captures[0].html_path
        target.write_bytes(target.read_bytes().replace(b"Notes for volume", b"Altered volume!!"))
        return captures

    monkeypatch.setattr(downloader, "load_current_captures", tamper_after_verify)
    assert corpus.main(["--project-root", str(tmp_path)]) == 2
    assert_no_outputs(tmp_path)


@pytest.mark.parametrize("mutation", ["blank_quote", "bad_source_field", "wrong_value", "swapped"])
def test_invalid_m4_evidence_with_updated_hash_fails_with_code_2(tmp_path, mutation):
    info = build_project(tmp_path)
    kw_ev = info["enriched"][3]["evidence"]["keywords"]
    if mutation == "blank_quote":
        kw_ev[0]["quote"] = "   "
    elif mutation == "bad_source_field":
        kw_ev[0]["source_field"] = "category"
    elif mutation == "wrong_value":
        kw_ev[0]["value"] = "gamma"
    else:
        info["enriched"][3]["evidence"]["keywords"] = [kw_ev[1], kw_ev[0]]
    write_enriched(tmp_path, info["enriched"], update_report=True)
    assert corpus.main(["--project-root", str(tmp_path)]) == 2
    assert_no_outputs(tmp_path)


def test_m4_missing_mandatory_key_with_updated_hash_fails_with_code_2(tmp_path):
    info = build_project(tmp_path)
    del info["enriched"][0]["keywords"]
    write_enriched(tmp_path, info["enriched"], update_report=True)
    assert corpus.main(["--project-root", str(tmp_path)]) == 2
    assert_no_outputs(tmp_path)


def test_mid_replace_write_failure_returns_code_1_and_detectable_mismatch(
    tmp_path, monkeypatch, capsys
):
    info = build_project(tmp_path)
    assert corpus.main(["--project-root", str(tmp_path)]) == 0
    capsys.readouterr()
    old_report = (tmp_path / PROCESSED / "corpus_report.json").read_bytes()
    old_hashes = json.loads(old_report)["artifact_sha256"]

    info["classical"][4]["title"] = "Updated Volume Title"
    write_csv(
        tmp_path / PROCESSED / "books_classical.csv",
        classical_scraper.CSV_FIELDS,
        info["classical"],
    )
    real_replace = Path.replace

    def fail_midway(self: Path, target: Path) -> Path:
        if Path(target).name == "corpus_b50.jsonl":
            raise OSError(f"SECRET_DISK_FAULT:{target}")
        return real_replace(self, target)

    monkeypatch.setattr(Path, "replace", fail_midway)
    assert corpus.main(["--project-root", str(tmp_path)]) == 1
    out = capsys.readouterr()
    assert "SECRET_DISK_FAULT" not in out.out + out.err
    assert str(tmp_path) not in out.out + out.err
    assert (tmp_path / PROCESSED / "corpus_report.json").read_bytes() == old_report
    assert any(
        hashlib.sha256((tmp_path / PROCESSED / name).read_bytes()).hexdigest() != expected
        for name, expected in old_hashes.items()
    )
    assert not list((tmp_path / PROCESSED).glob(".m6-*"))


def test_sample_source_url_mismatch_fails_with_code_2(tmp_path):
    info = build_project(tmp_path)
    info["sample"][0]["source_url"] = info["sample"][1]["source_url"]
    write_csv(tmp_path / sample.SAMPLE_RELATIVE_PATH, sample.SAMPLE_COLUMNS, info["sample"])
    assert corpus.main(["--project-root", str(tmp_path)]) == 2
    assert_no_outputs(tmp_path)
