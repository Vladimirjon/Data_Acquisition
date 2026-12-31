"""Offline checks for the M2 downloader's own implementation."""

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import requests
import responses

from books_scraping_ri import downloader
from books_scraping_ri.crawler import (
    CSV_FIELDS,
    MANIFEST_PATH,
    compute_doc_id,
)
from books_scraping_ri.downloader import (
    LOG_PATH,
    DownloadInputError,
    download_books,
    load_current_captures,
)
from books_scraping_ri.fetcher import CRAWL_ORIGIN, ROBOTS_URL

GOOD = b"""<!doctype html><html><body>
<div class="product_main"><h1>Fixture book</h1></div>
<table><tr><th>UPC</th><td>123</td></tr></table>
</body></html>
"""
NEW = GOOD.replace(b"Fixture book", b"Updated book")
DATE = "2026-12-21T01:00:00Z"


@dataclass
class SimulatedTime:
    seconds: float = 0

    def monotonic(self) -> float:
        return self.seconds

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds

    def now(self) -> datetime:
        return datetime(2026, 12, 21, 1, tzinfo=UTC) + timedelta(seconds=self.seconds)


def _url(number: int) -> str:
    return f"{CRAWL_ORIGIN}/catalogue/fixture_{number}/index.html"


def _manifest(root: Path, urls: list[str]) -> None:
    file = root / MANIFEST_PATH
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(CSV_FIELDS)
        writer.writerows((compute_doc_id(url), url, f"{CRAWL_ORIGIN}/", DATE) for url in urls)


def _capture(root: Path, url: str) -> Path:
    return root / "data/raw/books" / f"{compute_doc_id(url)}.html"


def _log(root: Path) -> list[dict[str, str]]:
    with (root / LOG_PATH).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _run(
    root: Path,
    *,
    refresh: bool = False,
    clock: SimulatedTime | None = None,
    resume_reason: str | None = None,
):
    clock = clock or SimulatedTime()
    return download_books(
        root,
        refresh=refresh,
        resume_reason=resume_reason,
        clock=clock.monotonic,
        sleep=clock.sleep,
        now=clock.now,
    )


def _get(mock: responses.RequestsMock, url: str, *, body=GOOD, status=200, headers=None) -> None:
    mock.get(
        url, body=body, status=status, headers={"Content-Type": "text/html", **(headers or {})}
    )


def _robots(mock: responses.RequestsMock) -> None:
    mock.get(ROBOTS_URL, status=404)


def _initial(root: Path, url: str) -> None:
    _manifest(root, [url])
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url)
        assert _run(root).complete


@pytest.mark.parametrize("kind", ["empty", "duplicate", "outside", "bad-id"])
def test_rejects_invalid_manifest_before_network(tmp_path, kind):
    url = _url(1)
    if kind == "bad-id":
        _manifest(tmp_path, [url])
        file = tmp_path / MANIFEST_PATH
        file.write_bytes(file.read_bytes().replace(compute_doc_id(url).encode(), b"invalid"))
    else:
        urls = {
            "empty": [],
            "duplicate": [url, url],
            "outside": ["https://example.invalid/catalogue/fixture_1/index.html"],
        }
        _manifest(tmp_path, urls[kind])
    with responses.RequestsMock() as mock:
        with pytest.raises(DownloadInputError, match="invalid_manifest"):
            _run(tmp_path)
        assert not mock.calls
    assert not (tmp_path / LOG_PATH).exists()


def test_valid_page_without_description_is_stored_exactly(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    assert _capture(tmp_path, url).read_bytes() == GOOD
    assert b"\r" not in (tmp_path / LOG_PATH).read_bytes()
    assert tuple(_log(tmp_path)[0]) == downloader.LOG_FIELDS
    assert _log(tmp_path)[0]["status"] == "ok"
    (capture,) = load_current_captures(tmp_path)
    assert capture.size == len(GOOD)
    assert capture.sha256 == _log(tmp_path)[0]["sha256"]


def test_truncated_page_and_non_html_are_logged_not_written(tmp_path):
    urls = [_url(1), _url(2)]
    _manifest(tmp_path, urls)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, urls[0], body=GOOD.replace(b"</body></html>", b""))
        _get(mock, urls[1], headers={"Content-Type": "application/json"})
        summary = _run(tmp_path)
    assert not summary.complete
    assert summary.attempted_pending == 2
    assert summary.unattempted_pending == 0
    assert [row["status"] for row in _log(tmp_path)] == ["invalid_html", "non_html"]
    assert not any(_capture(tmp_path, url).exists() for url in urls)


