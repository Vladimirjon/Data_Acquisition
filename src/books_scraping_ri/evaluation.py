"""M8: Evaluate frozen retrieval rankings against the shared judged sample."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

from books_scraping_ri import downloader, sample

GOLD = Path("data/gold_standard")
PROCESSED = Path("data/processed")
QUERY_PATH = GOLD / "queries.csv"
QRELS_PATH = GOLD / "qrels_50.csv"
QUERY_FIELDS = ("query_id", "query_text", "information_need")
QRELS_FIELDS = ("query_id", "doc_id", "relevance")
RANK_FIELDS = ("query_id", "doc_id", "rank", "score", "corpus", "model")
SYSTEMS = (
    ("bm25", "A50", "a50"),
    ("bm25", "B50", "b50"),
    ("bm25", "C50", "c50"),
    ("dense", "A50", "a50"),
    ("dense", "B50", "b50"),
    ("dense", "C50", "c50"),
    ("bm25", "A_full", "a_full"),
    ("bm25", "B_full", "b_full"),
)
CORPUS_FILES = {
    "A50": "a50",
    "B50": "b50",
    "C50": "c50",
    "A_full": "a",
    "B_full": "b",
}
COUNT_FIELDS = ("retrieved_at_10", "judged_at_10", "unjudged_at_10")
METRIC_FIELDS = ("precision_at_5", "ndcg_at_10", "judged_coverage_at_10")
QUERY_OUTPUT_FIELDS = (
    "query_id",
    "corpus",
    "model",
    "precision_at_5",
    "ndcg_at_10",
    *COUNT_FIELDS,
    "judged_coverage_at_10",
)
MACRO_OUTPUT_FIELDS = (
    "corpus",
    "model",
    "query_count",
    "mean_precision_at_5",
    "mean_ndcg_at_10",
    "mean_judged_coverage_at_10",
    *COUNT_FIELDS,
)
QUERY_ID = re.compile(r"Q[1-9][0-9]*")
SCORE = re.compile(r"-?[0-9]+\.[0-9]{6}")
ALLOWED_RANKS = {str(rank) for rank in range(1, 11)}


def precision_at_5(ranked_ids: list[str], qrels: dict[str, int]) -> float:
    """Count relevant returned documents at rank <= 5 over the fixed denominator 5."""
    return sum(qrels.get(doc_id, 0) >= 1 for doc_id in ranked_ids[:5]) / 5


def _dcg(grades: list[int]) -> float:
    return math.fsum((2**grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(grades, 1))


def ndcg_at_10(ranked_ids: list[str], qrels: dict[str, int]) -> float:
    """Normalize against all judged documents, not only those in this ranking."""
    ideal = _dcg(sorted(qrels.values(), reverse=True)[:10])
    actual = _dcg([qrels.get(doc_id, 0) for doc_id in ranked_ids[:10]])
    return actual / ideal if ideal else 0.0


def evaluate_ranking(ranked_ids: list[str], qrels: dict[str, int]) -> dict:
    """Per-query measures including coverage of explicitly judged documents."""
    retrieved = len(ranked_ids[:10])
    judged = sum(doc_id in qrels for doc_id in ranked_ids[:10])
    return {
        "precision_at_5": precision_at_5(ranked_ids, qrels),
        "ndcg_at_10": ndcg_at_10(ranked_ids, qrels),
        "retrieved_at_10": retrieved,
        "judged_at_10": judged,
        "unjudged_at_10": retrieved - judged,
        "judged_coverage_at_10": judged / retrieved if retrieved else 0.0,
    }


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("invalid_json_constant")


def _valid_doc_id(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and not any(char.isspace() or ord(char) < 32 for char in value)
    )


class _InputReader:
    """Read each input once; hash the exact bytes used for parsing and calculations."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.hashes: dict[str, str] = {}

    def text(self, relative: Path) -> str:
        file = downloader._project_path(self.root, relative)
        raw = file.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
            raise ValueError("invalid_text_encoding_or_endings")
        text = raw.decode("utf-8")
        self.hashes[relative.as_posix()] = hashlib.sha256(raw).hexdigest()
        return text

    def rows(self, relative: Path, fields: tuple[str, ...]) -> list[dict[str, str]]:
        reader = csv.reader(io.StringIO(self.text(relative), newline=""), strict=True)
        if next(reader, None) != list(fields):
            raise ValueError("invalid_csv_header")
        records = []
        for values in reader:
            if len(values) != len(fields):
                raise ValueError("invalid_csv_row")
            records.append(dict(zip(fields, values, strict=True)))
        return records

    def corpus_ids(self, relative: Path) -> set[str]:
        ids: set[str] = set()
        for line in self.text(relative).split("\n")[:-1]:
            row = json.loads(
                line, object_pairs_hook=_unique_object, parse_constant=_reject_constant
            )
            if not isinstance(row, dict) or set(row) != {"doc_id", "text"}:
                raise ValueError("invalid_corpus_row")
            doc_id = row["doc_id"]
            if not _valid_doc_id(doc_id) or doc_id in ids or not isinstance(row["text"], str):
                raise ValueError("invalid_corpus_row")
            # JSON escaped surrogates are not usable UTF-8 text.
            doc_id.encode("utf-8")
            row["text"].encode("utf-8")
            ids.add(doc_id)
        return ids


