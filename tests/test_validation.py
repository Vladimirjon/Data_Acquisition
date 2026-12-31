"""Offline unit and integration tests for M5 validation and robustness."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import types
from dataclasses import asdict
from pathlib import Path

import pytest

from books_scraping_ri import classical_scraper, crawler, downloader, llm_scraper, validation
from books_scraping_ri.llm_scraper import FIELDS, Config, Reply

BASE_URLS = [
    "https://books.toscrape.com/catalogue/alpha-book_1/index.html",
    "https://books.toscrape.com/catalogue/beta-book_2/index.html",
    "https://books.toscrape.com/catalogue/gamma-book_3/index.html",
    "https://books.toscrape.com/catalogue/extra-book_4/index.html",
]


def _make_html(
    *,
    upc: str,
    title: str,
    category: str,
    description: str | None,
    price: str,
    rating_word: str,
    stock: int,
    reviews: int,
    img_src: str,
    main_class: str = "product_main",
) -> bytes:
    desc = f'<div id="product_description"></div><p>{description}</p>' if description else ""
    html = (
        "<html><body>"
        f'<ul class="breadcrumb"><li>Home</li><li>Books</li><li><a>{category}</a></li>'
        f"<li>{title}</li></ul>"
        f'<div class="{main_class}"><h1>{title}</h1>'
        f'<p class="price_color">£{price}</p>'
        f'<p class="star-rating {rating_word}"></p>'
        f'<p class="availability">In stock ({stock} available)</p></div>'
        f'<div id="product_gallery"><img src="{img_src}"></div>{desc}'
        f"<table><tr><th>UPC</th><td>{upc}</td></tr>"
        f"<tr><th>Number of reviews</th><td>{reviews}</td></tr></table>"
        "</body></html>"
    )
    return html.encode("utf-8")


def _write_csv(path: Path, fieldnames: tuple[str, ...], rows: list[dict[str, str]]) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path.read_bytes()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _snapshot(directory: Path) -> dict[str, bytes]:
    if not directory.exists():
        return {}
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file()
    }


def _literal_reply_from_values(values: dict[str, str]) -> str:
    rating_words = {"1": "One", "2": "Two", "3": "Three", "4": "Four", "5": "Five"}
    img_src = "../../media/" + values["image_url"].rsplit("/", 1)[-1]
    payload = {
        "book_id": {"value": values["book_id"], "quote": values["book_id"]},
        "title": {"value": values["title"], "quote": values["title"]},
        "category": {"value": values["category"], "quote": values["category"]},
        "description": (
            {"value": values["description"], "quote": values["description"]}
            if values["description"]
            else {"value": None, "quote": None}
        ),
        "price": {"value": float(values["price"]), "quote": f"£{values['price']}"},
        "currency": {"value": values["currency"], "quote": f"£{values['price']}"},
        "rating": {
            "value": int(values["rating"]),
            "quote": f"star-rating {rating_words[values['rating']]}",
        },
        "available_stock": {
            "value": int(values["available_stock"]),
            "quote": f"In stock ({values['available_stock']} available)",
        },
        "number_of_reviews": {
            "value": int(values["number_of_reviews"]),
            "quote": values["number_of_reviews"],
        },
        "image_url": {"value": values["image_url"], "quote": img_src},
    }
    return json.dumps(payload, ensure_ascii=False)


def _build_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """Create a miniature project (4 catalog, 3 sample, 2 robustness) in tmp_path."""
    monkeypatch.setattr(validation, "SAMPLE_SIZE", 3)
    monkeypatch.setattr(validation, "ROBUSTNESS_SIZE", 2)
    monkeypatch.setattr(validation, "M3_REPEATS", 5)

    specs = [
        dict(
            url=BASE_URLS[0],
            upc="001a",
            title="Alpha Atlas",
            category="Science",
            description="A story about stars.",
            price="12.50",
            rating_word="Four",
            stock=5,
            reviews=0,
            img_src="../../media/alpha.jpg",
        ),
        dict(
            url=BASE_URLS[1],
            upc="002b",
            title="Beta Moon",
            category="Fiction",
            description=None,
            price="20.00",
            rating_word="Five",
            stock=0,
            reviews=2,
            img_src="../../media/beta.jpg",
        ),
        dict(
            url=BASE_URLS[2],
            upc="003c",
            title="Gamma Sea",
            category="Travel",
            description="Waves and maps.",
            price="8.99",
            rating_word="Three",
            stock=10,
            reviews=1,
            img_src="../../media/gamma.jpg",
        ),
        dict(
            url=BASE_URLS[3],
            upc="004d",
            title="Extra Book",
            category="History",
            description="Outside sample.",
            price="15.00",
            rating_word="Two",
            stock=3,
            reviews=0,
            img_src="../../media/extra.jpg",
        ),
    ]

    ts = "2026-12-20T10:00:00Z"
    manifest_rows, crawl_rows, classical_rows = [], [], []
    books: dict[str, dict] = {}
    for spec in specs:
        doc_id = crawler.compute_doc_id(spec["url"])
        html_bytes = _make_html(**{k: v for k, v in spec.items() if k != "url"})
        rel_html = Path("data/raw/books") / f"{doc_id}.html"
        html_file = tmp_path / rel_html
        html_file.parent.mkdir(parents=True, exist_ok=True)
        html_file.write_bytes(html_bytes)
        manifest_rows.append(
            {
                "doc_id": doc_id,
                "source_url": spec["url"],
                "catalogue_url": "https://books.toscrape.com/catalogue/page-1.html",
                "discovered_at": ts,
            }
        )
        crawl_rows.append(
            {
                "doc_id": doc_id,
                "source_url": spec["url"],
                "final_url": spec["url"],
                "status": "ok",
                "http_status": "200",
                "fetched_at": ts,
                "elapsed_ms": "10",
                "bytes": str(len(html_bytes)),
                "html_path": rel_html.as_posix(),
                "sha256": _sha(html_bytes),
                "error": "",
            }
        )
        extracted, _ = classical_scraper.extract_book(html_bytes, spec["url"])
        classical_rows.append(
            {"doc_id": doc_id, **extracted, "source_url": spec["url"], "scraped_at": ts}
        )
        books[doc_id] = {
            "doc_id": doc_id,
            "spec": spec,
            "html": html_bytes,
            "values": extracted,
            "rel_html": rel_html.as_posix(),
        }

    _write_csv(tmp_path / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest_rows)
    _write_csv(tmp_path / downloader.LOG_PATH, downloader.LOG_FIELDS, crawl_rows)
    _write_csv(
        tmp_path / validation.CLASSICAL_CSV_PATH, classical_scraper.CSV_FIELDS, classical_rows
    )

    sample_ids = sorted(list(books)[:3])
    _write_csv(
        tmp_path / "data/gold_standard/sample_50.csv",
        ("doc_id", "source_url", "annotator"),
        [
            {"doc_id": d, "source_url": books[d]["spec"]["url"], "annotator": "A"}
            for d in sample_ids
        ],
    )
    _write_csv(
        tmp_path / validation.GOLD_PATH,
        validation.GOLD_FIELDS,
        [{"doc_id": d, **books[d]["values"]} for d in sample_ids],
    )

    def _typed_value(field: str, raw: str) -> object:
        if raw == "":
            return None
        if field == "price":
            return float(raw)
        if field in {"rating", "available_stock", "number_of_reviews"}:
            return int(raw)
        return raw

    llm_csv_rows, llm_ev_lines = [], []
    for idx, doc_id in enumerate(sample_ids):
        vals = dict(books[doc_id]["values"])
        ev = {
            f: {
                "value": _typed_value(f, vals[f]),
                "quote": vals[f] or None,
                "present_in_html": True if vals[f] else None,
                "supports_value": True if vals[f] else None,
            }
            for f in FIELDS
        }
        llm_csv_rows.append(
            {
                "doc_id": doc_id,
                **vals,
                "source_url": books[doc_id]["spec"]["url"],
                "scraped_at": ts,
            }
        )
        llm_ev_lines.append(
            json.dumps(
                {
                    "doc_id": doc_id,
                    "model": Config.model,
                    "prompt_version": llm_scraper.LITERAL_VERSION,
                    "validation_status": "valid",
                    "retries": 0,
                    "latency_s": 1.0 + idx * 0.5,
                    "input_tokens": 100,
                    "output_tokens": 50,
                    "evidence": ev,
                    "errors": [],
                }
            )
        )
    llm_csv_bytes = _write_csv(
        tmp_path / validation.LLM_CSV_PATH, llm_scraper.CSV_FIELDS, llm_csv_rows
    )
    llm_ev_bytes = ("\n".join(llm_ev_lines) + "\n").encode("utf-8")
    (tmp_path / validation.LLM_EVIDENCE_PATH).write_bytes(llm_ev_bytes)
    enriched_bytes = b"{}\n"
    (tmp_path / "data/processed/books_enriched.jsonl").write_bytes(enriched_bytes)

    frozen_meta = {
        "model_digest": "digest_abc123",
        "ollama_version": "0.40.25",
        "client_version": "0.6.5",
        "hardware": "Equipo B CPU",
    }
    llm_report = {
        "model_metadata": frozen_meta,
        "config": asdict(Config()),
        "scraped_at": ts,
        "literal_prompt": llm_scraper.LITERAL_PROMPT,
        "enrich_prompt": llm_scraper.ENRICH_PROMPT,
        "retry_prompt": llm_scraper.RETRY_PROMPT,
        "literal_prompt_version": llm_scraper.LITERAL_VERSION,
        "enrich_prompt_version": llm_scraper.ENRICH_VERSION,
        "literal_schema": llm_scraper.LITERAL_SCHEMA,
        "enrich_schema": llm_scraper.ENRICH_SCHEMA,
        "artifact_sha256": {
            "books_llm.csv": _sha(llm_csv_bytes),
            "llm_evidence.jsonl": _sha(llm_ev_bytes),
            "books_enriched.jsonl": _sha(enriched_bytes),
        },
    }
    (tmp_path / validation.LLM_REPORT_PATH).write_text(
        json.dumps(llm_report, indent=2) + "\n", encoding="utf-8"
    )

    rob_ids = sample_ids[:2]
    change_log = []
    for idx, doc_id in enumerate(rob_ids):
        spec = books[doc_id]["spec"]
        var_bytes = _make_html(
            **{k: v for k, v in spec.items() if k != "url"},
            main_class="product_details" if idx == 0 else "product_main",
        )
        if idx == 1:
            var_bytes = var_bytes.replace(b"</body>", b"<!-- variant --></body>")
        rel_var = Path("data/gold_standard/robustness") / f"{doc_id}.html"
        var_file = tmp_path / rel_var
        var_file.parent.mkdir(parents=True, exist_ok=True)
        var_file.write_bytes(var_bytes)
        change_log.append(
            {
                "doc_id": doc_id,
                "source_url": spec["url"],
                "original_path": books[doc_id]["rel_html"],
                "variant_path": rel_var.as_posix(),
                "original_sha256": _sha(books[doc_id]["html"]),
                "variant_sha256": _sha(var_bytes),
                "original_bytes": len(books[doc_id]["html"]),
                "variant_bytes": len(var_bytes),
            }
        )
    (tmp_path / validation.ROBUSTNESS_LOG_PATH).write_text(
        json.dumps(change_log, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "root": tmp_path,
        "books": books,
        "sample_ids": sample_ids,
        "rob_ids": rob_ids,
        "runtime_meta": {**frozen_meta, "hardware": "Equipo A CPU"},
        "llm_report": llm_report,
    }


def _make_transport(
    books: dict[str, dict],
    *,
    calls: list[str] | None = None,
    timeout_on: set[tuple[str, bool]] | None = None,
    exec_error_on: set[tuple[str, bool]] | None = None,
    fail_warmup_after: int | None = None,
) -> llm_scraper.Transport:
    timeout_on, exec_error_on = timeout_on or set(), exec_error_on or set()
    warmup_count = 0

    def transport(messages: list[dict[str, str]], schema: dict, limit: int) -> Reply:
        nonlocal warmup_count
        if schema == validation.WARMUP_SCHEMA:
            warmup_count += 1
            if calls is not None:
                calls.append("warmup")
            if fail_warmup_after is not None and warmup_count > fail_warmup_after:
                raise ConnectionError("server down")
            return Reply("{}")
        data = json.loads(messages[1]["content"])
        if "html" in data:
            html = data["html"]
            doc_id = crawler.compute_doc_id(data["source_url"])
            is_var = "product_details" in html or html.encode("utf-8") != books[doc_id]["html"]
            if calls is not None:
                calls.append(f"literal:{'variant' if is_var else 'original'}:{doc_id}")
            if (doc_id, is_var) in timeout_on:
                raise TimeoutError("simulated timeout")
            if (doc_id, is_var) in exec_error_on:
                raise RuntimeError("simulated execution error")
            return Reply(_literal_reply_from_values(books[doc_id]["values"]), 100, 40)
        if calls is not None:
            calls.append("enrich")
        return Reply(
            json.dumps(
                {
                    "primary_topic": [],
                    "secondary_topics": [],
                    "keywords": [],
                    "target_audience": [],
                }
            ),
            20,
            10,
        )

    return transport


def test_public_api_and_no_matplotlib_import() -> None:
    for name in ("classify", "summarize", "run_robustness", "evaluate", "plot"):
        assert callable(getattr(validation, name))
    assert "matplotlib" not in sys.modules


@pytest.mark.parametrize("subcommand", ["robustness", "evaluate", "plot"])
def test_cli_subcommands_show_help_without_root(
    subcommand: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        validation._build_parser().parse_args([subcommand, "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert subcommand in out
    assert "--root" not in out


def test_spec_section5_example() -> None:
    rows = [
        ("1", "title", "Example Atlas", "Example Atlas", True),
        ("1", "description", "", "", None),
        ("1", "rating", "5", "", None),
        ("2", "title", "Blue Moon", "blue moon", False),
        ("2", "description", "A long story.", "A long story. ...more", True),
        ("2", "rating", "4", "4", True),
        ("3", "title", "Red Sea", "Red Sea", True),
        ("3", "description", "", "A sea story.", True),
        ("3", "rating", "2", "Two", True),
    ]
    comparisons = [
        {
            "doc_id": doc_id,
            "field": field,
            "gold": gold,
            "output": output,
            "outcome": validation.classify(field, gold, output),
            "supports_value": sv,
        }
        for doc_id, field, gold, output, sv in rows
    ]
    assert [c["outcome"] for c in comparisons] == [
        "correct",
        "correct",
        "omission",
        "wrong",
        "correct",
        "correct",
        "correct",
        "invented",
        "wrong",
    ]
    overall = validation.summarize(comparisons)["overall"]
    assert (
        overall["total"],
        overall["correct"],
        overall["omission"],
        overall["wrong"],
        overall["invented"],
    ) == (9, 5, 1, 2, 1)
    assert overall["accuracy"] == {"numerator": 5, "denominator": 9, "value": 5 / 9}
    assert overall["accuracy_present"] == {"numerator": 4, "denominator": 7, "value": 4 / 7}
    assert overall["completeness"] == {"numerator": 6, "denominator": 7, "value": 6 / 7}
    assert overall["unsupported_rate"] == {"numerator": 1, "denominator": 7, "value": 1 / 7}
    assert overall["unsupported_by_outcome"] == {"correct": 0, "wrong": 1, "invented": 0}

    classical_only = [{**c, "method": "classical", "supports_value": None} for c in comparisons]
    assert validation.summarize(classical_only)["overall"]["unsupported_rate"] is None


@pytest.mark.parametrize(
    ("field", "gold", "output", "expected"),
    [
        ("price", "24.5", "24.50", "correct"),
        ("price", "24.50", "24.5", "correct"),
        ("price", "24.50", "£24.50", "wrong"),
        ("price", "", "£24.50", "invented"),
        ("price", "24.50", "1,234.50", "wrong"),
        ("price", "24.50", "\u0662\u0664.\u0665\u0660", "wrong"),
        ("available_stock", "0", "", "omission"),
        ("available_stock", "", "0", "invented"),
        ("available_stock", "0", "0", "correct"),
        ("number_of_reviews", "0", "00", "correct"),
        ("rating", "", "N/A", "invented"),
        ("rating", "5", "N/A", "wrong"),
        ("rating", "4", "\u0664", "wrong"),
        ("rating", "", "null", "invented"),
        ("category", "Science Fiction", "science fiction", "correct"),
        ("currency", "GBP", "gbp", "correct"),
        ("title", "Blue Moon", "blue moon", "wrong"),
        ("title", "A\u00a0\u00a0long\n  title", "A long title", "correct"),
        ("title", "Cafe\u0301", "Caf\u00e9", "correct"),
        ("book_id", "00123", "00123", "correct"),
        ("book_id", "00123", "123", "wrong"),
        ("description", "A long story.", "A long story. ...more", "correct"),
        ("description", "A long story.", "A long story. ...more ...more", "wrong"),
        ("description", "A long story about stars.", "A long story", "wrong"),
        ("description", "", "", "correct"),
        (
            "image_url",
            "https://books.toscrape.com/media/Cover.jpg",
            "HTTPS://Books.ToScrape.COM/media/Cover.jpg",
            "correct",
        ),
        (
            "image_url",
            "https://books.toscrape.com/media/Cover.jpg",
            "../../media/Cover.jpg",
            "wrong",
        ),
        (
            "image_url",
            "https://books.toscrape.com/media/Cover.jpg",
            "https://books.toscrape.com/media/cover.jpg",
            "wrong",
        ),
        (
            "image_url",
            "https://user@example.com/x",
            "https://example.com/x",
            "wrong",
        ),
        (
            "image_url",
            "HTTPS://user@Example.COM/x",
            "https://user@example.com/x",
            "correct",
        ),
    ],
)
def test_classify_dictionary_rules(field: str, gold: str, output: str, expected: str) -> None:
    assert validation.classify(field, gold, output) == expected


def test_unsupported_values_are_split_by_outcome() -> None:
    rows = [
        ("title", "Red Sea", "Red Sea", False),
        ("rating", "4", "4", False),
        ("price", "8.99", "9.99", False),
        ("description", "", "A sea story.", False),
        ("category", "Travel", "Fiction", True),
        ("currency", "GBP", "", None),
    ]
    comparisons = [
        {
            "method": "llm",
            "field": field,
            "gold": gold,
            "output": output,
            "outcome": validation.classify(field, gold, output),
            "supports_value": supports,
        }
        for field, gold, output, supports in rows
    ]
    overall = validation.summarize(comparisons)["overall"]
    assert overall["unsupported_rate"] == {"numerator": 4, "denominator": 5, "value": 4 / 5}
    assert overall["unsupported_by_outcome"] == {"correct": 2, "wrong": 1, "invented": 1}
    assert (overall["correct"], overall["wrong"]) == (2, 2)

    classical = validation.summarize([{**c, "method": "classical"} for c in comparisons])
    assert classical["overall"]["unsupported_by_outcome"] is None


def test_zero_denominator_returns_none() -> None:
    all_null = [
        {
            "method": "llm",
            "field": "description",
            "gold": "",
            "output": "",
            "outcome": "correct",
            "supports_value": None,
        }
    ]
    overall = validation.summarize(all_null)["overall"]
    assert overall["accuracy"]["value"] == 1.0
    assert overall["accuracy_present"] == {"numerator": 0, "denominator": 0, "value": None}
    assert overall["completeness"] == {"numerator": 0, "denominator": 0, "value": None}
    assert overall["unsupported_rate"] == {"numerator": 0, "denominator": 0, "value": None}

    empty = validation.summarize([])["overall"]
    assert empty["accuracy"]["value"] is None
    assert empty["unsupported_rate"] is None


def test_robustness_order_progress_timeout_resume_and_evaluate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    ticks = iter([i * 0.01 for i in range(1, 5000)])
    monkeypatch.setattr(validation, "CLOCK", lambda: next(ticks))

    calls: list[str] = []
    rob_ids = env["rob_ids"]
    transport = _make_transport(env["books"], calls=calls, timeout_on={(rob_ids[1], True)})
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    stderr = capsys.readouterr().err
    assert "M5: 1/8" in stderr and "M5: 8/8" in stderr

    # Warmup first, then originals, then variants; timeout triggers a follow-up warmup check.
    assert calls[0] == "warmup"
    assert calls.count("warmup") == 2
    literal_calls = [c for c in calls if c.startswith("literal:")]
    assert list(dict.fromkeys(literal_calls)) == [
        f"literal:original:{rob_ids[0]}",
        f"literal:original:{rob_ids[1]}",
        f"literal:variant:{rob_ids[0]}",
        f"literal:variant:{rob_ids[1]}",
    ]
    run_doc = json.loads((tmp_path / validation.ROBUSTNESS_RUN_PATH).read_text(encoding="utf-8"))
    cs = run_doc["classical_sample"]
    assert cs["csv_sha256"] == _sha((tmp_path / validation.CLASSICAL_CSV_PATH).read_bytes())
    assert set(cs["latency_s"]) == set(env["sample_ids"])
    assert cs["invalid_encoding"] == 0

    jsonl_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
    lines = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 8
    timeout_rec = next(
        r
        for r in lines
        if r["method"] == "llm" and r["version"] == "variant" and r["doc_id"] == rob_ids[1]
    )
    assert timeout_rec["status"] == "error"
    assert all(v == "" for v in timeout_rec["values"].values())

    # Resume when complete: must NOT call transport or re-measure M3.
    resume_calls: list[str] = []
    monkeypatch.setattr(
        validation, "CLOCK", lambda: (_ for _ in ()).throw(AssertionError("clock called"))
    )
    assert (
        validation.run_robustness(
            tmp_path, _make_transport(env["books"], calls=resume_calls), env["runtime_meta"]
        )
        == 0
    )
    assert resume_calls == []

    # Truncated last line (no trailing LF) is discarded and only that item is repeated.
    monkeypatch.setattr(validation, "CLOCK", lambda: next(ticks))
    raw_lines = jsonl_path.read_bytes().splitlines(keepends=True)
    jsonl_path.write_bytes(b"".join(raw_lines[:-1]) + raw_lines[-1][:20])
    partial_calls: list[str] = []
    assert (
        validation.run_robustness(
            tmp_path,
            _make_transport(env["books"], calls=partial_calls, timeout_on={(rob_ids[1], True)}),
            env["runtime_meta"],
        )
        == 0
    )
    assert partial_calls[0] == "warmup"
    assert all(
        c == f"literal:variant:{rob_ids[1]}" for c in partial_calls if c.startswith("literal:")
    )

    # Evaluate does NOT use CLOCK and produces byte-identical outputs across runs.
    monkeypatch.setattr(
        validation, "CLOCK", lambda: (_ for _ in ()).throw(AssertionError("clock called"))
    )

    def eval_once() -> tuple[bytes, bytes]:
        assert validation.evaluate(tmp_path) == 0
        return (
            (tmp_path / validation.COMPARISONS_PATH).read_bytes(),
            (tmp_path / validation.METRICS_PATH).read_bytes(),
        )

    csv1, json1 = eval_once()
    csv2, json2 = eval_once()
    assert csv1 == csv2 and json1 == json2

    metrics = json.loads(json1.decode("utf-8"))
    m3_rob = metrics["robustness"]["classical"]
    assert m3_rob["original"]["summary"]["overall"]["accuracy"]["numerator"] == 20
    assert m3_rob["variant"]["summary"]["overall"]["accuracy"]["numerator"] == 15
    assert m3_rob["delta_accuracy"]["overall"] == pytest.approx(-0.25)
    assert m3_rob["transitions"]["overall"]["correct_to_incorrect"] == 5
    assert m3_rob["transitions"]["overall"]["incorrect_to_correct"] == 0
    assert m3_rob["repeatability_vs_sample"] == {"numerator": 20, "denominator": 20, "value": 1.0}
    assert metrics["sample"]["classical"]["api_cost"] is None
    assert metrics["sample"]["classical"]["summary"]["overall"]["unsupported_rate"] is None

    null_on_var1 = 1 if env["books"][rob_ids[1]]["values"]["description"] == "" else 0
    m4_rob = metrics["robustness"]["llm"]
    assert m4_rob["variant"]["execution_errors"]["error_docs"] == 1
    assert m4_rob["variant"]["summary"]["overall"]["accuracy"]["numerator"] == 10 + null_on_var1
    assert m4_rob["delta_accuracy"]["overall"] == pytest.approx((10 + null_on_var1 - 20) / 20)


def test_warmup_failure_returns_model_unavailable_without_m4_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    calls: list[str] = []
    transport = _make_transport(env["books"], calls=calls, fail_warmup_after=0)
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "model_unavailable"}
    assert calls == ["warmup"]
    assert not (tmp_path / validation.ROBUSTNESS_JSONL_PATH).exists()


@pytest.mark.parametrize("failure_kind", ["exec_error", "timeout"])
def test_mid_run_server_down_checks_warmup_and_resumes(
    failure_kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    rob_ids = env["rob_ids"]
    kwargs = (
        {"exec_error_on": {(rob_ids[1], False)}}
        if failure_kind == "exec_error"
        else {"timeout_on": {(rob_ids[1], False)}}
    )
    down_transport = _make_transport(env["books"], fail_warmup_after=1, **kwargs)
    assert validation.run_robustness(tmp_path, down_transport, env["runtime_meta"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "model_unavailable"}

    jsonl_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
    saved = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines()]
    assert len(saved) == 5  # 4 classical + 1st llm original; 2nd original was NOT saved.
    assert not any(
        r["method"] == "llm" and r["version"] == "original" and r["doc_id"] == rob_ids[1]
        for r in saved
    )

    # Resume with healthy server: 2nd original IS repeated and run completes.
    resume_calls: list[str] = []
    assert (
        validation.run_robustness(
            tmp_path, _make_transport(env["books"], calls=resume_calls), env["runtime_meta"]
        )
        == 0
    )
    assert f"literal:original:{rob_ids[1]}" in resume_calls
    assert len(jsonl_path.read_text(encoding="utf-8").splitlines()) == 8


def test_single_doc_execution_error_kept_when_warmup_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    rob_ids = env["rob_ids"]
    calls: list[str] = []
    transport = _make_transport(env["books"], calls=calls, exec_error_on={(rob_ids[0], True)})
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    assert calls.count("warmup") == 2  # initial warmup + health check after execution_error
    lines = [
        json.loads(line)
        for line in (tmp_path / validation.ROBUSTNESS_JSONL_PATH)
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    err_rec = next(
        r
        for r in lines
        if r["method"] == "llm" and r["version"] == "variant" and r["doc_id"] == rob_ids[0]
    )
    assert err_rec["status"] == "error" and "execution_error" in err_rec["errors"]


def test_read_error_in_robustness_reports_invalid_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    target_name = f"{env['rob_ids'][0]}.html"
    orig_read = Path.read_bytes
    reads = 0

    def fail_on_measure(self: Path) -> bytes:
        nonlocal reads
        if self.name == target_name and "raw" in self.parts:
            reads += 1
            if reads > 1:  # 1st read is change_log verification; 2nd is inside _measure_m3.
                raise OSError("read failed")
        return orig_read(self)

    monkeypatch.setattr(Path, "read_bytes", fail_on_measure)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 2
    )
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}


def test_duplicate_outside_sample_and_missing_rows_in_m3_and_m4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    extra_id = crawler.compute_doc_id(BASE_URLS[3])
    missing_id = crawler.compute_doc_id(BASE_URLS[1])

    # Duplicate outside sample + missing sample row in books_classical.csv.
    c_path = tmp_path / validation.CLASSICAL_CSV_PATH
    c_rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
    extra_row = next(r for r in c_rows if r["doc_id"] == extra_id)
    _write_csv(
        c_path,
        classical_scraper.CSV_FIELDS,
        [r for r in c_rows if r["doc_id"] != missing_id] + [extra_row],
    )

    # Missing sample row in books_llm.csv (with updated artifact_sha256).
    l_path = tmp_path / validation.LLM_CSV_PATH
    l_rows = [
        r
        for r in downloader._read_rows(l_path, llm_scraper.CSV_FIELDS)
        if r["doc_id"] != missing_id
    ]
    new_l_bytes = _write_csv(l_path, llm_scraper.CSV_FIELDS, l_rows)
    rep_path = tmp_path / validation.LLM_REPORT_PATH
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    rep["artifact_sha256"]["books_llm.csv"] = _sha(new_l_bytes)
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    assert validation.evaluate(tmp_path) == 0
    metrics = json.loads((tmp_path / validation.METRICS_PATH).read_text(encoding="utf-8"))
    for method in ("classical", "llm"):
        m = metrics["sample"][method]
        assert m["execution_errors"]["missing_rows"] == 1
        assert m["summary"]["overall"]["total"] == 30
        assert m["summary"]["overall"]["correct"] == 21
        assert m["summary"]["overall"]["omission"] == 9


def test_llm_evidence_unicode_line_separators_and_invalid_utf8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    capsys.readouterr()

    ev_path = tmp_path / validation.LLM_EVIDENCE_PATH
    rep_path = tmp_path / validation.LLM_REPORT_PATH
    rep = json.loads(rep_path.read_text(encoding="utf-8"))

    # Unescaped U+2028 / U+2029 / U+0085 inside JSON strings must NOT split JSONL lines.
    raw_text = ev_path.read_text(encoding="utf-8")
    first_line, rest = raw_text.split("\n", 1)
    first_obj = json.loads(first_line)
    first_obj["evidence"]["title"]["quote"] = "Alpha\u2028Atlas\u2029\u0085"
    new_ev = (json.dumps(first_obj, ensure_ascii=False) + "\n" + rest).encode("utf-8")
    ev_path.write_bytes(new_ev)
    rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(new_ev)
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    assert validation.evaluate(tmp_path) == 0
    capsys.readouterr()

    # Invalid UTF-8 bytes in llm_evidence.jsonl must return invalid_input (code 2), not raise.
    bad_utf8 = b"\xff\xfe\n"
    ev_path.write_bytes(bad_utf8)
    rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(bad_utf8)
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    before = _snapshot(tmp_path / "data/processed")
    assert validation.evaluate(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert _snapshot(tmp_path / "data/processed") == before


@pytest.mark.parametrize(
    ("scenario", "expected_cause"),
    [
        ("bad_digest", "config_mismatch"),
        ("rob_doc_not_in_sample", "invalid_input"),
        ("classical_mismatch_in_rob", "classical_mismatch"),
        ("resume_other_hw", "config_mismatch"),
        ("resume_changed_classical_csv", "config_mismatch"),
        ("corrupt_middle_rob", "invalid_input"),
        ("corrupt_complete_last_line", "invalid_input"),
        ("incomplete_rob", "invalid_input"),
        ("eval_changed_classical_csv", "invalid_input"),
        ("bad_llm_sha", "invalid_input"),
        ("foreign_llm_id", "invalid_input"),
        ("dup_classical_sample", "invalid_input"),
        ("bad_classical_source_url", "invalid_input"),
        ("bad_llm_source_url", "invalid_input"),
        ("excess_invalid_encoding", "invalid_input"),
        ("deep_nested_json_eval", "invalid_input"),
        ("deep_nested_json_rob", "invalid_input"),
    ],
)
def test_error_table_conditions_do_not_write(
    scenario: str,
    expected_cause: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    processed = tmp_path / "data/processed"
    calls: list[str] = []

    if scenario == "bad_digest":
        before = _snapshot(processed)
        bad_meta = {**env["runtime_meta"], "model_digest": "wrong"}
        code = validation.run_robustness(
            tmp_path, _make_transport(env["books"], calls=calls), bad_meta
        )
        assert calls == []
    elif scenario == "rob_doc_not_in_sample":
        extra_id = crawler.compute_doc_id(BASE_URLS[3])
        cl_path = tmp_path / validation.ROBUSTNESS_LOG_PATH
        cl = json.loads(cl_path.read_text(encoding="utf-8"))
        extra_var = tmp_path / f"data/gold_standard/robustness/{extra_id}.html"
        extra_var.write_bytes(env["books"][extra_id]["html"])
        cl[0] = {
            "doc_id": extra_id,
            "source_url": env["books"][extra_id]["spec"]["url"],
            "original_path": env["books"][extra_id]["rel_html"],
            "variant_path": f"data/gold_standard/robustness/{extra_id}.html",
            "original_sha256": _sha(env["books"][extra_id]["html"]),
            "variant_sha256": _sha(env["books"][extra_id]["html"]),
            "original_bytes": len(env["books"][extra_id]["html"]),
            "variant_bytes": len(env["books"][extra_id]["html"]),
        }
        cl_path.write_text(json.dumps(cl, indent=2) + "\n", encoding="utf-8")
        before = _snapshot(processed)
        code = validation.run_robustness(
            tmp_path, _make_transport(env["books"], calls=calls), env["runtime_meta"]
        )
        assert calls == []
    elif scenario == "classical_mismatch_in_rob":
        c_path = tmp_path / validation.CLASSICAL_CSV_PATH
        rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
        tampered = [
            dict(r, title="Wrong") if r["doc_id"] == env["sample_ids"][0] else r for r in rows
        ]
        _write_csv(c_path, classical_scraper.CSV_FIELDS, tampered)
        before = _snapshot(processed)
        code = validation.run_robustness(
            tmp_path, _make_transport(env["books"]), env["runtime_meta"]
        )
    elif scenario == "deep_nested_json_rob":
        (tmp_path / validation.LLM_REPORT_PATH).write_text(
            "[" * 5000 + "]" * 5000, encoding="utf-8"
        )
        before = _snapshot(processed)
        code = validation.run_robustness(
            tmp_path, _make_transport(env["books"], calls=calls), env["runtime_meta"]
        )
        assert calls == []
    else:
        assert (
            validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"])
            == 0
        )
        capsys.readouterr()
        if scenario == "resume_other_hw":
            before = _snapshot(processed)
            code = validation.run_robustness(
                tmp_path,
                _make_transport(env["books"], calls=calls),
                {**env["runtime_meta"], "hardware": "Other PC"},
            )
            assert calls == []
        elif scenario == "resume_changed_classical_csv":
            c_path = tmp_path / validation.CLASSICAL_CSV_PATH
            rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
            rows[0]["title"] = "Changed"
            _write_csv(c_path, classical_scraper.CSV_FIELDS, rows)
            before = _snapshot(processed)
            code = validation.run_robustness(
                tmp_path, _make_transport(env["books"], calls=calls), env["runtime_meta"]
            )
            assert calls == []
        elif scenario in {"corrupt_middle_rob", "corrupt_complete_last_line"}:
            rob_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
            lines = rob_path.read_bytes().splitlines(keepends=True)
            lines[1 if scenario == "corrupt_middle_rob" else -1] = b"{broken\n"
            rob_path.write_bytes(b"".join(lines))
            before = _snapshot(processed)
            code = validation.run_robustness(
                tmp_path, _make_transport(env["books"], calls=calls), env["runtime_meta"]
            )
            assert calls == []
        else:
            if scenario == "incomplete_rob":
                rob_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
                rob_path.write_bytes(b"".join(rob_path.read_bytes().splitlines(keepends=True)[:-1]))
            elif scenario == "eval_changed_classical_csv":
                c_path = tmp_path / validation.CLASSICAL_CSV_PATH
                rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
                rows[0]["title"] = "Changed"
                _write_csv(c_path, classical_scraper.CSV_FIELDS, rows)
            elif scenario == "bad_llm_sha":
                llm_csv = tmp_path / validation.LLM_CSV_PATH
                llm_csv.write_bytes(llm_csv.read_bytes() + b"\n")
            elif scenario == "foreign_llm_id":
                llm_csv = tmp_path / validation.LLM_CSV_PATH
                rows = list(downloader._read_rows(llm_csv, llm_scraper.CSV_FIELDS))
                data = _write_csv(
                    llm_csv,
                    llm_scraper.CSV_FIELDS,
                    [*rows, {**rows[0], "doc_id": crawler.compute_doc_id(BASE_URLS[3])}],
                )
                rep_path = tmp_path / validation.LLM_REPORT_PATH
                rep = json.loads(rep_path.read_text(encoding="utf-8"))
                rep["artifact_sha256"]["books_llm.csv"] = _sha(data)
                rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
            elif scenario == "dup_classical_sample":
                c_path = tmp_path / validation.CLASSICAL_CSV_PATH
                rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
                sample_row = next(r for r in rows if r["doc_id"] == env["sample_ids"][0])
                _write_csv(c_path, classical_scraper.CSV_FIELDS, [*rows, sample_row])
            elif scenario == "bad_classical_source_url":
                c_path = tmp_path / validation.CLASSICAL_CSV_PATH
                rows = list(downloader._read_rows(c_path, classical_scraper.CSV_FIELDS))
                for r in rows:
                    if r["doc_id"] == env["sample_ids"][0]:
                        r["source_url"] = BASE_URLS[3]
                data = _write_csv(c_path, classical_scraper.CSV_FIELDS, rows)
                run_path = tmp_path / validation.ROBUSTNESS_RUN_PATH
                run_doc = json.loads(run_path.read_text(encoding="utf-8"))
                run_doc["classical_sample"]["csv_sha256"] = _sha(data)
                run_path.write_text(json.dumps(run_doc, indent=2) + "\n", encoding="utf-8")
            elif scenario == "bad_llm_source_url":
                llm_csv = tmp_path / validation.LLM_CSV_PATH
                rows = list(downloader._read_rows(llm_csv, llm_scraper.CSV_FIELDS))
                rows[0]["source_url"] = BASE_URLS[3]
                data = _write_csv(llm_csv, llm_scraper.CSV_FIELDS, rows)
                rep_path = tmp_path / validation.LLM_REPORT_PATH
                rep = json.loads(rep_path.read_text(encoding="utf-8"))
                rep["artifact_sha256"]["books_llm.csv"] = _sha(data)
                rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
            elif scenario == "excess_invalid_encoding":
                run_path = tmp_path / validation.ROBUSTNESS_RUN_PATH
                run_doc = json.loads(run_path.read_text(encoding="utf-8"))
                run_doc["classical_sample"]["invalid_encoding"] = 1  # Every row has values.
                run_path.write_text(json.dumps(run_doc, indent=2) + "\n", encoding="utf-8")
            elif scenario == "deep_nested_json_eval":
                (tmp_path / validation.ROBUSTNESS_RUN_PATH).write_text(
                    "[" * 5000 + "]" * 5000, encoding="utf-8"
                )
            before = _snapshot(processed)
            code = validation.evaluate(tmp_path)

    assert code == 2
    assert json.loads(capsys.readouterr().out) == {"error": expected_cause}
    assert _snapshot(processed) == before


@pytest.mark.parametrize(
    ("target", "bad_latency"),
    [
        ("rob", -0.1),
        ("rob", float("nan")),
        ("rob", float("inf")),
        ("rob", "1.0"),
        ("rob", True),
        ("rob", 10**400),
        ("ev", -1.0),
        ("ev", float("nan")),
        ("ev", "fast"),
        ("ev", 10**400),
    ],
)
def test_invalid_latencies_rejected_and_null_allowed_in_llm_evidence(
    target: str,
    bad_latency: object,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    capsys.readouterr()

    if target == "rob":
        rob_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
        recs = [json.loads(line) for line in rob_path.read_text(encoding="utf-8").splitlines()]
        recs[0]["latency_s"] = bad_latency
        rob_path.write_text(
            "\n".join(json.dumps(r, allow_nan=True) for r in recs) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    else:
        ev_path = tmp_path / validation.LLM_EVIDENCE_PATH
        rep_path = tmp_path / validation.LLM_REPORT_PATH
        recs = [json.loads(line) for line in ev_path.read_text(encoding="utf-8").splitlines()]
        recs[0]["latency_s"] = None
        null_bytes = ("\n".join(json.dumps(r) for r in recs) + "\n").encode("utf-8")
        ev_path.write_bytes(null_bytes)
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(null_bytes)
        rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
        assert validation.evaluate(tmp_path) == 0
        capsys.readouterr()

        recs[0]["latency_s"] = bad_latency
        bad_bytes = ("\n".join(json.dumps(r, allow_nan=True) for r in recs) + "\n").encode("utf-8")
        ev_path.write_bytes(bad_bytes)
        rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(bad_bytes)
        rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

    before = _snapshot(tmp_path / "data/processed")
    assert validation.evaluate(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert _snapshot(tmp_path / "data/processed") == before


@pytest.mark.parametrize(
    "where", ["llm_evidence_null_sv", "llm_evidence_missing_key", "rob_null_sv"]
)
def test_incoherent_m4_evidence_rejected(
    where: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    capsys.readouterr()

    if where == "rob_null_sv":
        rob_path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
        recs = [json.loads(line) for line in rob_path.read_text(encoding="utf-8").splitlines()]
        llm_rec = next(r for r in recs if r["method"] == "llm")
        llm_rec["supports_value"]["title"] = None  # title output is non-empty!
        rob_path.write_text(
            "\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8", newline="\n"
        )
    else:
        ev_path = tmp_path / validation.LLM_EVIDENCE_PATH
        rep_path = tmp_path / validation.LLM_REPORT_PATH
        recs = [json.loads(line) for line in ev_path.read_text(encoding="utf-8").splitlines()]
        if where == "llm_evidence_null_sv":
            recs[0]["evidence"]["title"]["supports_value"] = None
        else:
            del recs[0]["evidence"]["title"]
        bad_bytes = ("\n".join(json.dumps(r) for r in recs) + "\n").encode("utf-8")
        ev_path.write_bytes(bad_bytes)
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(bad_bytes)
        rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

    before = _snapshot(tmp_path / "data/processed")
    assert validation.evaluate(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert _snapshot(tmp_path / "data/processed") == before


def _run_then_evaluate_rejects(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    before = _snapshot(root / "data/processed")
    assert validation.evaluate(root) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert _snapshot(root / "data/processed") == before


def _empty(rec: dict) -> dict:
    """Return the changes that leave a robustness record without values."""
    supports = None if rec["method"] == "classical" else dict.fromkeys(FIELDS)
    return {"values": dict.fromkeys(FIELDS, ""), "supports_value": supports}


@pytest.mark.parametrize(
    ("method", "change"),
    [
        ("llm", lambda r: {"values": {**r["values"], "rating": 4}}),
        ("llm", lambda r: {"values": {**r["values"], "price": "12.5"}}),
        ("llm", lambda r: {"values": {**r["values"], "rating": "9"}}),
        ("llm", lambda r: {"values": {**r["values"], "available_stock": "05"}}),
        ("llm", lambda r: {"values": {**r["values"], "currency": "gbp"}}),
        ("llm", lambda r: {"values": {**r["values"], "image_url": "../../media/a.jpg"}}),
        ("llm", lambda r: {"values": {**r["values"], "title": " "}}),
        ("llm", lambda r: {"values": list(FIELDS)}),
        ("llm", lambda r: {"status": "done"}),
        ("llm", lambda r: {"status": None}),
        ("llm", lambda r: {"errors": "timeout"}),
        ("llm", lambda r: {"errors": [1]}),
        ("llm", lambda r: {"errors": ["title: omitted_value"]}),
        ("llm", lambda r: {"status": "partial"}),
        ("llm", lambda r: {"status": "partial", "errors": ["title: unsupported_value"]}),
        ("llm", lambda r: {"status": "partial", "errors": ["title: omitted_value"]}),
        ("llm", lambda r: {"supports_value": {**r["supports_value"], "title": False}}),
        ("llm", lambda r: {"status": "error", "errors": ["timeout"]}),
        ("llm", lambda r: {**_empty(r), "status": "error", "errors": ["other"]}),
        ("llm", lambda r: {**_empty(r), "status": "partial", "errors": ["title: omitted_value"]}),
        ("llm", lambda r: {"retries": -1}),
        ("llm", lambda r: {"retries": True}),
        ("llm", lambda r: {"retries": 1.0}),
        ("llm", lambda r: {"retries": 2}),  # The frozen configuration allows one.
        ("classical", lambda r: {"retries": 1}),
        ("classical", lambda r: {"values": {**r["values"], "title": ""}}),
        ("classical", lambda r: {**_empty(r), "status": "invalid", "errors": ["title: x"]}),
        ("classical", lambda r: {**_empty(r), "status": "error", "errors": ["title: x"]}),
    ],
)
def test_incoherent_robustness_records_rejected(
    method: str,
    change,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rec = next(r for r in recs if r["method"] == method and r["status"] == "valid")
    rec.update(change(rec))
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8", newline="\n")
    _run_then_evaluate_rejects(tmp_path, capsys)


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("price", "x"),
        ("price", "12.5"),
        ("rating", "9"),
        ("available_stock", "05"),
        ("currency", "gbp"),
        ("image_url", "http://books.toscrape.com/a.jpg"),
        ("title", " "),
    ],
)
def test_invalid_gold_values_rejected(
    field: str,
    bad_value: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    gold_path = tmp_path / validation.GOLD_PATH
    rows = list(downloader._read_rows(gold_path, validation.GOLD_FIELDS))
    rows[0][field] = bad_value
    _write_csv(gold_path, validation.GOLD_FIELDS, rows)
    _run_then_evaluate_rejects(tmp_path, capsys)


def test_classical_unreadable_value_in_robustness_counts_as_wrong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    path = tmp_path / validation.ROBUSTNESS_JSONL_PATH
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    target = next(r for r in recs if r["method"] == "classical" and r["version"] == "original")
    target["values"]["price"] = "x"
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8", newline="\n")

    assert validation.evaluate(tmp_path) == 0
    rows = list(
        downloader._read_rows(tmp_path / validation.COMPARISONS_PATH, validation.COMPARISON_FIELDS)
    )
    row = next(
        r
        for r in rows
        if (r["dataset"], r["method"], r["doc_id"], r["field"])
        == ("original", "classical", target["doc_id"], "price")
    )
    assert row["outcome"] == "wrong"


def _change_evidence(root: Path, change) -> None:
    """Edit the first evidence record and update its hash in the M4 report."""
    path, report_path = root / validation.LLM_EVIDENCE_PATH, root / validation.LLM_REPORT_PATH
    recs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    change(recs[0])
    data = ("\n".join(json.dumps(r) for r in recs) + "\n").encode("utf-8")
    path.write_bytes(data)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["artifact_sha256"]["llm_evidence.jsonl"] = _sha(data)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def _title(**changes: object):
    return lambda rec: rec["evidence"]["title"].update(changes)


@pytest.mark.parametrize(
    "change",
    [
        _title(value="Another title"),  # Differs from books_llm.csv.
        _title(value=None, quote=None, present_in_html=None, supports_value=None),
        _title(value=None),
        _title(supports_value=False),  # Its status still says "valid".
        _title(present_in_html=False),
        _title(quote=None),
        _title(extra=1),
        lambda rec: rec.update(validation_status="done"),
        lambda rec: rec.update(validation_status="partial"),
        lambda rec: rec.update(validation_status="error", errors=["timeout"]),
        lambda rec: rec.update(errors=["title: unsupported_value"]),
        lambda rec: rec.update(retries=5),
        lambda rec: rec.pop("retries"),
    ],
)
def test_evidence_must_match_csv_and_status(
    change, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    _change_evidence(tmp_path, change)
    _run_then_evaluate_rejects(tmp_path, capsys)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            lambda rec: rec["evidence"]["price"].update(
                value=rec["evidence"]["price"]["value"] + 0.001
            ),
            id="price_third_decimal",
        ),
        pytest.param(
            lambda rec: rec["evidence"]["price"].update(
                value=f"{rec['evidence']['price']['value']:.2f}"
            ),
            id="price_as_str",
        ),
        pytest.param(
            lambda rec: rec["evidence"]["rating"].update(
                value=str(rec["evidence"]["rating"]["value"])
            ),
            id="rating_as_str",
        ),
        pytest.param(
            lambda rec: rec["evidence"]["rating"].update(value=True),
            id="rating_bool",
        ),
        pytest.param(
            lambda rec: rec["evidence"]["rating"].update(value=0),
            id="rating_below_range",
        ),
        pytest.param(
            lambda rec: rec["evidence"]["rating"].update(value=6),
            id="rating_above_range",
        ),
        *[
            pytest.param(lambda rec, k=key: rec.pop(k), id=f"missing_{key}")
            for key in (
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
            )
        ],
        pytest.param(lambda rec: rec.update(extra=1), id="extra_key"),
        pytest.param(lambda rec: rec.update(model=""), id="model_empty"),
        pytest.param(lambda rec: rec.update(model="   "), id="model_blank"),
        pytest.param(lambda rec: rec.update(model=None), id="model_none"),
        pytest.param(lambda rec: rec.update(model=123), id="model_int"),
        pytest.param(lambda rec: rec.update(model="other:model"), id="model_mismatch"),
        pytest.param(lambda rec: rec.update(prompt_version=""), id="prompt_version_empty"),
        pytest.param(lambda rec: rec.update(prompt_version="   "), id="prompt_version_blank"),
        pytest.param(lambda rec: rec.update(prompt_version=None), id="prompt_version_none"),
        pytest.param(lambda rec: rec.update(prompt_version=1), id="prompt_version_int"),
        pytest.param(
            lambda rec: rec.update(prompt_version="literal-v99"), id="prompt_version_mismatch"
        ),
        pytest.param(lambda rec: rec.update(input_tokens=-1), id="input_tokens_neg"),
        pytest.param(lambda rec: rec.update(input_tokens=True), id="input_tokens_bool"),
        pytest.param(lambda rec: rec.update(input_tokens=1.5), id="input_tokens_float"),
        pytest.param(lambda rec: rec.update(input_tokens="100"), id="input_tokens_str"),
        pytest.param(lambda rec: rec.update(output_tokens=-1), id="output_tokens_neg"),
        pytest.param(lambda rec: rec.update(output_tokens=False), id="output_tokens_bool"),
        pytest.param(lambda rec: rec.update(output_tokens=2.0), id="output_tokens_float"),
        pytest.param(lambda rec: rec.update(output_tokens="50"), id="output_tokens_str"),
    ],
)
def test_evidence_schema_and_field_types_rejected(
    change, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    _change_evidence(tmp_path, change)
    _run_then_evaluate_rejects(tmp_path, capsys)


@pytest.mark.parametrize("name", ["ROBUSTNESS_JSONL_PATH", "LLM_EVIDENCE_PATH"])
def test_duplicate_json_keys_rejected(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    path = tmp_path / getattr(validation, name)
    raw = path.read_bytes()
    changed = raw.replace(b'"doc_id":', b'"doc_id": "book_000000000000", "doc_id":', 1)
    assert changed != raw
    path.write_bytes(changed)
    report_path = tmp_path / validation.LLM_REPORT_PATH
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["artifact_sha256"]["llm_evidence.jsonl"] = _sha(
        (tmp_path / validation.LLM_EVIDENCE_PATH).read_bytes()
    )
    report_path.write_text(json.dumps(report) + "\n", encoding="utf-8")
    _run_then_evaluate_rejects(tmp_path, capsys)


def test_evidence_allows_null_latency_and_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    _change_evidence(
        tmp_path,
        lambda rec: rec.update(latency_s=None, input_tokens=None, output_tokens=None),
    )
    assert validation.evaluate(tmp_path) == 0


def test_missing_llm_csv_row_still_validates_evidence_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    missing_id = env["sample_ids"][0]
    l_path = tmp_path / validation.LLM_CSV_PATH
    l_rows = [
        r
        for r in downloader._read_rows(l_path, llm_scraper.CSV_FIELDS)
        if r["doc_id"] != missing_id
    ]
    new_l_bytes = _write_csv(l_path, llm_scraper.CSV_FIELDS, l_rows)
    rep_path = tmp_path / validation.LLM_REPORT_PATH
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    rep["artifact_sha256"]["books_llm.csv"] = _sha(new_l_bytes)
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    assert validation.evaluate(tmp_path) == 0

    _change_evidence(tmp_path, lambda rec: rec["evidence"]["rating"].update(value="4"))
    _run_then_evaluate_rejects(tmp_path, capsys)


def test_missing_doc_in_both_llm_csv_and_evidence_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    missing_id = env["sample_ids"][0]
    l_path = tmp_path / validation.LLM_CSV_PATH
    l_rows = [
        r
        for r in downloader._read_rows(l_path, llm_scraper.CSV_FIELDS)
        if r["doc_id"] != missing_id
    ]
    new_l_bytes = _write_csv(l_path, llm_scraper.CSV_FIELDS, l_rows)
    ev_path = tmp_path / validation.LLM_EVIDENCE_PATH
    ev_lines = [
        line
        for line in ev_path.read_text(encoding="utf-8").splitlines()
        if json.loads(line)["doc_id"] != missing_id
    ]
    new_ev_bytes = ("\n".join(ev_lines) + "\n").encode("utf-8")
    ev_path.write_bytes(new_ev_bytes)
    rep_path = tmp_path / validation.LLM_REPORT_PATH
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    rep["artifact_sha256"]["books_llm.csv"] = _sha(new_l_bytes)
    rep["artifact_sha256"]["llm_evidence.jsonl"] = _sha(new_ev_bytes)
    rep_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")

    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    _run_then_evaluate_rejects(tmp_path, capsys)


def test_unsupported_evidence_with_numeric_price_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0

    def change(rec: dict) -> None:
        price = rec["evidence"]["price"]
        price["value"] = float(price["value"])  # 12.5 in the JSONL is 12.50 in the CSV.
        rec["evidence"]["title"]["supports_value"] = False
        rec.update(validation_status="partial", errors=["title: unsupported_value"])

    _change_evidence(tmp_path, change)
    assert validation.evaluate(tmp_path) == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda rep: rep["artifact_sha256"].pop("books_enriched.jsonl"),
        lambda rep: rep["artifact_sha256"].update({"other.jsonl": "0" * 64}),
        lambda rep: rep["artifact_sha256"].update({"books_enriched.jsonl": "0" * 64}),
        lambda rep: rep["artifact_sha256"].update({"books_enriched.jsonl": None}),
        lambda rep: rep.update(artifact_sha256=list(rep["artifact_sha256"])),
        lambda rep: rep.update(model_metadata=[]),
        lambda rep: rep["config"].update(max_retries="1"),
        lambda rep: rep.pop("literal_prompt_version"),
        lambda rep: rep.update(literal_prompt_version="   "),
        lambda rep: rep.update(literal_prompt_version=123),
    ],
)
def test_llm_report_structure_and_hashes_required(
    change, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    path = tmp_path / validation.LLM_REPORT_PATH
    report = json.loads(path.read_text(encoding="utf-8"))
    change(report)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    _run_then_evaluate_rejects(tmp_path, capsys)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda run: run.pop("run_at"), id="run_at_missing"),
        pytest.param(lambda run: run.update(run_at=None), id="run_at_null"),
        pytest.param(lambda run: run.update(run_at="2026-12-24"), id="run_at_not_utc_datetime"),
        pytest.param(lambda run: run.update(extra=1), id="extra_key"),
        pytest.param(lambda run: run["model_metadata"].update(extra=1), id="extra_metadata_key"),
    ],
)
def test_robustness_run_schema_required_to_evaluate_and_resume(
    change, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    path = tmp_path / validation.ROBUSTNESS_RUN_PATH
    run = json.loads(path.read_text(encoding="utf-8"))
    change(run)
    path.write_text(json.dumps(run), encoding="utf-8")
    _run_then_evaluate_rejects(tmp_path, capsys)
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}


def test_negative_max_retries_rejected_before_calling_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    path = tmp_path / validation.LLM_REPORT_PATH
    report = json.loads(path.read_text(encoding="utf-8"))
    report["config"]["max_retries"] = -1
    path.write_text(json.dumps(report), encoding="utf-8")
    calls: list[str] = []
    transport = _make_transport(env["books"], calls=calls)
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert calls == []
    assert not (tmp_path / validation.ROBUSTNESS_RUN_PATH).exists()


@pytest.mark.parametrize("change", [{"max_retries": True}, {"temperature": 0}, {"think": 0}])
def test_robustness_run_config_types_must_match_report(
    change: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    transport = _make_transport(env["books"])
    assert validation.run_robustness(tmp_path, transport, env["runtime_meta"]) == 0
    path = tmp_path / validation.ROBUSTNESS_RUN_PATH
    run = json.loads(path.read_text(encoding="utf-8"))
    run["config"].update(change)
    path.write_text(json.dumps(run), encoding="utf-8")
    capsys.readouterr()
    assert validation.evaluate(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "config_mismatch"}


def test_evaluate_serializes_json_before_writing_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    capsys.readouterr()

    real_dumps = json.dumps

    def fail_metrics_dumps(obj, *args, **kwargs):
        if isinstance(obj, dict) and "sample_size" in obj:
            raise ValueError("cannot serialize")
        return real_dumps(obj, *args, **kwargs)

    monkeypatch.setattr(json, "dumps", fail_metrics_dumps)
    before = _snapshot(tmp_path / "data/processed")
    assert validation.evaluate(tmp_path) == 1
    assert _snapshot(tmp_path / "data/processed") == before


def test_write_error_preserves_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _build_project(tmp_path, monkeypatch)
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    assert validation.evaluate(tmp_path) == 0
    capsys.readouterr()

    metrics_path = tmp_path / validation.METRICS_PATH
    previous = metrics_path.read_bytes()
    monkeypatch.setattr(
        downloader, "_atomic_write", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
    )
    assert validation.evaluate(tmp_path) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "write_error"}
    assert metrics_path.read_bytes() == previous


def _stub_matplotlib(monkeypatch: pytest.MonkeyPatch, captured: dict[str, object]) -> None:
    try:
        import matplotlib  # noqa: F401
    except ImportError:

        class _Axis:
            def __init__(self, idx: int) -> None:
                self.idx = idx

            def set_xticks(self, pos, labels=None, **kwargs) -> None:
                captured[f"xticks_{self.idx}"] = (labels, kwargs)

            def __getattr__(self, _name: str):
                return lambda *a, **k: None

        class _Fig:
            def text(self, _x, _y, text: str, **_k) -> None:
                captured["footer"] = text

            def tight_layout(self, **_k) -> None:
                pass

            def savefig(self, buf, format: str = "png", dpi: int = 150) -> None:
                buf.write(b"\x89PNG\r\n\x1a\n")

        fake_plt = types.ModuleType("matplotlib.pyplot")
        fake_plt.subplots = lambda *a, **k: (_Fig(), (_Axis(0), _Axis(1)))  # type: ignore[attr-defined]
        fake_plt.close = lambda fig: None  # type: ignore[attr-defined]
        fake_mpl = types.ModuleType("matplotlib")
        fake_mpl.use = lambda backend: None  # type: ignore[attr-defined]
        fake_mpl.pyplot = fake_plt  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "matplotlib", fake_mpl)
        monkeypatch.setitem(sys.modules, "matplotlib.pyplot", fake_plt)


def test_plot_missing_input_and_render(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert validation.plot(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}

    env = _build_project(tmp_path, monkeypatch)
    ticks = iter([i * 0.01 for i in range(1, 5000)])
    monkeypatch.setattr(validation, "CLOCK", lambda: next(ticks))
    assert (
        validation.run_robustness(tmp_path, _make_transport(env["books"]), env["runtime_meta"]) == 0
    )
    assert validation.evaluate(tmp_path) == 0
    capsys.readouterr()

    captured: dict[str, object] = {}
    _stub_matplotlib(monkeypatch, captured)

    assert validation.plot(tmp_path) == 0
    assert (tmp_path / validation.PLOT_PATH).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    if "xticks_1" in captured:
        labels, kwargs = captured["xticks_1"]  # type: ignore[misc]
        assert labels == [
            "M3, 3 fichas\nequipo A",
            "M4, 3 fichas\nequipo B",
            "M3, 2 originales\nequipo A",
            "M4, 2 originales\nequipo A",
        ]
        assert "rotation" not in kwargs
        assert captured["footer"] == "Equipo A: Equipo A CPU\nEquipo B: Equipo B CPU"


def _valid_metrics() -> dict:
    return {
        "sample_size": 3,
        "robustness_size": 2,
        "sample": {
            "classical": {
                "summary": {"by_field": {f: {"accuracy": {"value": 0.9}} for f in FIELDS}},
                "latency_s": {"median": 0.5, "hardware": "CPU A"},
            },
            "llm": {
                "summary": {"by_field": {f: {"accuracy": {"value": 0.8}} for f in FIELDS}},
                "latency_s": {"median": 1.2, "hardware": "CPU B"},
            },
        },
        "robustness": {
            "classical": {"original": {"latency_s": {"median": 0.4}}},
            "llm": {"original": {"latency_s": {"median": 1.1}}},
        },
    }


def _set_acc(val: object):
    return lambda m: m["sample"]["llm"]["summary"]["by_field"]["title"]["accuracy"].update(
        value=val
    )


def _set_lat(val: object):
    return lambda m: m["sample"]["llm"]["latency_s"].update(median=val)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(_set_acc(1.2), id="acc_gt_1"),
        pytest.param(_set_acc(-1), id="acc_neg"),
        pytest.param(_set_acc(True), id="acc_bool"),
        pytest.param(_set_acc(float("nan")), id="acc_nan"),
        pytest.param(_set_acc("0.5"), id="acc_str"),
        pytest.param(_set_acc([0.5]), id="acc_list"),
        pytest.param(_set_lat(float("nan")), id="lat_nan"),
        pytest.param(_set_lat(float("inf")), id="lat_inf"),
        pytest.param(_set_lat(True), id="lat_bool"),
        pytest.param(_set_lat(10**400), id="lat_overflow"),
        pytest.param(_set_lat(0), id="lat_zero"),
        pytest.param(_set_lat(-1), id="lat_neg"),
        pytest.param(_set_lat(None), id="lat_none"),
        pytest.param(
            lambda m: m["sample"]["classical"]["latency_s"].update(hardware=""),
            id="hw_a_empty",
        ),
        pytest.param(
            lambda m: m["sample"]["llm"]["latency_s"].update(hardware="   "),
            id="hw_b_blank",
        ),
        pytest.param(
            lambda m: m["sample"]["llm"]["latency_s"].update(hardware=None),
            id="hw_b_none",
        ),
        pytest.param(lambda m: m.pop("sample_size"), id="sample_size_missing"),
        pytest.param(lambda m: m.update(sample_size="50"), id="sample_size_str"),
        pytest.param(lambda m: m.update(robustness_size=0), id="robustness_size_zero"),
    ],
)
def test_plot_rejects_invalid_metrics_without_creating_png(
    change,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    metrics = _valid_metrics()
    change(metrics)
    metrics_path = tmp_path / validation.METRICS_PATH
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics, allow_nan=True) + "\n", encoding="utf-8")
    # Block matplotlib import to prove invalid inputs fail before importing it.
    monkeypatch.setitem(sys.modules, "matplotlib", None)

    assert validation.plot(tmp_path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}
    assert not (tmp_path / validation.PLOT_PATH).exists()


def test_plot_allows_null_accuracy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    metrics = _valid_metrics()
    metrics["sample"]["llm"]["summary"]["by_field"]["description"]["accuracy"]["value"] = None
    metrics_path = tmp_path / validation.METRICS_PATH
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics) + "\n", encoding="utf-8")
    _stub_matplotlib(monkeypatch, {})

    assert validation.plot(tmp_path) == 0
    assert (tmp_path / validation.PLOT_PATH).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
