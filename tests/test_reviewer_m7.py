"""Independent reviewer B: synthetic examples, no qrels or real rankings."""

import csv
import io
import json
import re
from pathlib import Path

import pytest

from books_scraping_ri import retrieval


def test_bm25_hand_calculation_and_absent_terms() -> None:
    # N=5, average length 6/5 (including the empty document).
    # df(meteor)=2: IDF=ln(3.5/2.5)=0.3364722366.
    # Both matching lengths are 2, so K=1.5*(0.25+0.75*2/1.2)=2.25.
    # tf=2 -> IDF*5/4.25=0.395850; tf=1 -> IDF*2.5/3.25=0.258825.
    documents = {
        "d_z": "meteor meteor",
        "d_a": "meteor orbit",
        "d_b": "orbit",
        "d_empty": "",
        "d_h": "harbor",
    }
    queries = {"Q2": "The METEOR!", "Q1": "comet", "Q3": "the and"}
    assert retrieval.rank_bm25(documents, queries) == {
        "Q2": [("d_z", 0.395850), ("d_a", 0.258825)],
        "Q1": [],
        "Q3": [],
    }
    assert retrieval.rank_bm25(dict(reversed(list(documents.items()))), queries) == (
        retrieval.rank_bm25(documents, queries)
    )


def test_bm25_keeps_zero_and_negative_scores_only_with_match() -> None:
    # IDF of "tide" in exactly half the corpus is ln(2.5/2.5)=0.
    assert retrieval.rank_bm25(
        {"z": "tide", "y": "reef", "a": "tide", "b": "sand"},
        {"Q1": "tide"},
    ) == {"Q1": [("a", 0.0), ("z", 0.0)]}

    # One-document corpus: epsilon*ln(0.5/1.5)=-0.274653.
    assert retrieval.rank_bm25({"d": "reef"}, {"Q1": "reef", "Q2": "sky"}) == {
        "Q1": [("d", -0.274653)],
        "Q2": [],
    }


def test_bm25_tie_cutoff_independent_of_insertion_order() -> None:
    ids = [f"d{i:02}" for i in range(12)]
    docs = {doc_id: "nebula" for doc_id in reversed(ids)}
    ranking = retrieval.rank_bm25(docs, {"Q1": "nebula"})["Q1"]
    assert [doc_id for doc_id, _ in ranking] == ids[:10]
    assert len({score for _, score in ranking}) == 1


class FixedEncoder:
    """Each synthetic word uses a whole window; return unnormalized vectors."""

    def count_tokens(self, text: str) -> int:
        return 248 * len(text.split())

    def encode_queries(self, texts: list[str]) -> list[list[float]]:
        return [[0.0, 4.0] if text == "nomatch" else [4.0, 0.0] for text in texts]

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = {
            "high": [3.0, 4.0],
            "slightly": [3.000001, 4.0],
            "low": [0.0, 5.0],
            "negative": [-2.0, 0.0],
        }
        return [vectors[text] for text in texts]


def test_dense_best_window_rounded_ties_and_negative_neighbors() -> None:
    # C(q,[3,4])=3/5=.6. C(q,[3.000001,4]) rounds to .6 too,
    # so d_a must precede d_z despite its unrounded score being lower.
    docs = {
        "d_z": "slightly",
        "d_a": "low high",
        "d_b": "high low",
        "d_n": "negative",
        "d_e": " \n ",
    }
    results = {"Q1": [("d_a", 0.600000), ("d_b", 0.600000), ("d_z", 0.600000), ("d_n", -1.000000)]}
    assert retrieval.rank_dense(docs, {"Q1": "unrelated"}, FixedEncoder()) == results
    assert (
        retrieval.rank_dense(
            dict(reversed(list(docs.items()))), {"Q1": "unrelated"}, FixedEncoder()
        )
        == results
    )


def test_all_empty_documents_return_query_entries() -> None:
    docs = {"x": "", "y": "\t\n "}
    queries = {"Q1": "nebula", "Q2": "comet"}
    assert retrieval.rank_bm25(docs, queries) == {"Q1": [], "Q2": []}
    assert retrieval.rank_dense(docs, queries, FixedEncoder()) == {"Q1": [], "Q2": []}
    assert retrieval.rank_bm25({"x": "the and", "y": "!"}, queries) == {
        "Q1": [],
        "Q2": [],
    }


def _write_corpus(root: Path, name: str, docs: dict[str, str]) -> None:
    path = root / f"data/processed/corpus_{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(
        json.dumps({"doc_id": doc_id, "text": text}) + "\n" for doc_id, text in docs.items()
    )
    path.write_bytes(payload.encode("utf-8"))


def _inputs(root: Path, *, reverse: bool = False, dense: bool = False) -> None:
    docs = (
        {"z": "slightly", "a": "low high", "empty": ""}
        if dense
        else {"z": "meteor", "a": "meteor", "empty": ""}
    )
    docs_full = {**docs, "extra": "harbor"}
    for name in ("a50", "b50", "c50", "a", "b"):
        entries = list((docs if name.endswith("50") else docs_full).items())
        _write_corpus(root, name, dict(reversed(entries)) if reverse else dict(entries))
    queries = root / "data/gold_standard/queries.csv"
    queries.parent.mkdir(parents=True, exist_ok=True)
    queries.write_bytes(
        b"query_id,query_text,information_need\nQ2,meteor,the documentation is not a query\n"
        b"Q1,nomatch,ignored\n"
    )


