from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import pytest
import requests
import responses
from requests.exceptions import ConnectionError, ConnectTimeout, ReadTimeout
from urllib3.exceptions import ReadTimeoutError
from urllib3.response import HTTPResponse

from books_scraping_ri import fetcher as policy
from books_scraping_ri.crawler import normalize_catalogue_url

ROOT = policy.CRAWL_ORIGIN + "/"
PAGE = ROOT + "catalogue/page-2.html"
HTML = "<html>valid</html>"
MARKER = "mock-sensitive-value"


class FakeClock:
    def __init__(self):
        self.elapsed = 0
        self.sleeps = []

    def clock(self):
        return self.elapsed

    def now(self):
        return datetime(2026, 12, 19, tzinfo=UTC) + timedelta(seconds=self.elapsed)

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.elapsed += seconds


@pytest.fixture
def setup():
    with responses.RequestsMock() as mock, requests.Session() as session:
        clock = FakeClock()
        client = policy.Fetcher(
            session,
            lambda url: normalize_catalogue_url("", url),
            lambda body: body == HTML.encode(),
            clock=clock.clock,
            sleep=clock.sleep,
            now=clock.now,
        )
        yield mock, clock, client


def add_success(mock, url=ROOT):
    mock.get(url, body=HTML, content_type="Text/HTML; charset=UTF-8")


def robots_missing(mock):
    mock.get(policy.ROBOTS_URL, status=404)


def test_policy_constants_match_example():
    example = Path(__file__).resolve().parents[1] / ".env.example"
    expected = {
        key: value.strip('"')
        for line in example.read_text(encoding="utf-8").splitlines()
        if line.startswith("CRAWL_")
        for key, value in [line.split("=", 1)]
    }
    actual = {
        key: str(value).lower() if isinstance(value, bool) else str(value)
        for key, value in vars(policy).items()
        if key.startswith("CRAWL_")
    }
    assert actual == expected


@pytest.mark.parametrize("error", [ConnectTimeout, ReadTimeout, ConnectionError])
def test_network_failure(setup, error):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, body=error(MARKER))
    if error is not ConnectionError:
        add_success(mock)
    result = client.fetch(ROOT)
    attempt = result.attempts[0]
    assert attempt.final_url == attempt.http_status == ""
    assert MARKER not in repr(result)
    assert result.stop_cause is None
    if error is ConnectionError:
        assert attempt.status == "connection_error"
        assert result.response is None
        assert clock.sleeps == [1]
    else:
        assert [attempt.status for attempt in result.attempts] == ["timeout", "ok"]
        assert result.response is not None
        assert clock.sleeps == [1, 2]


def test_three_timeouts(setup):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, body=ReadTimeout("timeout"))
    result = client.fetch(ROOT)
    assert result.response is None and result.stop_cause is None
    assert [attempt.status for attempt in result.attempts] == ["timeout"] * 3
    assert clock.sleeps == [1, 2, 4]


def test_real_requests_wraps_timeout_from_body(setup, monkeypatch):
    mock, clock, client = setup
    stream = HTTPResponse.stream

    def failing_stream(self, *args, **kwargs):
        if self.headers.get("X-Mock-Read"):
            clock.elapsed += 10
            raise ReadTimeoutError(None, ROOT, MARKER)
        yield from stream(self, *args, **kwargs)

    monkeypatch.setattr(HTTPResponse, "stream", failing_stream)
    robots_missing(mock)
    mock.get(ROOT, body=HTML, headers={"X-Mock-Read": "1"})
    add_success(mock)
    result = client.fetch(ROOT)
    assert [attempt.status for attempt in result.attempts] == ["timeout", "ok"]
    assert result.attempts[0].elapsed_ms == 10000
    assert result.attempts[1].fetched_at == "2026-12-19T00:00:13Z"
    assert clock.sleeps == [1, 2]


@pytest.mark.parametrize(
    ("header", "delay"),
    [
        ("5", 5),
        ("31", None),
        ("date", 5),
        ("asctime", 5),
        ("garbage", 2),
        ("0", 2),
    ],
)
def test_retry_after(setup, header, delay):
    mock, clock, client = setup
    robots_missing(mock)
    if header == "date":
        header = format_datetime(clock.now() + timedelta(seconds=6), usegmt=True)
    elif header == "asctime":
        header = "Sat Dec 19 00:00:06 2026"
    mock.get(ROOT, status=503, headers={"Retry-After": header})
    if delay is not None:
        add_success(mock)
    result = client.fetch(ROOT)
    assert result.attempts[0].http_status == 503
    if delay is None:
        assert result.response is None
        assert result.stop_cause == "retry_delay_exceeded"
        assert clock.sleeps == [1]
    else:
        assert result.response is not None
        assert result.stop_cause is None
        assert clock.sleeps == [1, delay]


