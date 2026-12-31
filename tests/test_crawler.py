import csv
import hashlib
import io
import json
import sys

import pytest
import requests
import responses

from books_scraping_ri import crawler, fetcher
from test_fetcher import FakeClock

HOME = crawler.HOME_URL
PAGE2 = HOME + "catalogue/page-2.html"
PAGE3 = HOME + "catalogue/page-3.html"
BOOK1 = "first_1/index.html"
BOOK2 = "second_2/index.html"
MARKER = "mock-sensitive-value"
ABSENT = object()


def html(*links, next_href=ABSENT, total=None):
    cards = []
    for link in links:
        attribute = f' href="{link}"' if link is not None else ""
        cards.append(f'<article class="product_pod"><a title="libro"{attribute}></a></article>')
    next_tag = ""
    if next_href is not ABSENT:
        anchor = f'<a href="{next_href}">next</a>' if next_href is not None else ""
        next_tag = f'<li class="next">{anchor}</li>'
    announcement = f'<form class="form-horizontal"><strong>{total}</strong> results</form>'
    return f"<html><body>{announcement}{''.join(cards)}{next_tag}</body></html>\r\n".encode()


def register(mock, url, content):
    mock.get(url, body=content, content_type="text/html")


@pytest.fixture
def run(tmp_path):
    def execute(*, reason=None):
        with requests.Session() as session:
            clock = FakeClock()
            client = fetcher.Fetcher(
                session,
                lambda url: crawler.normalize_catalogue_url("", url),
                lambda content: crawler._catalogue_html(content) is not None,
                clock=clock.clock,
                sleep=clock.sleep,
                now=clock.now,
            )
            return crawler.crawl(tmp_path, client, reason)

    return execute


def read_report(root):
    return json.loads((root / crawler.REPORT_PATH).read_text(encoding="utf-8"))


def put_previous_manifest(root):
    manifest = root / crawler.MANIFEST_PATH
    manifest.parent.mkdir(parents=True)
    manifest.write_bytes(b"previous-manifest\n")
    return manifest


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("http://BOOKS.TOSCRAPE.COM:80/?gclid=1#top", HOME),
        ("catalogue/page-2.html?utm_test=", PAGE2),
        ("ftp://books.toscrape.com/", "Invalid scheme"),
        ("https://books.toscrape.com:80/", "Invalid host or port"),
        ("https://user@books.toscrape.com/", "Credentials are not allowed"),
        ("https://books.toscrape.com:invalid/", "Malformed URL or port"),
        ("/?search=", "Unexpected query parameter"),
        ("/catalogue/category/page-2.html", "Invalid catalogue path"),
        ("/index.html", "Invalid catalogue path"),
    ],
)
def test_catalogue_normalization(href, expected):
    if expected.startswith("https:"):
        assert crawler.normalize_catalogue_url(HOME, href) == expected
    else:
        with pytest.raises(ValueError, match=expected):
            crawler.normalize_catalogue_url(HOME, href)


