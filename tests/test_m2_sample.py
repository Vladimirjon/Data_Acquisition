"""Developer tests of the M2 sample against local synthetic HTML only."""

from __future__ import annotations

import csv
import hashlib
import io
import platform
import random
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from books_scraping_ri import sample
from books_scraping_ri.sample import (
    SAMPLE_RELATIVE_PATH,
    SampleError,
    build_sample,
    freeze_sample,
)

TEST_SEED = 482


@dataclass(frozen=True)
class _Capture:
    doc_id: str
    source_url: str
    sha256: str
    html_path: str


def _capture(
    root: Path, index: int, *, category: str, description: str = "<div id='product_description'/>"
) -> _Capture:
    source_url = f"https://books.toscrape.com/catalogue/book_{index}/index.html"
    doc_id = f"book_{hashlib.sha256(source_url.encode()).hexdigest()[:12]}"
    path = Path("data/raw/books") / f"{doc_id}.html"
    content = (
        "<!doctype html><html><body>"
        f"{category}"
        '<div class="product_main"><h1>Book</h1></div>'
        "<table><tr><th>UPC</th><td>sample</td></tr></table>"
        f"{description}</body></html>"
    ).encode()
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_bytes(content)
    return _Capture(doc_id, source_url, hashlib.sha256(content).hexdigest(), path.as_posix())


def _trail(category: str, home: str = "Home") -> str:
    return (
        f'<ul class="breadcrumb"><li><a>{home}</a></li><li><a>Books</a></li>'
        f"<li><a>{category}</a></li><li>A book</li></ul>"
    )


def _universe(root: Path, count: int = 72) -> list[_Capture]:
    return [
        _capture(
            root,
            index,
            category=_trail(["Fantasy", "Romance", " Cómics  juveniles  "][index % 3]),
            description="" if index == count - 1 else "<div id='product_description'/>",
        )
        for index in range(count)
    ]


def test_pure_build_forces_reserved_capture_and_is_repeatable(tmp_path: Path) -> None:
    captures = _universe(tmp_path)
    rows = build_sample(tmp_path, captures, seed=TEST_SEED)
    assert rows == build_sample(tmp_path, reversed(captures), seed=TEST_SEED)
    assert rows != build_sample(tmp_path, captures, seed=TEST_SEED + 1)
    ids = [row.doc_id for row in rows]
    assert ids == sorted(set(ids))
    assert len(ids) == 50
    assert captures[-1].doc_id in ids
    assert [row.annotator for row in rows].count("A") == 25
    assert [row.annotator for row in rows].count("B") == 25
    assert {int(row.source_url.split("_")[-1].split("/")[0]) % 3 for row in rows} == {0, 1, 2}
    assert not (tmp_path / SAMPLE_RELATIVE_PATH).exists()


def test_limits_diversity_pass_to_25_categories_then_fills_in_shuffled_order(
    tmp_path: Path,
) -> None:
    categorized = [
        (
            _capture(
                tmp_path,
                i,
                category=_trail(str(i % 50)),
                description="" if i == 149 else "<div id='product_description'/>",
            ),
            i % 50,
        )
        for i in range(150)
    ]
    ordered = sorted(categorized, key=lambda entry: entry[0].doc_id)
    random.Random(TEST_SEED).shuffle(ordered)
    reserved, category = categorized[-1]
    first_for_category = {category: reserved.doc_id}
    for capture, category in ordered:
        first_for_category.setdefault(category, capture.doc_id)
    diversity_ids = set(list(first_for_category.values())[:25])
    fill = [capture.doc_id for capture, _ in ordered if capture.doc_id not in diversity_ids]

    rows = build_sample(tmp_path, [capture for capture, _ in categorized], seed=TEST_SEED)
    assert {row.doc_id for row in rows if row.annotator == "A"} == diversity_ids
    assert {row.doc_id for row in rows if row.annotator == "B"} == set(fill[:25])


def test_applies_annotator_before_output_order(tmp_path: Path) -> None:
    captures = _universe(tmp_path)
    rows = build_sample(tmp_path, captures, seed=TEST_SEED)
    assert next(row for row in rows if row.doc_id == captures[-1].doc_id).annotator == "A"
    assert [row.annotator for row in rows] != ["A"] * 25 + ["B"] * 25


