"""Offline unit and integration tests for M7 retrieval (BM25 and dense)."""

from __future__ import annotations

import builtins
import csv
import json
import math
import os
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from books_scraping_ri import retrieval

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "artifacts"

SPEC_BM25_DOCS = {
    "d1": "red dragon",
    "d2": "red car",
    "d3": "",
    "d4": "blue sea",
    "d5": "green hill",
    "d6": "blue car",
}


class FakeEncoder:
    """Deterministic offline Encoder backed by fixed vectors per text."""

    def __init__(
        self,
        query_vectors: dict[str, list[float]] | list[list[float]],
        doc_vectors: dict[str, list[float]] | list[list[float]],
        *,
        token_counter=None,
        fail_on: str | None = None,
    ) -> None:
        self._query_vectors = query_vectors
        self._doc_vectors = doc_vectors
        self._token_counter = token_counter or (lambda text: len(text.split()))
        self._fail_on = fail_on
        self.seen_documents: list[list[str]] = []

    def count_tokens(self, text: str) -> int:
        if self._fail_on == "count_tokens":
            raise RuntimeError("tokenizer failure")
        return self._token_counter(text)

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        if self._fail_on == "encode_queries":
            raise RuntimeError("query encode failure")
        if isinstance(self._query_vectors, list):
            return self._query_vectors
        return [self._query_vectors[text] for text in texts]

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        if self._fail_on == "encode_documents":
            raise RuntimeError("document encode failure")
        self.seen_documents.append(list(texts))
        if isinstance(self._doc_vectors, list):
            return self._doc_vectors
        return [self._doc_vectors[text] for text in texts]


def write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_bytes(payload.encode("utf-8"))