def test_discovery_preserves_bytes_order_and_first_occurrence(run, tmp_path, capsys):
    first = html(
        f"catalogue/{BOOK1}",
        f"https://user:{MARKER}@example.com/catalogue/foreign_9/index.html?key={MARKER}",
        None,
        next_href="catalogue/page-2.html",
        total=3,
    )
    second = html(BOOK1, BOOK2, next_href="page-3.html")
    third = html(BOOK2)
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        for url, body in zip((HOME, PAGE2, PAGE3), (first, second, third), strict=True):
            register(mock, url, body)
        assert run() == 0
        assert [call.request.url for call in mock.calls] == [fetcher.ROBOTS_URL, HOME, PAGE2, PAGE3]
    report = read_report(tmp_path)
    assert report["status"] == "complete"
    assert report["robots"]["status"] == "not_found"
    assert [attempt for attempt in report["attempts"] if attempt["url"] == fetcher.ROBOTS_URL] == [
        {"url": fetcher.ROBOTS_URL, **report["robots"]["attempt"]}
    ]
    assert (report["announced_total"], report["difference"]) == (3, -1)
    assert report["counts"] == {
        "pages_visited": 3,
        "pages_downloaded": 3,
        "pages_reused": 0,
        "unique_urls": 2,
        "duplicates_discarded": 2,
        "rejected_links": 2,
        "errors": 0,
    }
    assert report["rejections"] == [
        {"catalogue_url": HOME, "position": 2, "cause": "Invalid host or port"},
        {"catalogue_url": HOME, "position": 3, "cause": "Missing href"},
    ]
    for page, name, body in zip(
        report["pages"],
        ("index.html", "page-2.html", "page-3.html"),
        (first, second, third),
        strict=True,
    ):
        assert page["html_path"] == f"data/raw/catalogue/{name}"
        assert (tmp_path / page["html_path"]).read_bytes() == body
        assert page["sha256"] == hashlib.sha256(body).hexdigest()
        assert page["bytes"] == len(body)
    manifest = (tmp_path / crawler.MANIFEST_PATH).read_bytes()
    assert manifest.startswith(b"doc_id,source_url,catalogue_url,discovered_at\n")
    assert b"\r" not in manifest
    rows = list(csv.DictReader(io.StringIO(manifest.decode())))
    for row, book, page in zip(rows, (BOOK1, BOOK2), report["pages"][:2], strict=True):
        expected = HOME + "catalogue/" + book
        assert row == dict(
            doc_id=crawler.compute_doc_id(expected),
            source_url=expected,
            catalogue_url=page["final_url"],
            discovered_at=page["fetched_at"],
        )
    output = capsys.readouterr().out
    assert "Justifica la diferencia de -1 fichas" in output
    assert MARKER not in output
    report_bytes = (tmp_path / crawler.REPORT_PATH).read_bytes()
    assert MARKER.encode() not in report_bytes and b"\r" not in report_bytes
    assert str(tmp_path) not in output


@pytest.mark.parametrize(
    ("next_href", "state"),
    [
        ("/", "pagination_cycle"),
        (f"https://example.com/?key={MARKER}", "invalid_next"),
        (None, "missing_next_href"),
        ("", "missing_next_href"),
        ("catalogue/page-2.html", "http_error"),
    ],
)
def test_incomplete_catalogue_preserves_manifest(run, tmp_path, capsys, next_href, state):
    manifest = put_previous_manifest(tmp_path)
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}", next_href=next_href))
        if state == "http_error":
            mock.get(PAGE2, status=404)
        assert run() == 1
        assert len(mock.calls) == (3 if state == "http_error" else 2)
    assert manifest.read_bytes() == b"previous-manifest\n"
    report = read_report(tmp_path)
    assert report["status"] == "incomplete"
    assert report["stop_cause"] == state
    assert report["counts"]["pages_visited"] == (1 if state == "http_error" else 0)
    if state == "http_error":
        assert report["attempts"][-1]["http_status"] == 404
    assert MARKER not in (tmp_path / crawler.REPORT_PATH).read_text(encoding="utf-8")
    assert MARKER not in capsys.readouterr().out


@pytest.mark.parametrize(
    "body",
    [b"", b'<html><article class="product_pod"><a title="x"></a>', b"<html></html>", b"\xff"],
)
def test_invalid_page_not_saved(run, tmp_path, body):
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, body)
        assert run() == 1
    assert read_report(tmp_path)["stop_cause"] == "invalid_html"
    assert not (tmp_path / crawler.RAW_DIR).exists()
    assert not (tmp_path / crawler.MANIFEST_PATH).exists()


def test_internal_redirect_uses_final_url_for_links_and_visit_tracking(run, tmp_path):
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        mock.get(HOME, status=302, headers={"Location": PAGE2})
        register(mock, PAGE2, html(BOOK1, next_href="page-2.html"))
        assert run() == 1
        assert len(mock.calls) == 3
    report = read_report(tmp_path)
    assert report["stop_cause"] == "pagination_cycle"
    assert report["counts"]["unique_urls"] == 0
    assert report["pages"] == []
    assert not (tmp_path / crawler.RAW_DIR / "page-2.html").exists()


