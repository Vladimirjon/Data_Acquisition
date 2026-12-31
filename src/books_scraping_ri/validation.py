"""M5: Extraction quality and HTML robustness evaluation metrics."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import re
import statistics
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit, urlunsplit

from books_scraping_ri import classical_scraper, corpus, crawler, downloader, llm_scraper, sample
from books_scraping_ri.llm_scraper import FIELDS, Config, Transport

SAMPLE_SIZE = sample.SAMPLE_SIZE
ROBUSTNESS_SIZE = 10
M3_REPEATS = 5
CLOCK: Callable[[], float] = time.perf_counter

GOLD_PATH = Path("data/gold_standard/gold_extraction.csv")
ROBUSTNESS_LOG_PATH = Path("data/gold_standard/robustness/change_log.json")
CLASSICAL_CSV_PATH = Path("data/processed/books_classical.csv")
LLM_CSV_PATH = Path("data/processed/books_llm.csv")
LLM_EVIDENCE_PATH = Path("data/processed/llm_evidence.jsonl")
LLM_REPORT_PATH = Path("data/processed/llm_run_report.json")
ROBUSTNESS_JSONL_PATH = Path("data/processed/m5_robustness.jsonl")
ROBUSTNESS_RUN_PATH = Path("data/processed/m5_robustness_run.json")
COMPARISONS_PATH = Path("data/processed/m5_comparisons.csv")
METRICS_PATH = Path("data/processed/m5_metrics.json")
PLOT_PATH = Path("data/processed/m5_accuracy_latency.png")

GOLD_FIELDS = ("doc_id", *FIELDS)
COMPARISON_FIELDS = tuple("dataset method doc_id field gold output outcome supports_value".split())
ROBUSTNESS_KEYS = set(
    "method version doc_id html_sha256 values supports_value"
    " status errors retries latency_s".split()
)
METHODS, VERSIONS = ("classical", "llm"), ("original", "variant")
STATUSES = ("valid", "partial", "invalid", "error")
EXECUTION_ERRORS = ("timeout", "execution_error", "missing_or_invalid_capture")
EVIDENCE_KEYS = {"value", "quote", "present_in_html", "supports_value"}
LLM_EVIDENCE_KEYS = set(
    "doc_id model prompt_version validation_status retries"
    " latency_s input_tokens output_tokens evidence errors".split()
)
LLM_ARTIFACTS = {"books_llm.csv", "llm_evidence.jsonl", "books_enriched.jsonl"}
META_KEYS = ("model_digest", "ollama_version", "client_version")
RUN_KEYS = {"model_metadata", "config", "file_sha256", "classical_sample", "run_at"}
PRICE_RE, INT_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?"), re.compile(r"[0-9]+")
CSV_PRICE_RE, CSV_INT_RE = re.compile(r"[0-9]+\.[0-9]{2}"), re.compile(r"0|[1-9][0-9]*")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
WARMUP_MESSAGES = [{"role": "user", "content": "Reply with {}."}]
WARMUP_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
INPUT_ERRORS = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    RecursionError,
    downloader.DownloadInputError,
)


class _ValidationError(Exception):
    def __init__(self, cause: str, code: int = 2) -> None:
        super().__init__(cause)
        self.cause, self.code = cause, code


class _Base(NamedTuple):
    """Validated inputs shared by the robustness run and the evaluation."""

    history: downloader._History
    sample_ids: list[str]
    sample_urls: dict[str, str]
    entries: list[dict]
    classical_rows: dict[str, dict[str, str]]
    classical_sha: str
    html_sha: dict[str, dict[str, str]]


class _RunInputs(NamedTuple):
    base: _Base
    config: Config
    metadata: dict
    resuming: bool
    completed: dict[tuple[str, str, str], dict]
    valid_lines: list[bytes]
    truncated: bool


class _EvalInputs(NamedTuple):
    base: _Base
    gold: dict[str, dict[str, str]]
    llm_rows: dict[str, dict[str, str]]
    llm_evidence: dict[str, dict]
    robustness: dict[tuple[str, str, str], dict]
    hardware_a: str
    hardware_b: str
    classical_latencies: list[float]
    classical_invalid_encoding: int


def _error(cause: str, code: int = 2) -> int:
    print(json.dumps({"error": cause}))
    return code


def _p(root: Path, rel: Path | str) -> Path:
    return downloader._project_path(root, Path(rel))


def _norm_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split())


def _norm_url(value: str) -> str | None:
    if any(ch.isspace() for ch in value):
        return None
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        return None
    auth, sep, hostport = parts.netloc.rpartition("@")
    return urlunsplit(
        (scheme, f"{auth}{sep}{hostport.lower()}", parts.path, parts.query, parts.fragment)
    )


def classify(field: str, gold: str, output: str) -> str:
    """Classify one CSV-formatted field output against gold using data_dictionary §9."""
    if field not in FIELDS:
        raise ValueError("invalid_field")
    if not gold or not output:
        return "correct" if gold == output else ("invented" if not gold else "omission")
    if field in {"book_id", "title"}:
        equal = _norm_text(gold) == _norm_text(output)
    elif field in {"category", "currency"}:
        equal = _norm_text(gold).casefold() == _norm_text(output).casefold()
    elif field == "description":
        g_txt, o_txt = _norm_text(gold), _norm_text(output)
        g_txt = g_txt[:-7].rstrip() if g_txt.endswith("...more") else g_txt
        o_txt = o_txt[:-7].rstrip() if o_txt.endswith("...more") else o_txt
        equal = g_txt == o_txt
    elif field == "price":
        equal = bool(PRICE_RE.fullmatch(gold) and PRICE_RE.fullmatch(output)) and Decimal(
            gold
        ) == Decimal(output)
    elif field in {"rating", "available_stock", "number_of_reviews"}:
        equal = (
            INT_RE.fullmatch(gold) is not None
            and INT_RE.fullmatch(output) is not None
            and (gold.lstrip("0") or "0") == (output.lstrip("0") or "0")
        )
    else:
        g_url, o_url = _norm_url(gold), _norm_url(output)
        equal = g_url is not None and o_url is not None and g_url == o_url
    return "correct" if equal else "wrong"


def _ratio(num: int, den: int) -> dict[str, int | float | None]:
    return {"numerator": num, "denominator": den, "value": None if den == 0 else num / den}


def _summarize_group(rows: list[dict], *, has_evidence: bool) -> dict:
    counts = Counter(r["outcome"] for r in rows)
    present = [r for r in rows if r["gold"] != ""]
    non_null = [r for r in rows if r["output"] != ""]
    unsupported = Counter(
        r["outcome"] for r in non_null if r.get("supports_value") in (False, "false")
    )
    return {
        "total": len(rows),
        **{k: counts[k] for k in ("correct", "omission", "wrong", "invented")},
        "accuracy": _ratio(counts["correct"], len(rows)),
        "accuracy_present": _ratio(sum(r["outcome"] == "correct" for r in present), len(present)),
        "completeness": _ratio(sum(r["output"] != "" for r in present), len(present)),
        "unsupported_rate": _ratio(unsupported.total(), len(non_null)) if has_evidence else None,
        # A correct value can lack support: it must not be read as an extraction error.
        "unsupported_by_outcome": {k: unsupported[k] for k in ("correct", "wrong", "invented")}
        if has_evidence
        else None,
    }


def summarize(comparisons: list[dict]) -> dict:
    """Compute overall and per-field extraction metrics from comparison records."""
    has_ev = bool(comparisons) and not any(r.get("method") == "classical" for r in comparisons)
    grouped: dict[str, list[dict]] = {}
    for row in comparisons:
        grouped.setdefault(row["field"], []).append(row)
    ordered = [f for f in FIELDS if f in grouped] + [f for f in grouped if f not in FIELDS]
    return {
        "overall": _summarize_group(comparisons, has_evidence=has_ev),
        "by_field": {f: _summarize_group(grouped[f], has_evidence=has_ev) for f in ordered},
    }


def _read_json(path: Path) -> object:
    try:
        return corpus._json_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        raise _ValidationError("invalid_input") from None


def _check_latency(value: object, *, allow_none: bool = False) -> float | None:
    if value is None and allow_none:
        return None
    if type(value) not in (int, float):
        raise _ValidationError("invalid_input")
    try:
        val = float(value)
    except OverflowError:
        raise _ValidationError("invalid_input") from None
    if not math.isfinite(val) or val < 0:
        raise _ValidationError("invalid_input")
    return val


def _check_csv_values(values: dict[str, str]) -> None:
    """Validate CSV-formatted field values against §3 formats, types and ranges."""
    for f in FIELDS:
        raw = values[f]
        if raw == "":
            continue
        if f == "price":
            if not CSV_PRICE_RE.fullmatch(raw):
                raise _ValidationError("invalid_input")
            parsed: object = float(raw)
        elif f in {"rating", "available_stock", "number_of_reviews"}:
            if not CSV_INT_RE.fullmatch(raw):
                raise _ValidationError("invalid_input")
            try:
                parsed = int(raw)
            except ValueError:
                raise _ValidationError("invalid_input") from None
        else:
            parsed = raw
        if not llm_scraper._valid_value(f, parsed):
            raise _ValidationError("invalid_input")


def _check_m4_supports(values: dict[str, str], supports: object) -> None:
    """Require a boolean for each value and null for each empty field."""
    if not isinstance(supports, dict) or set(supports) != set(FIELDS):
        raise _ValidationError("invalid_input")
    for f in FIELDS:
        if type(supports[f]) is not (bool if values[f] != "" else type(None)):
            raise _ValidationError("invalid_input")


def _check_field_errors(values: dict[str, str], supports: dict | None, errors: list[str]) -> None:
    """Match each "field: cause" error with the value and support of its field."""
    unsupported = set()
    for error in errors:
        field, _, cause = error.partition(": ")
        if field not in FIELDS or not cause:
            raise _ValidationError("invalid_input")
        if cause == "unsupported_value":
            unsupported.add(field)
        elif values[field] != "":
            raise _ValidationError("invalid_input")
    if unsupported != {f for f in FIELDS if supports and supports[f] is False}:
        raise _ValidationError("invalid_input")


def _check_result(
    method: str, values: dict[str, str], supports: dict | None, rec: dict, max_retries: int
) -> None:
    """Check status, errors and retries of one document against its values."""
    status, errors, retries = rec["status"], rec["errors"], rec["retries"]
    limit = max_retries if method == "llm" else 0
    if (
        status not in STATUSES
        or not isinstance(errors, list)
        or not all(isinstance(e, str) and e for e in errors)
        or (status == "valid") != (not errors)
        or type(retries) is not int
        or not 0 <= retries <= limit
    ):
        raise _ValidationError("invalid_input")
    has_values = any(values.values())
    if status in ("invalid", "error") and has_values:
        raise _ValidationError("invalid_input")
    if method == "llm":
        if status == "partial" and not has_values:
            raise _ValidationError("invalid_input")
        if status == "error":
            if len(errors) != 1 or errors[0] not in EXECUTION_ERRORS:
                raise _ValidationError("invalid_input")
            return
        if status == "invalid" and errors == ["invalid_structure"]:
            return
    else:
        error_fields = {e.partition(": ")[0] for e in errors}
        missing_cause = any(
            f != "description" and values[f] == "" and f not in error_fields for f in FIELDS
        )
        if (
            status == "invalid"
            or (status == "error") != any(e.endswith(": invalid_encoding") for e in errors)
            or missing_cause
        ):
            raise _ValidationError("invalid_input")
    _check_field_errors(values, supports, errors)


def _evidence_values(evidence: object) -> dict[str, str]:
    """Return the evidence values in CSV format after checking each entry."""
    if not isinstance(evidence, dict) or set(evidence) != set(FIELDS):
        raise _ValidationError("invalid_input")
    values = {}
    for f in FIELDS:
        entry = evidence[f]
        if not isinstance(entry, dict) or set(entry) != EVIDENCE_KEYS:
            raise _ValidationError("invalid_input")
        value, quote, present = entry["value"], entry["quote"], entry["present_in_html"]
        if value is None:
            coherent = quote is None and present is None
        else:
            has_quote = isinstance(quote, str) and quote.strip() != ""
            coherent = (
                llm_scraper._valid_value(f, value)
                and type(present) is bool
                and (has_quote or (quote is None and not present))
                and (present or entry["supports_value"] is not True)
            )
        if not coherent:
            raise _ValidationError("invalid_input")
        if value is None:
            values[f] = ""
        elif f == "price":
            values[f] = f"{Decimal(str(value)):.2f}"
        else:
            values[f] = str(value)
    return values


def _read_csv_map(
    root: Path, rel: Path, fields: tuple, allowed: set[str] | None = None, skip: bool = False
) -> dict[str, dict[str, str]]:
    try:
        rows = list(downloader._read_rows(_p(root, rel), fields))
    except (OSError, csv.Error, ValueError, downloader.DownloadInputError):
        raise _ValidationError("invalid_input") from None
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        d = row["doc_id"]
        if allowed is not None and d not in allowed:
            if skip:
                continue
            raise _ValidationError("invalid_input")
        if d in result:
            raise _ValidationError("invalid_input")
        result[d] = row
    return result


def _load_base(root: Path) -> _Base:
    _p(root, downloader.LOG_PATH).stat()
    manifest = downloader._read_manifest(root)
    history = downloader._read_log(root, manifest)
    sample_rows = _read_csv_map(root, sample.SAMPLE_RELATIVE_PATH, sample.SAMPLE_COLUMNS)
    if len(sample_rows) != SAMPLE_SIZE or any(
        manifest.get(doc_id) != row["source_url"] for doc_id, row in sample_rows.items()
    ):
        raise _ValidationError("invalid_input")
    sample_set = set(sample_rows)
    sample_urls = {d: row["source_url"] for d, row in sample_rows.items()}
    entries = _load_change_log(root, manifest, history, sample_set)
    classical_rows = _read_csv_map(
        root, CLASSICAL_CSV_PATH, classical_scraper.CSV_FIELDS, sample_set, skip=True
    )
    if any(row["source_url"] != sample_urls[d] for d, row in classical_rows.items()):
        raise _ValidationError("invalid_input")
    return _Base(
        history=history,
        sample_ids=list(sample_rows),
        sample_urls=sample_urls,
        entries=entries,
        classical_rows=classical_rows,
        classical_sha=downloader._digest(_p(root, CLASSICAL_CSV_PATH).read_bytes()),
        html_sha={v: {e["doc_id"]: e[f"{v}_sha256"] for e in entries} for v in VERSIONS},
    )


def _load_frozen_llm_report(root: Path, *, check_code: bool = False) -> tuple[dict, Config]:
    report = _read_json(_p(root, LLM_REPORT_PATH))
    try:
        meta, cfg, arts = report["model_metadata"], report["config"], report["artifact_sha256"]
        config = Config(**cfg)
    except (KeyError, TypeError):
        raise _ValidationError("invalid_input") from None
    req_meta = (*META_KEYS, "hardware")
    prompt_ver = report.get("literal_prompt_version")
    if (
        asdict(config) != cfg
        or not isinstance(config.model, str)
        or not config.model.strip()
        or not isinstance(prompt_ver, str)
        or not prompt_ver.strip()
        or type(config.max_retries) is not int
        or config.max_retries < 0
        or not isinstance(arts, dict)
        or set(arts) != LLM_ARTIFACTS
        or not all(isinstance(sha, str) and SHA256_RE.fullmatch(sha) for sha in arts.values())
        or not isinstance(meta, dict)
        or not all(isinstance(meta.get(k), str) and meta[k].strip() for k in req_meta)
    ):
        raise _ValidationError("invalid_input")
    if check_code:
        frozen_code = {
            "literal_prompt_version": llm_scraper.LITERAL_VERSION,
            "enrich_prompt_version": llm_scraper.ENRICH_VERSION,
            "literal_prompt": llm_scraper.LITERAL_PROMPT,
            "enrich_prompt": llm_scraper.ENRICH_PROMPT,
            "retry_prompt": llm_scraper.RETRY_PROMPT,
            "literal_schema": llm_scraper.LITERAL_SCHEMA,
            "enrich_schema": llm_scraper.ENRICH_SCHEMA,
        }
        if any(report.get(key) != value for key, value in frozen_code.items()):
            raise _ValidationError("config_mismatch")
    return report, config


def _check_run_doc(run_doc: object, base: _Base, config: Config, frozen: dict) -> dict:
    """Check that a saved run used the frozen model, configuration and HTML files."""
    if not isinstance(run_doc, dict) or set(run_doc) != RUN_KEYS:
        raise _ValidationError("invalid_input")
    metadata, run_at = run_doc["model_metadata"], run_doc["run_at"]
    if (
        not isinstance(metadata, dict)
        or set(metadata) != {"model", *META_KEYS, "hardware"}
        or not isinstance(metadata["hardware"], str)
        or not metadata["hardware"].strip()
        or not isinstance(run_at, str)
        or not downloader._date_valid(run_at)
    ):
        raise _ValidationError("invalid_input")
    if (
        # Compared as JSON because in Python True == 1 and 0 == 0.0.
        json.dumps(run_doc["config"], sort_keys=True) != json.dumps(asdict(config), sort_keys=True)
        or run_doc["file_sha256"] != base.html_sha
        or metadata["model"] != config.model
        or any(metadata[key] != frozen[key] for key in META_KEYS)
    ):
        raise _ValidationError("config_mismatch")
    return metadata


def _check_classical_sample(run_doc: dict, base: _Base, sha_cause: str) -> tuple[list[float], int]:
    """Return the saved M3 latencies and invalid-encoding count for the sample."""
    saved = run_doc.get("classical_sample")
    if not isinstance(saved, dict) or set(saved) != {
        "csv_sha256",
        "latency_s",
        "invalid_encoding",
    }:
        raise _ValidationError("invalid_input")
    if saved["csv_sha256"] != base.classical_sha:
        raise _ValidationError(sha_cause)
    latencies, invalid = saved["latency_s"], saved["invalid_encoding"]
    # A page with invalid encoding leaves its ten fields empty in the CSV.
    empty_rows = sum(not any(row[f] for f in FIELDS) for row in base.classical_rows.values())
    if (
        not isinstance(latencies, dict)
        or set(latencies) != set(base.classical_rows)
        or type(invalid) is not int
        or not 0 <= invalid <= empty_rows
    ):
        raise _ValidationError("invalid_input")
    return [_check_latency(latencies[doc_id]) for doc_id in base.classical_rows], invalid


def _load_change_log(
    root: Path, manifest: dict[str, str], history: downloader._History, sample_set: set[str]
) -> list[dict]:
    entries = _read_json(_p(root, ROBUSTNESS_LOG_PATH))
    if not isinstance(entries, list) or len(entries) != ROBUSTNESS_SIZE:
        raise _ValidationError("invalid_input")
    seen, validated = set(), []
    for e in entries:
        try:
            d, cap = e["doc_id"], downloader._verify(root, e["doc_id"], history)
            vf = _p(root, e["variant_path"])
            vb = vf.read_bytes()
            orig = (e["original_path"], e["original_sha256"], e["original_bytes"])
            var = (e["variant_bytes"], e["variant_sha256"])
            if (
                d in seen
                or d not in sample_set
                or manifest.get(d) != e["source_url"]
                or cap is None
                or (cap.html_path, cap.sha256, cap.size) != orig
                or (len(vb), downloader._digest(vb)) != var
            ):
                raise _ValidationError("invalid_input")
        except INPUT_ERRORS:
            raise _ValidationError("invalid_input") from None
        seen.add(d)
        validated.append({**e, "original_path": _p(root, e["original_path"]), "variant_path": vf})
    return validated


def _load_existing_robustness(
    jsonl_path: Path,
    expected_sha: dict[str, dict[str, str]],
    max_retries: int,
    *,
    allow_truncated_last: bool,
) -> tuple[dict[tuple[str, str, str], dict], list[bytes], bool]:
    try:
        content = jsonl_path.read_bytes() if jsonl_path.exists() else b""
    except OSError:
        raise _ValidationError("invalid_input") from None
    if not content:
        return {}, [], False
    if b"\r" in content:
        raise _ValidationError("invalid_input")
    parts = content.split(b"\n")
    raw_lines = [p + b"\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
    records, valid_lines, truncated = {}, [], False
    for index, raw_line in enumerate(raw_lines):
        if not raw_line.endswith(b"\n"):
            if index == len(raw_lines) - 1 and allow_truncated_last:
                truncated = True
                break
            raise _ValidationError("invalid_input")
        try:
            rec = corpus._json_load(raw_line.decode("utf-8"))
            m, v, d = rec["method"], rec["version"], rec["doc_id"]
            values, supports = rec["values"], rec["supports_value"]
            if (
                set(rec) != ROBUSTNESS_KEYS
                or m not in METHODS
                or v not in VERSIONS
                or d not in expected_sha[v]
                or not isinstance(values, dict)
                or set(values) != set(FIELDS)
                or not all(isinstance(value, str) for value in values.values())
                or (m, v, d) in records
            ):
                raise _ValidationError("invalid_input")
            if rec["html_sha256"] != expected_sha[v][d]:
                raise _ValidationError("config_mismatch")
            _check_latency(rec["latency_s"])
            if m == "classical" and supports is not None:
                raise _ValidationError("invalid_input")
            if m == "llm":
                _check_csv_values(values)
                _check_m4_supports(values, supports)
            _check_result(m, values, supports, rec, max_retries)
        except INPUT_ERRORS:
            raise _ValidationError("invalid_input") from None
        records[(m, v, d)] = rec
        valid_lines.append(raw_line)
    return records, valid_lines, truncated


def _read_verified_html(path: Path, expected_bytes: int, expected_sha: str) -> bytes:
    try:
        content = path.read_bytes()
    except OSError:
        raise _ValidationError("invalid_input") from None
    if len(content) != expected_bytes or downloader._digest(content) != expected_sha:
        raise _ValidationError("invalid_input")
    return content


def _measure_m3(
    html_path: Path, source_url: str, expected_bytes: int, expected_sha: str
) -> tuple[dict[str, str], dict[str, str], float]:
    durations, values, errors = [], {}, {}
    for _ in range(M3_REPEATS):
        started = CLOCK()
        content = _read_verified_html(html_path, expected_bytes, expected_sha)
        values, errors = classical_scraper.extract_book(content, source_url)
        durations.append(CLOCK() - started)
    return values, errors, round(statistics.median(durations), 6)


def _measure_classical_sample(root: Path, base: _Base) -> dict:
    """Time M3 on the sample and check that it still reproduces its CSV."""
    latencies, invalid_encoding = {}, 0
    for doc_id in base.sample_ids:
        if (row := base.classical_rows.get(doc_id)) is None:
            continue
        try:
            cap = downloader._verify(root, doc_id, base.history)
        except downloader.DownloadInputError:
            raise _ValidationError("invalid_input") from None
        if cap is None:
            raise _ValidationError("invalid_input")
        values, errors, latency = _measure_m3(
            _p(root, cap.html_path), cap.source_url, cap.size, cap.sha256
        )
        if any(values[f] != row[f] for f in FIELDS):
            raise _ValidationError("classical_mismatch")
        invalid_encoding += "invalid_encoding" in errors.values()
        latencies[doc_id] = latency
    return {
        "csv_sha256": base.classical_sha,
        "latency_s": latencies,
        "invalid_encoding": invalid_encoding,
    }


def _run_robustness_item(
    method: str, entry: dict, version: str, config: Config, transport: Transport
) -> dict:
    d, url = entry["doc_id"], entry["source_url"]
    path, size, sha = (
        entry[f"{version}_path"],
        entry[f"{version}_bytes"],
        entry[f"{version}_sha256"],
    )
    rec: dict = {"method": method, "version": version, "doc_id": d, "html_sha256": sha}
    if method == "classical":
        vals, errs, lat = _measure_m3(path, url, size, sha)
        st = "error" if "invalid_encoding" in errs.values() else ("partial" if errs else "valid")
        rec["values"], rec["supports_value"], rec["status"] = vals, None, st
        rec["errors"] = [f"{f}: {errs[f]}" for f in FIELDS if f in errs]
        rec["retries"], rec["latency_s"] = 0, lat
        return rec
    t0 = CLOCK()
    content = _read_verified_html(path, size, sha)
    try:
        html: str | None = content.decode("utf-8")
    except UnicodeDecodeError:
        html = None
    prep_s, ts = CLOCK() - t0, datetime.now(UTC).strftime(crawler.DATE_FORMAT)
    row, lit, _ = llm_scraper.extract_document(d, url, ts, html, config, transport)
    rec["values"] = {f: "" if row[f] is None else str(row[f]) for f in FIELDS}
    rec["supports_value"] = {f: lit["evidence"][f]["supports_value"] for f in FIELDS}
    rec["status"], rec["errors"] = lit["validation_status"], lit["errors"]
    rec["retries"], rec["latency_s"] = lit["retries"], round(lit["latency_s"] + prep_s, 6)
    return rec


def _warmup(transport: Transport) -> None:
    try:
        transport(WARMUP_MESSAGES, WARMUP_SCHEMA, 16)
    except Exception:
        raise _ValidationError("model_unavailable", 2) from None


def _load_robustness_inputs(root: Path, metadata: dict) -> _RunInputs:
    report, config = _load_frozen_llm_report(root, check_code=True)
    hardware = metadata.get("hardware") if isinstance(metadata, dict) else None
    if not isinstance(hardware, str) or not hardware.strip():
        raise _ValidationError("invalid_input")
    frozen = report["model_metadata"]
    if any(metadata.get(key) != frozen[key] for key in META_KEYS):
        raise _ValidationError("config_mismatch")
    run_metadata = {
        "model": config.model,
        **{key: frozen[key] for key in META_KEYS},
        "hardware": hardware,
    }
    base = _load_base(root)
    run_path, jsonl_path = _p(root, ROBUSTNESS_RUN_PATH), _p(root, ROBUSTNESS_JSONL_PATH)
    resuming = run_path.exists()
    if resuming:
        run_doc = _read_json(run_path)
        if _check_run_doc(run_doc, base, config, frozen) != run_metadata:
            raise _ValidationError("config_mismatch")
        _check_classical_sample(run_doc, base, "config_mismatch")
    elif jsonl_path.exists():
        raise _ValidationError("invalid_input")
    completed, valid_lines, truncated = _load_existing_robustness(
        jsonl_path, base.html_sha, config.max_retries, allow_truncated_last=True
    )
    return _RunInputs(base, config, run_metadata, resuming, completed, valid_lines, truncated)


def run_robustness(project_root: Path, transport: Transport, metadata: dict) -> int:
    """Run M3 and M4 on robustness originals and variants with safe line-by-line resume."""
    try:
        root = project_root.resolve()
        inputs = _load_robustness_inputs(root, metadata)
    except _ValidationError as exc:
        return _error(exc.cause, exc.code)
    except (OSError, downloader.DownloadInputError):
        return _error("invalid_input")

    base, config = inputs.base, inputs.config
    all_tasks = [(m, v, e) for m in METHODS for v in VERSIONS for e in base.entries]
    tasks = [t for t in all_tasks if (t[0], t[1], t[2]["doc_id"]) not in inputs.completed]
    total, done = len(all_tasks), len(inputs.completed)
    run_path, jsonl_path = _p(root, ROBUSTNESS_RUN_PATH), _p(root, ROBUSTNESS_JSONL_PATH)
    try:
        if any(m == "llm" for m, _, _ in tasks):
            _warmup(transport)
        if not inputs.resuming:
            doc = {
                "model_metadata": inputs.metadata,
                "config": asdict(config),
                "file_sha256": base.html_sha,
                "classical_sample": _measure_classical_sample(root, base),
                "run_at": datetime.now(UTC).strftime(crawler.DATE_FORMAT),
            }
            raw = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            downloader._atomic_write(run_path, raw)
        if inputs.truncated:
            downloader._atomic_write(jsonl_path, b"".join(inputs.valid_lines))
        jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        for method, version, entry in tasks:
            rec = _run_robustness_item(method, entry, version, config, transport)
            if method == "llm" and ({"execution_error", "timeout"} & set(rec["errors"])):
                _warmup(transport)
            line = (json.dumps(rec, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
            with jsonl_path.open("ab") as stream:
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
            done += 1
            print(f"M5: {done}/{total}", file=sys.stderr, flush=True)
    except _ValidationError as exc:
        return _error(exc.cause, exc.code)
    except OSError:
        return _error("write_error", 1)
    print(json.dumps({"completed": done}))
    return 0


def _load_llm_evidence(
    root: Path,
    sample_set: set[str],
    l_rows: dict[str, dict[str, str]],
    max_retries: int,
    model: str,
    prompt_version: str,
) -> dict[str, dict]:
    evidence: dict[str, dict] = {}
    try:
        raw = _p(root, LLM_EVIDENCE_PATH).read_bytes()
        if b"\r" in raw or (raw and not raw.endswith(b"\n")):
            raise _ValidationError("invalid_input")
        for line in raw.decode("utf-8")[:-1].split("\n") if raw else []:
            rec = corpus._json_load(line)
            if not isinstance(rec, dict) or set(rec) != LLM_EVIDENCE_KEYS:
                raise _ValidationError("invalid_input")
            d = rec["doc_id"]
            if d in evidence or d not in sample_set:
                raise _ValidationError("invalid_input")
            if (
                rec["model"] != model
                or rec["prompt_version"] != prompt_version
                or any(
                    rec[k] is not None and (type(rec[k]) is not int or rec[k] < 0)
                    for k in ("input_tokens", "output_tokens")
                )
            ):
                raise _ValidationError("invalid_input")
            _check_latency(rec["latency_s"], allow_none=True)
            values = _evidence_values(rec["evidence"])
            # A page without a CSV row counts as ten empty outputs, so only its evidence is checked.
            if d in l_rows and any(l_rows[d][f] != values[f] for f in FIELDS):
                raise _ValidationError("invalid_input")
            sup = {f: rec["evidence"][f]["supports_value"] for f in FIELDS}
            _check_m4_supports(values, sup)
            _check_result(
                "llm", values, sup, {**rec, "status": rec["validation_status"]}, max_retries
            )
            evidence[d] = rec
    except INPUT_ERRORS:
        raise _ValidationError("invalid_input") from None
    if set(evidence) != sample_set:
        raise _ValidationError("invalid_input")
    return evidence


def _doc_comparisons(ds: str, m: str, d: str, g_row: dict, vals, sup) -> list[dict]:
    out = []
    for f in FIELDS:
        o, g = "" if vals is None else vals[f], g_row[f]
        sv = None if sup is None or o == "" else sup[f]
        out.append(
            dict(zip(COMPARISON_FIELDS, (ds, m, d, f, g, o, classify(f, g, o), sv), strict=True))
        )
    return out


def _method_metrics(
    rows: list[dict], latencies: list[float], hardware: str, errors: dict[str, int]
) -> dict:
    return {
        "summary": summarize(rows),
        "execution_errors": errors,
        "latency_s": {
            "mean": round(statistics.mean(latencies), 6) if latencies else None,
            "median": round(statistics.median(latencies), 6) if latencies else None,
            "count": len(latencies),
            "hardware": hardware,
        },
    }


def _delta_accuracy(original: dict, variant: dict) -> dict:
    """Return variant accuracy minus original accuracy, overall and by field."""

    def delta(before: dict, after: dict) -> float:
        return after["accuracy"]["value"] - before["accuracy"]["value"]

    return {
        "overall": delta(original["overall"], variant["overall"]),
        "by_field": {f: delta(original["by_field"][f], variant["by_field"][f]) for f in FIELDS},
    }


def _transitions(original_rows: list[dict], variant_rows: list[dict]) -> dict:
    """Count how each value changed between a page and its variant."""
    names = {
        (True, True): "unchanged_correct",
        (True, False): "correct_to_incorrect",
        (False, True): "incorrect_to_correct",
        (False, False): "unchanged_incorrect",
    }
    counts = {f: dict.fromkeys(names.values(), 0) for f in FIELDS}
    for before, after in zip(original_rows, variant_rows, strict=True):
        if (before["doc_id"], before["field"]) != (after["doc_id"], after["field"]):
            raise ValueError("unpaired_comparisons")
        name = names[before["outcome"] == "correct", after["outcome"] == "correct"]
        counts[before["field"]][name] += 1
    return {
        "overall": {name: sum(counts[f][name] for f in FIELDS) for name in names.values()},
        "by_field": counts,
    }


def _repeatability(sample_rows: list[dict], rerun_rows: list[dict]) -> dict:
    """Share of rerun values equal to those of the 50-page run, right or wrong."""
    first = {(r["doc_id"], r["field"]): r["output"] for r in sample_rows}
    equal = sum(
        classify(r["field"], first[r["doc_id"], r["field"]], r["output"]) == "correct"
        for r in rerun_rows
    )
    return _ratio(equal, len(rerun_rows))


def _robustness_summary(
    method: str, entries: list[dict], by_group: dict, records: dict, hardware: str
) -> dict:
    blocks = {}
    for version in VERSIONS:
        runs = [records[method, version, e["doc_id"]] for e in entries]
        errors = {f"{s}_docs": sum(r["status"] == s for r in runs) for s in ("error", "invalid")}
        latencies = [float(r["latency_s"]) for r in runs]
        blocks[version] = _method_metrics(by_group[version, method], latencies, hardware, errors)
    original_rows = by_group["original", method]
    return {
        **blocks,
        "delta_accuracy": _delta_accuracy(
            blocks["original"]["summary"], blocks["variant"]["summary"]
        ),
        "transitions": _transitions(original_rows, by_group["variant", method]),
        "repeatability_vs_sample": _repeatability(by_group["sample", method], original_rows),
    }


def _load_eval_inputs(root: Path) -> _EvalInputs:
    base = _load_base(root)
    sample_set = set(base.sample_ids)
    gold = _read_csv_map(root, GOLD_PATH, GOLD_FIELDS, sample_set)
    if len(gold) != SAMPLE_SIZE:
        raise _ValidationError("invalid_input")
    for row in gold.values():
        _check_csv_values(row)
    report, config = _load_frozen_llm_report(root)
    processed = _p(root, "data/processed")
    for name, sha in report["artifact_sha256"].items():
        if downloader._digest(_p(processed, name).read_bytes()) != sha:
            raise _ValidationError("invalid_input")
    llm_rows = _read_csv_map(root, LLM_CSV_PATH, llm_scraper.CSV_FIELDS, sample_set)
    if any(row["source_url"] != base.sample_urls[d] for d, row in llm_rows.items()):
        raise _ValidationError("invalid_input")
    run_doc = _read_json(_p(root, ROBUSTNESS_RUN_PATH))
    metadata = _check_run_doc(run_doc, base, config, report["model_metadata"])
    latencies, invalid_encoding = _check_classical_sample(run_doc, base, "invalid_input")
    robustness, _, _ = _load_existing_robustness(
        _p(root, ROBUSTNESS_JSONL_PATH),
        base.html_sha,
        config.max_retries,
        allow_truncated_last=False,
    )
    expected = {(m, v, e["doc_id"]) for m in METHODS for v in VERSIONS for e in base.entries}
    if set(robustness) != expected:
        raise _ValidationError("invalid_input")
    return _EvalInputs(
        base=base,
        gold=gold,
        llm_rows=llm_rows,
        llm_evidence=_load_llm_evidence(
            root,
            sample_set,
            llm_rows,
            config.max_retries,
            config.model,
            report["literal_prompt_version"],
        ),
        robustness=robustness,
        hardware_a=metadata["hardware"],
        hardware_b=report["model_metadata"]["hardware"],
        classical_latencies=latencies,
        classical_invalid_encoding=invalid_encoding,
    )


def _build_eval_outputs(inputs: _EvalInputs) -> tuple[list[dict], dict]:
    base, gold = inputs.base, inputs.gold
    by_group: dict[tuple[str, str], list[dict]] = {}
    for method in METHODS:
        group = by_group.setdefault(("sample", method), [])
        for d in base.sample_ids:
            ev = None if method == "classical" else inputs.llm_evidence.get(d)
            vals = base.classical_rows.get(d) if method == "classical" else inputs.llm_rows.get(d)
            sup = None if ev is None else {f: ev["evidence"][f]["supports_value"] for f in FIELDS}
            group.extend(_doc_comparisons("sample", method, d, gold[d], vals, sup))
    for v in VERSIONS:
        for method in METHODS:
            group = by_group.setdefault((v, method), [])
            for e in base.entries:
                d = e["doc_id"]
                r = inputs.robustness[(method, v, d)]
                group.extend(
                    _doc_comparisons(v, method, d, gold[d], r["values"], r["supports_value"])
                )
    comparisons = [row for rows in by_group.values() for row in rows]

    classical_missing, llm_missing = (
        len(base.sample_ids) - len(base.classical_rows),
        len(base.sample_ids) - len(inputs.llm_rows),
    )
    llm_latencies = [
        float(r["latency_s"])
        for r in inputs.llm_evidence.values()
        if r.get("latency_s") is not None
    ]
    classical_errors = {
        "error_docs": classical_missing + inputs.classical_invalid_encoding,
        "missing_rows": classical_missing,
        "invalid_encoding": inputs.classical_invalid_encoding,
    }
    evidence_records = list(inputs.llm_evidence.values())
    llm_errors = {
        "error_docs": sum(r["validation_status"] == "error" for r in evidence_records),
        "invalid_docs": sum(r["validation_status"] == "invalid" for r in evidence_records),
        "missing_rows": llm_missing,
    }
    classical_metrics = _method_metrics(
        by_group[("sample", "classical")],
        inputs.classical_latencies,
        inputs.hardware_a,
        classical_errors,
    )
    llm_metrics = _method_metrics(
        by_group[("sample", "llm")], llm_latencies, inputs.hardware_b, llm_errors
    )
    classical_metrics["api_cost"] = llm_metrics["api_cost"] = None
    rob_out = {
        m: _robustness_summary(m, base.entries, by_group, inputs.robustness, inputs.hardware_a)
        for m in METHODS
    }
    metrics = {
        "sample_size": len(base.sample_ids),
        "robustness_size": len(base.entries),
        "sample": {"classical": classical_metrics, "llm": llm_metrics},
        "robustness": {
            "hardware": inputs.hardware_a,
            "doc_ids": [e["doc_id"] for e in base.entries],
            **rob_out,
        },
    }
    return comparisons, metrics


def _write_eval_outputs(root: Path, comparisons: list[dict], metrics: dict) -> None:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COMPARISON_FIELDS, lineterminator="\n")
    writer.writeheader()
    for row in comparisons:
        sv = row["supports_value"]
        writer.writerow({**row, "supports_value": "" if sv is None else str(sv).lower()})
    csv_bytes = stream.getvalue().encode("utf-8")
    out = json.dumps(metrics, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    json_bytes = out.encode("utf-8")
    downloader._atomic_write(_p(root, COMPARISONS_PATH), csv_bytes)
    downloader._atomic_write(_p(root, METRICS_PATH), json_bytes)


def evaluate(project_root: Path) -> int:
    """Validate all inputs, compute M5 metrics, and write CSV/JSON outputs."""
    try:
        root = project_root.resolve()
        comparisons, metrics = _build_eval_outputs(_load_eval_inputs(root))
    except _ValidationError as exc:
        return _error(exc.cause, exc.code)
    except (OSError, TypeError, downloader.DownloadInputError):
        return _error("invalid_input")
    try:
        _write_eval_outputs(root, comparisons, metrics)
    except (OSError, ValueError):
        return _error("write_error", 1)
    print(json.dumps({"comparisons": len(comparisons)}))
    return 0


def _check_accuracy(value: object) -> float:
    if value is None:
        return 0.0
    val = _check_latency(value)
    if val is None or val > 1.0:
        raise _ValidationError("invalid_input")
    return val


def plot(project_root: Path) -> int:
    """Render accuracy-by-field and log-scale median latency chart from m5_metrics.json."""
    try:
        root = project_root.resolve()
        m = _read_json(_p(root, METRICS_PATH))
        s3, s4 = m["sample"]["classical"], m["sample"]["llm"]
        r3, r4 = m["robustness"]["classical"]["original"], m["robustness"]["llm"]["original"]
        sn, rn = m["sample_size"], m["robustness_size"]
        if any(type(size) is not int or size < 1 for size in (sn, rn)):
            raise _ValidationError("invalid_input")
        hw_a, hw_b = s3["latency_s"]["hardware"], s4["latency_s"]["hardware"]
        if (
            not isinstance(hw_a, str)
            or not hw_a.strip()
            or not isinstance(hw_b, str)
            or not hw_b.strip()
        ):
            raise _ValidationError("invalid_input")
        acc_m3 = [
            _check_accuracy(s3["summary"]["by_field"][f]["accuracy"]["value"]) for f in FIELDS
        ]
        acc_m4 = [
            _check_accuracy(s4["summary"]["by_field"][f]["accuracy"]["value"]) for f in FIELDS
        ]
        labels = [
            f"M3, {sn} fichas\nequipo A",
            f"M4, {sn} fichas\nequipo B",
            f"M3, {rn} originales\nequipo A",
            f"M4, {rn} originales\nequipo A",
        ]
        lat_vals = [_check_latency(block["latency_s"]["median"]) for block in (s3, s4, r3, r4)]
        if any(val is None or val <= 0 for val in lat_vals):
            raise _ValidationError("invalid_input")
    except (_ValidationError, KeyError, TypeError, downloader.DownloadInputError):
        return _error("invalid_input")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    es_labels = "UPC Título Categoría Descripción Precio Moneda Calificación Stock Reseñas Imagen"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.8), gridspec_kw={"width_ratios": [1.5, 1]})
    pos = list(range(len(FIELDS)))
    ax1.bar([p - 0.19 for p in pos], acc_m3, 0.38, label="M3 (Clásico)")
    ax1.bar([p + 0.19 for p in pos], acc_m4, 0.38, label="M4 (LLM)")
    ax1.set(ylim=(0.0, 1.08), ylabel="Exactitud", title=f"Exactitud por campo ({sn} fichas)")
    ax1.set_xticks(pos, es_labels.split(), rotation=30, ha="right")
    ax1.legend(loc="lower right", framealpha=1.0)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    ax2.bar(range(4), lat_vals, color=["#1f77b4", "#ff7f0e", "#1f77b4", "#ff7f0e"])
    ax2.set(yscale="log", ylabel="Latencia mediana (s, log)", title="Latencia mediana por método")
    ax2.set_xticks(range(4), labels, fontsize=8)
    ax2.grid(axis="y", which="both", linestyle="--", alpha=0.4)
    for idx, val in enumerate(lat_vals):
        ax2.text(idx, val, f"{val:.3g} s", ha="center", va="bottom", fontsize=8)
    fig.text(0.5, 0.01, f"Equipo A: {hw_a}\nEquipo B: {hw_b}", ha="center", va="bottom", fontsize=8)
    fig.tight_layout(rect=(0.0, 0.08, 1.0, 1.0))
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150)
    plt.close(fig)
    try:
        downloader._atomic_write(_p(root, PLOT_PATH), buf.getvalue())
    except OSError:
        return _error("write_error", 1)
    print(json.dumps({"plot": PLOT_PATH.as_posix()}))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="M5 extraction quality and robustness evaluation.")
    sub = parser.add_subparsers(dest="command", required=True)
    rob = sub.add_parser("robustness", help="Run M3 and M4 on robustness HTML variants.")
    rob.add_argument("--hardware", required=True, help="Hardware description for this run.")
    sub.add_parser("evaluate", help="Evaluate M3 and M4 against the gold standard.")
    sub.add_parser("plot", help="Generate accuracy and latency chart from metrics.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = Path(".")
    if args.command != "robustness":
        return evaluate(root) if args.command == "evaluate" else plot(root)
    try:
        _, config = _load_frozen_llm_report(root.resolve(), check_code=True)
        transport, metadata = llm_scraper.ollama_transport(config)
    except _ValidationError as exc:
        return _error(exc.cause, exc.code)
    except ValueError:
        return _error("config_mismatch")
    except Exception:
        return _error("model_unavailable")
    metadata["hardware"] = args.hardware
    return run_robustness(root, transport, metadata)


if __name__ == "__main__":
    raise SystemExit(main())
