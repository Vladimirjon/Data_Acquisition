"""Build and explicitly freeze the M2 gold-standard sample from local captures."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import platform
import random
import re
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from bs4 import BeautifulSoup, Tag

SAMPLE_SIZE = 50
DIVERSITY_CATEGORY_LIMIT = 25
SAMPLE_RELATIVE_PATH = Path("data/gold_standard/sample_50.csv")
RULE_VERSION = "v1"
SAMPLE_COLUMNS = ("doc_id", "source_url", "annotator")
UNIVERSE_COLUMNS = ("doc_id", "source_url", "sha256")
DOC_ID_PATTERN = re.compile(r"book_[0-9a-f]{12}")


class Capture(Protocol):
    """Structural interface for a latest, verified downloader capture."""

    @property
    def doc_id(self) -> str: ...

    @property
    def source_url(self) -> str: ...

    @property
    def sha256(self) -> str: ...

    @property
    def html_path(self) -> Path | str: ...


@dataclass(frozen=True, slots=True)
class SampleRow:
    doc_id: str
    source_url: str
    annotator: Literal["A", "B"]


@dataclass(frozen=True, slots=True)
class SampleEvidence:
    seed: int
    python_version: str
    rule_version: str
    universe_sha256: str


@dataclass(frozen=True, slots=True)
class _Candidate:
    capture: Capture
    category: str | None
    no_description: bool


class SampleError(ValueError):
    """The sample contract could not be satisfied."""


def _csv_bytes(columns: Sequence[str], rows: Iterable[Sequence[str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _text(tag: Tag) -> str:
    return " ".join(tag.get_text(" ", strip=True).split())


def _category(soup: BeautifulSoup) -> str | None:
    trail = soup.select_one("ul.breadcrumb")
    if trail is None:
        return None
    items = trail.find_all("li", recursive=False)
    if len(items) != 4 or [_text(item).casefold() for item in items[:2]] != ["home", "books"]:
        return None
    link = items[2].find("a", recursive=False)
    if link is None or not _text(items[3]):
        return None
    return _text(link).casefold() or None


def _local_bytes(project_root: Path, capture: Capture) -> bytes:
    if not DOC_ID_PATTERN.fullmatch(capture.doc_id):
        raise SampleError("invalid_capture_doc_id")
    relative_path = Path("data/raw/books") / f"{capture.doc_id}.html"
    expected_path = project_root / relative_path
    given_path = Path(capture.html_path)
    if given_path not in (relative_path, expected_path):
        raise SampleError("invalid_capture_path")
    try:
        if expected_path.resolve() != expected_path:
            raise SampleError("invalid_capture_path")
        content = expected_path.read_bytes()
    except OSError:
        raise SampleError("capture_read_error") from None
    if hashlib.sha256(content).hexdigest() != capture.sha256:
        raise SampleError("capture_integrity_error")
    return content


def _select(
    project_root: Path, captures: Iterable[Capture], *, seed: int
) -> tuple[list[SampleRow], str]:
    if type(seed) is not int:
        raise SampleError("invalid_seed")
    ordered = sorted(captures, key=lambda capture: capture.doc_id)
    if len({capture.doc_id for capture in ordered}) != len(ordered):
        raise SampleError("duplicate_capture_doc_id")
    if len(ordered) < SAMPLE_SIZE:
        raise SampleError("insufficient_captures")
    candidates = []
    for capture in ordered:
        soup = BeautifulSoup(_local_bytes(project_root, capture), "html.parser")
        candidates.append(
            _Candidate(capture, _category(soup), soup.select_one("#product_description") is None)
        )
    if len({c.category for c in candidates if c.category is not None}) < 2:
        raise SampleError("insufficient_known_categories")
    random.Random(seed).shuffle(candidates)
    reserved = next((candidate for candidate in candidates if candidate.no_description), None)
    if reserved is None:
        raise SampleError("missing_capture_without_description")
    selected = [reserved]
    used = {reserved.capture.doc_id}
    represented = {reserved.category} if reserved.category is not None else set()
    for candidate in candidates:
        if len(represented) == DIVERSITY_CATEGORY_LIMIT:
            break
        if candidate.category is not None and candidate.category not in represented:
            selected.append(candidate)
            used.add(candidate.capture.doc_id)
            represented.add(candidate.category)
    for candidate in candidates:
        if len(selected) == SAMPLE_SIZE:
            break
        if candidate.capture.doc_id not in used:
            selected.append(candidate)
            used.add(candidate.capture.doc_id)
    rows = [
        SampleRow(candidate.capture.doc_id, candidate.capture.source_url, "A" if i < 25 else "B")
        for i, candidate in enumerate(selected)
    ]
    rows.sort(key=lambda row: row.doc_id)
    universe_sha256 = hashlib.sha256(
        _csv_bytes(
            UNIVERSE_COLUMNS,
            ((capture.doc_id, capture.source_url, capture.sha256) for capture in ordered),
        )
    ).hexdigest()
    return rows, universe_sha256


def build_sample(project_root: Path, captures: Iterable[Capture], *, seed: int) -> list[SampleRow]:
    """Return the reproducible sample without writing or contacting the network."""
    rows, _ = _select(project_root.resolve(), captures, seed=seed)
    return rows


def freeze_sample(project_root: Path, captures: Iterable[Capture], *, seed: int) -> SampleEvidence:
    """Atomically publish the CSV; the caller must supply the agreed seed."""
    project_root = project_root.resolve()
    rows, universe_sha256 = _select(project_root, captures, seed=seed)
    data = _csv_bytes(SAMPLE_COLUMNS, ((r.doc_id, r.source_url, r.annotator) for r in rows))
    destination = project_root / SAMPLE_RELATIVE_PATH
    temporary: Path | None = None
    try:
        if destination.parent.resolve() != destination.parent:
            raise SampleError("invalid_sample_path")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.", dir=destination.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except OSError:
        raise SampleError("sample_write_error") from None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return SampleEvidence(seed, platform.python_version(), RULE_VERSION, universe_sha256)
