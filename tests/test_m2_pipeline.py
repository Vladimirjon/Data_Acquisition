"""Offline integration check from the shared fetcher to the final sample CSV."""

import csv
from collections import Counter

import pytest
import responses

from books_scraping_ri.crawler import CSV_FIELDS, MANIFEST_PATH, compute_doc_id
from books_scraping_ri.downloader import build_sample, download_books, load_current_captures
from books_scraping_ri.fetcher import CRAWL_ORIGIN, ROBOTS_URL
from books_scraping_ri.sample import SAMPLE_RELATIVE_PATH, SampleError, freeze_sample


def test_download_to_sample_uses_only_verified_captures(tmp_path):
    urls = [f"{CRAWL_ORIGIN}/catalogue/integration_{i}/index.html" for i in range(51)]
    manifest = tmp_path / MANIFEST_PATH
    manifest.parent.mkdir(parents=True)
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(CSV_FIELDS)
        writer.writerows(
            (compute_doc_id(url), url, f"{CRAWL_ORIGIN}/", "2026-12-21T00:00:00Z") for url in urls
        )
    with responses.RequestsMock() as mocked:
        mocked.get(ROBOTS_URL, status=404)
        for i, url in enumerate(urls):
            category = ("Fiction", "History")[i % 2]
            description = "" if i == 0 else '<div id="product_description"></div><p>Text</p>'
            html = f"""<!doctype html><html><body>
<ul class="breadcrumb"><li>Home</li><li>Books</li><li><a>{category}</a></li><li>Book</li></ul>
<div class="product_main"><h1>Book {i}</h1></div>
<table><tr><th>UPC</th><td>{i}</td></tr></table>{description}
</body></html>""".encode()
            mocked.get(url, body=html, status=200, content_type="text/html")
        summary = download_books(tmp_path, sleep=lambda _seconds: None)
        assert summary.complete and summary.valid_captures == 51
        assert len(mocked.calls) == 52
    with responses.RequestsMock() as mocked:
        captures = load_current_captures(tmp_path)
        evidence = freeze_sample(tmp_path, captures, seed=17)
        path = tmp_path / SAMPLE_RELATIVE_PATH
        baseline = path.read_bytes()
        assert evidence == freeze_sample(tmp_path, reversed(captures), seed=17)
        assert path.read_bytes() == baseline
        assert len(build_sample(tmp_path, seed=17)) == 50
        rows = list(csv.DictReader(baseline.decode().splitlines()))
        assert Counter(row["annotator"] for row in rows) == {"A": 25, "B": 25}
        reserved = next(c for c in captures if c.doc_id == compute_doc_id(urls[0]))
        assert any(row["doc_id"] == reserved.doc_id for row in rows)
        (tmp_path / reserved.html_path).write_bytes(b"changed after the acquisition")
        with pytest.raises(SampleError, match="missing_capture_without_description"):
            freeze_sample(tmp_path, load_current_captures(tmp_path), seed=17)
        assert path.read_bytes() == baseline
        assert not mocked.calls
