"""Offline integration from the local capture manifest to retrieval metrics."""

import csv
import hashlib
import json
import socket
from collections.abc import Iterable
from pathlib import Path

import pytest

from books_scraping_ri import (
    classical_scraper,
    corpus,
    crawler,
    downloader,
    evaluation,
    llm_scraper,
    retrieval,
    sample,
    validation,
)

ORIGIN = "https://books.toscrape.com"
DATE = "2026-12-20T00:00:00Z"
PROCESSED = Path("data/processed")
GOLD = Path("data/gold_standard")
IMAGE = "../../media/cover.jpg"
PRICE = "£12.50"
QUERIES = (
    ("Q1", "aurora", "Find books about polar lights."),
    ("Q2", "pottery", "Find books about making ceramics."),
    ("Q3", "orchids", "Find books about growing orchids."),
    ("Q4", "glaciers", "Find books about glaciers."),
    ("Q5", "violin", "Find books about playing the violin."),
)


def write_csv(path: Path, fields: Iterable[str], rows: Iterable[Iterable[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def book_values(index: int) -> dict:
    return {
        "book_id": f"{index:04d}",
        "title": ("Aurora Atlas", "Northern Lights")[index] if index < 2 else f"Voyage {index}",
        "category": "Astronomy" if index == 0 else "Travel",
        "description": None if index == 1 else "Illustrated field notes.",
        "price": 12.50,
        "currency": "GBP",
        "rating": 4,
        "available_stock": 3,
        "number_of_reviews": 0,
        "image_url": f"{ORIGIN}/media/cover.jpg",
    }


def book_html(book: dict) -> bytes:
    title, category, description, upc = (
        book[field] for field in ("title", "category", "description", "book_id")
    )
    paragraph = f'<div id="product_description"></div><p>{description}</p>' if description else ""
    return f"""<!doctype html><html><body>
<ul class="breadcrumb"><li>Home</li><li>Books</li><li><a>{category}</a></li><li>{title}</li></ul>
<div class="product_main"><h1>{title}</h1><p class="price_color">{PRICE}</p>
<p class="star-rating Four"></p><p class="availability">In stock (3 available)</p></div>
<div id="product_gallery"><img src="{IMAGE}"></div>
{paragraph}
<table><tr><th>UPC</th><td>{upc}</td></tr><tr><th>Number of reviews</th><td>0</td></tr></table>
</body></html>""".encode()


def write_captures(root: Path) -> dict[str, dict]:
    manifest, log, books = [], [], {}
    for index in range(51):
        url = f"{ORIGIN}/catalogue/integration_{index}/index.html"
        doc_id = crawler.compute_doc_id(url)
        books[doc_id] = book = book_values(index)
        content = book_html(book)
        path = Path("data/raw/books") / f"{doc_id}.html"
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(content)
        manifest.append((doc_id, url, f"{ORIGIN}/", DATE))
        # The downloader needs a capture receipt to verify the existing local HTML.
        log.append(
            (
                doc_id,
                url,
                url,
                "ok",
                200,
                DATE,
                1,
                len(content),
                path.as_posix(),
                hashlib.sha256(content).hexdigest(),
                "",
            )
        )
    write_csv(root / crawler.MANIFEST_PATH, crawler.CSV_FIELDS, manifest)
    write_csv(root / downloader.LOG_PATH, downloader.LOG_FIELDS, log)
    return books


def write_robustness_inputs(root: Path, captures: tuple, sample_ids: set[str]) -> None:
    log = root / validation.ROBUSTNESS_LOG_PATH
    log.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    selected = [capture for capture in captures if capture.doc_id in sample_ids]
    for capture in selected[:10]:
        variant = log.parent / f"{capture.doc_id}.html"
        original = (root / capture.html_path).read_bytes()
        content = original.replace(b"</body>", b"<!-- layout marker --></body>")
        variant.write_bytes(content)
        entries.append(
            {
                "doc_id": capture.doc_id,
                "source_url": capture.source_url,
                "original_path": capture.html_path,
                "original_sha256": capture.sha256,
                "original_bytes": capture.size,
                "variant_path": variant.relative_to(root).as_posix(),
                "variant_sha256": hashlib.sha256(content).hexdigest(),
                "variant_bytes": len(content),
            }
        )
    log.write_text(json.dumps(entries) + "\n", encoding="utf-8", newline="\n")


def model_transport(books: dict[str, dict]) -> llm_scraper.Transport:
    def reply(messages: list[dict[str, str]], schema: dict, _tokens: int) -> llm_scraper.Reply:
        if schema == validation.WARMUP_SCHEMA:
            return llm_scraper.Reply("{}")
        data = json.loads(messages[-1]["content"])
        if schema == llm_scraper.ENRICH_SCHEMA:
            keyword = data["title"].split()[0]
            payload = dict(primary_topic=[], secondary_topics=[], keywords=[], target_audience=[])
            payload["keywords"] = [{"value": keyword, "quote": keyword, "source_field": "title"}]
        else:
            assert schema == llm_scraper.LITERAL_SCHEMA
            book = books[crawler.compute_doc_id(data["source_url"])]
            quotes = {
                "price": PRICE,
                "currency": PRICE,
                "rating": "star-rating Four",
                "available_stock": "In stock (3 available)",
                "number_of_reviews": "0",
                "image_url": IMAGE,
            }
            payload = {
                field: {"value": value, "quote": quotes.get(field, value)}
                for field, value in book.items()
            }
        return llm_scraper.Reply(json.dumps(payload))

    return reply


class OfflineEncoder:
    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] if "aurora" in text.lower() else [0.0, 1.0] for text in texts]

    encode_documents = encode_queries


@pytest.fixture(scope="module", autouse=True)
def no_network():
    attempts = []

    def refuse(_socket, address):
        attempts.append(address)
        raise OSError("network access is not allowed")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, "connect", refuse)
        yield
    assert not attempts


