"""Deterministic M4 review: revalidate saved pairs and compare enrichment prompts."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from bs4 import BeautifulSoup

from books_scraping_ri import downloader
from books_scraping_ri import llm_scraper as m4


def revalidate_record(record: dict, html: str, source_url: str) -> dict:
    result = deepcopy(record)
    if result["validation_status"] == "error":
        return result
    soup = BeautifulSoup(html, "lxml")
    regions = m4._regions(soup)
    errors = [e for e in result["errors"] if not e.endswith(": unsupported_value")]
    for field, item in result["evidence"].items():
        if item["value"] is None:
            continue
        quote = item["quote"]
        present = quote is not None and m4._present_in_html(quote, html, soup)
        supported = bool(
            present and m4._supports(field, item["value"], quote, regions[field], source_url)
        )
        item.update(present_in_html=present, supports_value=supported)
        if not supported:
            errors.append(f"{field}: unsupported_value")
    # Maintain the same field ordering as validate_literal, including prior errors.
    errors.sort(key=lambda err: m4.FIELDS.index(err.split(":")[0]) if ": " in err else -1)
    result["errors"] = errors
    retained = any(item["value"] is not None for item in result["evidence"].values())
    result["validation_status"] = ("partial" if retained else "invalid") if errors else "valid"
    return result


def _inputs(root: Path):
    manifest = downloader._read_manifest(root)
    selection = m4._sample(root, manifest)
    history = downloader._read_log(root, manifest)
    return manifest, selection, history


def _html(root, doc_id, history):
    html = m4._local_html(root, downloader._verify(root, doc_id, history))
    if html is None:
        raise ValueError(f"invalid_capture: {doc_id}")
    return html


def _write(target: Path, payloads: dict[str, bytes]):
    with TemporaryDirectory(dir=target) as staging:
        for name, payload in payloads.items():
            (Path(staging) / name).write_bytes(payload)
        for name in payloads:
            (Path(staging) / name).replace(target / name)


def revalidate(root: Path) -> dict:
    _, selection, history = _inputs(root)
    target = root / "data/processed"
    report = json.loads((target / "llm_run_report.json").read_bytes())
    for name, digest in report["artifact_sha256"].items():
        if hashlib.sha256((target / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"artifact_hash_mismatch: {name}")
    records = [
        json.loads(line) for line in (target / "llm_evidence.jsonl").read_bytes().splitlines()
    ]
    if [rec["doc_id"] for rec in records] != [item["doc_id"] for item in selection]:
        raise ValueError("coverage_mismatch")
    revised = [
        revalidate_record(rec, _html(root, rec["doc_id"], history), item["source_url"])
        for rec, item in zip(records, selection, strict=True)
    ]
    changed = [old["doc_id"] for old, new in zip(records, revised, strict=True) if old != new]
    counts = Counter(item["supports_value"] for rec in revised for item in rec["evidence"].values())
    states = Counter(rec["validation_status"] for rec in revised)
    # This guard targets the one frozen run reviewed in #54; do not silently amend other runs.
    if (
        set(changed) not in (set(), {"book_7e8475a63feb", "book_f8e15b2dd641"})
        or counts != {True: 456, False: 18, None: 26}
        or states != {"valid": 28, "partial": 20, "error": 2}
    ):
        raise ValueError(f"unexpected revalidation: {changed}, {counts}, {states}")
    evidence = m4._jsonl(revised)
    report["config"].update(temperature=0.0, think=False)
    report["literal_statuses"] = dict(states)
    report["artifact_sha256"]["llm_evidence.jsonl"] = hashlib.sha256(evidence).hexdigest()
    _write(
        target,
        {
            "llm_evidence.jsonl": evidence,
            "llm_run_report.json": (
                json.dumps(report, ensure_ascii=False, indent=2) + "\n"
            ).encode(),
        },
    )
    return {
        "changed": changed,
        "states": dict(states),
        "support": dict(counts),
        "literal_csv_sha256": report["artifact_sha256"]["books_llm.csv"],
    }


def compare(root: Path, output: Path) -> None:
    manifest, selection, history = _inputs(root)
    exclusion = {item["doc_id"] for item in selection}
    ids = random.Random(20261223).sample(sorted(set(manifest) - exclusion), 5)
    report = json.loads((root / "data/processed/llm_run_report.json").read_bytes())
    config = m4.Config(**report["config"])
    transport, metadata = m4.ollama_transport(config)
    if metadata["model_digest"] != report["model_metadata"]["model_digest"]:
        raise ValueError("model_digest_mismatch")
    if metadata["ollama_version"] != report["model_metadata"]["ollama_version"]:
        raise ValueError("ollama_version_mismatch")
    if metadata["client_version"] != report["model_metadata"]["client_version"]:
        raise ValueError("client_version_mismatch")
    result = {
        "selection_seed": 20261223,
        "model_metadata": metadata,
        "config": report["config"],
        "prompts": {"enrich-v3": m4.ENRICH_PROMPT, "enrich-v4": m4.ENRICH_V4_PROMPT},
        "cases": [],
    }
    for doc_id in ids:
        html = _html(root, doc_id, history)
        regions = m4._regions(BeautifulSoup(html, "lxml"))
        sources = {
            key: m4._text(regions[key]) if regions[key] is not None else ""
            for key in ("title", "description")
        }
        case = {"doc_id": doc_id, "sources": sources, "versions": {}}
        result["cases"].append(case)
        for version, prompt in result["prompts"].items():
            raw = []

            def traced(messages, schema, limit, raw=raw):
                try:
                    reply = transport(messages, schema, limit)
                except Exception as exc:
                    raw.append({"error": type(exc).__name__})
                    raise
                raw.append(
                    {
                        "text": reply.text,
                        "input_tokens": reply.input_tokens,
                        "output_tokens": reply.output_tokens,
                    }
                )
                return reply

            outcome, stats = m4._attempt(
                traced,
                m4._messages(prompt, sources),
                m4.ENRICH_SCHEMA,
                config.enrich_tokens,
                lambda text, sources=sources, version=version: m4.validate_enrichment(
                    text, sources, version=version
                ),
                ("error", m4._empty_enriched(), {}, ["execution_error"]),
                config.max_retries,
            )
            status, values, evidence, errors = outcome
            case["versions"][version] = dict(
                status=status, values=values, evidence=evidence, errors=errors, stats=stats, raw=raw
            )
            output.write_text(
                json.dumps(result, ensure_ascii=True, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            print(f"{doc_id} {version} {status}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("revalidate", "compare"))
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument(
        "--output", type=Path, default=Path("data/processed/m4_enrichment_comparison.json")
    )
    args = p.parse_args()
    if args.mode == "revalidate":
        print(json.dumps(revalidate(args.root.resolve())))
    else:
        compare(args.root.resolve(), args.output)


if __name__ == "__main__":
    main()