def test_single_ok_allows_skip_and_later_404_keeps_verified_capture(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    with responses.RequestsMock() as mock:
        assert _run(tmp_path).complete
        assert not mock.calls
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=b"404", status=404)
        assert _run(tmp_path, refresh=True).complete
    rows = _log(tmp_path)
    assert [row["status"] for row in rows] == ["ok", "skipped_existing", "http_error"]
    assert not rows[1]["final_url"] and not rows[1]["elapsed_ms"] and not rows[1]["http_status"]
    assert not rows[2]["sha256"] and not rows[2]["html_path"] and not rows[2]["bytes"]
    assert _capture(tmp_path, url).read_bytes() == GOOD


def test_log_rejects_http_error_with_a_blocked_code(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, status=404)
        _run(tmp_path, refresh=True)
    rows = _log(tmp_path)
    assert rows[-1]["status"] == "http_error"
    rows[-1]["http_status"] = "429"
    downloader._write_log(tmp_path.resolve(), rows)
    with pytest.raises(DownloadInputError, match="invalid_crawl_log"):
        load_current_captures(tmp_path)


def test_interrupted_or_damaged_capture_is_redownloaded_and_never_backtracks(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=NEW)
        assert _run(tmp_path, refresh=True).complete
    # Matches an older OK but not the latest candidate: no historical fallback.
    _capture(tmp_path, url).write_bytes(GOOD)
    assert not load_current_captures(tmp_path)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=NEW)
        assert _run(tmp_path).complete
    assert _capture(tmp_path, url).read_bytes() == NEW
    assert [row["status"] for row in _log(tmp_path)] == ["ok", "ok", "ok"]


def test_corrupt_log_aborts_without_network_or_overwrite(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    file = tmp_path / LOG_PATH
    corrupt = file.read_bytes() + b"broken,row\n"
    file.write_bytes(corrupt)
    with responses.RequestsMock() as mock:
        with pytest.raises(DownloadInputError, match="invalid_crawl_log"):
            _run(tmp_path)
        assert not mock.calls
    assert file.read_bytes() == corrupt


def test_timeout_and_retry_after_are_logged_with_policy_clock(tmp_path):
    url = _url(1)
    _manifest(tmp_path, [url])
    clock = SimulatedTime()
    with responses.RequestsMock() as mock:
        _robots(mock)
        mock.get(url, body=requests.Timeout("not safe for the log"))
        _get(mock, url, body=b"slow down", status=429, headers={"Retry-After": "7"})
        _get(mock, url)
        assert _run(tmp_path, clock=clock).complete
    rows = _log(tmp_path)
    assert [r["status"] for r in rows] == ["timeout", "blocked", "ok"]
    assert rows[1]["error"] == "rate_limited"
    assert rows[1]["fetched_at"] == "2026-12-21T01:00:03Z"
    assert rows[2]["fetched_at"] == "2026-12-21T01:00:10Z"
    assert "not safe" not in (tmp_path / LOG_PATH).read_text(encoding="utf-8")


def test_retry_after_over_limit_stops_without_requesting_remaining_fiches(tmp_path):
    urls = [_url(1), _url(2)]
    _manifest(tmp_path, urls)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, urls[0], body=b"slow down", status=429, headers={"Retry-After": "31"})
        summary = _run(tmp_path)
        assert len(mock.calls) == 2
    assert summary.stop_cause == "retry_delay_exceeded"
    assert (summary.attempted_pending, summary.unattempted_pending) == (1, 1)
    assert [row["status"] for row in _log(tmp_path)] == ["blocked"]


def test_blocking_robots_stops_without_a_synthetic_book_row(tmp_path):
    url = _url(1)
    _manifest(tmp_path, [url])
    with responses.RequestsMock() as mock:
        mock.get(
            ROBOTS_URL, body="User-agent: *\nDisallow: /catalogue/\n", content_type="text/plain"
        )
        summary = _run(tmp_path)
        assert len(mock.calls) == 1
    assert summary.stop_cause == "robots_disallowed"
    assert summary.unattempted_pending == 1
    assert not (tmp_path / LOG_PATH).exists()