def write_queries(path: Path, rows: list[tuple[str, str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["query_id", "query_text", "information_need"])
        writer.writerows(rows)


def snapshot_processed(root: Path) -> dict[str, bytes]:
    processed = root / "data/processed"
    if not processed.exists():
        return {}
    return {p.name: p.read_bytes() for p in sorted(processed.iterdir()) if p.is_file()}


def build_workspace(
    root: Path,
    *,
    sample_docs: dict[str, dict[str, str]] | None = None,
    full_docs: dict[str, dict[str, str]] | None = None,
    queries: list[tuple[str, str, str]] | None = None,
) -> Path:
    sample_corpora = sample_docs or {
        "a50": SPEC_BM25_DOCS,
        "b50": SPEC_BM25_DOCS,
        "c50": SPEC_BM25_DOCS,
    }
    full_corpora = full_docs or {
        "a": {**SPEC_BM25_DOCS, "d7": "yellow boat"},
        "b": {**SPEC_BM25_DOCS, "d7": "yellow boat"},
    }
    for key, docs in {**sample_corpora, **full_corpora}.items():
        write_jsonl(
            root / f"data/processed/corpus_{key}.jsonl",
            [{"doc_id": doc_id, "text": text} for doc_id, text in docs.items()],
        )
    write_queries(
        root / "data/gold_standard/queries.csv",
        queries
        or [
            ("Q1", "red dragon", "Find books about red dragons."),
            ("Q2", "blue car", "Find books about blue cars."),
            ("Q3", "zebra", "No matches expected."),
        ],
    )
    return root


# --- Tokenization ---


def test_tokenize_unicode_punctuation_stopwords_and_empty() -> None:
    assert retrieval.tokenize("The RED dragon!") == ["red", "dragon"]
    assert retrieval.tokenize("author's sci-fi_2025") == ["author", "s", "sci", "fi", "2025"]
    # NFKC turns ligature U+FB01 into "fi", fullwidth digits into ASCII, and composes accents.
    assert retrieval.tokenize("ﬁle Cafe\u0301 Straße ＡＢ１２") == [
        "file",
        "café",
        "strasse",
        "ab12",
    ]
    assert len(retrieval.STOP_WORDS) == 33
    assert retrieval.tokenize(" ".join(sorted(retrieval.STOP_WORDS))) == []
    assert retrieval.tokenize("") == []
    assert retrieval.tokenize("   --- !!! \t\n ") == []


# --- BM25 ---


def test_bm25_spec_examples_six_decimals() -> None:
    queries = {
        "Q1": "red dragon",
        "Q2": "The RED dragon!",
        "Q3": "blue car",
        "Q4": "zebra",
    }
    rankings = retrieval.rank_bm25(SPEC_BM25_DOCS, queries)
    assert rankings["Q1"] == [("d1", 1.731257), ("d2", 0.539254)]
    assert rankings["Q2"] == rankings["Q1"]
    assert rankings["Q3"] == [("d6", 1.078508), ("d2", 0.539254), ("d4", 0.539254)]
    assert rankings["Q4"] == []


def test_bm25_edge_cases_top10_half_df_negative_idf_and_all_empty() -> None:
    # More than 10 matching documents: truncated to 10, deterministic doc_id tie-break.
    many_docs = {f"d{i:02d}": "comet" for i in range(15)}
    many_docs["d99"] = "other"
    res_many = retrieval.rank_bm25(many_docs, {"Q1": "comet"})
    assert len(res_many["Q1"]) == 10
    assert [doc_id for doc_id, _ in res_many["Q1"]] == [f"d{i:02d}" for i in range(10)]

    # Term in exactly half the documents gets IDF 0; matching docs still enter with 0.0.
    half_docs = {"d1": "alpha beta", "d2": "alpha gamma", "d3": "delta", "d4": "epsilon"}
    res_half = retrieval.rank_bm25(half_docs, {"Q1": "alpha"})
    assert res_half["Q1"] == [("d1", 0.0), ("d2", 0.0)]
    assert all(math.copysign(1.0, score) > 0 for _, score in res_half["Q1"])

    # Tiny collection with negative average IDF still includes matching docs.
    tiny_docs = {"d2": "cat", "d1": "cat"}
    res_tiny = retrieval.rank_bm25(tiny_docs, {"Q1": "cat"})
    assert [doc_id for doc_id, _ in res_tiny["Q1"]] == ["d1", "d2"]
    assert all(score < 0 for _, score in res_tiny["Q1"])

    # Corpus with all empty / stopword-only texts is valid and yields no results.
    assert retrieval.rank_bm25({"d1": "", "d2": "the and"}, {"Q1": "red"}) == {"Q1": []}
    assert retrieval.rank_bm25(SPEC_BM25_DOCS, {"Q1": "the and of"}) == {"Q1": []}


def test_bm25_uses_corpus_specific_statistics_with_same_tokenization(tmp_path: Path) -> None:
    # Same document d1 ("red dragon") in two corpora with different background frequencies.
    corpus_rare = {"d1": "red dragon", "d2": "blue sea", "d3": "green hill", "d4": "yellow boat"}
    corpus_common = {"d1": "red dragon", "d2": "red car", "d3": "red sky", "d4": "red boat"}
    build_workspace(
        tmp_path,
        sample_docs={"a50": corpus_rare, "b50": corpus_common, "c50": corpus_rare},
        full_docs={"a": corpus_rare, "b": corpus_common},
        queries=[("Q1", "The RED!", "test")],
    )
    assert retrieval.run(tmp_path, "bm25") == 0
    with (tmp_path / "data/processed/rankings_bm25_a50.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        score_rare = float(next(csv.DictReader(f))["score"])
    with (tmp_path / "data/processed/rankings_bm25_b50.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        rows_common = list(csv.DictReader(f))
    score_common = float(next(r["score"] for r in rows_common if r["doc_id"] == "d1"))
    assert score_rare > score_common


# --- split_text ---


def test_split_text_boundaries_long_word_and_reconstruction() -> None:
    def by_words(text: str) -> int:
        return len(text.split())

    def by_chars(text: str) -> int:
        return len(text)

    assert retrieval.split_text("", by_words, limit=5) == []
    assert retrieval.split_text("   \t\n  ", by_words, limit=5) == []
    assert retrieval.split_text("one two three", by_words, limit=3) == ["one two three"]

    long_text = "  one   two\tthree four\nfive  six seven "
    windows = retrieval.split_text(long_text, by_words, limit=3)
    assert windows == ["one two three", "four five six", "seven"]
    assert " ".join(windows) == " ".join(long_text.split())

    # A single word whose token count exceeds the limit stays uncut in its own window.
    text_with_long_word = "hi supercalifragilistic ok yes"
    char_windows = retrieval.split_text(text_with_long_word, by_chars, limit=6)
    assert char_windows == ["hi", "supercalifragilistic", "ok yes"]
    assert " ".join(char_windows) == text_with_long_word

    with pytest.raises(ValueError):
        retrieval.split_text("hello", by_words, limit=0)


# --- Dense ---


def test_dense_spec_example_six_decimals() -> None:
    # Document d1 exceeds 248 tokens and splits into two windows; d2 stays in one window.
    w1 = " ".join(f"a{i}" for i in range(248))
    w2 = " ".join(f"b{i}" for i in range(5))
    docs = {"d1": f"{w1} {w2}", "d2": "short doc"}
    encoder = FakeEncoder(
        query_vectors={"q": [1.0, 0.0]},
        doc_vectors={w1: [0.0, 1.0], w2: [3.0, 4.0], "short doc": [1.0, 0.0]},
    )
    rankings = retrieval.rank_dense(docs, {"Q1": "q"}, encoder)
    assert rankings == {"Q1": [("d2", 1.0), ("d1", 0.6)]}


def test_dense_unnormalized_best_window_tie_empty_neg_zero_and_top10() -> None:
    # Long document (>248 tokens): relevant passage sits in the last window and is not dropped.
    tail = "matching tail"
    long_doc = " ".join(f"pad{i}" for i in range(500)) + " " + tail
    windows = retrieval.split_text(long_doc, lambda s: len(s.split()), limit=248)
    assert len(windows) == 3 and windows[-1].endswith(tail)

    doc_vectors = {
        windows[0]: [-2.0, 0.0],
        windows[1]: [-1.0, 0.0],
        windows[2]: [6.0, 8.0],  # cosine with [2, 0] is 0.600000
        "tie_b": [3.0, 4.0],  # cosine 0.600000
        "tie_a": [30.0, 40.0],  # cosine 0.600000 (tie broken by doc_id)
        "neg_zero": [-1e-9, 1.0],  # cosine -1e-9 -> rounds to +0.000000
    }
    docs = {
        "d_long": long_doc,
        "d_b": "tie_b",
        "d_a": "tie_a",
        "d_zero": "neg_zero",
        "d_empty": "   ",
    }
    encoder = FakeEncoder({"q": [2.0, 0.0]}, doc_vectors)
    rankings = retrieval.rank_dense(docs, {"Q1": "q"}, encoder)
    assert rankings["Q1"] == [
        ("d_a", 0.6),
        ("d_b", 0.6),
        ("d_long", 0.6),
        ("d_zero", 0.0),
    ]
    assert math.copysign(1.0, rankings["Q1"][-1][1]) > 0

    # All-empty corpus returns empty lists without failing.
    assert retrieval.rank_dense({"d1": "", "d2": "  "}, {"Q1": "q"}, encoder) == {"Q1": []}

    # Top-10 truncation with >10 documents.
    many = {f"d{i:02d}": f"text{i}" for i in range(12)}
    enc_many = FakeEncoder({"q": [1.0, 0.0]}, {f"text{i}": [1.0, 0.0] for i in range(12)})
    res = retrieval.rank_dense(many, {"Q1": "q"}, enc_many)
    assert [doc_id for doc_id, _ in res["Q1"]] == [f"d{i:02d}" for i in range(10)]


@pytest.mark.parametrize(
    ("query_vecs", "doc_vecs"),
    [
        ([[0.0, 0.0]], [[1.0, 0.0]]),  # zero query vector
        ([[1.0, 0.0]], [[0.0, 0.0]]),  # zero doc vector
        ([[float("nan"), 1.0]], [[1.0, 0.0]]),  # NaN
        ([[1.0, 0.0]], [[float("inf"), 0.0]]),  # Inf
        ([[1.0, 0.0]], [[1.0, 0.0, 0.0]]),  # dim mismatch query vs doc
        ([[1.0, 0.0]], [[1.0, 0.0], [1.0, 0.0]]),  # count mismatch
        ([[]], [[]]),  # empty vector
    ],
)
def test_dense_rejects_invalid_vectors(query_vecs, doc_vecs) -> None:
    encoder = FakeEncoder(query_vecs, doc_vecs)
    with pytest.raises(ValueError):
        retrieval.rank_dense({"d1": "hello"}, {"Q1": "world"}, encoder)


def test_real_encoder_wrapper_configuration_and_lazy_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "sentence_transformers" not in sys.modules
    calls: dict[str, object] = {}

    class FakeTokenizer:
        def encode(self, text: str, **kwargs):
            calls["tokenizer_kwargs"] = kwargs
            return text.split()

    created: list[FakeST] = []

    class FakeST:
        def __init__(self, model_name: str, **kwargs) -> None:
            calls["init"] = (model_name, kwargs)
            self.max_seq_length = 512
            self.tokenizer = FakeTokenizer()
            created.append(self)

        def encode_query(self, texts: list[str], **kwargs):
            calls["encode_query_kwargs"] = kwargs
            return np.array([[1.0, 0.0] for _ in texts])

        def encode_document(self, texts: list[str], **kwargs):
            calls["encode_document_kwargs"] = kwargs
            return np.array([[1.0, 0.0] for _ in texts])

    fake_mod = types.SimpleNamespace(SentenceTransformer=FakeST)
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_mod)

    build_workspace(tmp_path)
    assert retrieval.run(tmp_path, "dense") == 0
    assert calls["init"] == (
        retrieval.DENSE_MODEL,
        {"revision": retrieval.DENSE_REVISION, "device": "cpu", "token": False},
    )
    assert created[0].max_seq_length == 250
    assert calls["tokenizer_kwargs"] == {
        "add_special_tokens": False,
        "truncation": False,
        "verbose": False,
    }
    assert calls["encode_query_kwargs"] == {"show_progress_bar": False}
    assert calls["encode_document_kwargs"] == {"show_progress_bar": False}


# --- run(), CLI, format, reproducibility, warnings ---


def test_run_bm25_outputs_format_warnings_and_reproducibility(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    build_workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert retrieval.main(["--model", "bm25"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["model"] == "bm25"
    assert "Q3" in captured.err and str(tmp_path) not in captured.err

    expected_files = {
        "A50": "rankings_bm25_a50.csv",
        "B50": "rankings_bm25_b50.csv",
        "C50": "rankings_bm25_c50.csv",
        "A_full": "rankings_bm25_a_full.csv",
        "B_full": "rankings_bm25_b_full.csv",
    }
    first_run: dict[str, bytes] = {}
    for corpus_name, filename in expected_files.items():
        path = tmp_path / "data/processed" / filename
        raw = path.read_bytes()
        assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"\n")
        first_run[filename] = raw
        lines = raw.decode("utf-8").split("\n")[:-1]
        assert lines[0] == "query_id,doc_id,rank,score,corpus,model"
        rows = list(csv.DictReader(lines))
        assert all(r["corpus"] == corpus_name and r["model"] == "bm25" for r in rows)
        assert all(len(r["score"].split(".")[1]) == 6 for r in rows)
        assert all(r["query_id"] != "Q3" for r in rows)
        # Queries appear in queries.csv order (Q1 before Q2).
        q_order = [r["query_id"] for r in rows]
        assert q_order.index("Q1") < q_order.index("Q2")

    # Reversing corpus line order produces byte-identical outputs.
    for key in ("a50", "b50", "c50", "a", "b"):
        path = tmp_path / f"data/processed/corpus_{key}.jsonl"
        lines = path.read_text(encoding="utf-8").split("\n")[:-1]
        path.write_bytes(("\n".join(reversed(lines)) + "\n").encode("utf-8"))

    assert retrieval.run(tmp_path, "bm25") == 0
    for filename, expected_bytes in first_run.items():
        assert (tmp_path / "data/processed" / filename).read_bytes() == expected_bytes


def test_run_dense_outputs_reproducibility_and_unicode_line_separator(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Include literal U+2028 inside text; splitlines() would corrupt it, split("\n") keeps it.
    docs = {
        "d2": "alpha\u2028beta",
        "d1": "gamma",
        "d3": "",
    }
    build_workspace(
        tmp_path,
        sample_docs={"a50": docs, "b50": docs, "c50": docs},
        queries=[("Q1", "find", "need")],
    )
    doc_vecs = {"gamma": [1.0, 0.0], "alpha beta": [0.0, 1.0]}
    enc1 = FakeEncoder({"find": [1.0, 0.0]}, doc_vecs)
    assert retrieval.run(tmp_path, "dense", encoder=enc1) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["model"] == "dense"
    assert "Q1" in captured.err

    dense_files = ("rankings_dense_a50.csv", "rankings_dense_b50.csv", "rankings_dense_c50.csv")
    first = {name: (tmp_path / "data/processed" / name).read_bytes() for name in dense_files}
    assert not (tmp_path / "data/processed/rankings_dense_a_full.csv").exists()

    # Reverse corpus line order: outputs and document batch order must remain identical.
    for key in ("a50", "b50", "c50"):
        path = tmp_path / f"data/processed/corpus_{key}.jsonl"
        lines = path.read_text(encoding="utf-8").split("\n")[:-1]
        path.write_bytes(("\n".join(reversed(lines)) + "\n").encode("utf-8"))

    enc2 = FakeEncoder({"find": [1.0, 0.0]}, doc_vecs)
    assert retrieval.run(tmp_path, "dense", encoder=enc2) == 0
    assert enc2.seen_documents == enc1.seen_documents
    for name, expected in first.items():
        assert (tmp_path / "data/processed" / name).read_bytes() == expected


def test_run_valid_all_empty_corpora(tmp_path: Path) -> None:
    empty = {"d1": "", "d2": "   "}
    build_workspace(
        tmp_path,
        sample_docs={"a50": empty, "b50": empty, "c50": empty},
        full_docs={"a": empty, "b": empty},
        queries=[("Q1", "red dragon", "need")],
    )
    assert retrieval.run(tmp_path, "bm25") == 0
    assert (
        tmp_path / "data/processed/rankings_bm25_a50.csv"
    ).read_bytes() == b"query_id,doc_id,rank,score,corpus,model\n"
    enc = FakeEncoder({"red dragon": [1.0, 0.0]}, {})
    assert retrieval.run(tmp_path, "dense", encoder=enc) == 0
    assert (
        tmp_path / "data/processed/rankings_dense_a50.csv"
    ).read_bytes() == b"query_id,doc_id,rank,score,corpus,model\n"


# --- Every error row of spec §3 ---


@pytest.mark.parametrize(
    "case",
    [
        "missing_corpus",
        "missing_queries",
        "unreadable_utf8",
        "corpus_crlf",
        "corpus_bom",
        "corpus_no_trailing_lf",
        "corpus_blank_line",
        "empty_corpus",
        "empty_queries",
        "extra_corpus_key",
        "duplicate_json_key",
        "wrong_query_columns",
        "non_string_text",
        "empty_doc_id",
        "doc_id_with_line_break",
        "duplicate_doc_id",
        "empty_query_id",
        "padded_query_id",
        "duplicate_query_id",
        "blank_query_text",
        "invalid_model",
    ],
)
def test_errors_invalid_input_preserve_existing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: str
) -> None:
    build_workspace(tmp_path)
    assert retrieval.run(tmp_path, "bm25") == 0
    capsys.readouterr()

    corpus_a50 = tmp_path / "data/processed/corpus_a50.jsonl"
    queries_csv = tmp_path / "data/gold_standard/queries.csv"
    model = "bm25"

    if case == "missing_corpus":
        corpus_a50.unlink()
    elif case == "missing_queries":
        queries_csv.unlink()
    elif case == "unreadable_utf8":
        corpus_a50.write_bytes(b"\xff\xfe\n")
    elif case == "corpus_crlf":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":"hi"}\r\n')
    elif case == "corpus_bom":
        corpus_a50.write_bytes(b'\xef\xbb\xbf{"doc_id":"d1","text":"hi"}\n')
    elif case == "corpus_no_trailing_lf":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":"hi"}')
    elif case == "corpus_blank_line":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":"hi"}\n\n')
    elif case == "empty_corpus":
        corpus_a50.write_bytes(b"")
    elif case == "empty_queries":
        queries_csv.write_bytes(b"query_id,query_text,information_need\n")
    elif case == "extra_corpus_key":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":"hi","extra":1}\n')
    elif case == "duplicate_json_key":
        corpus_a50.write_bytes(b'{"doc_id":"d1","doc_id":"d1","text":"hi"}\n')
    elif case == "wrong_query_columns":
        queries_csv.write_bytes(b"query_id,query_text\nQ1,red\n")
    elif case == "non_string_text":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":null}\n')
    elif case == "empty_doc_id":
        corpus_a50.write_bytes(b'{"doc_id":"   ","text":"hi"}\n')
    elif case == "doc_id_with_line_break":
        corpus_a50.write_bytes(b'{"doc_id":"d\\r1","text":"hi"}\n')
    elif case == "duplicate_doc_id":
        corpus_a50.write_bytes(b'{"doc_id":"d1","text":"a"}\n{"doc_id":"d1","text":"b"}\n')
    elif case == "empty_query_id":
        write_queries(queries_csv, [("", "red", "need")])
    elif case == "padded_query_id":
        write_queries(queries_csv, [("Q1 ", "red", "need")])
    elif case == "duplicate_query_id":
        write_queries(queries_csv, [("Q1", "red", "n1"), ("Q1", "blue", "n2")])
    elif case == "blank_query_text":
        write_queries(queries_csv, [("Q1", "   ", "need")])
    elif case == "invalid_model":
        model = "tfidf"

    before = snapshot_processed(tmp_path)
    code = retrieval.run(tmp_path, model)
    out = capsys.readouterr().out
    assert code == 2
    assert json.loads(out) == {"error": "invalid_input"}
    assert str(tmp_path) not in out
    assert snapshot_processed(tmp_path) == before


@pytest.mark.parametrize("field", ["doc_id", "text"])
def test_errors_unpaired_surrogate_in_corpus_returns_invalid_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], field: str
) -> None:
    build_workspace(tmp_path)
    assert retrieval.run(tmp_path, "bm25") == 0
    capsys.readouterr()

    # Keep all five corpora aligned on the same doc_id so alignment passes first.
    line = (
        b'{"doc_id":"\\ud800","text":"red"}\n'
        if field == "doc_id"
        else b'{"doc_id":"d1","text":"red \\ud800"}\n'
    )
    for key in ("a50", "b50", "c50", "a", "b"):
        (tmp_path / f"data/processed/corpus_{key}.jsonl").write_bytes(line)

    before = snapshot_processed(tmp_path)
    code = retrieval.run(tmp_path, "bm25")
    out = capsys.readouterr().out
    assert code == 2
    assert json.loads(out) == {"error": "invalid_input"}
    assert snapshot_processed(tmp_path) == before


def test_cli_invalid_model_prints_json_and_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    build_workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert retrieval.main(["--model", "tfidf"]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}


@pytest.mark.parametrize(
    ("model", "mismatch_target"), [("bm25", "c50"), ("bm25", "b"), ("dense", "b50")]
)
def test_errors_misaligned_corpora_preserve_existing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], model: str, mismatch_target: str
) -> None:
    build_workspace(tmp_path)
    sentinel = tmp_path / f"data/processed/rankings_{model}_a50.csv"
    sentinel.write_bytes(b"existing\n")
    path = tmp_path / f"data/processed/corpus_{mismatch_target}.jsonl"
    write_jsonl(path, [{"doc_id": "other_doc", "text": "different"}])

    before = snapshot_processed(tmp_path)
    enc = FakeEncoder({"red dragon": [1.0, 0.0]}, {"different": [1.0, 0.0]})
    code = retrieval.run(tmp_path, model, encoder=enc if model == "dense" else None)
    assert code == 2
    assert json.loads(capsys.readouterr().out) == {"error": "misaligned_corpora"}
    assert snapshot_processed(tmp_path) == before


def test_sample_outside_catalogue_is_misaligned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    catalogue = {"other": "red dragon"}
    build_workspace(tmp_path, full_docs={"a": catalogue, "b": catalogue})
    before = snapshot_processed(tmp_path)
    assert retrieval.run(tmp_path, "bm25") == 2
    assert json.loads(capsys.readouterr().out) == {"error": "misaligned_corpora"}
    assert snapshot_processed(tmp_path) == before


@pytest.mark.parametrize("failure_mode", ["missing_package", "loader_raises"])
def test_errors_model_unavailable_preserve_existing_files(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    failure_mode: str,
) -> None:
    build_workspace(tmp_path)
    (tmp_path / "data/processed/rankings_dense_a50.csv").write_bytes(b"existing\n")
    before = snapshot_processed(tmp_path)

    if failure_mode == "missing_package":
        monkeypatch.delitem(sys.modules, "sentence_transformers", raising=False)
        real_import = builtins.__import__

        def blocked_import(name, *args, **kwargs):
            if name == "sentence_transformers":
                raise ImportError("no dense group")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", blocked_import)
    else:

        def broken_loader(*args, **kwargs):
            raise OSError("cannot load model")

        monkeypatch.setitem(
            sys.modules,
            "sentence_transformers",
            types.SimpleNamespace(SentenceTransformer=broken_loader),
        )

    code = retrieval.run(tmp_path, "dense")
    assert code == 2
    assert json.loads(capsys.readouterr().out) == {"error": "model_unavailable"}
    assert snapshot_processed(tmp_path) == before


@pytest.mark.parametrize(
    "encoder",
    [
        FakeEncoder({}, {}, fail_on="encode_queries"),
        FakeEncoder({"red dragon": [1.0, 0.0]}, {}, fail_on="encode_documents"),
        FakeEncoder({}, {}, fail_on="count_tokens"),
        FakeEncoder([[0.0, 0.0]], [[1.0, 0.0]]),
        FakeEncoder([[1.0, float("nan")]], [[1.0, 0.0]]),
        FakeEncoder([[1.0, 0.0]], [[1.0, 0.0, 0.0]]),
        FakeEncoder([[1.0, 0.0]], [[1.0, 0.0]]),  # doc count mismatch (5 non-empty docs vs 1)
    ],
)
def test_errors_invalid_embedding_preserve_existing_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], encoder: FakeEncoder
) -> None:
    build_workspace(tmp_path, queries=[("Q1", "red dragon", "need")])
    (tmp_path / "data/processed/rankings_dense_a50.csv").write_bytes(b"existing\n")
    before = snapshot_processed(tmp_path)

    code = retrieval.run(tmp_path, "dense", encoder=encoder)
    assert code == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_embedding"}
    assert snapshot_processed(tmp_path) == before