@pytest.mark.parametrize(
    ("next_href", "cause"),
    [
        (None, "missing_next_href"),
        ("https://example.com/", "invalid_next"),
        ("/", "pagination_cycle"),
    ],
)
@pytest.mark.parametrize("cached", [False, True])
def test_resume_after_bad_pagination(run, tmp_path, next_href, cause, cached):
    broken = html(BOOK2, next_href=next_href)
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}", next_href=PAGE2))
        register(mock, PAGE2, html(BOOK2) if cached else broken)
        assert run() == (0 if cached else 1)
    capture = tmp_path / crawler.RAW_DIR / "page-2.html"
    if cached:
        report = read_report(tmp_path)
        report["pages"][1].update(bytes=len(broken), sha256=hashlib.sha256(broken).hexdigest())
        crawler._save_report(tmp_path, report)
        capture.write_bytes(broken)
        with responses.RequestsMock() as mock:
            assert run() == 1
            assert not mock.calls
    else:
        assert not capture.exists()
    report = read_report(tmp_path)
    assert report["errors"][-1] == {"url": PAGE2, "cause": cause}
    assert [page["url"] for page in report["pages"]] == [HOME]
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, PAGE2, html(BOOK2))
        assert run(reason="Paginación corregida") == 0
        assert [call.request.url for call in mock.calls] == [fetcher.ROBOTS_URL, PAGE2]
    assert read_report(tmp_path)["status"] == "complete"


def test_redirect_capture_replaces_previous_owner(run, tmp_path):
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}", next_href=PAGE2))
        register(mock, PAGE2, html(BOOK2))
        assert run() == 0
    (tmp_path / crawler.RAW_DIR / "index.html").unlink()
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        mock.get(HOME, status=302, headers={"Location": PAGE2})
        register(mock, PAGE2, html(BOOK2, next_href=PAGE3))
        mock.get(PAGE3, status=404)
        assert run() == 1
    assert [(page["url"], page["final_url"]) for page in read_report(tmp_path)["pages"]] == [
        (HOME, PAGE2)
    ]


def test_report_rejects_duplicate_capture_paths(run, tmp_path):
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        mock.get(HOME, status=302, headers={"Location": PAGE2})
        register(mock, PAGE2, html(BOOK2))
        assert run() == 0
    report = read_report(tmp_path)
    report["pages"].append({**report["pages"][0], "url": PAGE2})
    crawler._save_report(tmp_path, report)
    with responses.RequestsMock() as mock:
        assert run() == 2
        assert not mock.calls
    assert read_report(tmp_path) == report


@pytest.mark.parametrize(
    "change",
    [
        lambda a: a.pop("fetched_at"),
        lambda a: a.update(fetched_at="2026-12-19"),
        lambda a: a.update(status="unknown"),
        lambda a: a.update(elapsed_ms="5"),
        lambda a: a.update(http_status="200"),
        lambda a: a.update(extra=""),
        lambda a: a.update(http_status=404),
        lambda a: a.update(error="http_error"),
        lambda a: a.update(final_url=""),
        lambda a: a.update(status="http_error", error="http_error"),
        lambda a: a.update(status="timeout", error="timeout"),
        lambda a: a.update(status="non_html", error="non_html", http_status=404),
        lambda a: a.update(status="blocked", error="", http_status=403),
        lambda a: a.update(status="http_error", error="http_error", http_status=99),
        lambda a: a.update(status="http_error", error="http_error", http_status=1000),
        lambda a: a.update(status="blocked", error="rate_limited", http_status=403),
        lambda a: a.update(status="http_error", error="rate_limited", http_status=429),
        lambda a: a.update(status="http_error", error="http_error", http_status=429),
    ],
)
def test_report_rejects_invalid_attempt_history(run, tmp_path, change):
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}"))
        assert run() == 0
    report = read_report(tmp_path)
    change(report["attempts"][-1])
    crawler._save_report(tmp_path, report)
    with responses.RequestsMock() as mock:
        assert run() == 2
        assert not mock.calls
    assert read_report(tmp_path) == report