def test_sanitized_rejected_redirect_stays_in_one_attempt(tmp_path):
    url = _url(1)
    _manifest(tmp_path, [url])
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(
            mock,
            url,
            status=302,
            headers={
                "Location": "https://user:secret@example.invalid/else?password=secret#secret",
            },
        )
        assert not _run(tmp_path).complete
        assert len(mock.calls) == 2
    (row,) = _log(tmp_path)
    assert row["status"] == "redirect_rejected"
    assert row["final_url"] == "https://example.invalid/else"
    assert "secret" not in (tmp_path / LOG_PATH).read_text(encoding="utf-8")


def test_html_replace_failure_keeps_old_bytes_and_logs_write_error(tmp_path, monkeypatch):
    url = _url(1)
    _initial(tmp_path, url)
    destination = _capture(tmp_path, url)
    original = downloader.os.replace

    def replace(source, target):
        if target == destination:
            raise OSError("simulated HTML replace failure")
        return original(source, target)

    monkeypatch.setattr(downloader.os, "replace", replace)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=NEW)
        summary = _run(tmp_path, refresh=True)
        assert summary.complete and summary.stop_cause == "write_error"
    assert destination.read_bytes() == GOOD
    row = _log(tmp_path)[-1]
    assert row["status"] == row["error"] == "write_error"
    assert not row["html_path"] and not row["bytes"] and not row["sha256"]
    assert list(destination.parent.iterdir()) == [destination]


def test_log_replace_failure_invalidates_unrecorded_new_bytes(tmp_path, monkeypatch):
    url = _url(1)
    _initial(tmp_path, url)
    logfile = tmp_path / LOG_PATH
    previous = logfile.read_bytes()
    original = downloader.os.replace

    def replace(source, target):
        if target == logfile:
            raise OSError("simulated log replace failure")
        return original(source, target)

    monkeypatch.setattr(downloader.os, "replace", replace)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=NEW)
        summary = _run(tmp_path, refresh=True)
    assert summary.stop_cause == "crawl_log_write_error"
    assert summary.valid_captures == 0
    assert logfile.read_bytes() == previous
    assert _capture(tmp_path, url).read_bytes() == NEW
    assert not load_current_captures(tmp_path)


def test_cli_requires_an_explicit_coordinated_capture(tmp_path, monkeypatch, capsys):
    def forbid(*args, **kwargs):
        pytest.fail("CLI attempted network without an explicit flag")

    monkeypatch.setattr(downloader, "download_books", forbid)
    monkeypatch.setattr("sys.argv", ["downloader", "--root", str(tmp_path)])
    with pytest.raises(SystemExit) as err:
        downloader.main()
    assert err.value.code == 2
    assert "--execute" in capsys.readouterr().err


def test_orphan_skip_cannot_create_provenance(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    with responses.RequestsMock():
        assert _run(tmp_path).complete
    file = tmp_path / LOG_PATH
    lines = file.read_bytes().splitlines(keepends=True)
    file.write_bytes(lines[0] + lines[-1])
    assert not load_current_captures(tmp_path)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, body=NEW)
        assert _run(tmp_path).complete
    assert [row["status"] for row in _log(tmp_path)] == ["skipped_existing", "ok"]


def test_allowed_redirect_in_manifest_does_not_make_an_extra_row(tmp_path):
    urls = [_url(1), _url(2)]
    _manifest(tmp_path, urls)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, urls[0], status=302, headers={"Location": urls[1]})
        _get(mock, urls[1])
        _get(mock, urls[1])
        assert _run(tmp_path).complete
        assert len(mock.calls) == 4
    rows = _log(tmp_path)
    assert len(rows) == 2 and rows[0]["final_url"] == urls[1]
    assert rows[0]["source_url"] == urls[0]


def test_same_origin_redirect_outside_manifest_is_not_followed(tmp_path):
    url = _url(1)
    _manifest(tmp_path, [url])
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, status=302, headers={"Location": _url(2)})
        assert not _run(tmp_path).complete
        assert len(mock.calls) == 2
    assert _log(tmp_path)[0]["status"] == "redirect_rejected"