def test_errors_write_error_preserves_previous_file_and_leaves_no_temp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    build_workspace(tmp_path)
    target = tmp_path / "data/processed/rankings_bm25_a50.csv"
    target.write_bytes(b"previous_version\n")
    before = snapshot_processed(tmp_path)

    real_replace = os.replace

    def failing_replace(src, dst):
        if Path(dst).name == "rankings_bm25_a50.csv":
            raise OSError("disk full")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", failing_replace)
    code = retrieval.run(tmp_path, "bm25")
    out = capsys.readouterr().out
    assert code == 1
    assert json.loads(out) == {"error": "write_error"}
    assert str(tmp_path) not in out
    assert target.read_bytes() == b"previous_version\n"
    assert snapshot_processed(tmp_path) == before


# --- Fixture consistency ---


def test_fixture_rankings_bm25_b50_matches_code() -> None:
    docs = retrieval._read_corpus(FIXTURES_DIR.resolve(), Path("corpus_b50.jsonl"))
    queries = {
        row["query_id"]: row["query_text"]
        for row in retrieval.downloader._read_rows(
            FIXTURES_DIR / "queries.csv", retrieval.QUERY_FIELDS
        )
    }
    expected = retrieval._format_rankings_csv(
        queries, retrieval.rank_bm25(docs, queries), "B50", "bm25"
    )
    actual = (FIXTURES_DIR / "rankings_bm25_b50.csv").read_bytes()
    assert actual == expected
