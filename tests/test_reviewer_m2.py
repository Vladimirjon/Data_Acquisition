"""Independent offline reviewer tests of the M2 acquisition contract."""

import csv
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
import requests
import responses

from books_scraping_ri import downloader
from books_scraping_ri.crawler import compute_doc_id
from books_scraping_ri.fetcher import CRAWL_ORIGIN, ROBOTS_URL

ALPHA = f"{CRAWL_ORIGIN}/catalogue/alpha_101/index.html"
BETA = f"{CRAWL_ORIGIN}/catalogue/beta_102/index.html"
START = datetime(2026, 12, 21, tzinfo=UTC)


def book(title):
    return (
        f"<!doctype html><html><body><div class='product_main'><h1>{title}</h1></div>"
        f"<table><tr><th>UPC</th><td>00{title}</td></tr></table></body></html>\n"
    ).encode()


def reply(status=200, body=b"", content_type="text/html", **headers):
    return {"status": status, "body": body, "content_type": content_type, "headers": headers}


def write_manifest(root, *urls):
    path = root / "data/processed/urls.csv"
    path.parent.mkdir(parents=True)
    rows = [f"{compute_doc_id(url)},{url},{CRAWL_ORIGIN}/,2026-12-21T00:00:00Z" for url in urls]
    header = "doc_id,source_url,catalogue_url,discovered_at"
    path.write_text("\n".join([header, *rows, ""]), encoding="utf-8", newline="\n")


def run(root, *replies, **options):
    """Serve the replies in order; return the summary and the requested books."""
    tick = [0.0]

    def sleep(seconds):
        tick[0] += seconds

    with responses.RequestsMock(
        registry=responses.registries.OrderedRegistry, assert_all_requests_are_fired=True
    ) as mock:
        if replies:
            mock.get(ROBOTS_URL, status=404)
        for url, answer in replies:
            mock.get(url, **answer)
        with requests.Session() as session:
            session.trust_env = False
            summary = downloader.download_books(
                root,
                session=session,
                clock=lambda: tick[0],
                sleep=sleep,
                now=lambda: START + timedelta(seconds=tick[0]),
                **options,
            )
        requested = [call.request.url for call in mock.calls][1:]
    return summary, requested


def log(root):
    path = root / "data/processed/crawl_log.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def html_path(root, url):
    return root / f"data/raw/books/{compute_doc_id(url)}.html"


def test_valid_response_keeps_exact_bytes_and_provenance(tmp_path):
    write_manifest(tmp_path, ALPHA)
    body = book("Café £ 日本").replace(b"</body>", b"\r\n\t</body>")
    summary, requested = run(tmp_path, (ALPHA, reply(body=body)))
    (row,) = log(tmp_path)
    assert html_path(tmp_path, ALPHA).read_bytes() == body
    assert (row["bytes"], row["sha256"]) == (str(len(body)), hashlib.sha256(body).hexdigest())
    assert row["html_path"] == f"data/raw/books/{row['doc_id']}.html"
    assert (row["status"], row["http_status"], row["final_url"], row["error"]) == (
        "ok",
        "200",
        ALPHA,
        "",
    )
    assert requested == [ALPHA]
    assert summary.complete and summary.coverage == 1


def test_timeout_is_retried_with_backoff_and_every_attempt_is_logged(tmp_path):
    write_manifest(tmp_path, ALPHA)
    late = {"body": requests.exceptions.ReadTimeout("secret-token")}
    summary, requested = run(
        tmp_path, (ALPHA, late), (ALPHA, late), (ALPHA, reply(body=book("Alpha")))
    )
    rows = log(tmp_path)
    assert [row["status"] for row in rows] == ["timeout", "timeout", "ok"]
    assert [row["fetched_at"][-3:-1] for row in rows] == ["01", "03", "07"]
    for row in rows[:2]:
        assert not any(row[key] for key in ("final_url", "http_status", "bytes", "sha256"))
    assert "secret-token" not in json.dumps(rows)
    assert requested == [ALPHA] * 3
    assert summary.complete


def test_404_is_not_retried_and_the_next_book_is_still_acquired(tmp_path):
    write_manifest(tmp_path, ALPHA, BETA)
    summary, requested = run(
        tmp_path, (ALPHA, reply(404, book("Not found"))), (BETA, reply(body=book("Beta")))
    )
    rows = log(tmp_path)
    assert [(row["status"], row["http_status"]) for row in rows] == [
        ("http_error", "404"),
        ("ok", "200"),
    ]
    assert requested == [ALPHA, BETA]
    assert not html_path(tmp_path, ALPHA).exists()
    assert (summary.pending, summary.attempted_pending, summary.coverage) == (1, 1, 0.5)
    assert not summary.complete


def test_429_waits_the_full_retry_after_before_recovering(tmp_path):
    write_manifest(tmp_path, ALPHA)
    limited = reply(429, **{"Retry-After": "9"})
    summary, _ = run(tmp_path, (ALPHA, limited), (ALPHA, reply(body=book("Alpha"))))
    rows = log(tmp_path)
    assert [(row["status"], row["http_status"], row["error"]) for row in rows] == [
        ("blocked", "429", "rate_limited"),
        ("ok", "200", ""),
    ]
    first, second = (datetime.fromisoformat(row["fetched_at"]) for row in rows)
    assert second - first >= timedelta(seconds=9)
    assert summary.complete


