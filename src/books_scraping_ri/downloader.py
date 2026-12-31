"""M2: acquire book HTML and maintain the ordered acquisition log."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests
from bs4 import BeautifulSoup

from books_scraping_ri.crawler import (
    CSV_FIELDS as MANIFEST_FIELDS,
)
from books_scraping_ri.crawler import (
    DATE_FORMAT,
    MANIFEST_PATH,
    compute_doc_id,
    normalize_book_url,
    normalize_catalogue_url,
)
from books_scraping_ri.fetcher import BLOCKED_CODES, Attempt, Fetcher, safe_url
from books_scraping_ri.sample import SampleError, SampleRow, freeze_sample
from books_scraping_ri.sample import build_sample as select_sample

LOG_PATH = Path("data/processed/crawl_log.csv")
BOOKS_PATH = Path("data/raw/books")
RUN_STATE_PATH = Path("data/processed/m2_run_state.json")
RESUME_REASONS = (
    "reviewed_policy",
    "local_failure_resolved",
    "interruption_recovered",
    "retry_pending",
)
LOG_FIELDS = (
    "doc_id",
    "source_url",
    "final_url",
    "status",
    "http_status",
    "fetched_at",
    "elapsed_ms",
    "bytes",
    "html_path",
    "sha256",
    "error",
)
CAPTURE_STATUSES = {"ok", "skipped_existing"}
ATTEMPT_STATUSES = {
    "ok",
    "http_error",
    "timeout",
    "connection_error",
    "redirect_rejected",
    "non_html",
    "invalid_html",
    "blocked",
    "write_error",
}
ATTEMPT_ERRORS = {
    "http_error",
    "timeout",
    "connection_error",
    "invalid_redirect",
    "redirect_after_429",
    "redirect_cycle",
    "redirect_limit",
    "robots_disallowed",
    "non_html",
    "invalid_html",
    "blocked",
    "rate_limited",
    "write_error",
}
CLOSING_TAGS = re.compile(rb"</body\s*>.*</html\s*>\s*\Z", re.IGNORECASE | re.DOTALL)
EXPECTED_URLS = 1000


class DownloadInputError(ValueError):
    """An invalid source artifact or local path; the message is a fixed cause."""


@dataclass(frozen=True)
class Capture:
    """A verified local HTML file supported by its current log entry."""

    doc_id: str
    source_url: str
    html_path: str
    sha256: str
    size: int


@dataclass(frozen=True)
class DownloadSummary:
    """Coverage at the end of a run and a breakdown of remaining manifest entries."""

    unique_urls: int
    valid_captures: int
    manifest_difference: int
    pending: int
    coverage: float
    unattempted_pending: int
    attempted_pending: int
    stop_cause: str | None

    @property
    def complete(self) -> bool:
        """Whether every manifest entry has a valid current capture."""
        return self.pending == 0


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _timestamp(now: datetime) -> str:
    return now.astimezone(UTC).strftime(DATE_FORMAT)


def _date_valid(value: str) -> bool:
    try:
        return datetime.strptime(value, DATE_FORMAT).strftime(DATE_FORMAT) == value
    except ValueError:
        return False


def _project_path(root: Path, relative: Path) -> Path:
    path = root / relative
    try:
        # An absolute path replaces root when joined, so containment is checked too.
        if path.resolve() != path or not path.is_relative_to(root):
            raise DownloadInputError("unsafe_local_path")
    except (OSError, RuntimeError):
        raise DownloadInputError("unsafe_local_path") from None
    return path


def validate_book_html(content: bytes) -> bool:
    """Recognize complete product pages without requiring optional description."""
    if not CLOSING_TAGS.search(content):
        return False
    try:
        soup = BeautifulSoup(content.decode("utf-8"), "lxml")
    except UnicodeDecodeError:
        return False
    title = soup.select_one(".product_main h1")
    return bool(
        title
        and title.get_text(strip=True)
        and any(
            th.get_text(strip=True) == "UPC" and th.find_next_sibling("td") is not None
            for th in soup.select("table tr > th")
        )
    )


def _read_rows(path: Path, fields: tuple[str, ...]) -> Iterator[dict[str, str]]:
    content = path.read_bytes()
    if b"\r" in content or not content.endswith(b"\n"):
        raise ValueError("invalid CSV line endings")
    with io.StringIO(content.decode("utf-8"), newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(fields):
            raise ValueError("invalid CSV header")
        for values in reader:
            if len(values) != len(fields):
                raise ValueError("invalid CSV row")
            yield dict(zip(fields, values, strict=True))


def _read_manifest(root: Path) -> dict[str, str]:
    path = _project_path(root, MANIFEST_PATH)
    rows: dict[str, str] = {}
    urls: set[str] = set()
    try:
        for row in _read_rows(path, MANIFEST_FIELDS):
            url, doc_id = row["source_url"], row["doc_id"]
            catalogue_url = row["catalogue_url"]
            if (
                url != normalize_book_url("", url)
                or doc_id != compute_doc_id(url)
                or catalogue_url != normalize_catalogue_url("", catalogue_url)
                or not _date_valid(row["discovered_at"])
                or doc_id in rows
                or url in urls
            ):
                raise ValueError("invalid manifest row")
            rows[doc_id] = url
            urls.add(url)
        if not rows:
            raise ValueError("empty manifest")
    except (OSError, csv.Error, ValueError):
        raise DownloadInputError("invalid_manifest") from None
    return rows


def _capture_path(doc_id: str) -> Path:
    return BOOKS_PATH / f"{doc_id}.html"


def _positive_int(value: str) -> bool:
    return re.fullmatch(r"[0-9]+", value) is not None


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _capture_fields(row: dict[str, str]) -> tuple[str, str, str]:
    return row["bytes"], row["html_path"], row["sha256"]


def _check_log_row(row: dict[str, str], manifest: dict[str, str]) -> None:
    status, code, final, error = (
        row["status"],
        row["http_status"],
        row["final_url"],
        row["error"],
    )
    if (
        manifest.get(row["doc_id"]) != row["source_url"]
        or not _date_valid(row["fetched_at"])
        or (final and safe_url(final) != final)
    ):
        raise ValueError("invalid log row")
    if status in CAPTURE_STATUSES:
        size, path, digest = _capture_fields(row)
        if (
            path != _capture_path(row["doc_id"]).as_posix()
            or not _positive_int(size)
            or int(size) == 0
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or error
        ):
            raise ValueError("invalid capture metadata")
    elif any(_capture_fields(row)) or error not in ATTEMPT_ERRORS:
        raise ValueError("invalid failure metadata")

    if status == "skipped_existing":
        valid = not (final or code or row["elapsed_ms"])
    elif status not in ATTEMPT_STATUSES or not _positive_int(row["elapsed_ms"]):
        valid = False
    elif status in {"timeout", "connection_error"}:
        valid = not (final or code) and error == status
    elif not code:
        valid = status == "redirect_rejected"
    elif not re.fullmatch(r"[1-9][0-9]{2}", code):
        valid = False
    elif status in {"ok", "non_html", "write_error"}:
        valid = code == "200" and bool(final)
    elif status == "http_error":
        valid = int(code) not in {200, *BLOCKED_CODES}
    else:
        valid = True
    if not valid or (error == "rate_limited" and (status != "blocked" or code != "429")):
        raise ValueError("invalid attempt metadata")


@dataclass
class _History:
    rows: list[dict[str, str]]
    latest: dict[str, dict[str, str]]
    latest_ok: dict[str, dict[str, str]]

    def record(self, rows: list[dict[str, str]]) -> None:
        self.rows.extend(rows)
        for row in rows:
            doc_id, status = row["doc_id"], row["status"]
            if status in CAPTURE_STATUSES:
                self.latest[doc_id] = row
            if status == "ok":
                self.latest_ok[doc_id] = row


def _read_log(root: Path, manifest: dict[str, str]) -> _History:
    path = _project_path(root, LOG_PATH)
    history = _History([], {}, {})
    try:
        for row in _read_rows(path, LOG_FIELDS):
            _check_log_row(row, manifest)
            history.record([row])
    except FileNotFoundError:
        pass
    except (OSError, csv.Error, ValueError):
        raise DownloadInputError("invalid_crawl_log") from None
    return history


def _verify(root: Path, doc_id: str, history: _History) -> Capture | None:
    row = history.latest.get(doc_id)
    if row is None:
        return None
    if row["status"] == "skipped_existing":
        backing = history.latest_ok.get(doc_id)
        if backing is None or _capture_fields(backing) != _capture_fields(row):
            return None
    path = _project_path(root, _capture_path(doc_id))
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise DownloadInputError("capture_read_error") from None
    digest = _digest(content)
    if int(row["bytes"]) != len(content) or row["sha256"] != digest:
        return None
    return Capture(doc_id, row["source_url"], row["html_path"], digest, len(content))


def load_current_captures(project_root: Path) -> tuple[Capture, ...]:
    """Read verified current captures without hitting the network or changing disk."""
    root = project_root.resolve()
    manifest = _read_manifest(root)
    history = _read_log(root, manifest)
    return tuple(verified for doc_id in manifest if (verified := _verify(root, doc_id, history)))


def _atomic_write(
    path: Path, content: bytes, validate: Callable[[bytes], bool] | None = None
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary.close()
            if validate is not None and not validate(staged.read_bytes()):
                raise OSError("staged_file_validation_failed")
            for retry in range(6):
                try:
                    os.replace(staged, path)
                    break
                except PermissionError as exc:
                    # Windows readers may briefly deny replacement of the CSV.
                    # Retry only the local rename; never repeat the HTTP request.
                    if getattr(exc, "winerror", None) not in {5, 32, 33} or retry == 5:
                        raise
                    time.sleep(0.05 * (2**retry))
        finally:
            temporary.close()
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass


def _write_log(root: Path, rows: list[dict[str, str]]) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, LOG_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    _atomic_write(_project_path(root, LOG_PATH), output.getvalue().encode("utf-8"))


def _attempt_row(doc_id: str, url: str, attempt: Attempt) -> dict[str, str]:
    row = dict.fromkeys(LOG_FIELDS, "")
    row.update({key: str(value) for key, value in asdict(attempt).items()})
    row.update(doc_id=doc_id, source_url=url)
    return row


def _skipped_row(capture: Capture, now: datetime) -> dict[str, str]:
    row = dict.fromkeys(LOG_FIELDS, "")
    row.update(
        doc_id=capture.doc_id,
        source_url=capture.source_url,
        status="skipped_existing",
        fetched_at=_timestamp(now),
        html_path=capture.html_path,
        sha256=capture.sha256,
    )
    row["bytes"] = str(capture.size)
    return row


def _commit_html(root: Path, doc_id: str, content: bytes, row: dict[str, str]) -> Capture | None:
    relative = _capture_path(doc_id)
    size, digest = len(content), _digest(content)
    try:
        _atomic_write(
            _project_path(root, relative),
            content,
            lambda staged: (
                len(staged) == size and _digest(staged) == digest and validate_book_html(staged)
            ),
        )
    except OSError:
        row.update(status="write_error", error="write_error")
        return None
    row.update(html_path=relative.as_posix(), sha256=digest)
    row["bytes"] = str(size)
    return Capture(doc_id, row["source_url"], relative.as_posix(), digest, size)


def _acquire(
    root: Path,
    manifest: dict[str, str],
    history: _History,
    fetcher: Fetcher,
    refresh: bool,
    now: Callable[[], datetime],
) -> DownloadSummary:
    current = {
        doc_id: capture
        for doc_id in manifest
        if (capture := _verify(root, doc_id, history)) is not None
    }
    attempted: set[str] = set()
    stop = None
    for doc_id, url in manifest.items():
        capture = current.get(doc_id)
        if capture is not None and not refresh:
            rows = [_skipped_row(capture, now())]
        else:
            result = fetcher.fetch(url)
            stop = result.stop_cause
            rows = [_attempt_row(doc_id, url, attempt) for attempt in result.attempts]
            if rows:
                attempted.add(doc_id)
            if result.response is not None:
                capture = _commit_html(root, doc_id, result.response.content, rows[-1])
                if capture is not None:
                    current[doc_id] = capture
                else:
                    stop = "write_error"
        if rows:
            try:
                _write_log(root, history.rows + rows)
            except OSError:
                stop = "crawl_log_write_error"
                # An HTML replaced immediately before a failed log write has no new
                # provenance. Recheck this doc against the still-committed log only.
                verified = _verify(root, doc_id, history)
                if verified is None:
                    current.pop(doc_id, None)
                else:
                    current[doc_id] = verified
            else:
                history.record(rows)
        if stop is not None:
            break
    pending = set(manifest) - current.keys()
    total, valid = len(manifest), len(current)
    return DownloadSummary(
        unique_urls=total,
        valid_captures=valid,
        manifest_difference=total - EXPECTED_URLS,
        pending=len(pending),
        coverage=valid / total,
        unattempted_pending=len(pending - attempted),
        attempted_pending=len(pending & attempted),
        stop_cause=stop,
    )


def _read_run_state(root: Path) -> dict:
    path = _project_path(root, RUN_STATE_PATH)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(state, dict)
            or state.get("state") not in ("in_progress", "complete", "incomplete")
            or (state.get("stop_cause") is not None and not isinstance(state["stop_cause"], str))
            or (state["state"] == "complete" and state.get("stop_cause") is not None)
        ):
            raise ValueError("invalid run state")
        return state
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise DownloadInputError("invalid_run_state") from None


def _save_run_state(root: Path, state: dict) -> None:
    path = _project_path(root, RUN_STATE_PATH)
    try:
        data = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
        _atomic_write(path, data.encode("utf-8"))
    except OSError:
        raise DownloadInputError("run_state_write_error") from None


def _resume_decision(previous: dict, reason: str | None) -> dict:
    if reason is not None and reason not in RESUME_REASONS:
        raise DownloadInputError("invalid_resume_reason")
    state = previous.get("state")
    cause = previous.get("stop_cause")
    if state in ("in_progress", "incomplete"):
        if reason is None:
            raise DownloadInputError("resume_reason_required")
        if (
            cause not in (None, "write_error", "crawl_log_write_error")
            and reason != "reviewed_policy"
        ):
            raise DownloadInputError("policy_review_required")
    return {
        "previous_state": state,
        "previous_stop_cause": cause,
        "resume_reason": reason,
        "resume_decision": "confirmed" if reason else "not_required",
    }


def _in_manifest_url(url: str, allowed: set[str]) -> str:
    normalized = normalize_book_url("", url)
    if normalized not in allowed:
        raise ValueError("Book destination is not in the manifest")
    return normalized


def download_books(
    project_root: Path,
    *,
    refresh: bool = False,
    resume_reason: str | None = None,
    session: requests.Session | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    now: Callable[[], datetime] = _utc_now,
) -> DownloadSummary:
    """Acquire one manifest sequentially according to the shared Fetcher policy."""
    root = project_root.resolve()
    manifest = _read_manifest(root)
    history = _read_log(root, manifest)
    decision = _resume_decision(_read_run_state(root), resume_reason)
    state = {
        "state": "in_progress",
        "stop_cause": None,
        "started_at": _timestamp(now()),
        **decision,
    }
    _save_run_state(root, state)
    allowed = set(manifest.values())
    with requests.Session() if session is None else nullcontext(session) as http:
        if session is None:
            http.trust_env = False
        fetcher = Fetcher(
            http,
            lambda url: _in_manifest_url(url, allowed),
            validate_book_html,
            clock=clock,
            sleep=sleep,
            now=now,
        )
        summary = _acquire(root, manifest, history, fetcher, refresh, now)
        robots_status = fetcher.robots["status"]
    outcome = "complete" if summary.complete and summary.stop_cause is None else "incomplete"
    _save_run_state(
        root,
        {
            **state,
            "state": outcome,
            "stop_cause": summary.stop_cause,
            "finished_at": _timestamp(now()),
            "robots_status": robots_status,
            "summary": asdict(summary),
        },
    )
    return summary


def build_sample(project_root: Path, *, seed: int) -> list[SampleRow]:
    """Compute the M2 sample from the latest verified entries without writing."""
    return select_sample(project_root, load_current_captures(project_root), seed=seed)


def main() -> int:
    parser = argparse.ArgumentParser(description="Acquire book HTML using CP-1.")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="project directory")
    parser.add_argument("--refresh", action="store_true", help="reacquire existing captures")
    parser.add_argument(
        "--resume-reason",
        choices=RESUME_REASONS,
        help="document why an incomplete or suspended run can safely resume",
    )
    # Require explicit acknowledgment for the CLI's only network action.
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--execute", action="store_true", help="confirm this is the coordinated capture"
    )
    actions.add_argument(
        "--freeze-sample",
        type=int,
        metavar="SEED",
        help="write the local sample with the agreed seed",
    )
    args = parser.parse_args()
    if args.freeze_sample is not None:
        if args.refresh or args.resume_reason:
            parser.error("capture options are not valid with --freeze-sample")
        try:
            evidence = freeze_sample(
                args.root, load_current_captures(args.root), seed=args.freeze_sample
            )
        except (DownloadInputError, SampleError) as exc:
            print(json.dumps({"error": str(exc)}))
            return 2
        print(json.dumps(asdict(evidence)))
        return 0
    if not args.execute:
        parser.error("pass --execute only after coordinating the capture")
    try:
        summary = download_books(args.root, refresh=args.refresh, resume_reason=args.resume_reason)
    except DownloadInputError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps({**asdict(summary), "complete": summary.complete}))
    return 0 if summary.complete and summary.stop_cause is None else 1


if __name__ == "__main__":
    raise SystemExit(main())