def _queries(reader: _InputReader) -> list[str]:
    rows = reader.rows(QUERY_PATH, QUERY_FIELDS)
    ids = [row["query_id"] for row in rows]
    if (
        len(ids) < 5
        or len(set(ids)) != len(ids)
        or any(not QUERY_ID.fullmatch(key) for key in ids)
        or any(not row["query_text"].strip() or not row["information_need"].strip() for row in rows)
    ):
        raise ValueError("invalid_queries")
    return ids


def _sample(reader: _InputReader) -> set[str]:
    rows = reader.rows(sample.SAMPLE_RELATIVE_PATH, sample.SAMPLE_COLUMNS)
    ids = {row["doc_id"] for row in rows}
    if (
        len(rows) != sample.SAMPLE_SIZE
        or len(ids) != sample.SAMPLE_SIZE
        or any(not _valid_doc_id(row["doc_id"]) or not row["source_url"].strip() for row in rows)
        or Counter(row["annotator"] for row in rows) != {"A": 25, "B": 25}
    ):
        raise ValueError("invalid_sample")
    return ids


def _qrels(
    reader: _InputReader, queries: list[str], sample_ids: set[str]
) -> dict[str, dict[str, int]]:
    judgments: dict[str, dict[str, int]] = {query: {} for query in queries}
    for row in reader.rows(QRELS_PATH, QRELS_FIELDS):
        query, doc_id, grade = row["query_id"], row["doc_id"], row["relevance"]
        if (
            query not in judgments
            or doc_id not in sample_ids
            or doc_id in judgments[query]
            or grade not in {"0", "1", "2"}
        ):
            raise ValueError("invalid_qrel")
        judgments[query][doc_id] = int(grade)
    if any(set(graded) != sample_ids for graded in judgments.values()):
        raise ValueError("incomplete_qrels")
    return judgments


def _corpora(reader: _InputReader, sample_ids: set[str]) -> dict[str, set[str]]:
    corpora = {
        label: reader.corpus_ids(PROCESSED / f"corpus_{suffix}.jsonl")
        for label, suffix in CORPUS_FILES.items()
    }
    if (
        any(corpora[label] != sample_ids for label in ("A50", "B50", "C50"))
        or corpora["A_full"] != corpora["B_full"]
        or not sample_ids <= corpora["A_full"]
    ):
        raise ValueError("misaligned_corpora")
    return corpora


def _ranking_score(value: str) -> Decimal:
    if (
        not SCORE.fullmatch(value)
        or not math.isfinite(float(value))
        or (value.startswith("-") and Decimal(value).is_zero())
    ):
        raise ValueError("invalid_ranking_score")
    return Decimal(value)


def _check_ranking(entries: list[tuple[int, str, Decimal]]) -> list[str]:
    entries.sort(key=lambda entry: entry[0])
    ranks = [rank for rank, _, _ in entries]
    docs = [doc_id for _, doc_id, _ in entries]
    if ranks != list(range(1, len(entries) + 1)) or len(set(docs)) != len(docs):
        raise ValueError("invalid_ranking_positions")
    for (_, previous_id, previous_score), (_, doc_id, score) in zip(
        entries, entries[1:], strict=False
    ):
        if previous_score < score or (previous_score == score and previous_id > doc_id):
            raise ValueError("invalid_ranking_order")
    return docs


def _read_ranking(
    reader: _InputReader,
    queries: list[str],
    corpus_ids: set[str],
    model: str,
    corpus: str,
    suffix: str,
) -> dict[str, list[str]]:
    grouped: dict[str, list[tuple[int, str, Decimal]]] = {query: [] for query in queries}
    relative = PROCESSED / f"rankings_{model}_{suffix}.csv"
    for row in reader.rows(relative, RANK_FIELDS):
        query, doc_id = row["query_id"], row["doc_id"]
        if (
            row["corpus"] != corpus
            or row["model"] != model
            or query not in grouped
            or doc_id not in corpus_ids
            or row["rank"] not in ALLOWED_RANKS
        ):
            raise ValueError("invalid_ranking_row")
        grouped[query].append((int(row["rank"]), doc_id, _ranking_score(row["score"])))
    return {query: _check_ranking(entries) for query, entries in grouped.items()}


def _serialize_csv(fields: tuple[str, ...], rows: list[dict]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                key: f"{value:.6f}" if isinstance(value, float) else value
                for key, value in row.items()
            }
        )
    return output.getvalue().encode("utf-8")


def _macro(rows: list[dict], corpus: str, model: str) -> dict:
    n = len(rows)
    return {
        "corpus": corpus,
        "model": model,
        "query_count": n,
        **{f"mean_{key}": math.fsum(row[key] for row in rows) / n for key in METRIC_FIELDS},
        **{key: sum(row[key] for row in rows) for key in COUNT_FIELDS},
    }