def test_second_429_stops_before_requesting_the_next_book(tmp_path):
    write_manifest(tmp_path, ALPHA, BETA)
    limited = reply(429, **{"Retry-After": "2"})
    summary, requested = run(tmp_path, (ALPHA, limited), (ALPHA, limited))
    assert requested == [ALPHA, ALPHA]
    assert summary.stop_cause == "repeated_429"
    assert (summary.attempted_pending, summary.unattempted_pending) == (1, 1)


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        (reply(body=book("Alpha"), content_type="application/json"), "non_html"),
        (reply(body=book("Alpha")[:-20]), "invalid_html"),
        (reply(body=b"<html><body><h1>Maintenance</h1></body></html>"), "invalid_html"),
        (reply(body=b""), "invalid_html"),
        (reply(body=book(" ")), "invalid_html"),
    ],
)
def test_other_content_is_never_stored_as_a_book(tmp_path, answer, status):
    write_manifest(tmp_path, ALPHA)
    summary, _ = run(tmp_path, (ALPHA, answer))
    (row,) = log(tmp_path)
    assert (row["status"], row["http_status"]) == (status, "200")
    assert not any(row[key] for key in ("bytes", "html_path", "sha256"))
    assert not html_path(tmp_path, ALPHA).exists()
    assert summary.valid_captures == 0


def test_resume_requests_only_the_missing_book(tmp_path):
    write_manifest(tmp_path, ALPHA, BETA)
    run(tmp_path, (ALPHA, reply(body=book("Alpha"))), (BETA, reply(503)), *[(BETA, reply(503))] * 2)
    history = log(tmp_path)
    before = html_path(tmp_path, ALPHA).read_bytes()
    summary, requested = run(
        tmp_path, (BETA, reply(body=book("Beta"))), resume_reason="retry_pending"
    )
    rows = log(tmp_path)
    assert requested == [BETA]
    assert rows[: len(history)] == history
    assert [row["status"] for row in rows[len(history) :]] == ["skipped_existing", "ok"]
    assert html_path(tmp_path, ALPHA).read_bytes() == before
    assert summary.complete


def test_completed_run_does_not_touch_the_network(tmp_path):
    write_manifest(tmp_path, ALPHA)
    run(tmp_path, (ALPHA, reply(body=book("Alpha"))))
    summary, requested = run(tmp_path)
    assert requested == []
    assert summary.complete


def test_altered_capture_of_equal_size_is_not_current_and_is_downloaded_again(tmp_path):
    write_manifest(tmp_path, ALPHA)
    body = book("Alpha")
    run(tmp_path, (ALPHA, reply(body=body)))
    html_path(tmp_path, ALPHA).write_bytes(body.replace(b"Alpha", b"Omega"))
    assert downloader.load_current_captures(tmp_path) == ()
    summary, requested = run(tmp_path, (ALPHA, reply(body=body)))
    assert requested == [ALPHA]
    assert html_path(tmp_path, ALPHA).read_bytes() == body
    assert summary.complete


def test_failed_refresh_keeps_the_previous_capture(tmp_path):
    write_manifest(tmp_path, ALPHA)
    run(tmp_path, (ALPHA, reply(body=book("Alpha"))))
    summary, _ = run(tmp_path, (ALPHA, reply(404)), refresh=True)
    (capture,) = downloader.load_current_captures(tmp_path)
    assert html_path(tmp_path, ALPHA).read_bytes() == book("Alpha")
    assert capture.sha256 == hashlib.sha256(book("Alpha")).hexdigest()
    assert summary.coverage == 1


def test_write_failure_keeps_old_html_and_leaves_no_temporary_files(tmp_path, monkeypatch):
    write_manifest(tmp_path, ALPHA)
    run(tmp_path, (ALPHA, reply(body=book("Alpha"))))
    replace = downloader.os.replace

    def fail_html(source, target):
        if str(target).endswith(".html"):
            raise OSError(f"disk full at {tmp_path}")
        replace(source, target)

    monkeypatch.setattr(downloader.os, "replace", fail_html)
    summary, _ = run(tmp_path, (ALPHA, reply(body=book("Changed"))), refresh=True)
    row = log(tmp_path)[-1]
    assert (row["status"], row["http_status"], row["error"]) == (
        "write_error",
        "200",
        "write_error",
    )
    assert not any(row[key] for key in ("bytes", "html_path", "sha256"))
    assert summary.stop_cause == "write_error"
    assert [path.name for path in html_path(tmp_path, ALPHA).parent.iterdir()] == [
        html_path(tmp_path, ALPHA).name
    ]
    assert len(downloader.load_current_captures(tmp_path)) == 1


@pytest.mark.parametrize(
    "answer",
    [
        reply(204),
        reply(403),
        reply(451),
        reply(500, **{"Retry-After": "31"}),
        reply(301),
        reply(302, Location="https://example.org/a?token=secret"),
        reply(302, Location="http://[broken"),
        reply(
            302, Location="https://user:secret@books.toscrape.com/catalogue/alpha_101/index.html"
        ),
        reply(302, Location=ALPHA),
        reply(**{"cf-mitigated": "challenge"}),
        {"body": requests.exceptions.ConnectionError("secret")},
        {"body": requests.exceptions.ChunkedEncodingError("secret")},
    ],
)
def test_every_failure_leaves_a_log_the_module_can_read_again(tmp_path, answer):
    """A failure row rejected by the module's own reader would block every later run."""
    write_manifest(tmp_path, ALPHA)
    run(tmp_path, (ALPHA, answer))
    assert downloader.load_current_captures(tmp_path) == ()
    (row,) = log(tmp_path)
    assert row["error"]
    assert "secret" not in json.dumps(row)
    assert "secret" not in (tmp_path / "data/processed/m2_run_state.json").read_text("utf-8")
