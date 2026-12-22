"""Shared CP-1 request policy for catalogue pages and book details."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from requests.exceptions import RequestException, Timeout
from urllib3.exceptions import ReadTimeoutError

CRAWL_ORIGIN = "https://books.toscrape.com"
CRAWL_USER_AGENT = "BooksToScrapeResearch/1.0 (+https://github.com/Vladimirjon/Data_Acquisition)"
CRAWL_REQUEST_DELAY_SECONDS = 1
CRAWL_CONNECT_TIMEOUT_SECONDS = 10
CRAWL_READ_TIMEOUT_SECONDS = 10
CRAWL_MAX_RETRIES_PER_URL = 2
CRAWL_MAX_CONSECUTIVE_FAILURES = 5
CRAWL_RETRY_BACKOFF_SECONDS = 2
CRAWL_MAX_RETRY_DELAY_SECONDS = 30
CRAWL_MAX_REDIRECTS = 3
CRAWL_ALLOWED_CONTENT_TYPE = "text/html"
CRAWL_DOWNLOAD_IMAGES = False
CRAWL_DOWNLOAD_EXTERNAL_RESOURCES = False

BLOCKED_CODES = {401, 403, 407, 429, 451}
RETRY_CODES = {500, 502, 503, 504}
REDIRECT_CODES = {301, 302, 303, 307, 308}
ROBOTS_URL = CRAWL_ORIGIN + "/robots.txt"
CHALLENGE_TITLE = re.compile(
    rb"<title>\s*(?:just a moment|access denied|attention required|verify you are human)\b",
    re.IGNORECASE,
)


@dataclass
class Attempt:
    status: str
    final_url: str
    http_status: int | str
    fetched_at: str
    elapsed_ms: int
    error: str


@dataclass
class FetchResult:
    response: requests.Response | None
    attempts: list[Attempt]
    stop_cause: str | None = None


def media_type(response: requests.Response) -> str:
    return response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()


def safe_url(url: str) -> str:
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return ""
    if not host or parts.scheme not in {"http", "https"} or "@" in parts.path:
        return ""
    authority = f"[{host}]" if ":" in host else host
    if port is not None:
        authority = f"{authority}:{port}"
    return urlunsplit((parts.scheme, authority, parts.path, "", ""))


def _is_challenge(response: requests.Response) -> bool:
    return response.headers.get("cf-mitigated", "").strip().lower() == "challenge" or bool(
        CHALLENGE_TITLE.search(response.content)
    )


def is_timeout(error: BaseException) -> bool:
    pending = [error]
    seen = set()
    while pending:
        cause = pending.pop()
        if id(cause) in seen:
            continue
        seen.add(id(cause))
        if isinstance(cause, (Timeout, ReadTimeoutError, TimeoutError)):
            return True
        pending.extend(
            item
            for item in (*cause.args, cause.__cause__, cause.__context__)
            if isinstance(item, BaseException)
        )
    return False


def retry_after(value: str, now: datetime) -> float:
    value = value.strip()
    if re.fullmatch(r"[0-9]+", value):
        return float(value)
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0, (date - now).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


class Fetcher:
    """Fetch sequentially, keeping rate limits and robots rules for one run."""

    def __init__(
        self,
        session: requests.Session,
        validate_url: Callable[[str], str],
        validate_html: Callable[[bytes], bool],
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session = session
        self.validate_url = validate_url
        self.validate_html = validate_html
        self.clock = clock
        self.sleep = sleep
        self.now = now
        self.last_end = None
        self.delay = CRAWL_REQUEST_DELAY_SECONDS
        self.seen_429 = False
        self.failures: set[str] = set()
        self.robots: dict = {"status": "not_checked"}
        self.robot_rules: RobotFileParser | None = None
        self.stop_cause: str | None = None

    def _destination(self, url: str) -> str:
        target = self.validate_url(url)
        parts = urlsplit(target)
        if (
            (parts.scheme, parts.netloc) != ("https", "books.toscrape.com")
            or parts.query
            or parts.fragment
        ):
            raise ValueError("Invalid request destination")
        return target

    def _get(self, url: str, delay: float) -> tuple[requests.Response | None, Attempt]:
        if self.last_end is not None:
            remaining = delay - (self.clock() - self.last_end)
            if remaining > 0:
                self.sleep(remaining)
        started = self.clock()
        timestamp = self.now().astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
        response = received = None
        status = error = ""
        location = None

        def defer_location(reply: requests.Response, **kwargs) -> None:
            # Requests prepares redirects even with allow_redirects=False.
            nonlocal location
            if reply.status_code in REDIRECT_CODES:
                location = reply.headers.pop("Location", None)

        try:
            response = self.session.get(
                url,
                allow_redirects=False,
                headers={"User-Agent": CRAWL_USER_AGENT},
                hooks={"response": defer_location},
                stream=True,
                timeout=(CRAWL_CONNECT_TIMEOUT_SECONDS, CRAWL_READ_TIMEOUT_SECONDS),
            )
            if location is not None:
                response.headers["Location"] = location
            received = response
            _ = response.content  # read the body here so a truncated one keeps its HTTP status
        except RequestException as exc:
            if received is not None and (
                received.status_code in BLOCKED_CODES
                or received.headers.get("cf-mitigated", "").strip().lower() == "challenge"
            ):
                # A failed body read must not hide a denial already present in headers.
                status = "blocked"
                error = "rate_limited" if received.status_code == 429 else "blocked"
            elif is_timeout(exc):
                status = error = "timeout"
                received = None
            else:
                status = error = "invalid_html" if received is not None else "connection_error"
            if response is not None:
                response.close()
            response = None
        finally:
            self.last_end = self.clock()
        attempt = Attempt(
            status,
            safe_url(url) if received is not None else "",
            received.status_code if received is not None else "",
            timestamp,
            int(round((self.last_end - started) * 1000)),
            error,
        )
        return response, attempt

    def _robots_rules(self, response: requests.Response) -> RobotFileParser | None:
        if response.status_code != 200 or media_type(response) != "text/plain":
            return None
        try:
            lines = response.content.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError:
            return None
        records = [line.split("#", 1)[0].strip() for line in lines]
        if any(records) and (
            any(line.startswith("<") for line in records)
            or not any(re.match(r"(?i)^(user-agent|sitemap)\s*:\s*\S", line) for line in records)
        ):
            return None
        rules = RobotFileParser()
        rules.parse(lines)
        return rules

    def _check_robots(self) -> None:
        response, attempt = self._get(ROBOTS_URL, self.delay)
        if response is not None:
            code = response.status_code
            if _is_challenge(response):
                attempt.status, attempt.error = "blocked", "robots_blocked"
            elif code == 404:
                attempt.status, attempt.error = "http_error", "robots_not_found"
                self.robots = {"status": "not_found"}
            else:
                self.robot_rules = self._robots_rules(response)
                if self.robot_rules is not None:
                    self.delay = max(
                        self.delay, self.robot_rules.crawl_delay(CRAWL_USER_AGENT) or 0
                    )
                    attempt.status = "ok"
                    status = (
                        "review_required"
                        if self.delay > CRAWL_MAX_RETRY_DELAY_SECONDS
                        else "checked"
                    )
                    self.robots = {"status": status, "crawl_delay": self.delay}
                elif code == 200:
                    attempt.status, attempt.error = "invalid_html", "robots_invalid"
                elif code in REDIRECT_CODES:
                    attempt.status, attempt.error = "redirect_rejected", "robots_redirect"
                elif code in BLOCKED_CODES:
                    attempt.status, attempt.error = "blocked", "robots_blocked"
                else:
                    attempt.status, attempt.error = "http_error", "robots_http_error"
        if self.robots["status"] == "not_checked":
            self.robots = {"status": "review_required"}
        if self.robots["status"] == "review_required":
            self.stop_cause = "robots_review_required"
        self.robots["attempt"] = attempt

    def _attempt(
        self, url: str, delay: float, recovering_429: bool
    ) -> tuple[str, requests.Response | None, Attempt | None]:
        redirects = {url}
        previous = None
        while True:
            if self.robot_rules is not None and not self.robot_rules.can_fetch(
                CRAWL_USER_AGENT, url
            ):
                self.robots["status"] = "disallowed"
                self.stop_cause = "robots_disallowed"
                if previous is not None:
                    previous.status, previous.error = "redirect_rejected", "robots_disallowed"
                    previous.final_url = url
                return url, None, previous
            response, attempt = self._get(url, delay)
            if previous is None:
                started = self.last_end - attempt.elapsed_ms / 1000
            else:
                attempt.fetched_at = previous.fetched_at
                attempt.elapsed_ms = int(round((self.last_end - started) * 1000))
            if response is None:
                return url, response, attempt
            if _is_challenge(response):
                attempt.status = attempt.error = "blocked"
                return url, response, attempt
            if response.status_code not in REDIRECT_CODES:
                return url, response, attempt
            location = response.headers.get("Location", "").strip()
            rejected = ""
            try:
                if not location:
                    raise ValueError("Missing redirect destination")
                resolved = urljoin(url, location)
                rejected = safe_url(resolved)
                if urlsplit(resolved).scheme != "https":
                    raise ValueError("Invalid redirect scheme")
                target = self._destination(resolved)
            except ValueError:
                attempt.status, attempt.error = "redirect_rejected", "invalid_redirect"
            else:
                if recovering_429:
                    attempt.status, attempt.error = "redirect_rejected", "redirect_after_429"
                elif target in redirects:
                    attempt.status, attempt.error = "redirect_rejected", "redirect_cycle"
                elif len(redirects) > CRAWL_MAX_REDIRECTS:
                    attempt.status, attempt.error = "redirect_rejected", "redirect_limit"
                else:
                    redirects.add(target)
                    url, delay, previous = target, self.delay, attempt
                    continue
            attempt.final_url = rejected
            return url, response, attempt

    def _classify(self, response: requests.Response, attempt: Attempt) -> None:
        code = response.status_code
        if code in BLOCKED_CODES:
            attempt.status, attempt.error = "blocked", "rate_limited" if code == 429 else "blocked"
        elif code != 200:
            attempt.status = attempt.error = "http_error"
        elif media_type(response) != CRAWL_ALLOWED_CONTENT_TYPE:
            attempt.status = attempt.error = "non_html"
        elif not response.content or not self.validate_html(response.content):
            attempt.status = attempt.error = "invalid_html"
        else:
            attempt.status = "ok"

    def fetch(self, url: str) -> FetchResult:
        attempts: list[Attempt] = []
        if self.stop_cause is not None:
            return FetchResult(None, attempts, self.stop_cause)
        work_url = target = self._destination(url)
        if self.robots["status"] == "not_checked":
            self._check_robots()
        delay = self.delay
        recovering_429 = False
        for retry in range(CRAWL_MAX_RETRIES_PER_URL + 1):
            if self.stop_cause is not None:
                break
            target, response, attempt = self._attempt(target, delay, recovering_429)
            if attempt is None:
                break
            attempts.append(attempt)
            if response is not None and not attempt.status:
                self._classify(response, attempt)
            if attempt.status == "ok":
                self.failures.clear()
                return FetchResult(response, attempts)
            if self.stop_cause is not None:
                break
            rate_limited = attempt.error == "rate_limited"
            if response is None and attempt.status == "blocked":
                # With no readable response, stop rather than attempting recovery.
                self.stop_cause = "blocked"
                break
            if recovering_429 or (rate_limited and self.seen_429):
                self.stop_cause = "repeated_429" if rate_limited else "failed_429_recovery"
                break
            if rate_limited:
                self.seen_429 = recovering_429 = True
            elif attempt.status == "blocked":
                self.stop_cause = "blocked"
                break
            elif attempt.status != "timeout" and (
                # A truncated body is final even when its status code is retryable.
                attempt.status != "http_error" or attempt.http_status not in RETRY_CODES
            ):
                break
            if retry == CRAWL_MAX_RETRIES_PER_URL:
                if rate_limited:
                    self.stop_cause = "no_retry_for_429"
                break
            header = response.headers.get("Retry-After", "") if response is not None else ""
            delay = max(
                self.delay,
                CRAWL_RETRY_BACKOFF_SECONDS * (2**retry),
                retry_after(header, self.now()),
            )
            if delay > CRAWL_MAX_RETRY_DELAY_SECONDS:
                self.stop_cause = "retry_delay_exceeded"
                break
        if self.stop_cause is None:
            self.failures.add(work_url)
            if len(self.failures) >= CRAWL_MAX_CONSECUTIVE_FAILURES:
                self.stop_cause = "consecutive_failures"
        return FetchResult(None, attempts, self.stop_cause)