def test_freeze_uses_exact_csv_and_returns_universe_fingerprint(tmp_path: Path) -> None:
    captures = _universe(tmp_path)
    evidence = freeze_sample(tmp_path, captures, seed=TEST_SEED)
    result = (tmp_path / SAMPLE_RELATIVE_PATH).read_bytes()
    reversed_result = freeze_sample(tmp_path, reversed(captures), seed=TEST_SEED)
    assert result == (tmp_path / SAMPLE_RELATIVE_PATH).read_bytes()
    assert reversed_result == evidence
    assert evidence.seed == TEST_SEED
    assert evidence.python_version == platform.python_version()
    assert evidence.rule_version == "v1"
    digest_text = "doc_id,source_url,sha256\n" + "".join(
        f"{c.doc_id},{c.source_url},{c.sha256}\n"
        for c in sorted(captures, key=lambda capture: capture.doc_id)
    )
    assert evidence.universe_sha256 == hashlib.sha256(digest_text.encode()).hexdigest()
    assert result.startswith(b"doc_id,source_url,annotator\n")
    assert b"\r" not in result and result.endswith(b"\n")
    rows = list(csv.reader(io.StringIO(result.decode("utf-8"))))
    assert all(len(row) == 3 for row in rows)
    assert len(rows) == 51


def test_stops_for_normalized_single_category_or_invalid_trail(tmp_path: Path) -> None:
    captures = [
        _capture(
            tmp_path,
            index,
            category=_trail(" SCIENCE   Fiction " if index % 2 else "science fiction")
            if index != 49
            else _trail("Romance", home="Not home"),
            description="",
        )
        for index in range(50)
    ]
    with pytest.raises(SampleError, match="^insufficient_known_categories$"):
        freeze_sample(tmp_path, captures, seed=TEST_SEED)
    assert not (tmp_path / SAMPLE_RELATIVE_PATH).exists()


def test_heading_without_paragraph_does_not_qualify_as_no_description(tmp_path: Path) -> None:
    captures = [
        _capture(tmp_path, index, category=_trail("A" if index % 2 else "B")) for index in range(50)
    ]
    with pytest.raises(SampleError, match="^missing_capture_without_description$"):
        build_sample(tmp_path, captures, seed=TEST_SEED)


def test_does_not_overwrite_existing_sample_on_insufficient_captures(tmp_path: Path) -> None:
    captures = _universe(tmp_path, 49)
    old = tmp_path / SAMPLE_RELATIVE_PATH
    old.parent.mkdir(parents=True)
    old.write_bytes(b"previous sample\n")
    with pytest.raises(SampleError, match="^insufficient_captures$"):
        freeze_sample(tmp_path, captures, seed=TEST_SEED)
    assert old.read_bytes() == b"previous sample\n"


def test_rejects_duplicate_id_invalid_path_and_corruption(tmp_path: Path) -> None:
    captures = _universe(tmp_path)
    with pytest.raises(SampleError, match="^duplicate_capture_doc_id$"):
        build_sample(tmp_path, [*captures, captures[0]], seed=TEST_SEED)
    wrong_path = replace(captures[0], html_path="data/raw/books/wrong.html")
    with pytest.raises(SampleError, match="^invalid_capture_path$"):
        build_sample(tmp_path, [wrong_path, *captures[1:]], seed=TEST_SEED)
    (tmp_path / captures[0].html_path).write_bytes(b"changed since verification")
    with pytest.raises(SampleError, match="^capture_integrity_error$"):
        build_sample(tmp_path, captures, seed=TEST_SEED)


def test_freeze_preserves_previous_file_if_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captures = _universe(tmp_path)
    path = tmp_path / SAMPLE_RELATIVE_PATH
    path.parent.mkdir(parents=True)
    path.write_bytes(b"previous sample\n")

    def fail_replace(*_args):
        raise OSError("simulated storage failure")

    monkeypatch.setattr(sample.os, "replace", fail_replace)
    with pytest.raises(SampleError, match="^sample_write_error$"):
        freeze_sample(tmp_path, captures, seed=TEST_SEED)
    assert path.read_bytes() == b"previous sample\n"
    assert list(path.parent.iterdir()) == [path]