def write_annotations(root: Path, books: dict[str, dict], selected: set[str]) -> None:
    best, related = list(books)[:2]
    gold_rows = (
        {"doc_id": doc_id, **book, "price": f"{book['price']:.2f}"}
        for doc_id, book in books.items()
        if doc_id in selected
    )
    write_csv(
        root / validation.GOLD_PATH,
        validation.GOLD_FIELDS,
        ([row[field] for field in validation.GOLD_FIELDS] for row in gold_rows),
    )
    write_csv(root / GOLD / "queries.csv", retrieval.QUERY_FIELDS, QUERIES)
    relevance = {best: 2, related: 1}
    write_csv(
        root / GOLD / "qrels_50.csv",
        ("query_id", "doc_id", "relevance"),
        (
            (qid, doc_id, relevance.get(doc_id, 0) if qid == "Q1" else 0)
            for qid, _, _ in QUERIES
            for doc_id in sorted(selected)
        ),
    )


@pytest.fixture(scope="module")
def ranked_collection(tmp_path_factory: pytest.TempPathFactory):
    tmp_path = tmp_path_factory.mktemp("pipeline")
    books = write_captures(tmp_path)
    best, related = list(books)[:2]
    captures = downloader.load_current_captures(tmp_path)
    sample.freeze_sample(tmp_path, captures, seed=17)
    selected = {row["doc_id"] for row in read_csv(tmp_path / sample.SAMPLE_RELATIVE_PATH)}
    assert len(selected) == 50 and selected < books.keys() and {best, related} <= selected
    write_annotations(tmp_path, books, selected)
    write_robustness_inputs(tmp_path, captures, selected)

    assert classical_scraper.extract_all(tmp_path) == 0
    transport = model_transport(books)
    config = llm_scraper.Config(model="fixture-model")
    metadata = {
        "model": config.model,
        "model_digest": "0" * 64,
        "ollama_version": "fixture",
        "client_version": "fixture",
        "hardware": "fixture",
    }
    llm_scraper.run(tmp_path, config, transport, model_metadata=metadata)
    assert validation.run_robustness(tmp_path, transport, metadata) == 0
    assert validation.evaluate(tmp_path) == 0
    corpus.build_corpora(tmp_path)
    assert retrieval.run(tmp_path, "bm25") == 0
    assert retrieval.run(tmp_path, "dense", encoder=OfflineEncoder()) == 0
    return tmp_path, best, related, set(books), selected


