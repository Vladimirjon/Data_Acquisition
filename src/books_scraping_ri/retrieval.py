"""M7: BM25 and dense retrieval ranking engines."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

from rank_bm25 import BM25Okapi

from books_scraping_ri import corpus, downloader

TOP_K = 10
MAX_SEQ_LENGTH = 250
WINDOW_TOKEN_LIMIT = 248
DENSE_MODEL = "sentence-transformers/multi-qa-MiniLM-L6-cos-v1"
DENSE_REVISION = "b207367332321f8e44f96e224ef15bc607f4dbf0"

QUERIES_PATH = Path("data/gold_standard/queries.csv")
QUERY_FIELDS = ("query_id", "query_text", "information_need")
RANKING_FIELDS = ("query_id", "doc_id", "rank", "score", "corpus", "model")

# Default 33 English stop words from Apache Lucene's EnglishAnalyzer.
STOP_WORDS = frozenset(
    "a an and are as at be but by for if in into is it no not of on or such "
    "that the their then there these they this to was will with".split()
)
TOKEN_RE = re.compile(r"[^\W_]+")
QUERY_ID_RE = re.compile(r"Q[1-9][0-9]*")
CORPORA_BY_MODEL: dict[str, tuple[str, ...]] = {
    "bm25": ("A50", "B50", "C50", "A_full", "B_full"),
    "dense": ("A50", "B50", "C50"),
}


class Encoder(Protocol):
    """Minimal embedding interface used by dense retrieval and offline tests."""

    def count_tokens(self, text: str) -> int: ...

    def encode_queries(self, texts: list[str]) -> list[list[float]]: ...

    def encode_documents(self, texts: list[str]) -> list[list[float]]: ...


class _RunError(Exception):
    def __init__(self, cause: str, code: int = 2) -> None:
        super().__init__(cause)
        self.cause = cause
        self.code = code


class _SentenceTransformerEncoder:
    def __init__(self) -> None:
        # Import lazily so BM25 and offline tests work without the dense group.
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(
            DENSE_MODEL,
            revision=DENSE_REVISION,
            device="cpu",
            token=False,
        )
        model.max_seq_length = MAX_SEQ_LENGTH
        self._model = model

    def count_tokens(self, text: str) -> int:
        return len(
            self._model.tokenizer.encode(
                text,
                add_special_tokens=False,
                truncation=False,
                verbose=False,
            )
        )

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode_query(texts, show_progress_bar=False).tolist()

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode_document(texts, show_progress_bar=False).tolist()


def tokenize(text: str) -> list[str]:
    """Normalize with NFKC + casefold, split Unicode alphanumeric runs, drop stop words."""
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return [token for token in TOKEN_RE.findall(normalized) if token not in STOP_WORDS]


def split_text(
    text: str, count_tokens: Callable[[str], int], limit: int = WINDOW_TOKEN_LIMIT
) -> list[str]:
    """Split text into consecutive non-overlapping word windows within the token limit."""
    if limit < 1:
        raise ValueError("limit must be positive")
    words = text.split()
    if not words:
        return []
    windows: list[str] = []
    start = 0
    while start < len(words):
        remaining = " ".join(words[start:])
        if count_tokens(remaining) <= limit:
            windows.append(remaining)
            break
        low, high = start + 1, len(words)
        while low + 1 < high:
            mid = (low + high) // 2
            if count_tokens(" ".join(words[start:mid])) <= limit:
                low = mid
            else:
                high = mid
        windows.append(" ".join(words[start:low]))
        start = low
    return windows


def _round_score(score: float) -> float:
    rounded = round(float(score), 6)
    return 0.0 if rounded == 0.0 else rounded


def _top_k(scored: list[tuple[str, float]]) -> list[tuple[str, float]]:
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored[:TOP_K]


def rank_bm25(
    documents: dict[str, str], queries: dict[str, str]
) -> dict[str, list[tuple[str, float]]]:
    """Rank documents per query using BM25Okapi over shared tokenization."""
    doc_ids = sorted(documents)
    doc_tokens = [tokenize(documents[doc_id]) for doc_id in doc_ids]
    # BM25Okapi divides by zero when the corpus has no tokens at all.
    if not any(doc_tokens):
        return {query_id: [] for query_id in queries}
    doc_term_sets = [set(tokens) for tokens in doc_tokens]
    bm25 = BM25Okapi(doc_tokens)
    rankings: dict[str, list[tuple[str, float]]] = {}
    for query_id, query_text in queries.items():
        query_tokens = tokenize(query_text)
        if not query_tokens:
            rankings[query_id] = []
            continue
        query_terms = set(query_tokens)
        scores = bm25.get_scores(query_tokens)
        scored = [
            (doc_id, _round_score(score))
            for doc_id, terms, score in zip(doc_ids, doc_term_sets, scores, strict=True)
            if terms & query_terms
        ]
        rankings[query_id] = _top_k(scored)
    return rankings


def _normalize_vectors(
    vectors: Sequence[Sequence[float]],
    expected_count: int,
    expected_dim: int | None = None,
) -> tuple[list[list[float]], int]:
    if len(vectors) != expected_count:
        raise ValueError("embedding count mismatch")
    dim = expected_dim
    normalized: list[list[float]] = []
    for vector in vectors:
        if not vector or (dim is not None and len(vector) != dim):
            raise ValueError("embedding dimension mismatch")
        dim = len(vector)
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or norm == 0.0:
            raise ValueError("invalid embedding norm")
        normalized.append([value / norm for value in vector])
    if dim is None:
        raise ValueError("missing embedding dimension")
    return normalized, dim


def rank_dense(
    documents: dict[str, str], queries: dict[str, str], encoder: Encoder
) -> dict[str, list[tuple[str, float]]]:
    """Rank non-empty documents per query by maximum cosine similarity across windows."""
    window_doc_ids: list[str] = []
    window_texts: list[str] = []
    for doc_id in sorted(documents):
        for window in split_text(documents[doc_id], encoder.count_tokens, limit=WINDOW_TOKEN_LIMIT):
            window_doc_ids.append(doc_id)
            window_texts.append(window)
    if not window_texts:
        return {query_id: [] for query_id in queries}
    query_ids = list(queries)
    query_texts = [queries[query_id] for query_id in query_ids]
    query_vectors, dim = _normalize_vectors(encoder.encode_queries(query_texts), len(query_texts))
    doc_vectors, _ = _normalize_vectors(
        encoder.encode_documents(window_texts), len(window_texts), expected_dim=dim
    )
    rankings: dict[str, list[tuple[str, float]]] = {}
    for query_id, q_vec in zip(query_ids, query_vectors, strict=True):
        best: dict[str, float] = {}
        for doc_id, d_vec in zip(window_doc_ids, doc_vectors, strict=True):
            score = sum(a * b for a, b in zip(q_vec, d_vec, strict=True))
            previous = best.get(doc_id)
            if previous is None or score > previous:
                best[doc_id] = score
        scored = [(doc_id, _round_score(score)) for doc_id, score in best.items()]
        rankings[query_id] = _top_k(scored)
    return rankings


def _corpus_paths(corpus_name: str, model: str) -> tuple[Path, Path]:
    slug = corpus_name.lower()
    return (
        Path(f"data/processed/corpus_{slug.removesuffix('_full')}.jsonl"),
        Path(f"data/processed/rankings_{model}_{slug}.csv"),
    )


def _read_queries(root: Path) -> dict[str, str]:
    path = downloader._project_path(root, QUERIES_PATH)
    queries: dict[str, str] = {}
    for row in downloader._read_rows(path, QUERY_FIELDS):
        query_id, query_text = row["query_id"], row["query_text"]
        if not QUERY_ID_RE.fullmatch(query_id) or query_id in queries or not query_text.strip():
            raise ValueError("invalid query row")
        queries[query_id] = query_text
    if not queries:
        raise ValueError("empty queries")
    return queries


def _read_corpus(root: Path, relative: Path) -> dict[str, str]:
    path = downloader._project_path(root, relative)
    content = path.read_bytes()
    if (
        not content
        or content.startswith(b"\xef\xbb\xbf")
        or b"\r" in content
        or not content.endswith(b"\n")
    ):
        raise ValueError("invalid corpus formatting")
    documents: dict[str, str] = {}
    # Split strictly on LF so Unicode separators inside text fields stay intact.
    for line in content.decode("utf-8").split("\n")[:-1]:
        row = corpus._json_load(line)
        if not isinstance(row, dict) or set(row) != {"doc_id", "text"}:
            raise ValueError("invalid corpus record")
        doc_id, text = row["doc_id"], row["text"]
        if not isinstance(doc_id, str) or doc_id.split() != [doc_id] or doc_id in documents:
            raise ValueError("invalid corpus doc_id")
        if not isinstance(text, str):
            raise ValueError("invalid corpus text")
        # JSON \uD800-\uDFFF escapes decode to lone surrogates that fail later on UTF-8 output.
        doc_id.encode("utf-8")
        text.encode("utf-8")
        documents[doc_id] = text
    if not documents:
        raise ValueError("empty corpus")
    return documents


def _load_inputs(
    project_root: Path, model: str
) -> tuple[dict[str, str], dict[str, dict[str, str]], dict[str, Path]]:
    if model not in CORPORA_BY_MODEL:
        raise _RunError("invalid_input")
    try:
        root = project_root.resolve()
        queries = _read_queries(root)
        corpora: dict[str, dict[str, str]] = {}
        destinations: dict[str, Path] = {}
        for name in CORPORA_BY_MODEL[model]:
            src, dst = _corpus_paths(name, model)
            corpora[name] = _read_corpus(root, src)
            destinations[name] = downloader._project_path(root, dst)
    except (
        OSError,
        ValueError,
        TypeError,
        RecursionError,
        csv.Error,
        downloader.DownloadInputError,
    ) as exc:
        raise _RunError("invalid_input") from exc
    if not (corpora["A50"].keys() == corpora["B50"].keys() == corpora["C50"].keys()):
        raise _RunError("misaligned_corpora")
    if model == "bm25" and not (
        corpora["A50"].keys() <= corpora["A_full"].keys() == corpora["B_full"].keys()
    ):
        raise _RunError("misaligned_corpora")
    return queries, corpora, destinations


def _compute_rankings(
    model: str,
    corpora: dict[str, dict[str, str]],
    queries: dict[str, str],
    encoder: Encoder | None,
) -> dict[str, dict[str, list[tuple[str, float]]]]:
    if model == "bm25":
        return {name: rank_bm25(docs, queries) for name, docs in corpora.items()}
    active_encoder = encoder
    if active_encoder is None:
        try:
            active_encoder = _SentenceTransformerEncoder()
        except Exception as exc:
            raise _RunError("model_unavailable") from exc
    try:
        return {name: rank_dense(docs, queries, active_encoder) for name, docs in corpora.items()}
    except Exception as exc:
        raise _RunError("invalid_embedding") from exc


def _format_rankings_csv(
    queries: dict[str, str],
    rankings: dict[str, list[tuple[str, float]]],
    corpus_name: str,
    model: str,
) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(RANKING_FIELDS)
    for query_id in queries:
        for rank, (doc_id, score) in enumerate(rankings[query_id], start=1):
            writer.writerow([query_id, doc_id, rank, f"{score:.6f}", corpus_name, model])
    return buffer.getvalue().encode("utf-8")


def _error(cause: str, code: int = 2) -> int:
    print(json.dumps({"error": cause}))
    return code


def run(project_root: Path, model: str, encoder: Encoder | None = None) -> int:
    """Validate inputs, compute rankings for all corpora of model, and write CSVs."""
    try:
        queries, corpora, destinations = _load_inputs(project_root, model)
        all_rankings = _compute_rankings(model, corpora, queries, encoder)
    except _RunError as exc:
        return _error(exc.cause, exc.code)

    payloads = {
        name: _format_rankings_csv(queries, all_rankings[name], name, model)
        for name in destinations
    }
    try:
        for name, destination in destinations.items():
            downloader._atomic_write(destination, payloads[name])
    except OSError:
        return _error("write_error", 1)

    for name, rankings in all_rankings.items():
        for query_id in queries:
            count = len(rankings[query_id])
            if count < TOP_K:
                print(
                    f"warning: {model} {name} {query_id} returned {count} results",
                    file=sys.stderr,
                )
    print(
        json.dumps(
            {
                "model": model,
                "corpora": {
                    name: sum(len(rows) for rows in rankings.values())
                    for name, rankings in all_rankings.items()
                },
            }
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute BM25 or dense retrieval rankings.")
    parser.add_argument("--model", required=True, help="Retrieval model: bm25 or dense.")
    args = parser.parse_args(argv)
    return run(Path("."), args.model)


if __name__ == "__main__":
    raise SystemExit(main())