def test_no_valid_books_preserves_manifest(run, tmp_path):
    manifest = put_previous_manifest(tmp_path)
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(None, "/"))
        assert run() == 1
    assert manifest.read_bytes() == b"previous-manifest\n"
    report = read_report(tmp_path)
    assert report["status"] == "incomplete"
    assert report["stop_cause"] == "no_books_found"
    assert report["errors"][-1] == {"url": HOME, "cause": "no_books_found"}


def test_resume_and_second_run_without_network(run, tmp_path):
    first = html(f"catalogue/{BOOK1}", next_href="catalogue/page-2.html")

    def unavailable(_request):
        checkpoint = read_report(tmp_path)
        assert checkpoint["status"] == "incomplete"
        assert [page["url"] for page in checkpoint["pages"]] == [HOME]
        assert not (tmp_path / crawler.MANIFEST_PATH).exists()
        return 404, {}, ""

    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, first)
        mock.add_callback(responses.GET, PAGE2, callback=unavailable)
        assert run() == 1
    pending = (tmp_path / crawler.REPORT_PATH).read_bytes()
    with responses.RequestsMock() as mock:
        assert run(reason="  ") == 2
        assert not mock.calls
    assert (tmp_path / crawler.REPORT_PATH).read_bytes() == pending
    assert not (tmp_path / crawler.MANIFEST_PATH).exists()
    original_page = read_report(tmp_path)["pages"][0]
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, PAGE2, html(BOOK2))
        assert run(reason="Se revisó la respuesta previa.") == 0
        assert [call.request.url for call in mock.calls] == [fetcher.ROBOTS_URL, PAGE2]
    report = read_report(tmp_path)
    assert report["resume_reason"] == "Se revisó la respuesta previa."
    assert report["pages"][0] == original_page
    assert report["counts"]["pages_reused"] == 1
    assert any(item["url"] == PAGE2 and item["http_status"] == 404 for item in report["attempts"])
    manifest = (tmp_path / crawler.MANIFEST_PATH).read_bytes()
    with responses.RequestsMock() as mock:
        assert run() == 0
        assert not mock.calls
    rebuilt = read_report(tmp_path)
    assert rebuilt["counts"]["pages_reused"] == 2
    assert rebuilt["robots"] == {"status": "not_checked"}
    assert rebuilt["resume_reason"] == report["resume_reason"]
    assert rebuilt["pages"] == report["pages"]
    assert (tmp_path / crawler.MANIFEST_PATH).read_bytes() == manifest


def test_altered_capture_is_downloaded_again_even_with_same_size(run, tmp_path):
    original = html(f"catalogue/{BOOK1}")
    for altered in (False, True):
        with responses.RequestsMock() as mock:
            mock.get(fetcher.ROBOTS_URL, status=404)
            register(mock, HOME, original)
            assert run() == 0
        capture = tmp_path / crawler.RAW_DIR / "index.html"
        assert capture.read_bytes() == original
        if not altered:
            capture.write_bytes(original.replace(b"first", b"third"))
    assert read_report(tmp_path)["counts"]["pages_downloaded"] == 1


@pytest.mark.parametrize("bad_path", [False, True])
def test_bad_previous_report_is_preserved(run, tmp_path, capsys, bad_path):
    report_path = tmp_path / crawler.REPORT_PATH
    report_path.parent.mkdir(parents=True)
    previous = {
        "status": "complete",
        "attempts": [],
        "pages": [
            {"url": HOME, "final_url": HOME, "html_path": f"../../../{MARKER}.html"},
        ],
    }
    content = json.dumps(previous).encode() if bad_path else b'{ "status": '
    report_path.write_bytes(content)
    with responses.RequestsMock() as mock:
        assert run() == 2
        assert not mock.calls
    assert report_path.read_bytes() == content
    assert "No se pudo usar crawl_report.json" in capsys.readouterr().out