@pytest.mark.parametrize(
    ("second", "stop"),
    [
        (200, None),
        (429, "repeated_429"),
        (500, "failed_429_recovery"),
        (302, "failed_429_recovery"),
    ],
)
def test_429_only_one_extra_get(setup, second, stop):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=429, headers={"Retry-After": "5"})
    mock.get(ROOT, status=second, body=HTML, content_type="text/html", headers={"Location": PAGE})
    result = client.fetch(ROOT)
    assert [item.http_status for item in result.attempts] == [429, second]
    assert result.attempts[0].status == "blocked"
    assert result.stop_cause == stop
    assert (result.response is not None) == (stop is None)
    assert clock.sleeps == [1, 5]
    assert [call.request.url for call in mock.calls] == [policy.ROBOTS_URL, ROOT, ROOT]


def test_429_across_urls_and_sticky_stop(setup):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=429)
    add_success(mock)
    mock.get(PAGE, status=429)
    assert client.fetch(ROOT).response is not None
    assert client.fetch(PAGE).stop_cause == "repeated_429"
    assert not client.fetch(ROOT).attempts
    assert clock.sleeps == [1, 2, 1]


def test_retry_budget_survives_redirect(setup):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=500)
    mock.get(ROOT, status=302, headers={"Location": PAGE})
    mock.get(PAGE, status=502)
    mock.get(PAGE, status=429)
    result = client.fetch(ROOT)
    assert result.stop_cause == "no_retry_for_429"
    assert [item.http_status for item in result.attempts] == [500, 502, 429]
    assert clock.sleeps == [1, 2, 1, 4]


@pytest.mark.parametrize(
    ("code", "content_type", "body", "status", "stop"),
    [
        (401, "text/html", HTML, "blocked", "blocked"),
        (403, "text/html", HTML, "blocked", "blocked"),
        (407, "text/html", HTML, "blocked", "blocked"),
        (451, "text/html", HTML, "blocked", "blocked"),
        (404, "text/html", HTML, "http_error", None),
        (501, "text/html", HTML, "http_error", None),
        (200, "text/plain", HTML, "non_html", None),
        (200, "text/html", "", "invalid_html", None),
        (200, "text/html", "<html>", "invalid_html", None),
        (200, "text/html", "<title>Just a moment...</title>", "blocked", "blocked"),
    ],
)
def test_final_result_status(setup, code, content_type, body, status, stop):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=code, body=body, content_type=content_type)
    result = client.fetch(ROOT)
    assert result.response is None and result.stop_cause == stop
    assert [attempt.status for attempt in result.attempts] == [status]
    assert clock.sleeps == [1]


def test_redirect_and_failure_share_pause_from_end(setup):
    mock, clock, client = setup
    robots_missing(mock)
    start_times = []

    def reply(request):
        start_times.append(clock.elapsed)
        clock.elapsed += 3
        assert request.headers["User-Agent"] == policy.CRAWL_USER_AGENT
        if request.url == ROOT:
            return 302, {"Location": "/catalogue/page-2.html"}, ""
        return 404, {}, ""

    mock.add_callback(responses.GET, ROOT, callback=reply)
    mock.add_callback(responses.GET, PAGE, callback=reply)
    page3 = PAGE.replace("-2.", "-3.")
    mock.add_callback(responses.GET, page3, callback=reply)
    result = client.fetch(ROOT)
    assert result.response is None
    assert result.attempts[0].final_url == PAGE
    assert result.attempts[0].elapsed_ms == 7000
    assert client.fetch(page3).response is None
    assert clock.sleeps == [1, 1, 1]
    assert start_times == [1, 5, 9]
    assert client.robots["status"] == "not_found"


@pytest.mark.parametrize(
    ("location", "error", "final"),
    [
        (
            f"https://user:{MARKER}@example.com/path?key={MARKER}#x",
            "invalid_redirect",
            "https://example.com/path",
        ),
        ("/media/a.png", "invalid_redirect", ROOT + "media/a.png"),
        ("https://[broken", "invalid_redirect", ""),
        (ROOT, "redirect_cycle", ROOT),
        (ROOT.replace("https", "http"), "invalid_redirect", ROOT.replace("https", "http")),
    ],
)
def test_redirect_rejection_before_get(setup, location, error, final):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=302, headers={"Location": location})
    result = client.fetch(ROOT)
    assert [call.request.url for call in mock.calls] == [policy.ROBOTS_URL, ROOT]
    assert result.attempts[-1].status == "redirect_rejected"
    assert result.attempts[-1].error == error
    assert result.attempts[-1].final_url == final
    assert clock.sleeps == [1]


