"""Independent contract tests for M8 retrieval evaluation."""

import csv
import hashlib
import json
import re
from pathlib import Path

import pytest

from books_scraping_ri import evaluation

GOLD = Path("data/gold_standard")
PROCESSED = Path("data/processed")
QUERIES = GOLD / "queries.csv"
SAMPLE = GOLD / "sample_50.csv"
QRELS = GOLD / "qrels_50.csv"
RANKING = PROCESSED / "rankings_bm25_a50.csv"
BY_QUERY = PROCESSED / "evaluation_by_query.csv"
MACRO = PROCESSED / "evaluation_macro.csv"
REPORT = PROCESSED / "evaluation_report.json"
SYSTEMS = (
    ("A50", "bm25"),
    ("B50", "bm25"),
    ("C50", "bm25"),
    ("A50", "dense"),
    ("B50", "dense"),
    ("C50", "dense"),
    ("A_full", "bm25"),
    ("B_full", "bm25"),
)
QUERY_ORDER = ("Q3", "Q1", "Q5", "Q2", "Q4")

# M8 §§3–4: ideal 3 + 1/log2(3) + 1/2 = 4.130929753571458.
GRADES = {"a": 2, "b": 1, "c": 1, "d": 0}


@pytest.mark.parametrize(
    ("ranking", "qrels", "precision", "ndcg", "counts", "coverage"),
    [
        # Three hits / 5, DCG equals ideal, and all four are judged.
        pytest.param("abcd", GRADES, 0.6, 1.0, (4, 4, 0), 1.0, id="perfect"),
        # Three hits / 5, (1/log2(3) + 1/2 + 3/log2(5)) / ideal.
        pytest.param("dcba", GRADES, 0.6, 0.586540941708542, (4, 4, 0), 1.0, id="reversed"),
        # One hit / 5, gain 3 / ideal, including two unretrieved grade-1 judgments.
        pytest.param("a", GRADES, 0.2, 0.726228761795406, (1, 1, 0), 1.0, id="short-missed-ideal"),
        # No hits / 5, zero gains and zero ideal; both retrieved rows are judged.
        pytest.param("fg", {"f": 0, "g": 0}, 0.0, 0.0, (2, 2, 0), 1.0, id="zero-idcg"),
        # No hits / 5, DCG 0 / positive ideal, and no retrieved rows.
        pytest.param("", GRADES, 0.0, 0.0, (0, 0, 0), 0.0, id="empty"),
        # Two hits / 5, (1 + 3/2) / ideal, and two judgments / three retrieved.
        pytest.param(
            "bxa",
            GRADES,
            0.4,
            0.605190634829505,
            (3, 2, 1),
            0.666666666666667,
            id="unjudged-in-middle",
        ),
        # Only rank 1 hits P@5; (3 + 1/log2(7) + 1/log2(11)) / ideal.
        pytest.param(
            "adefgbhijc",
            GRADES | dict.fromkeys("efghij", 0),
            0.2,
            0.882433793572581,
            (10, 10, 0),
            1.0,
            id="top-ten-ranks-six-and-ten",
        ),
        # Rank 11 earns no credit; DCG 0 / ideal 3, with ten judged rows at the cut.
        pytest.param(
            "bcdefghijka",
            dict.fromkeys("bcdefghijk", 0) | {"a": 2},
            0.0,
            0.0,
            (10, 10, 0),
            1.0,
            id="rank-eleven",
        ),
        # No judgments among the two retrieved, DCG 0 / positive ideal.
        pytest.param("xy", GRADES, 0.0, 0.0, (2, 0, 2), 0.0, id="all-unjudged"),
    ],
)
def test_metrics(ranking, qrels, precision, ndcg, counts, coverage):
    ranked_ids = list(ranking)
    assert evaluation.precision_at_5(ranked_ids, qrels) == pytest.approx(precision)
    assert evaluation.ndcg_at_10(ranked_ids, qrels) == pytest.approx(ndcg)
    retrieved, judged, unjudged = counts
    assert evaluation.evaluate_ranking(ranked_ids, qrels) == {
        "precision_at_5": pytest.approx(precision),
        "ndcg_at_10": pytest.approx(ndcg),
        "retrieved_at_10": retrieved,
        "judged_at_10": judged,
        "unjudged_at_10": unjudged,
        "judged_coverage_at_10": pytest.approx(coverage),
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream, lineterminator="\n").writerows(rows)