def test_doc_id_collision(run, tmp_path, monkeypatch):
    monkeypatch.setattr(crawler, "compute_doc_id", lambda _: "book_collision")
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}", f"catalogue/{BOOK2}"))
        assert run() == 1
    assert read_report(tmp_path)["stop_cause"] == "doc_id_collision"
    assert not (tmp_path / crawler.MANIFEST_PATH).exists()


@pytest.mark.parametrize("target", [crawler.RAW_DIR / "index.html", crawler.MANIFEST_PATH])
def test_atomic_write_failure(run, tmp_path, monkeypatch, capsys, target):
    manifest = put_previous_manifest(tmp_path)
    replace = crawler.os.replace

    def fail_one_replace(source, destination):
        if destination == tmp_path / target:
            raise OSError(f"{MARKER}: {tmp_path}")
        replace(source, destination)

    monkeypatch.setattr(crawler.os, "replace", fail_one_replace)
    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}"))
        assert run() == 1
        assert len(mock.calls) == 2
    assert manifest.read_bytes() == b"previous-manifest\n"
    report = read_report(tmp_path)
    assert report["status"] == "incomplete"
    assert report["stop_cause"] == "write_error"
    assert {p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file()} <= {
        crawler.REPORT_PATH,
        crawler.RAW_DIR / "index.html",
        crawler.MANIFEST_PATH,
    }
    assert MARKER not in str(report)
    assert str(tmp_path) not in capsys.readouterr().out


def test_cli_argument_errors_do_not_echo_values(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["crawler", f"--{MARKER}"])
    with pytest.raises(SystemExit) as exit_info:
        crawler.main()
    assert exit_info.value.code == 2
    assert MARKER not in capsys.readouterr().err


def test_main_disables_trust_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["crawler"])
    session = requests.Session()
    monkeypatch.setattr(crawler.requests, "Session", lambda: session)

    with responses.RequestsMock() as mock:
        mock.get(fetcher.ROBOTS_URL, status=403)
        assert crawler.main() == 1
        assert [call.request.url for call in mock.calls] == [fetcher.ROBOTS_URL]
    assert session.trust_env is False


def test_resume_after_manifest_write_before_complete(run, tmp_path, monkeypatch):
    save_report = crawler._save_report

    def interrupt(root, report):
        if report["status"] == "complete":
            raise KeyboardInterrupt
        save_report(root, report)

    with monkeypatch.context() as patch, responses.RequestsMock() as mock:
        patch.setattr(crawler, "_save_report", interrupt)
        mock.get(fetcher.ROBOTS_URL, status=404)
        register(mock, HOME, html(f"catalogue/{BOOK1}"))
        with pytest.raises(KeyboardInterrupt):
            run()
    manifest = (tmp_path / crawler.MANIFEST_PATH).read_bytes()
    assert read_report(tmp_path)["status"] == "incomplete"
    with responses.RequestsMock() as mock:
        assert run(reason="Se verificó el manifiesto") == 0
        assert not mock.calls
    assert (tmp_path / crawler.MANIFEST_PATH).read_bytes() == manifest
    assert read_report(tmp_path)["status"] == "complete"


def test_resume_downloads_again_when_no_books_were_found(run, tmp_path):
    bodies = (html(None), html(f"catalogue/{BOOK1}"))
    for body, reason, code in zip(bodies, (None, "Sitio corregido."), (1, 0), strict=True):
        with responses.RequestsMock() as mock:
            mock.get(fetcher.ROBOTS_URL, status=404)
            register(mock, HOME, body)
            assert run(reason=reason) == code
    assert read_report(tmp_path)["status"] == "complete"