@pytest.mark.parametrize("overflow", [False, True])
def test_redirect_limit(setup, overflow):
    mock, clock, client = setup
    robots_missing(mock)
    urls = [ROOT, *(ROOT + f"catalogue/page-{i}.html" for i in range(2, 6))]
    for url, target in zip(urls[:3], urls[1:4], strict=True):
        mock.get(url, status=302, headers={"Location": target})
    if overflow:
        mock.get(urls[3], status=302, headers={"Location": urls[4]})
    else:
        add_success(mock, urls[3])
    result = client.fetch(ROOT)
    assert len(result.attempts) == 1
    assert clock.sleeps == [1] * 4
    assert len(mock.calls) == 5
    assert result.attempts[0].error == ("redirect_limit" if overflow else "")
    assert (result.response is not None) == (not overflow)


@pytest.mark.parametrize(
    ("code", "content_type", "body", "result"),
    [
        (200, "text/plain", "User-agent: *\nAllow: /\nCrawl-delay: 3\n", "checked"),
        (200, "text/plain", "User-agent: *\nAllow: /\nCrawl-delay: 31\n", "review_required"),
        (200, "text/plain", "User-agent: *\nDisallow: /\n", "disallowed"),
        (200, "text/html", "<html></html>", "review_required"),
        (200, "text/plain", "<html></html>", "review_required"),
        (200, "text/plain", "not rules", "review_required"),
        (302, "text/plain", "", "review_required"),
        (403, "text/plain", "", "review_required"),
        (429, "text/plain", "", "review_required"),
        (503, "text/plain", "", "review_required"),
        (200, "text/plain", ReadTimeout("offline"), "review_required"),
    ],
)
def test_robots_gate(setup, code, content_type, body, result):
    mock, clock, client = setup
    mock.get(policy.ROBOTS_URL, status=code, body=body, content_type=content_type)
    if result == "checked":
        add_success(mock)
        add_success(mock, PAGE)
    fetch = client.fetch(ROOT)
    assert client.robots["status"] == result
    if result == "checked":
        assert fetch.response is not None and client.fetch(PAGE).response is not None
        assert clock.sleeps == [3, 3]
        assert client.robots["crawl_delay"] == 3
    else:
        assert fetch.stop_cause == f"robots_{result}"
        assert not client.fetch(PAGE).attempts
        assert len(mock.calls) == 1


def test_robots_checks_redirect_destination(setup):
    mock, clock, client = setup
    mock.get(
        policy.ROBOTS_URL, body="User-agent: *\nDisallow: /catalogue/\n", content_type="text/plain"
    )
    mock.get(ROOT, status=302, headers={"Location": PAGE})
    result = client.fetch(ROOT)
    assert result.stop_cause == "robots_disallowed"
    assert result.attempts[0].final_url == PAGE
    assert len(mock.calls) == 2


def test_consecutive_distinct_failures_reset_on_success(setup):
    mock, _, client = setup
    robots_missing(mock)
    urls = [ROOT + f"catalogue/page-{i}.html" for i in range(8)]
    for url in urls[:7]:
        mock.get(url, status=404)
    add_success(mock)
    assert client.fetch(urls[0]).stop_cause is None
    assert client.fetch(urls[1]).stop_cause is None
    assert client.fetch(ROOT).response is not None
    for url in [*urls[2:6], urls[5]]:
        assert client.fetch(url).stop_cause is None
    assert client.fetch(urls[6]).stop_cause == "consecutive_failures"
    assert not client.fetch(urls[7]).attempts


@pytest.mark.parametrize("code", [200, 302, 404, 429, 503])
@pytest.mark.parametrize("header_only", [False, True])
@pytest.mark.parametrize("robots", [False, True])
def test_challenge_stops_before_retry_or_redirect(setup, code, header_only, robots):
    mock, clock, client = setup
    headers = {"Location": PAGE, "Content-Type": "text/html"}
    if header_only:
        headers["cf-mitigated"] = "challenge"
    if not robots:
        robots_missing(mock)
    mock.get(
        policy.ROBOTS_URL if robots else ROOT,
        status=code,
        headers=headers,
        body=HTML if header_only else "<title>Just a moment...</title>",
    )
    result = client.fetch(ROOT)
    assert result.stop_cause == ("robots_review_required" if robots else "blocked")
    assert result.response is None
    assert len(mock.calls) == (1 if robots else 2)
    if robots:
        assert client.robots["attempt"].status == "blocked"
    else:
        assert [attempt.status for attempt in result.attempts] == ["blocked"]
    assert clock.sleeps == ([] if robots else [1])


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"https://user:{MARKER}/x@books.toscrape.com/", ""),
        (f"https://books.toscrape.com:{MARKER}/", ""),
        (f"https://user:{MARKER}@books.toscrape.com/?key={MARKER}#x", ROOT),
        ("https://books.toscrape.com/x@y", ""),
        ("https://[2001:db8::1]:443/path", "https://[2001:db8::1]:443/path"),
    ],
)
def test_safe_url(url, expected):
    assert policy.safe_url(url) == expected