def test_pipeline_to_rankings(ranked_collection):
    tmp_path, best, related, all_ids, sample_ids = ranked_collection
    for path, expected_ids in (
        (validation.CLASSICAL_CSV_PATH, all_ids),
        (validation.LLM_CSV_PATH, sample_ids),
    ):
        rows = read_csv(tmp_path / path)
        by_id = {row["doc_id"]: row for row in rows}
        assert len(rows) == len(expected_ids) and by_id.keys() == expected_ids
        assert (by_id[best]["book_id"], by_id[best]["title"], by_id[best]["price"]) == (
            "0000",
            "Aurora Atlas",
            "12.50",
        )
        assert by_id[related]["description"] == ""

    metrics = json.loads((tmp_path / validation.METRICS_PATH).read_text(encoding="utf-8"))
    for method in ("classical", "llm"):
        accuracy = metrics["sample"][method]["summary"]["overall"]["accuracy"]
        assert accuracy == {"numerator": 500, "denominator": 500, "value": 1.0}
    comparisons = read_csv(tmp_path / validation.COMPARISONS_PATH)
    assert {row["doc_id"] for row in comparisons if row["dataset"] == "sample"} == sample_ids

    for name in ("a", "b", "a50", "b50", "c50"):
        rows = read_jsonl(tmp_path / PROCESSED / f"corpus_{name}.jsonl")
        expected_ids = sample_ids if name.endswith("50") else all_ids
        texts = {row["doc_id"]: row["text"] for row in rows}
        assert len(rows) == len(expected_ids) and texts.keys() == expected_ids
        if name == "c50":
            assert texts[best] == "Aurora Atlas Astronomy Illustrated field notes. Aurora"
    for model, names in (
        ("bm25", ("a50", "b50", "c50", "a_full", "b_full")),
        ("dense", ("a50", "b50", "c50")),
    ):
        for name in names:
            rows = read_csv(tmp_path / PROCESSED / f"rankings_{model}_{name}.csv")
            first = next(row for row in rows if row["query_id"] == "Q1")
            assert (first["rank"], first["doc_id"]) == ("1", best)
            expected_ids = sample_ids if name.endswith("50") else all_ids
            assert {row["doc_id"] for row in rows} <= expected_ids


def test_pipeline_evaluation(ranked_collection):
    tmp_path, *_ = ranked_collection
    assert evaluation.run(tmp_path) == 0
    processed = tmp_path / PROCESSED
    by_query = read_csv(processed / "evaluation_by_query.csv")
    assert len(by_query) == 40
    row = next(
        row
        for row in by_query
        if (row["query_id"], row["model"], row["corpus"]) == ("Q1", "bm25", "B50")
    )
    # Only the grade-2 Aurora Atlas matches. P@5 = 1/5 = 0.2.
    # DCG = 3/log2(2) = 3. The ideal also includes grade-1 Northern Lights:
    # IDCG = 3 + 1/log2(3) = 3.63092975, so NDCG@10 = 0.826235.
    assert row["precision_at_5"] == "0.200000"
    assert row["ndcg_at_10"] == "0.826235"
    macro = read_csv(processed / "evaluation_macro.csv")
    assert len(macro) == 8
    summary = next(row for row in macro if (row["model"], row["corpus"]) == ("bm25", "B50"))
    assert (summary["query_count"], summary["mean_precision_at_5"]) == ("5", "0.040000")
    report = json.loads((processed / "evaluation_report.json").read_text(encoding="utf-8"))
    for filename in ("evaluation_by_query.csv", "evaluation_macro.csv"):
        assert hashlib.sha256((processed / filename).read_bytes()).hexdigest() in json.dumps(report)