@pytest.fixture
def project(tmp_path):
    """Build one complete local project conforming to M8 §2 and dictionary §§5–7."""
    (tmp_path / GOLD).mkdir(parents=True)
    (tmp_path / PROCESSED).mkdir()
    urls = [
        f"https://books.toscrape.com/catalogue/fictional-book_{number}/index.html"
        for number in range(1, 52)
    ]
    catalog = sorted(
        (f"book_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:12]}", url) for url in urls
    )
    sample = catalog[:50]
    d1, d2, d3, d4, d5, d6, d7, d8, d9 = [doc_id for doc_id, _ in sample[:9]]
    outside = catalog[-1][0]
    topics = ("poetry", "astronomy", "botany", "migration", "theatre")
    write_csv(
        tmp_path / QUERIES,
        [("query_id", "query_text", "information_need")]
        + [
            (qid, f"books about {topic}", f"Find books covering {topic}.")
            for qid, topic in zip(QUERY_ORDER, topics, strict=True)
        ],
    )
    write_csv(
        tmp_path / SAMPLE,
        [("doc_id", "source_url", "annotator")]
        + [(doc_id, url, "A" if i < 25 else "B") for i, (doc_id, url) in enumerate(sample)],
    )
    positive = {"Q1": {d1: 2, d2: 1, d3: 1}, "Q2": {d4: 1}, "Q4": {d6: 2}, "Q5": {d9: 1}}
    write_csv(
        tmp_path / QRELS,
        [("query_id", "doc_id", "relevance")]
        + [
            (qid, doc_id, positive.get(qid, {}).get(doc_id, 0))
            for qid in QUERY_ORDER
            for doc_id, _ in sample
        ],
    )
    for corpus in ("a", "b", "a50", "b50", "c50"):
        documents = sample if corpus.endswith("50") else catalog
        with (tmp_path / PROCESSED / f"corpus_{corpus}.jsonl").open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            for doc_id, _ in documents:
                stream.write(json.dumps({"doc_id": doc_id, "text": "Fictional book"}) + "\n")

    for corpus, model in SYSTEMS:
        full = corpus.endswith("_full")
        rankings = {
            "Q1": [d2, outside, d1] if full else [d7, d8, d9, d1, d3],
            "Q2": [outside] if full else [d5, d4],
            "Q3": [d4],
            "Q4": [d6],
        }
        rows = [("query_id", "doc_id", "rank", "score", "corpus", "model")]
        for qid, ranked in rankings.items():
            for rank, doc_id in enumerate(ranked, start=1):
                score = 0 if qid == "Q1" and rank == 2 else 1 - rank
                rows.append((qid, doc_id, str(rank), f"{score:.6f}", corpus, model))
        write_csv(tmp_path / PROCESSED / f"rankings_{model}_{corpus.lower()}.csv", rows)
    return tmp_path


def snapshot(root):
    return {path.relative_to(root): path.read_bytes() for path in root.rglob("*") if path.is_file()}


def check_csv(content, expected):
    assert not content.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in content
    assert content.endswith(b"\n")
    assert content.decode("utf-8").splitlines() == expected


def test_run_and_main(project):
    """M8 §§2–4, 6: ordered results, fixed decimals, macro, hashes and reproducibility."""
    inputs = snapshot(project)
    assert evaluation.run(project) == 0
    first = snapshot(project)
    assert first.keys() - inputs.keys() == {BY_QUERY, MACRO, REPORT}
    assert {path: first[path] for path in inputs} == inputs
    assert evaluation.main(["--project-root", str(project)]) == 0
    assert snapshot(project) == first

    by_query = [
        "query_id,corpus,model,precision_at_5,ndcg_at_10,retrieved_at_10,judged_at_10,"
        "unjudged_at_10,judged_coverage_at_10"
    ]
    macro = [
        "corpus,model,query_count,mean_precision_at_5,mean_ndcg_at_10,mean_judged_coverage_at_10,"
        "retrieved_at_10,judged_at_10,unjudged_at_10"
    ]
    for corpus, model in SYSTEMS:
        full = corpus.endswith("_full")
        # Q1: same ideal 4.130929753571458 and 2/5 hits in both experiments.
        # Sample DCG 3/log2(5) + 1/log2(6); full DCG 1 + 3/2, with coverage 2/3.
        q1 = "0.400000,0.605191,3,2,1,0.666667" if full else "0.400000,0.406418,5,5,0,1.000000"
        # Q2: sample gain 1/log2(3), ideal 1; full retrieves only an unjudged row.
        q2 = "0.000000,0.000000,1,0,1,0.000000" if full else "0.200000,0.630930,2,2,0,1.000000"
        results = (
            "0.000000,0.000000,1,1,0,1.000000",  # Q3: sole zero-IDCG query, judged grade 0.
            q1,
            "0.000000,0.000000,0,0,0,0.000000",  # Q5: no rows, but a positive ideal.
            q2,
            "0.200000,1.000000,1,1,0,1.000000",  # Q4: 1/5 hit, gain 3 / ideal 3.
        )
        by_query.extend(
            f"{qid},{corpus},{model},{result}"
            for qid, result in zip(QUERY_ORDER, results, strict=True)
        )
        # Sample: 0.8/5, (0.406417581902... + 0.630929753571... + 1)/5, 4/5.
        # Full: 0.6/5, (0.605190634830... + 1)/5, (1 + 2/3 + 1)/5.
        means = "0.120000,0.321038,0.533333,6,4,2" if full else "0.160000,0.407469,0.800000,9,9,0"
        macro.append(f"{corpus},{model},5,{means}")
    check_csv(first[BY_QUERY], by_query)
    check_csv(first[MACRO], macro)

    report = first[REPORT].decode("utf-8")
    assert isinstance(json.loads(report), dict)
    assert re.findall(r'"idcg_zero_query_count"\s*:\s*([^,}\s]+)', report) == ["1"]
    for content in (*inputs.values(), first[BY_QUERY], first[MACRO]):
        assert hashlib.sha256(content).hexdigest() in report
    assert_no_local_path(report, project)