def test_local_write_failure_stops_and_does_not_attempt_next_fiche(tmp_path, monkeypatch):
    urls = [_url(1), _url(2)]
    _manifest(tmp_path, urls)
    destination = _capture(tmp_path, urls[0])
    original = downloader.os.replace

    def replace(source, target):
        if target == destination:
            raise OSError("simulated first capture failure")
        return original(source, target)

    monkeypatch.setattr(downloader.os, "replace", replace)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, urls[0])
        summary = _run(tmp_path)
        assert len(mock.calls) == 2
    assert summary.stop_cause == "write_error"
    assert (summary.attempted_pending, summary.unattempted_pending) == (1, 1)
    assert [row["status"] for row in _log(tmp_path)] == ["write_error"]


def test_resume_of_policy_stop_requires_review_and_preserves_the_decision(tmp_path):
    url = _url(1)
    _initial(tmp_path, url)
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, status=429, body=b"slow down", headers={"Retry-After": "31"})
        summary = _run(tmp_path, refresh=True)
    assert summary.complete and summary.stop_cause == "retry_delay_exceeded"
    assert _capture(tmp_path, url).read_bytes() == GOOD
    with responses.RequestsMock() as mock:
        with pytest.raises(DownloadInputError, match="resume_reason_required"):
            _run(tmp_path)
        with pytest.raises(DownloadInputError, match="policy_review_required"):
            _run(tmp_path, resume_reason="retry_pending")
        assert _run(tmp_path, resume_reason="reviewed_policy").complete
        assert not mock.calls
    state = json.loads((tmp_path / downloader.RUN_STATE_PATH).read_text(encoding="utf-8"))
    assert state["resume_decision"] == "confirmed"
    assert state["resume_reason"] == "reviewed_policy"
    assert state["previous_stop_cause"] == "retry_delay_exceeded"


def test_complete_run_state_with_stop_cause_is_rejected_before_network(tmp_path):
    _initial(tmp_path, _url(1))
    path = tmp_path / downloader.RUN_STATE_PATH
    state = json.loads(path.read_text(encoding="utf-8"))
    assert (state["state"], state["stop_cause"]) == ("complete", None)
    path.write_text(json.dumps({**state, "stop_cause": "blocked"}), encoding="utf-8")
    with responses.RequestsMock() as mock:
        with pytest.raises(DownloadInputError, match="invalid_run_state"):
            _run(tmp_path)
        assert not mock.calls


@pytest.mark.parametrize("winerror", [5, 32, 33])
def test_atomic_write_retries_a_temporary_windows_lock(tmp_path, monkeypatch, winerror):
    path = tmp_path / "output.csv"
    path.write_bytes(b"previous")
    replace = downloader.os.replace
    calls = []
    waits = []

    def intermittent(src, dst):
        calls.append(dst)
        assert path.read_bytes() == b"previous"
        if len(calls) < 3:
            error = PermissionError(13, "sharing conflict")
            error.winerror = winerror
            raise error
        replace(src, dst)

    monkeypatch.setattr(downloader.os, "replace", intermittent)
    monkeypatch.setattr(downloader.time, "sleep", waits.append)
    downloader._atomic_write(path, b"updated")
    assert path.read_bytes() == b"updated"
    assert len(calls) == 3 and waits == [0.05, 0.1]


@pytest.mark.parametrize("status", [600, 799, 999])
def test_unexpected_three_digit_http_status_keeps_log_readable(tmp_path, status):
    url = _url(1)
    _manifest(tmp_path, [url])
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url, status=status)
        assert not _run(tmp_path).complete
    row = _log(tmp_path)[0]
    assert (row["status"], row["http_status"], row["error"]) == (
        "http_error",
        str(status),
        "http_error",
    )
    assert load_current_captures(tmp_path) == ()
    with responses.RequestsMock() as mock:
        _robots(mock)
        _get(mock, url)
        assert _run(tmp_path, resume_reason="retry_pending").complete
    assert _log(tmp_path)[0] == row


def test_project_path_rejects_locations_outside_the_project(tmp_path):
    root = tmp_path.resolve() / "project"
    outside = root.parent / "outside.html"
    for path in (outside, Path("../outside.html")):
        with pytest.raises(DownloadInputError, match="unsafe_local_path"):
            downloader._project_path(root, path)
    assert downloader._project_path(root, LOG_PATH) == root / LOG_PATH