@pytest.mark.parametrize("revisit", [False, True])
def test_redirect_history_is_reset_on_retry(setup, revisit):
    mock, _, client = setup
    robots_missing(mock)
    pages = [ROOT, *(ROOT + f"catalogue/page-{i}.html" for i in range(2, 5))]
    for url, target in zip(pages[:-1], pages[1:], strict=True):
        mock.get(url, status=302, headers={"Location": target})
    mock.get(pages[-1], status=502)
    destination = PAGE if revisit else ROOT + "catalogue/page-5.html"
    mock.get(pages[-1], status=302, headers={"Location": destination})
    add_success(mock, destination)
    result = client.fetch(ROOT)
    assert [attempt.http_status for attempt in result.attempts] == [502, 200]
    assert result.response is not None
    assert [call.request.url for call in mock.calls] == [
        policy.ROBOTS_URL,
        *pages,
        pages[-1],
        destination,
    ]


def test_get_timeout_and_agent_across_robots_redirect_and_retry(setup, monkeypatch):
    mock, _, client = setup
    get = client.session.get
    options = []

    def record_get(url, **kwargs):
        options.append((url, kwargs.get("timeout")))
        return get(url, **kwargs)

    monkeypatch.setattr(client.session, "get", record_get)
    robots_missing(mock)
    mock.get(ROOT, status=302, headers={"Location": PAGE})
    mock.get(PAGE, status=503)
    add_success(mock, PAGE)
    assert client.fetch(ROOT).response is not None
    assert options == [(url, (10, 10)) for url in (policy.ROBOTS_URL, ROOT, PAGE, PAGE)]
    assert all(call.request.headers["User-Agent"] == policy.CRAWL_USER_AGENT for call in mock.calls)


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_retryable_http_codes(setup, code):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=code)
    add_success(mock)
    result = client.fetch(ROOT)
    assert [attempt.http_status for attempt in result.attempts] == [code, 200]
    assert result.response is not None
    assert clock.sleeps == [1, 2]


@pytest.mark.parametrize("code", sorted(policy.RETRY_CODES))
def test_truncated_server_error_is_not_retried(setup, code):
    mock, clock, client = setup
    robots_missing(mock)
    headers = {"Content-Length": "1000", "Retry-After": "31"}
    mock.get(ROOT, status=code, body=HTML, headers=headers)
    result = client.fetch(ROOT)
    assert [(a.status, a.http_status, a.final_url) for a in result.attempts] == [
        ("invalid_html", code, ROOT)
    ]
    assert result.response is None
    assert clock.sleeps == [1]


@pytest.mark.parametrize("header", ["31", "5"])
def test_429_after_internal_redirect(setup, header):
    mock, clock, client = setup
    robots_missing(mock)
    mock.get(ROOT, status=302, headers={"Location": PAGE})
    mock.get(PAGE, status=429, headers={"Retry-After": header})
    expected = [policy.ROBOTS_URL, ROOT, PAGE]
    if header == "5":
        add_success(mock, PAGE)
        expected.append(PAGE)
    result = client.fetch(ROOT)
    assert result.stop_cause == ("retry_delay_exceeded" if header == "31" else None)
    assert (result.response is not None) == (header == "5")
    assert [call.request.url for call in mock.calls] == expected
    assert clock.sleeps == ([1, 1] if header == "31" else [1, 1, 5])


def test_truncated_content_length(setup):
    mock, _, client = setup
    robots_missing(mock)
    mock.get(ROOT, body=HTML, content_type="text/html", headers={"Content-Length": "100"})
    result = client.fetch(ROOT)
    assert result.response is None
    [attempt] = result.attempts
    assert (attempt.status, attempt.error, attempt.http_status) == ("invalid_html",) * 2 + (200,)
    assert attempt.final_url == ROOT
    assert len(mock.calls) == 2


@pytest.mark.parametrize(
    ("code", "extra_headers", "error"),
    [
        (403, {}, "blocked"),
        (429, {"Retry-After": "31"}, "rate_limited"),
        (503, {"CF-Mitigated": "challenge"}, "blocked"),
    ],
)
def test_unreadable_block_response_stops_even_when_headers_were_received(
    setup, code, extra_headers, error
):
    mock, _, client = setup
    robots_missing(mock)
    mock.get(ROOT, body=HTML, status=code, headers={"Content-Length": "100", **extra_headers})
    result = client.fetch(ROOT)
    assert result.response is None and result.stop_cause == "blocked"
    [attempt] = result.attempts
    assert (attempt.status, attempt.http_status, attempt.error) == ("blocked", code, error)
    assert client.fetch(PAGE).attempts == []
    assert [call.request.url for call in mock.calls] == [policy.ROBOTS_URL, ROOT]
