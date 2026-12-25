"""M6: Reproducible local corpus representations with shared document identities."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from books_scraping_ri import classical_scraper, downloader, sample

PROCESSED = Path("data/processed")
TEXT_FIELDS = ("title", "category", "description")
METADATA_FIELDS = (
    "doc_id",
    "price",
    "currency",
    "rating",
    "available_stock",
    "number_of_reviews",
    "image_url",
    "source_url",
)
SEMANTIC_FIELDS = ("primary_topic", "secondary_topics", "keywords", "target_audience")
STATES = ("valid", "partial", "invalid", "error")
ENRICHED_FIELDS = frozenset(
    (
        "doc_id",
        "model",
        "prompt_version",
        "retries",
        "latency_s",
        "input_tokens",
        "output_tokens",
        *SEMANTIC_FIELDS,
        "evidence",
        "validation_status",
        "errors",
    )
)
HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)"
    r"\s*(?:!important\s*)?(?:;|$)",
    re.IGNORECASE,
)
EXCLUDED_HEADERS = {
    "upc",
    "id",
    "book id",
    "book_id",
    "doc id",
    "doc_id",
    "price",
    "price (excl. tax)",
    "price (incl. tax)",
    "tax",
    "price (excluding tax)",
    "price (including tax)",
    "url",
    "source url",
    "source_url",
    "image url",
    "image_url",
    "scraped at",
    "scraped_at",
    "fetched at",
    "fetched_at",
    "timestamp",
    "capture date",
}
CORPUS_KEYS = ("a", "b", "a50", "b50", "c50")


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _parts(*texts: str) -> str:
    return " ".join(part for text in texts if (part := _normalize(text)))


def extract_visible_text(html: str) -> str:
    """Approximate visible body text, removing only hidden nodes and explicit metadata."""
    body = BeautifulSoup(html, "lxml").body
    if body is None or body.has_attr("hidden") or HIDDEN_STYLE.search(body.get("style", "")):
        return ""
    for row in body.select("table tr"):
        if row.decomposed:
            continue
        header = row.find("th", recursive=False)
        if (
            header is not None
            and _normalize(header.get_text(" ")).casefold().rstrip(":").strip() in EXCLUDED_HEADERS
        ):
            row.decompose()
    for tag in body.find_all(True):
        # Descendants of a decomposed parent remain in the list returned by find_all.
        if tag.decomposed:
            continue
        if (
            tag.name in {"script", "style", "noscript", "template"}
            or tag.has_attr("hidden")
            or HIDDEN_STYLE.search(tag.get("style", ""))
            or "price_color" in (tag.get("class") or [])
        ):
            tag.decompose()
    return _normalize(body.get_text(" "))


def build_selective_text(row: dict[str, str]) -> str:
    """Keep only the three ordered textual fields from M3."""
    description = _normalize(row.get("description", ""))
    if description.endswith("...more"):
        description = description.removesuffix("...more")
    return _parts(row.get("title", ""), row.get("category", ""), description)


def _semantic_values(row: dict) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for field in SEMANTIC_FIELDS:
        value = row[field]
        if field in {"primary_topic", "target_audience"}:
            if value is not None and (not isinstance(value, str) or not _normalize(value)):
                raise ValueError("invalid_semantic_value")
            items = [] if value is None else [value]
        else:
            if not isinstance(value, list) or any(
                not isinstance(item, str) or not _normalize(item) for item in value
            ):
                raise ValueError("invalid_semantic_list")
            items = value
        values[field] = items
    return values


def _retained_values(row: dict) -> dict[str, list[str]]:
    state = row["validation_status"]
    if state not in STATES:
        raise ValueError("invalid_enrichment_status")
    values = _semantic_values(row)
    evidence = row["evidence"]
    expected = {field for field, items in values.items() if items}
    if not isinstance(evidence, dict) or set(evidence) != expected:
        raise ValueError("invalid_enrichment_evidence")
    if state in {"invalid", "error"}:
        if expected:
            raise ValueError("unexpected_failed_enrichment_values")
        return values
    for field in expected:
        entries = evidence[field]
        if not isinstance(entries, list) or len(entries) != len(values[field]):
            raise ValueError("invalid_enrichment_evidence")
        for value, entry in zip(values[field], entries, strict=True):
            if (
                not isinstance(entry, dict)
                or set(entry) != {"value", "quote", "source_field"}
                or entry["value"] != value
                or not isinstance(entry["quote"], str)
                or not _normalize(entry["quote"])
                or entry["source_field"] not in ("title", "description")
            ):
                raise ValueError("invalid_enrichment_evidence")
    return values


def build_enriched_text(base: str, row: dict) -> str:
    """Append only M4-retained semantic values; preserve B exactly on failures."""
    values = _retained_values(row)
    components = [value for items in values.values() for value in items]
    return _parts(base, *components) if components else base


def _path(root: Path, relative: Path) -> Path:
    return downloader._project_path(root, relative)


def _read_capture(root: Path, capture: downloader.Capture) -> str:
    path = _path(root, Path(capture.html_path))
    content = path.read_bytes()
    if len(content) != capture.size or hashlib.sha256(content).hexdigest() != capture.sha256:
        raise ValueError("invalid_capture")
    return content.decode("utf-8")


def _capture_universe(
    root: Path,
) -> tuple[dict[str, str], dict[str, downloader.Capture]]:
    manifest = downloader._read_manifest(root)
    _path(root, downloader.LOG_PATH).stat()
    history = downloader._read_log(root, manifest)
    verified = downloader.load_current_captures(root)
    captures = {item.doc_id: item for item in verified}
    if not captures or len(captures) != len(verified) or set(captures) != set(history.latest):
        raise ValueError("invalid_capture_universe")
    return manifest, captures


def _sample_ids(root: Path, captures: dict[str, downloader.Capture]) -> set[str]:
    rows = list(
        downloader._read_rows(_path(root, sample.SAMPLE_RELATIVE_PATH), sample.SAMPLE_COLUMNS)
    )
    ids = {row["doc_id"] for row in rows}
    if (
        len(rows) != sample.SAMPLE_SIZE
        or len(ids) != sample.SAMPLE_SIZE
        or not ids <= captures.keys()
        or Counter(row["annotator"] for row in rows)
        != {"A": sample.SAMPLE_SIZE // 2, "B": sample.SAMPLE_SIZE // 2}
        or any(row["source_url"] != captures[row["doc_id"]].source_url for row in rows)
    ):
        raise ValueError("invalid_sample")
    return ids


def _check_classical_values(row: dict[str, str]) -> None:
    patterns = {
        "price": r"[0-9]+\.[0-9]{2}",
        "currency": r"[A-Z]{3}",
        "rating": r"[1-5]",
        "available_stock": r"[0-9]+",
        "number_of_reviews": r"[0-9]+",
    }
    if any(
        row[field] and not re.fullmatch(pattern, row[field]) for field, pattern in patterns.items()
    ):
        raise ValueError("invalid_classical_metadata")
    image = row["image_url"]
    if image:
        parts = urlsplit(image)
        _ = parts.port
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or any(char.isspace() for char in image)
        ):
            raise ValueError("invalid_classical_image_url")
    if not downloader._date_valid(row["scraped_at"]):
        raise ValueError("invalid_classical_timestamp")


def _classical_rows(
    root: Path, captures: dict[str, downloader.Capture]
) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    path = _path(root, PROCESSED / "books_classical.csv")
    for row in downloader._read_rows(path, classical_scraper.CSV_FIELDS):
        doc_id = row["doc_id"]
        if (
            doc_id in rows
            or doc_id not in captures
            or row["source_url"] != captures[doc_id].source_url
        ):
            raise ValueError("invalid_classical_row")
        _check_classical_values(row)
        rows[doc_id] = row
    return rows


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate_json_key")
        obj[key] = value
    return obj


def _json_load(data: str | bytes) -> object:
    def reject_constant(value: str) -> None:
        raise ValueError("invalid_json_constant")

    return json.loads(data, object_pairs_hook=_unique_object, parse_constant=reject_constant)


def _valid_integer(value: object) -> bool:
    return type(value) is int and value >= 0


def _check_enriched_row(row: dict) -> None:
    if (
        frozenset(row) != ENRICHED_FIELDS
        or any(
            not isinstance(row[key], str) or not _normalize(row[key])
            for key in ("doc_id", "model", "prompt_version")
        )
        or not _valid_integer(row["retries"])
        or any(
            row[key] is not None and not _valid_integer(row[key])
            for key in ("input_tokens", "output_tokens")
        )
        or not isinstance(row["errors"], list)
        or any(not isinstance(err, str) for err in row["errors"])
    ):
        raise ValueError("invalid_enriched_row")
    latency = row["latency_s"]
    if latency is not None and (
        type(latency) not in (int, float) or not math.isfinite(latency) or latency < 0
    ):
        raise ValueError("invalid_enriched_latency")
    retained = _retained_values(row)
    state = row["validation_status"]
    if state == "valid" and row["errors"]:
        raise ValueError("unexpected_valid_enrichment_errors")
    if state == "partial" and (not row["errors"] or not any(retained.values())):
        raise ValueError("invalid_partial_enrichment")


def _enriched_rows(root: Path, ids: set[str]) -> dict[str, dict]:
    path = _path(root, PROCESSED / "books_enriched.jsonl")
    report_path = _path(root, PROCESSED / "llm_run_report.json")
    content = path.read_bytes()
    report = _json_load(report_path.read_text(encoding="utf-8"))
    expected_hash = report["artifact_sha256"][path.name]
    if hashlib.sha256(content).hexdigest() != expected_hash:
        raise ValueError("invalid_enriched_hash")
    if b"\r" in content or not content.endswith(b"\n"):
        raise ValueError("invalid_jsonl_line_endings")
    rows = {}
    for line in content.decode("utf-8").split("\n")[:-1]:
        row = _json_load(line)
        if not isinstance(row, dict):
            raise ValueError("invalid_enriched_row")
        _check_enriched_row(row)
        doc_id = row["doc_id"]
        if doc_id in rows or doc_id not in ids:
            raise ValueError("invalid_enriched_id")
        rows[doc_id] = row
    if set(rows) != ids:
        raise ValueError("incomplete_enrichment")
    return rows


def _metadata(
    captures: dict[str, downloader.Capture], classical: dict[str, dict[str, str]]
) -> list[dict[str, str]]:
    return [
        {
            **{field: classical.get(doc_id, {}).get(field, "") for field in METADATA_FIELDS},
            "doc_id": doc_id,
            "source_url": captures[doc_id].source_url,
        }
        for doc_id in sorted(captures)
    ]


def _jsonl(rows: dict[str, str]) -> bytes:
    return "".join(
        json.dumps({"doc_id": key, "text": rows[key]}, ensure_ascii=False) + "\n"
        for key in sorted(rows)
    ).encode("utf-8")


def _csv(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, METADATA_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _corpus_stats(rows: dict[str, str], expected: set[str], size_bytes: int) -> dict:
    if rows.keys() != expected:
        raise ValueError("corpus_identity_mismatch")
    lengths = [len(text.split()) for text in rows.values()]
    return {
        "documents": len(rows),
        "expected_documents": len(expected),
        "coverage": len(rows) / len(expected),
        "size_bytes": size_bytes,
        "empty_texts": lengths.count(0),
        "null_texts": 0,
        "duplicate_doc_ids": 0,
        "duplicate_texts": len(rows) - len(set(rows.values())),
        "length_words": {
            "min": min(lengths),
            "max": max(lengths),
            "mean": statistics.mean(lengths),
            "median": statistics.median(lengths),
            "distribution": {
                "0": lengths.count(0),
                "1-100": sum(1 <= n <= 100 for n in lengths),
                "101-500": sum(101 <= n <= 500 for n in lengths),
                ">500": sum(n > 500 for n in lengths),
            },
        },
    }


def _build_outputs(root: Path) -> tuple[dict[str, bytes], dict]:
    manifest, captures = _capture_universe(root)
    ids = _sample_ids(root, captures)
    classical = _classical_rows(root, captures)
    enriched = _enriched_rows(root, ids)
    a = {doc_id: extract_visible_text(_read_capture(root, cap)) for doc_id, cap in captures.items()}
    b = {doc_id: build_selective_text(classical.get(doc_id, {})) for doc_id in captures}
    a50 = {doc_id: a[doc_id] for doc_id in ids}
    b50 = {doc_id: b[doc_id] for doc_id in ids}
    c50 = {doc_id: build_enriched_text(b50[doc_id], enriched[doc_id]) for doc_id in ids}
    corpora = dict(zip(CORPUS_KEYS, (a, b, a50, b50, c50), strict=True))
    metadata = _metadata(captures, classical)
    payloads = {f"corpus_{key}.jsonl": _jsonl(rows) for key, rows in corpora.items()}
    payloads["corpus_metadata.csv"] = _csv(metadata)
    counts = Counter(row["validation_status"] for row in enriched.values())
    report = {
        "universe": {
            "manifest": len(manifest),
            "captures": len(captures),
            "sample": len(ids),
            "capture_coverage": len(captures) / len(manifest),
            "missing_classical_rows": len(captures) - len(classical),
            "missing_capture_ids": sorted(manifest.keys() - captures.keys()),
        },
        "identity_checks": {
            "full_equal": a.keys() == b.keys() == captures.keys(),
            "sample_equal": a50.keys() == b50.keys() == c50.keys() == ids,
            "sample_subsets": all(a50[key] == a[key] and b50[key] == b[key] for key in ids),
            "metadata_equal": {row["doc_id"] for row in metadata} == captures.keys(),
        },
        "corpora": {
            key: _corpus_stats(
                rows,
                set(captures) if key in {"a", "b"} else ids,
                len(payloads[f"corpus_{key}.jsonl"]),
            )
            for key, rows in corpora.items()
        },
        "classical_null_counts": {
            field: sum(classical.get(key, {}).get(field, "") == "" for key in captures)
            for field in (*TEXT_FIELDS, *METADATA_FIELDS[1:])
        },
        "enrichment_null_counts": {
            field: sum(not row[field] for row in enriched.values()) for field in SEMANTIC_FIELDS
        },
        "enrichment_status_counts": {state: counts[state] for state in STATES},
        "enrichment_fallback_count": sum(
            not any(row[field] for field in SEMANTIC_FIELDS) for row in enriched.values()
        ),
        "artifact_sha256": {
            name: hashlib.sha256(content).hexdigest() for name, content in payloads.items()
        },
    }
    if not all(report["identity_checks"].values()):
        raise ValueError("corpus_identity_mismatch")
    payloads["corpus_report.json"] = (
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    return payloads, report


class CorpusWriteError(OSError):
    """The new corpus outputs could not be fully published."""


def build_corpora(project_root: Path) -> dict:
    """Build and publish the reproducible corpus files without accessing network or model."""
    try:
        root = project_root.resolve()
        payloads, report = _build_outputs(root)
        processed = _path(root, PROCESSED)
        destinations = {name: _path(root, PROCESSED / name) for name in payloads}
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        OverflowError,
        csv.Error,
    ) as exc:
        raise ValueError("invalid_input") from exc
    try:
        with tempfile.TemporaryDirectory(dir=processed, prefix=".m6-") as temporary:
            staging = Path(temporary)
            for name, content in payloads.items():
                (staging / name).write_bytes(content)
            # The report is last and certifies the other six artifacts by hash.
            for name, destination in destinations.items():
                (staging / name).replace(destination)
    except OSError as exc:
        raise CorpusWriteError("write_error") from exc
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build reproducible corpora from local artifacts.")
    parser.add_argument("--project-root", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        report = build_corpora(args.project_root)
    except ValueError:
        print(json.dumps({"error": "invalid_input"}))
        return 2
    except CorpusWriteError:
        print(json.dumps({"error": "write_error"}))
        return 1
    print(
        json.dumps({"universe": report["universe"], "identity_checks": report["identity_checks"]})
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