def assert_no_local_path(message, root):
    for local_path in (str(root), root.as_posix(), json.dumps(str(root))[1:-1]):
        assert local_path.casefold() not in message.casefold()


# M8 §3 and dictionary §§5–7: rows are indexed from the header (CSV) or first line (JSONL).
@pytest.mark.parametrize(
    ("file", "row", "column", "value"),
    [
        pytest.param(QRELS, 1, None, 1, id="qrels-duplicate-pair"),
        pytest.param(QRELS, 1, None, None, id="qrels-missing-pair"),
        pytest.param(QRELS, 1, 2, "3", id="qrels-invalid-grade"),
        pytest.param(QRELS, 1, 2, "1.0", id="qrels-nonliteral-grade"),
        pytest.param(QRELS, 1, 0, "Q99", id="qrels-foreign-query"),
        pytest.param(QRELS, 1, 1, "book_ffffffffffff", id="qrels-foreign-doc"),
        pytest.param(QUERIES, 1, None, 1, id="queries-duplicate"),
        pytest.param(QUERIES, 1, 0, "Q01", id="queries-invalid-id"),
        pytest.param(QUERIES, 1, 2, "", id="queries-empty-intent"),
        pytest.param(SAMPLE, 1, 0, 2, id="sample-duplicate-id"),
        pytest.param(SAMPLE, 1, None, None, id="sample-missing-id"),
        pytest.param(SAMPLE, 1, 2, "B", id="sample-unbalanced-annotators"),
        pytest.param(PROCESSED / "corpus_a50.jsonl", 0, None, 0, id="sample-corpus-duplicate"),
        pytest.param(PROCESSED / "corpus_b50.jsonl", 0, None, None, id="sample-corpus-missing-id"),
        pytest.param(PROCESSED / "corpus_b.jsonl", 50, None, None, id="full-corpus-mismatch"),
        pytest.param(RANKING, 2, 1, 1, id="ranking-duplicate-doc"),
        pytest.param(RANKING, 2, 2, "1", id="ranking-duplicate-rank"),
        pytest.param(RANKING, 2, None, None, id="ranking-rank-gap"),
        pytest.param(RANKING, 5, 2, "11", id="ranking-rank-outside-cut"),
        pytest.param(RANKING, 2, 3, "0e0", id="ranking-malformed-score"),
        pytest.param(RANKING, 2, 3, "NaN", id="ranking-nonfinite-score"),
        pytest.param(RANKING, 2, 3, "-0.000000", id="ranking-negative-zero"),
        pytest.param(RANKING, 7, 3, "0.000000", id="ranking-reversed-tie"),
        pytest.param(RANKING, 1, 4, "B50", id="ranking-wrong-corpus"),
        pytest.param(RANKING, 1, 5, "dense", id="ranking-wrong-model"),
        pytest.param(RANKING, 1, 1, "book_ffffffffffff", id="ranking-foreign-doc"),
        pytest.param(RANKING, 1, 0, "Q99", id="ranking-foreign-query"),
        pytest.param(RANKING, None, None, None, id="ranking-missing-file"),
    ],
)
def test_invalid_input(project, capsys, file, row, column, value):
    path = project / file
    if row is None:
        path.unlink()
    elif column is None:
        lines = path.read_bytes().splitlines(keepends=True)
        if value is None:
            del lines[row]
        else:
            lines.insert(row, lines[value])
        path.write_bytes(b"".join(lines))
    else:
        with path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        rows[row][column] = rows[value][column] if isinstance(value, int) else value
        write_csv(path, rows)

    inputs = snapshot(project)
    assert evaluation.main(["--project-root", str(project)]) == 2
    assert snapshot(project) == inputs
    captured = capsys.readouterr()
    message = captured.out + captured.err
    assert "invalid_input" in message
    assert_no_local_path(message, project)


def test_write_error(project, capsys):
    """M8 §3: a destination occupied by a directory produces write_error."""
    (project / BY_QUERY).mkdir()
    assert evaluation.main(["--project-root", str(project)]) == 1
    captured = capsys.readouterr()
    message = captured.out + captured.err
    assert "write_error" in message
    assert_no_local_path(message, project)


@pytest.mark.parametrize("file", [QUERIES, SAMPLE, QRELS, RANKING])
@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param(b"", b"\xef\xbb\xbf", id="bom"),
        pytest.param(b"\n", b"\r\n", id="crlf"),
        pytest.param(b"_id,", b"_ID,", id="header"),
    ],
)
def test_strict_csv_format(project, file, old, new):
    """M8 §3: exact header and strict UTF-8/LF in every input CSV."""
    path = project / file
    path.write_bytes(path.read_bytes().replace(old, new, 1))
    inputs = snapshot(project)
    assert evaluation.main(["--project-root", str(project)]) == 2
    assert snapshot(project) == inputs