def _report(
    reader: _InputReader,
    queries: list[str],
    sample_ids: set[str],
    qrels: dict[str, dict[str, int]],
    corpora: dict[str, set[str]],
    ranking_rows: dict[str, int],
    payloads: dict[str, bytes],
) -> dict:
    return {
        "metric_policy": {
            "version": "m8-v1",
            "precision_at": 5,
            "relevant_min_grade": 1,
            "ndcg_at": 10,
            "gain": "2^relevance - 1",
            "discount": "log2(rank + 1)",
            "idcg": "all_judged_sample_grades_sorted",
            "idcg_zero": 0,
            "missing_final_positions": "zero_gain",
            "unjudged": "zero_gain_for_metrics_only",
            "full_precision": "conservative_lower_bound",
            "full_ndcg": "partial_sample_normalized_not_guaranteed_lower_bound",
            "judged_coverage": "judged_at_10/retrieved_at_10",
            "coverage_if_empty": 0,
            "macro": "all_queries",
        },
        "counts": {
            "query_count": len(queries),
            "sample_documents": len(sample_ids),
            "full_documents": len(corpora["A_full"]),
            "qrels_rows": sum(len(grades) for grades in qrels.values()),
            "idcg_zero_query_count": sum(not any(grades.values()) for grades in qrels.values()),
            "ranking_rows": ranking_rows,
            "by_query_rows": len(queries) * len(SYSTEMS),
            "macro_rows": len(SYSTEMS),
        },
        "systems": [
            {
                "corpus": corpus,
                "model": model,
                "ranking_file": (PROCESSED / f"rankings_{model}_{suffix}.csv").as_posix(),
            }
            for model, corpus, suffix in SYSTEMS
        ],
        "input_sha256": reader.hashes,
        "output_sha256": {
            name: hashlib.sha256(content).hexdigest() for name, content in payloads.items()
        },
    }


def _build_outputs(root: Path) -> tuple[dict[str, bytes], dict]:
    reader = _InputReader(root)
    queries = _queries(reader)
    sample_ids = _sample(reader)
    qrels = _qrels(reader, queries, sample_ids)
    corpora = _corpora(reader, sample_ids)
    per_query: list[dict] = []
    macros: list[dict] = []
    ranking_rows: dict[str, int] = {}
    for model, corpus, suffix in SYSTEMS:
        rankings = _read_ranking(reader, queries, corpora[corpus], model, corpus, suffix)
        rows = [
            {
                "query_id": query,
                "corpus": corpus,
                "model": model,
                **evaluate_ranking(rankings[query], qrels[query]),
            }
            for query in queries
        ]
        per_query.extend(rows)
        macros.append(_macro(rows, corpus, model))
        ranking_rows[f"{model}_{suffix}"] = sum(len(ranked) for ranked in rankings.values())
    payloads = {
        "evaluation_by_query.csv": _serialize_csv(QUERY_OUTPUT_FIELDS, per_query),
        "evaluation_macro.csv": _serialize_csv(MACRO_OUTPUT_FIELDS, macros),
    }
    report = _report(reader, queries, sample_ids, qrels, corpora, ranking_rows, payloads)
    payloads["evaluation_report.json"] = (
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    return payloads, report


def _remote_or_device_path(path: Path) -> bool:
    # Reject UNC and Windows device namespaces before filesystem resolution.
    return str(path).replace("\\", "/").startswith("//")


def run(project_root: Path) -> int:
    """Validate the frozen artifacts and publish an offline evaluation."""
    try:
        if _remote_or_device_path(project_root):
            raise ValueError("nonlocal_path")
        absolute = project_root.absolute()
        if _remote_or_device_path(absolute):
            raise ValueError("nonlocal_path")
        root = absolute.resolve()
        if _remote_or_device_path(root):
            raise ValueError("nonlocal_path")
        payloads, report = _build_outputs(root)
        processed = downloader._project_path(root, PROCESSED)
        destinations = {name: downloader._project_path(root, PROCESSED / name) for name in payloads}
    except (OSError, ValueError, RuntimeError, OverflowError, TypeError, KeyError, csv.Error):
        print(json.dumps({"error": "invalid_input"}))
        return 2
    try:
        with tempfile.TemporaryDirectory(dir=processed, prefix=".m8-") as temporary:
            staging = Path(temporary)
            for name, data in payloads.items():
                (staging / name).write_bytes(data)
            # Publish report last so its hashes certify the completed CSV files.
            for name, destination in destinations.items():
                (staging / name).replace(destination)
    except OSError:
        print(json.dumps({"error": "write_error"}))
        return 1
    print(json.dumps({"counts": report["counts"]}))
    return 0


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError("invalid_arguments")


def main(argv: list[str] | None = None) -> int:
    parser = _ArgumentParser(description="Evaluate all frozen M7 rankings offline.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    try:
        args = parser.parse_args(argv)
    except ValueError:
        print(json.dumps({"error": "invalid_input"}))
        return 2
    return run(args.project_root)


if __name__ == "__main__":
    raise SystemExit(main())
