"""M1: URL discovery crawler for the Books to Scrape catalogue."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
from collections import deque
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

from books_scraping_ri.fetcher import BLOCKED_CODES, CRAWL_ORIGIN, Fetcher

HOME_URL = CRAWL_ORIGIN + "/"
BOOK_PATH_RE = re.compile(r"/catalogue/[A-Za-z0-9_-]+_[0-9]+/index\.html")
CATALOGUE_PATH_RE = re.compile(r"/(?:catalogue/page-[0-9]+\.html)?")
BOOK_SELECTOR = "article.product_pod a[title]"
RAW_DIR = Path("data/raw/catalogue")
REPORT_PATH = Path("data/processed/crawl_report.json")
MANIFEST_PATH = Path("data/processed/urls.csv")
CSV_FIELDS = ("doc_id", "source_url", "catalogue_url", "discovered_at")
DATE_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
ATTEMPT_KEYS = {"url", "status", "final_url", "http_status", "fetched_at", "elapsed_ms", "error"}
ATTEMPT_STATUSES = {
    "ok",
    "http_error",
    "timeout",
    "connection_error",
    "redirect_rejected",
    "non_html",
    "invalid_html",
    "blocked",
}


def _normalize_url(base_url: str, href: str, path_pattern: re.Pattern, path_error: str) -> str:
    try:
        parts = urlsplit(urljoin(base_url, href))
        port = parts.port
    except ValueError:
        raise ValueError("Malformed URL or port") from None
    host = (parts.hostname or "").lower()
    default_ports = {"http": 80, "https": 443}
    if parts.scheme not in default_ports:
        raise ValueError("Invalid scheme")
    if host != "books.toscrape.com" or port not in (None, default_ports[parts.scheme]):
        raise ValueError("Invalid host or port")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Credentials are not allowed")
    for key, _ in parse_qsl(parts.query, keep_blank_values=True):
        if not (key.startswith("utm_") or key in {"gclid", "fbclid"}):
            raise ValueError("Unexpected query parameter")
    if not path_pattern.fullmatch(parts.path):
        raise ValueError(path_error)
    return urlunsplit(("https", host, parts.path, "", ""))


def normalize_book_url(base_url: str, href: str) -> str:
    """Resolve a book URL according to the M1 data contract."""
    return _normalize_url(base_url, href, BOOK_PATH_RE, "Invalid book path")


def normalize_catalogue_url(base_url: str, href: str) -> str:
    """Resolve a URL limited to the homepage and catalogue pagination."""
    return _normalize_url(base_url, href, CATALOGUE_PATH_RE, "Invalid catalogue path")


def compute_doc_id(normalized_url: str) -> str:
    """Compute deterministic doc_id from a normalized UTF-8 book URL."""
    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:12]
    return f"book_{digest}"


def _catalogue_html(content: bytes) -> BeautifulSoup | None:
    try:
        html = content.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not html.rstrip().lower().endswith("</html>"):
        return None
    soup = BeautifulSoup(html, "lxml")
    return soup if soup.select_one(BOOK_SELECTOR) else None


def _capture_path(final_url: str) -> Path:
    return RAW_DIR / (urlsplit(final_url).path.rsplit("/", 1)[-1] or "index.html")


def _local_capture(root: Path, path: Path) -> Path:
    full_path = root / path
    if not full_path.resolve().is_relative_to(root.resolve() / RAW_DIR):
        raise ValueError("Invalid capture path")
    return full_path


def _valid_date(value: object) -> bool:
    try:
        return datetime.strptime(value, DATE_FORMAT).strftime(DATE_FORMAT) == value
    except (TypeError, ValueError):
        return False


def _check_attempt(attempt: dict) -> None:
    if (
        set(attempt) != ATTEMPT_KEYS
        or attempt["status"] not in ATTEMPT_STATUSES
        or not _valid_date(attempt["fetched_at"])
        or type(attempt["elapsed_ms"]) is not int
        or attempt["elapsed_ms"] < 0
        or not (attempt["http_status"] == "" or type(attempt["http_status"]) is int)
        or not all(isinstance(attempt[key], str) for key in ("url", "final_url", "error"))
        or not _consistent_attempt(attempt)
    ):
        raise ValueError("Invalid attempt")


def _consistent_attempt(attempt: dict) -> bool:
    status, code, error = attempt["status"], attempt["http_status"], attempt["error"]
    if code != "" and not 100 <= code <= 999:
        return False
    if error == "rate_limited" and (status, code) != ("blocked", 429):
        return False
    if status == "ok":
        return code == 200 and not error and bool(attempt["final_url"])
    if status in {"timeout", "connection_error"}:
        return code == "" and not attempt["final_url"] and error == status
    if not error:
        return False
    if status in {"http_error", "blocked", "invalid_html"}:
        return type(code) is int and (status != "http_error" or code not in {200, *BLOCKED_CODES})
    return status != "non_html" or code == 200


def _read_report(root: Path) -> dict:
    try:
        report = json.loads((root / REPORT_PATH).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"pages": [], "attempts": []}
    if report["status"] not in {"complete", "incomplete"} or not isinstance(report["pages"], list):
        raise ValueError("Invalid report")
    if not isinstance(report["attempts"], list):
        raise ValueError("Invalid attempts")
    for attempt in report["attempts"]:
        _check_attempt(attempt)
    if report.get("resume_reason") is not None and not isinstance(report["resume_reason"], str):
        raise ValueError("Invalid resume reason")
    seen_urls = set()
    seen_paths = set()
    for page in report["pages"]:
        url, final = page["url"], page["final_url"]
        if url != normalize_catalogue_url("", url) or final != normalize_catalogue_url("", final):
            raise ValueError("Invalid report URL")
        path = _capture_path(final)
        if page["html_path"] != path.as_posix() or url in seen_urls or path in seen_paths:
            raise ValueError("Invalid or duplicate capture path or duplicate URL")
        _local_capture(root, path)
        if type(page["bytes"]) is not int or page["bytes"] <= 0:
            raise ValueError("Invalid capture size")
        if not re.fullmatch(r"[0-9a-f]{64}", page["sha256"]):
            raise ValueError("Invalid capture hash")
        if not _valid_date(page["fetched_at"]):
            raise ValueError("Invalid capture date")
        seen_urls.add(url)
        seen_paths.add(path)
    return report


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(content)
            temporary.close()
            os.replace(staged, path)
        finally:
            temporary.close()
            staged.unlink(missing_ok=True)


def _save_report(root: Path, report: dict) -> None:
    content = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    _atomic_write(root / REPORT_PATH, content.encode("utf-8"))


def _save_manifest(root: Path, rows: dict) -> None:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows.values())
    _atomic_write(root / MANIFEST_PATH, output.getvalue().encode("utf-8"))


def _reuse(root: Path, page: dict) -> tuple[dict, BeautifulSoup, None] | None:
    try:
        content = _local_capture(root, Path(page["html_path"])).read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise CrawlFailure("read_error") from None
    if len(content) == page["bytes"] and hashlib.sha256(content).hexdigest() == page["sha256"]:
        soup = _catalogue_html(content)
        if soup is not None:
            return page, soup, None
    return None


class CrawlFailure(Exception):
    """A failure with a fixed diagnostic safe to include in the report."""


def _download(url: str, fetcher: Fetcher, report: dict) -> tuple[dict, BeautifulSoup, bytes]:
    result = fetcher.fetch(url)
    robots = fetcher.robots.copy()
    if "attempt" in robots:
        robots["attempt"] = asdict(robots["attempt"])
        if report["robots"]["status"] == "not_checked":
            report["attempts"].append({"url": CRAWL_ORIGIN + "/robots.txt", **robots["attempt"]})
    report["robots"] = robots
    report["attempts"].extend({"url": url, **asdict(item)} for item in result.attempts)
    if result.response is None:
        raise CrawlFailure(result.stop_cause or result.attempts[-1].error)
    attempt = result.attempts[-1]
    content = result.response.content
    page = {
        "url": url,
        "final_url": attempt.final_url,
        "html_path": _capture_path(attempt.final_url).as_posix(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
        "fetched_at": attempt.fetched_at,
    }
    soup = _catalogue_html(content)
    assert soup is not None
    return page, soup, content


def _discover(soup: BeautifulSoup, page: dict, report: dict, rows: dict) -> None:
    catalogue_url = page["final_url"]
    for position, link in enumerate(soup.select(BOOK_SELECTOR), start=1):
        try:
            href = str(link.get("href") or "").strip()
            if not href:
                raise ValueError("Missing href")
            source_url = normalize_book_url(catalogue_url, href)
        except ValueError as exc:
            report["rejections"].append(
                {"catalogue_url": catalogue_url, "position": position, "cause": str(exc)}
            )
            report["counts"]["rejected_links"] += 1
            continue
        doc_id = compute_doc_id(source_url)
        previous = rows.get(doc_id)
        if previous is not None:
            if previous["source_url"] != source_url:
                raise CrawlFailure("doc_id_collision")
            report["counts"]["duplicates_discarded"] += 1
            continue
        rows[doc_id] = {
            "doc_id": doc_id,
            "source_url": source_url,
            "catalogue_url": catalogue_url,
            "discovered_at": page["fetched_at"],
        }
        report["counts"]["unique_urls"] += 1


def _next_page(soup: BeautifulSoup, final_url: str, visited: set[str]) -> str | None:
    if soup.select_one("li.next") is None:
        return None
    next_link = soup.select_one("li.next a")
    href = str(next_link.get("href") or "").strip() if next_link is not None else ""
    if not href:
        raise CrawlFailure("missing_next_href")
    try:
        next_url = normalize_catalogue_url(final_url, href)
    except ValueError:
        raise CrawlFailure("invalid_next") from None
    if next_url in visited:
        raise CrawlFailure("pagination_cycle")
    return next_url


def _announced_total(soup: BeautifulSoup) -> int | None:
    count = soup.select_one(".form-horizontal strong")
    if count is None:
        return None
    text = count.get_text(strip=True)
    try:
        return int(text) if re.fullmatch(r"[0-9]+", text) else None
    except ValueError:
        return None


def _summary(report: dict) -> None:
    counts = report["counts"]
    print(
        f"Estado {report['status']}. Páginas recorridas {counts['pages_visited']}, "
        f"descargadas {counts['pages_downloaded']}, reutilizadas {counts['pages_reused']}. "
        f"Fichas únicas {counts['unique_urls']}, duplicados {counts['duplicates_discarded']}, "
        f"enlaces rechazados {counts['rejected_links']}, errores {counts['errors']}."
    )
    if report["stop_cause"]:
        print(f"Causa de parada {report['stop_cause']}.")
    if report["difference"]:
        print(
            f"Se anunciaron {report['announced_total']} fichas. "
            f"Justifica la diferencia de {report['difference']:+d} fichas."
        )


def _walk(root: Path, fetcher: Fetcher, report: dict) -> int:
    pending = deque([HOME_URL])
    visited = set()
    rows = {}
    captures = {page["url"]: page for page in report["pages"]}
    traversed = []
    url = HOME_URL
    counts = report["counts"]
    try:
        _save_report(root, report)
        while pending:
            url = pending.popleft()
            cached = _reuse(root, captures[url]) if url in captures else None
            page, soup, content = cached or _download(url, fetcher, report)
            final = page["final_url"]
            try:
                if final in visited:
                    raise CrawlFailure("pagination_cycle")
                visited.update((url, final))
                next_url = _next_page(soup, final, visited)
            except CrawlFailure:
                captures.pop(url, None)
                report["pages"] = list(captures.values())
                raise
            if content is not None:
                path = page["html_path"]
                _atomic_write(_local_capture(root, Path(path)), content)
                captures = {
                    key: capture
                    for key, capture in captures.items()
                    if capture["html_path"] != path
                }
            captures[url] = page
            traversed.append(page)
            report["pages"] = list(captures.values())
            counts["pages_visited"] += 1
            counts["pages_reused" if cached else "pages_downloaded"] += 1
            if url == HOME_URL:
                report["announced_total"] = _announced_total(soup)
            _discover(soup, page, report, rows)
            total = report["announced_total"]
            report["difference"] = counts["unique_urls"] - total if total is not None else None
            if next_url is not None:
                pending.append(next_url)
            _save_report(root, report)
        if not rows:
            report["pages"] = []
            raise CrawlFailure("no_books_found")
        _save_manifest(root, rows)
        report["status"] = "complete"
        report["pages"] = traversed
        _save_report(root, report)
        return 0
    except (OSError, ValueError, CrawlFailure) as exc:
        if isinstance(exc, CrawlFailure):
            cause = str(exc)
        else:
            cause = "write_error" if isinstance(exc, OSError) else "invalid_capture_path"
        report["status"], report["stop_cause"] = "incomplete", cause
        report["errors"].append({"url": url, "cause": cause})
        counts["errors"] += 1
        total = report["announced_total"]
        report["difference"] = counts["unique_urls"] - total if total is not None else None
        try:
            _save_report(root, report)
        except OSError:
            print("No se pudo actualizar crawl_report.json.")
        return 1


def crawl(root: Path, fetcher: Fetcher, resume_reason: str | None = None) -> int:
    try:
        previous = _read_report(root)
    except (OSError, ValueError, AttributeError, KeyError, TypeError, RuntimeError):
        print("No se pudo usar crawl_report.json. Revisa su formato y las rutas de captura.")
        return 2
    reason = (resume_reason or "").strip()
    if previous.get("status") == "incomplete" and not reason:
        print("El reporte está incompleto. Indica un motivo con --resume-reason.")
        return 2
    report = {
        "status": "incomplete",
        "stop_cause": None,
        "resume_reason": reason or previous.get("resume_reason"),
        "robots": {"status": "not_checked"},
        "counts": dict.fromkeys(
            (
                "pages_visited",
                "pages_downloaded",
                "pages_reused",
                "unique_urls",
                "duplicates_discarded",
                "rejected_links",
                "errors",
            ),
            0,
        ),
        "announced_total": None,
        "difference": None,
        "rejections": [],
        "errors": [],
        "pages": previous["pages"],
        "attempts": previous["attempts"],
    }
    code = _walk(root, fetcher, report)
    _summary(report)
    return code


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.exit(2, "Argumentos inválidos. Usa --help para consultar el comando.\n")


def main() -> int:
    parser = _ArgumentParser(prog="books_scraping_ri.crawler")
    parser.add_argument("--resume-reason", metavar="TEXTO")
    args = parser.parse_args()
    with requests.Session() as session:
        session.trust_env = False
        fetcher = Fetcher(
            session,
            lambda url: normalize_catalogue_url("", url),
            lambda content: _catalogue_html(content) is not None,
        )
        return crawl(Path.cwd(), fetcher, args.resume_reason)


if __name__ == "__main__":
    raise SystemExit(main())