def _snapshot_rankings(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in (root / "data/processed").glob("rankings_*.csv")}


@pytest.mark.parametrize("model", ["bm25", "dense"])
def test_run_csv_reproducibility_short_rankings_and_query_order(
    tmp_path: Path, model: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _inputs(tmp_path, dense=model == "dense")
    encoder = FixedEncoder() if model == "dense" else None
    assert retrieval.run(tmp_path, model, encoder) == 0
    before = _snapshot_rankings(tmp_path)
    corpora = (
        ["a50", "b50", "c50"] if model == "dense" else ["a50", "b50", "c50", "a_full", "b_full"]
    )
    assert {path.name for path in before} == {f"rankings_{model}_{name}.csv" for name in corpora}
    stderr = capsys.readouterr().err
    assert f"warning: {model} A50 Q2 returned 2 results" in stderr
    assert f"warning: {model} A50 Q1 returned {2 if model == 'dense' else 0} results" in stderr
    for path, payload in before.items():
        assert payload.endswith(b"\n")
        assert b"\r" not in payload and not payload.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8"))))
        assert list(rows[0]) == ["query_id", "doc_id", "rank", "score", "corpus", "model"]
        q2 = [row for row in rows if row["query_id"] == "Q2"]
        assert [(row["doc_id"], row["rank"]) for row in q2] == [("a", "1"), ("z", "2")]
        assert all(re.fullmatch(r"-?\d+\.\d{6}", row["score"]) for row in rows)
        if model == "bm25":
            # Sample: N=3, df=2, negative IDF floor .25*ln(1.5/2.5).
            # avgdl=2/3; tf=1 and L=1 -> multiplier 2.5/3.0625.
            # Full: N=4, df=2 and IDF=0, independent of sample statistics.
            expected_score = "0.000000" if "_full" in path.name else "-0.104250"
            assert [row["score"] for row in q2] == [expected_score, expected_score]
        else:
            assert [row["score"] for row in q2] == ["0.600000", "0.600000"]
            q1 = [row for row in rows if row["query_id"] == "Q1"]
            assert [(row["doc_id"], row["score"]) for row in q1] == [
                ("a", "1.000000"),
                ("z", "0.800000"),
            ]
        assert all(row["model"] == model for row in rows)
        assert [row["query_id"] for row in rows] == (
            ["Q2", "Q2", "Q1", "Q1"] if model == "dense" else ["Q2", "Q2"]
        )
        expected_name = f"rankings_{model}_{rows[0]['corpus'].lower()}.csv"
        assert path.name == expected_name
    _inputs(tmp_path, reverse=True, dense=model == "dense")
    assert retrieval.run(tmp_path, model, encoder) == 0
    assert _snapshot_rankings(tmp_path) == before


@pytest.mark.parametrize(
    "changed,docs,expected",
    [
        ("c50", {"z": "meteor", "a": "meteor", "another": ""}, "misaligned_corpora"),
        ("b", {"z": "meteor", "a": "meteor", "empty": "", "different": ""}, "misaligned_corpora"),
        ("a", {"z": "meteor", "a": "meteor"}, "misaligned_corpora"),
        ("b50", {"z": "meteor", "a": "meteor", " bad": ""}, "invalid_input"),
        ("b50", {"z": "meteor", "a": "meteor", "bad\nline": ""}, "invalid_input"),
    ],
)
def test_misalignment_or_invalid_id_keeps_all_previous_rankings(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    changed: str,
    docs: dict[str, str],
    expected: str,
) -> None:
    _inputs(tmp_path)
    assert retrieval.run(tmp_path, "bm25") == 0
    old = _snapshot_rankings(tmp_path)
    capsys.readouterr()
    _write_corpus(tmp_path, changed, docs)
    assert retrieval.run(tmp_path, "bm25") == 2
    assert json.loads(capsys.readouterr().out) == {"error": expected}
    assert _snapshot_rankings(tmp_path) == old


def test_catalogue_must_contain_sample_even_if_full_pair_aligned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _inputs(tmp_path)
    for name in ("a", "b"):
        _write_corpus(tmp_path, name, {"z": "meteor", "a": "meteor"})
    assert retrieval.run(tmp_path, "bm25") == 2
    assert json.loads(capsys.readouterr().out) == {"error": "misaligned_corpora"}
    assert _snapshot_rankings(tmp_path) == {}


class FailingEncoder(FixedEncoder):
    def __init__(self) -> None:
        self.calls = 0

    def encode_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.calls == 2:
            return [[float("nan"), 0.0] for _ in texts]
        return super().encode_documents(texts)


def test_invalid_dense_embedding_preserves_all_previous_outputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _inputs(tmp_path, dense=True)
    assert retrieval.run(tmp_path, "dense", FixedEncoder()) == 0
    for path in _snapshot_rankings(tmp_path):
        # Distinguishable preexisting bytes make a premature write detectable
        # even if a successful ranking would otherwise have the same values.
        path.write_bytes(b"previous output\n")
    before = _snapshot_rankings(tmp_path)
    capsys.readouterr()
    failing = FailingEncoder()
    assert retrieval.run(tmp_path, "dense", failing) == 2
    assert failing.calls == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_embedding"}
    assert _snapshot_rankings(tmp_path) == before
