"""Independent offline reviewer tests of the M1 discovery contract."""

import csv
import hashlib
import json
from datetime import UTC, datetime

import requests
import responses

from books_scraping_ri import crawler, fetcher

ORIGIN = "https://books.toscrape.com"
HOME = f"{ORIGIN}/"
SECOND = f"{ORIGIN}/catalogue/page-2.html"
THIRD = f"{ORIGIN}/catalogue/page-3.html"
ROBOTS = f"{ORIGIN}/robots.txt"
MANIFEST = "data/processed/urls.csv"
REPORT = "data/processed/crawl_report.json"
ALPHA = "/catalogue/alpha_101/index.html"
BETA = "/catalogue/beta_102/index.html"
GAMMA = "/catalogue/gamma_103/index.html"


def document(href, next_href=None):
    link = f'<li class="next"><a href="{next_href}">Next</a></li>' if next_href else ""
    return (
        f'<html><body><article class="product_pod"><h3>'
        f'<a href="{href}" title="Book">Book</a></h3></article>{link}</body></html>'
    )


def run(root, pages):
    tick = [0.0]

    def sleep(seconds):
        tick[0] += seconds

    with responses.RequestsMock(assert_all_requests_are_fired=True) as mock:
        mock.get(ROBOTS, status=404)
        for url, body, status in pages:
            mock.get(url, body=body, status=status, content_type="text/html")
        with requests.Session() as session:
            session.trust_env = False
            result = crawler.crawl(
                root,
                fetcher.Fetcher(
                    session,
                    lambda url: crawler.normalize_catalogue_url("", url),
                    lambda body: crawler._catalogue_html(body) is not None,
                    clock=lambda: tick[0],
                    sleep=sleep,
                    now=lambda: datetime(2026, 12, 19, tzinfo=UTC),
                ),
            )
        requested = [call.request.url for call in mock.calls]
    return result, requested, json.loads((root / REPORT).read_text(encoding="utf-8"))


def manifest(root):
    with (root / MANIFEST).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_reviewer_pagination_relative_to_each_page(tmp_path):
    result, trace, _ = run(
        tmp_path,
        [
            (HOME, document(ALPHA, "catalogue/page-2.html"), 200),
            (SECOND, document("beta_102/index.html", "page-3.html"), 200),
            (THIRD, document("gamma_103/index.html"), 200),
        ],
    )
    assert result == 0
    assert trace == [ROBOTS, HOME, SECOND, THIRD]
    assert [row["source_url"] for row in manifest(tmp_path)] == [
        ORIGIN + ALPHA,
        ORIGIN + BETA,
        ORIGIN + GAMMA,
    ]


def test_reviewer_terminal_page_without_next(tmp_path):
    result, trace, report = run(tmp_path, [(HOME, document(ALPHA), 200)])
    assert result == 0
    assert trace == [ROBOTS, HOME]
    assert report["status"] == "complete"
    assert report["counts"]["pages_visited"] == 1
    assert len(manifest(tmp_path)) == 1


def test_reviewer_duplicate_keeps_first_catalogue_and_canonical_id(tmp_path):
    result, _, report = run(
        tmp_path,
        [
            (
                HOME,
                document(ALPHA + "?utm_source=review", "catalogue/page-2.html"),
                200,
            ),
            (SECOND, document("alpha_101/index.html#second"), 200),
        ],
    )
    assert result == 0
    canonical = ORIGIN + ALPHA
    expected_id = "book_" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    rows = manifest(tmp_path)
    assert [(row["doc_id"], row["source_url"], row["catalogue_url"]) for row in rows] == [
        (expected_id, canonical, HOME),
    ]
    assert report["counts"]["duplicates_discarded"] == 1


def test_reviewer_pagination_cycle_does_not_publish_manifest(tmp_path):
    result, trace, report = run(
        tmp_path,
        [
            (HOME, document(ALPHA, "catalogue/page-2.html"), 200),
            (SECOND, document(BETA, "/"), 200),
        ],
    )
    assert result == 1
    assert trace == [ROBOTS, HOME, SECOND]
    assert report["status"] == "incomplete"
    assert report["stop_cause"] == "pagination_cycle"
    assert not (tmp_path / MANIFEST).exists()


def test_reviewer_external_book_link_is_rejected_without_request(tmp_path):
    body = document(ALPHA).replace(
        "</body>",
        '<article class="product_pod"><a title="Other" '
        'href="https://example.invalid/catalogue/other_104/index.html">Other</a></article>'
        "</body>",
    )
    result, trace, report = run(tmp_path, [(HOME, body, 200)])
    assert result == 0
    assert trace == [ROBOTS, HOME]
    assert [row["source_url"] for row in manifest(tmp_path)] == [ORIGIN + ALPHA]
    assert report["counts"]["rejected_links"] == 1


def test_reviewer_http_error_preserves_previous_manifest(tmp_path):
    target = tmp_path / MANIFEST
    target.parent.mkdir(parents=True)
    target.write_bytes(b"previous-manifest\n")
    result, trace, report = run(
        tmp_path,
        [
            (HOME, document(ALPHA, "catalogue/page-2.html"), 200),
            (SECOND, "Absent", 404),
        ],
    )
    assert result == 1
    assert trace == [ROBOTS, HOME, SECOND]
    assert report["status"] == "incomplete"
    assert report["stop_cause"] == "http_error"
    assert report["attempts"][-1]["http_status"] == 404
    assert target.read_bytes() == b"previous-manifest\n"
