"""Developer M8 tests using only invented data; no network or retrieval/model."""

import csv
import hashlib
import json
import math
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from books_scraping_ri import evaluation as m8

OUTPUTS = ("evaluation_by_query.csv", "evaluation_macro.csv", "evaluation_report.json")
IDS = [f"d{i:02}" for i in range(1, 51)]
EXTRAS = ["outside-a", "outside-b"]
QUERIES = ["Q3", "Q1", "Q5", "Q2", "Q4"]
SYSTEMS = (
    ("bm25", "A50", "a50"),
    ("bm25", "B50", "b50"),
    ("bm25", "C50", "c50"),
    ("dense", "A50", "a50"),
    ("dense", "B50", "b50"),
    ("dense", "C50", "c50"),
    ("bm25", "A_full", "a_full"),
    ("bm25", "B_full", "b_full"),
)
RANK_HEADER = ("query_id", "doc_id", "rank", "score", "corpus", "model")
IDEAL = 3 + 1 / math.log2(3)
INVERTED = (1 / math.log2(3) + 3 / math.log2(4)) / IDEAL
UNJUDGED_FIRST = (3 / math.log2(3) + 1 / math.log2(4)) / IDEAL
LAST_RANK = 1 / math.log2(11)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("M8 tests must not use the network")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def write_csv(path: Path, fields: tuple, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
    )


def ranking_path(root: Path, model: str = "bm25", suffix: str = "a50") -> Path:
    return root / "data/processed" / f"rankings_{model}_{suffix}.csv"


def project(root: Path) -> Path:
    gold = root / "data/gold_standard"
    processed = root / "data/processed"
    write_csv(
        gold / "queries.csv",
        ("query_id", "query_text", "information_need"),
        [
            {"query_id": q, "query_text": f"Fictitious intent {q}", "information_need": "Synthetic"}
            for q in QUERIES
        ],
    )
    write_csv(
        gold / "sample_50.csv",
        ("doc_id", "source_url", "annotator"),
        [
            {
                "doc_id": doc_id,
                "source_url": f"https://example.invalid/{doc_id}",
                "annotator": "A" if i < 25 else "B",
            }
            for i, doc_id in enumerate(IDS)
        ],
    )
    nonzero = {
        "Q1": {"d01": 2, "d02": 1},
        "Q2": {},
        "Q3": {"d04": 2, "d05": 1},
        "Q4": {"d06": 2, "d07": 1},
        "Q5": {"d08": 2},
    }
    write_csv(
        gold / "qrels_50.csv",
        ("query_id", "doc_id", "relevance"),
        [
            {"query_id": q, "doc_id": d, "relevance": nonzero[q].get(d, 0)}
            for q in QUERIES
            for d in IDS
        ],
    )
    for suffix in ("a", "b", "a50", "b50", "c50"):
        docs = [*IDS, *EXTRAS] if suffix in ("a", "b") else IDS
        write_jsonl(
            processed / f"corpus_{suffix}.jsonl",
            [{"doc_id": d, "text": "" if d == "d50" else f"Invented text {d}"} for d in docs],
        )
    for model, corpus, suffix in SYSTEMS:
        full = suffix in ("a_full", "b_full")
        rankings = {
            "Q1": (
                ["outside-a", "d01", "d02", "d03", "outside-b"] if full else ["d01", "d02", "d03"]
            ),
            "Q2": ["outside-a", "d03"] if full else ["d03"],
            "Q3": [],  # Missing query despite positive judged gains.
            "Q4": ["outside-a", "d07", "d06"] if full else ["d02", "d07", "d06"],
            "Q5": [*IDS[8:17], "d08"],  # Sole relevant document at rank 10.
        }
        if (model, corpus) == ("dense", "C50"):
            rankings = {q: [] for q in QUERIES}
        rows = [
            {
                "query_id": q,
                "doc_id": d,
                "rank": rank,
                "score": f"{11 - rank:.6f}",
                "corpus": corpus,
                "model": model,
            }
            for q in reversed(QUERIES)  # Physical query order is immaterial.
            for rank, d in enumerate(rankings[q], 1)
        ]
        write_csv(ranking_path(root, model, suffix), RANK_HEADER, rows)
    return root


@pytest.fixture
def dataset(tmp_path):
    return project(tmp_path)


def snapshots(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in (root / "data").rglob("*")
        if p.is_file()
    }


def outputs(root: Path) -> dict[str, bytes]:
    return {
        name: (root / "data/processed" / name).read_bytes()
        for name in OUTPUTS
        if (root / "data/processed" / name).exists()
    }


def per_query(root: Path, corpus: str, model: str, query: str) -> dict:
    return next(
        row
        for row in read_csv(root / "data/processed/evaluation_by_query.csv")
        if (row["corpus"], row["model"], row["query_id"]) == (corpus, model, query)
    )


def test_hand_calculated_perfect_inverted_short_and_empty():
    qrels = {"a": 2, "b": 1, "c": 0}
    assert m8.precision_at_5(["a", "b", "c"], qrels) == 2 / 5
    assert m8.ndcg_at_10(["a", "b", "c"], qrels) == 1
    assert m8.ndcg_at_10(["c", "b", "a"], qrels) == pytest.approx(0.58688267143572)
    assert m8.ndcg_at_10(["a"], qrels) == pytest.approx(0.8262346571285599)
    assert m8.precision_at_5(["a"], qrels) == 1 / 5
    assert m8.precision_at_5([], qrels) == 0
    assert m8.ndcg_at_10([], qrels) == 0


def test_idcg_all_judgments_not_only_retrieved():
    qrels = {"a": 2, "b": 1, "c": 0}
    assert m8.ndcg_at_10(["b"], qrels) == pytest.approx(1 / IDEAL)
    assert m8.ndcg_at_10(["c"], {"c": 0, "b": 0}) == 0
    assert m8.evaluate_ranking(["c"], {"c": 0})["judged_at_10"] == 1


def test_cuts_and_grade_two_counts_once():
    ranking = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k"]
    assert m8.precision_at_5(ranking, {"f": 2}) == 0
    assert m8.precision_at_5(ranking, {"a": 2, "f": 1}) == 0.2
    assert m8.ndcg_at_10(ranking, {"j": 2}) == pytest.approx(LAST_RANK)
    assert m8.ndcg_at_10(ranking, {"k": 2}) == 0
    assert m8.evaluate_ranking(ranking, {"k": 2})["retrieved_at_10"] == 10


def test_unknown_ids_keep_original_positions():
    qrels = {"a": 2, "b": 1, "c": 0}
    result = m8.evaluate_ranking(["x", "a", "b", "c", "y"], qrels)
    assert result == {
        "precision_at_5": 0.4,
        "ndcg_at_10": pytest.approx(0.6590018048024133),
        "retrieved_at_10": 5,
        "judged_at_10": 3,
        "unjudged_at_10": 2,
        "judged_coverage_at_10": 0.6,
    }
    assert m8.evaluate_ranking(["x", "y"], qrels) == {
        "precision_at_5": 0.0,
        "ndcg_at_10": 0.0,
        "retrieved_at_10": 2,
        "judged_at_10": 0,
        "unjudged_at_10": 2,
        "judged_coverage_at_10": 0.0,
    }
    assert m8.evaluate_ranking([], qrels)["judged_coverage_at_10"] == 0


def test_every_system_query_macro_report_and_frozen_bytes(dataset, capsys):
    before = snapshots(dataset)
    assert m8.main(["--project-root", str(dataset)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["counts"]["idcg_zero_query_count"] == 1
    rows = read_csv(dataset / "data/processed/evaluation_by_query.csv")
    macros = read_csv(dataset / "data/processed/evaluation_macro.csv")
    assert list(rows[0]) == list(m8.QUERY_OUTPUT_FIELDS)
    assert list(macros[0]) == list(m8.MACRO_OUTPUT_FIELDS)
    assert [(r["model"], r["corpus"], r["query_id"]) for r in rows] == [
        (model, corpus, query) for model, corpus, _ in SYSTEMS for query in QUERIES
    ]
    assert [(r["model"], r["corpus"]) for r in macros] == [(m, c) for m, c, _ in SYSTEMS]
    assert all(r["query_count"] == "5" for r in macros)
    sample = per_query(dataset, "A50", "bm25", "Q1")
    assert sample["precision_at_5"] == "0.400000"
    assert sample["ndcg_at_10"] == "1.000000"
    assert sample["judged_at_10"] == "3"
    assert sample["judged_coverage_at_10"] == "1.000000"
    no_results = per_query(dataset, "A50", "bm25", "Q3")
    assert all(no_results[k] == "0" for k in m8.COUNT_FIELDS)
    assert all(no_results[k] == "0.000000" for k in m8.METRIC_FIELDS)
    zero_idcg = per_query(dataset, "B50", "bm25", "Q2")
    assert zero_idcg["ndcg_at_10"] == zero_idcg["precision_at_5"] == "0.000000"
    assert zero_idcg["judged_at_10"] == "1"
    full = per_query(dataset, "A_full", "bm25", "Q1")
    assert full["precision_at_5"] == "0.400000"
    assert full["ndcg_at_10"] == "0.659002"
    assert (full["retrieved_at_10"], full["judged_at_10"], full["unjudged_at_10"]) == (
        "5",
        "3",
        "2",
    )
    assert full["judged_coverage_at_10"] == "0.600000"
    assert per_query(dataset, "A_full", "bm25", "Q4")["judged_coverage_at_10"] == "0.666667"
    assert per_query(dataset, "B50", "dense", "Q5")["ndcg_at_10"] == f"{LAST_RANK:.6f}"
    assert macros[0]["mean_precision_at_5"] == "0.160000"
    assert macros[0]["mean_ndcg_at_10"] == f"{(1 + INVERTED + LAST_RANK) / 5:.6f}"
    assert macros[0]["mean_judged_coverage_at_10"] == "0.800000"
    assert macros[5]["mean_precision_at_5"] == "0.000000"  # Header-only C50/dense.
    assert macros[5]["mean_ndcg_at_10"] == "0.000000"
    assert macros[5]["mean_judged_coverage_at_10"] == "0.000000"
    assert macros[6]["mean_precision_at_5"] == "0.160000"
    assert macros[6]["mean_ndcg_at_10"] == f"{(UNJUDGED_FIRST + INVERTED + LAST_RANK) / 5:.6f}"
    assert macros[6]["mean_judged_coverage_at_10"] == f"{(0.6 + 0.5 + 2 / 3 + 1) / 5:.6f}"

    published = outputs(dataset)
    report = json.loads(published["evaluation_report.json"])
    assert report["counts"]["query_count"] == 5
    assert report["counts"]["qrels_rows"] == 250
    assert report["counts"]["sample_documents"] == 50
    assert report["counts"]["full_documents"] == 52
    assert report["counts"]["idcg_zero_query_count"] == 1
    assert report["counts"]["by_query_rows"] == 40
    assert report["counts"]["macro_rows"] == 8
    assert report["counts"]["ranking_rows"]["dense_c50"] == 0
    assert (
        report["metric_policy"]["full_ndcg"]
        == "partial_sample_normalized_not_guaranteed_lower_bound"
    )
    assert report["input_sha256"] == {
        name: hashlib.sha256(content).hexdigest() for name, content in before.items()
    }
    assert report["output_sha256"] == {
        name: hashlib.sha256(published[name]).hexdigest() for name in OUTPUTS[:2]
    }
    assert m8.main(["--project-root", str(dataset)]) == 0
    assert outputs(dataset) == published
    assert all((dataset / name).read_bytes() == content for name, content in before.items())


def test_finite_negative_and_tie_order_are_valid(dataset):
    path = ranking_path(dataset)
    rows = [
        {
            "query_id": "Q1",
            "doc_id": "d01",
            "rank": 1,
            "score": "-0.500000",
            "corpus": "A50",
            "model": "bm25",
        },
        {
            "query_id": "Q1",
            "doc_id": "d02",
            "rank": 2,
            "score": "-0.500000",
            "corpus": "A50",
            "model": "bm25",
        },
        {
            "query_id": "Q1",
            "doc_id": "d03",
            "rank": 3,
            "score": "-2.000000",
            "corpus": "A50",
            "model": "bm25",
        },
    ]
    write_csv(path, RANK_HEADER, rows)
    assert m8.run(dataset) == 0
    assert per_query(dataset, "A50", "bm25", "Q1")["ndcg_at_10"] == "1.000000"


@pytest.mark.parametrize(
    ("mutation", "score"),
    [
        ("rank", "0"),
        ("rank", "11"),
        ("rank", "01"),
        ("rank", "2"),
        ("score", "NaN"),
        ("score", "inf"),
        ("score", "1e3"),
        ("score", "1.00000"),
        ("score", "-0.000000"),
        ("score", "9" * 400 + ".000000"),
        ("query_id", "Q999"),
        ("doc_id", "outside-a"),
        ("doc_id", "absent"),
        ("corpus", "B50"),
        ("model", "dense"),
    ],
)
def test_invalid_ranking_rows_fail_without_writing(dataset, mutation, score):
    path = ranking_path(dataset)
    rows = read_csv(path)
    # Q1 first recorded result has rank 1; edit it while keeping the other rows.
    row = next(r for r in rows if r["query_id"] == "Q1" and r["rank"] == "1")
    row[mutation] = score
    write_csv(path, RANK_HEADER, rows)
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize("mutation", ["gap", "duplicate_doc", "wrong_score_order", "wrong_tie"])
def test_invalid_ranking_sequence_fails(dataset, mutation):
    path = ranking_path(dataset)
    rows = read_csv(path)
    query_rows = [r for r in rows if r["query_id"] == "Q1"]
    if mutation == "gap":
        rows.remove(query_rows[1])
    elif mutation == "duplicate_doc":
        query_rows[1]["doc_id"] = query_rows[0]["doc_id"]
    elif mutation == "wrong_score_order":
        query_rows[1]["score"] = "99.000000"
    else:
        query_rows[0]["score"] = query_rows[1]["score"]
        query_rows[0]["doc_id"], query_rows[1]["doc_id"] = (
            query_rows[1]["doc_id"],
            query_rows[0]["doc_id"],
        )
    write_csv(path, RANK_HEADER, rows)
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize(
    "mutation",
    [
        "missing",
        "duplicate",
        "foreign_query",
        "foreign_doc",
        "wrong_grade",
        "decimal_grade",
        "blank_grade",
    ],
)
def test_qrels_are_exact_cartesian_product(dataset, mutation):
    path = dataset / "data/gold_standard/qrels_50.csv"
    rows = read_csv(path)
    if mutation == "missing":
        rows.pop()
    elif mutation == "duplicate":
        rows.append(rows[0].copy())
    elif mutation == "foreign_query":
        rows[0]["query_id"] = "Q999"
    elif mutation == "foreign_doc":
        rows[0]["doc_id"] = "outside-a"
    else:
        rows[0]["relevance"] = {"wrong_grade": "3", "decimal_grade": "1.0", "blank_grade": ""}[
            mutation
        ]
    write_csv(path, ("query_id", "doc_id", "relevance"), rows)
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize("mutation", ["duplicate", "too_few", "bad_id", "blank_text", "blank_need"])
def test_invalid_queries(dataset, mutation):
    path = dataset / "data/gold_standard/queries.csv"
    rows = read_csv(path)
    if mutation == "duplicate":
        rows.append(rows[0].copy())
    elif mutation == "too_few":
        rows.pop()
    elif mutation == "bad_id":
        rows[0]["query_id"] = "Q01"
    elif mutation == "blank_text":
        rows[0]["query_text"] = "  "
    else:
        rows[0]["information_need"] = ""
    write_csv(path, ("query_id", "query_text", "information_need"), rows)
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize("mutation", ["duplicate", "wrong_annotation", "blank_url", "missing"])
def test_invalid_sample(dataset, mutation):
    path = dataset / "data/gold_standard/sample_50.csv"
    rows = read_csv(path)
    if mutation == "duplicate":
        rows[1]["doc_id"] = rows[0]["doc_id"]
    elif mutation == "wrong_annotation":
        rows[0]["annotator"] = "B"
    elif mutation == "blank_url":
        rows[0]["source_url"] = ""
    else:
        rows.pop()
    write_csv(path, ("doc_id", "source_url", "annotator"), rows)
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize(
    "mutation", ["missing_doc", "duplicate_id", "not_text", "duplicate_key", "bad_id"]
)
def test_invalid_corpus_rows_or_alignment(dataset, mutation):
    path = dataset / "data/processed/corpus_a50.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    if mutation == "missing_doc":
        lines.pop()
    elif mutation == "duplicate_id":
        lines.append(lines[0])
    elif mutation == "not_text":
        lines[0] = json.dumps({"doc_id": IDS[0], "text": None})
    elif mutation == "duplicate_key":
        lines[0] = '{"doc_id":"d01","doc_id":"d01","text":""}'
    else:
        lines[0] = json.dumps({"doc_id": "bad id", "text": ""})
    path.write_bytes(("\n".join(lines) + "\n").encode())
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


def test_full_corpus_must_contain_sample(dataset):
    for suffix in ("a", "b"):
        write_jsonl(
            dataset / "data/processed" / f"corpus_{suffix}.jsonl",
            [{"doc_id": d, "text": ""} for d in IDS[:-1]],
        )
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


@pytest.mark.parametrize(
    "mutation",
    ["absent_ranking", "absent_corpus", "bad_header", "bad_row", "bom", "crlf", "invalid_utf8"],
)
def test_missing_or_malformed_files(dataset, mutation):
    path = ranking_path(dataset, "dense", "c50")
    if mutation == "absent_ranking":
        path.unlink()
    elif mutation == "absent_corpus":
        (dataset / "data/processed/corpus_c50.jsonl").unlink()
    elif mutation == "bad_header":
        path.write_bytes(b"not,a,ranking\n")
    elif mutation == "bad_row":
        path.write_bytes(path.read_bytes() + b"Q1,d01,1\n")
    elif mutation == "bom":
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    elif mutation == "crlf":
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    else:
        path.write_bytes(path.read_bytes() + b"\xff\n")
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


def test_invalid_input_never_overwrites_valid_outputs(dataset):
    assert m8.run(dataset) == 0
    previous = outputs(dataset)
    ranking_path(dataset).write_bytes(b"invalid\n")
    assert m8.run(dataset) == 2
    assert outputs(dataset) == previous


def test_staging_write_failure_leaves_all_outputs_untouched(dataset, monkeypatch, capsys):
    assert m8.run(dataset) == 0
    prior = outputs(dataset)
    capsys.readouterr()
    write_bytes = Path.write_bytes

    def fail(path, data):
        if path.name == "evaluation_macro.csv":
            raise OSError("secret")
        return write_bytes(path, data)

    monkeypatch.setattr(Path, "write_bytes", fail)
    assert m8.run(dataset) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "write_error"}
    assert outputs(dataset) == prior
    assert not list((dataset / "data/processed").glob(".m8-*"))


def test_mid_publish_failure_old_report_exposes_mixed_outputs(dataset, monkeypatch, capsys):
    assert m8.run(dataset) == 0
    prior = outputs(dataset)
    old_report = json.loads(prior["evaluation_report.json"])
    capsys.readouterr()
    # Valid header-only replacement changes the metrics.
    write_csv(ranking_path(dataset), RANK_HEADER, [])
    replace = Path.replace

    def fail(path, destination):
        if Path(destination).name == "evaluation_macro.csv":
            raise OSError("secret path")
        return replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail)
    assert m8.run(dataset) == 1
    assert json.loads(capsys.readouterr().out) == {"error": "write_error"}
    after = outputs(dataset)
    assert after["evaluation_report.json"] == prior["evaluation_report.json"]
    assert (
        hashlib.sha256(after["evaluation_by_query.csv"]).hexdigest()
        != (old_report["output_sha256"]["evaluation_by_query.csv"])
    )
    assert not list((dataset / "data/processed").glob(".m8-*"))


def test_module_entrypoint_with_synthetic_project(dataset):
    completed = subprocess.run(
        [sys.executable, "-m", "books_scraping_ri.evaluation", "--project-root", str(dataset)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["counts"]["macro_rows"] == 8
    assert set(outputs(dataset)) == set(OUTPUTS)


@pytest.mark.parametrize("path", [Path("//invalid-host/share"), Path(r"\\?\C:\private")])
def test_unc_and_device_paths_rejected_before_resolve(path, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("Remote/device paths must not be resolved")

    monkeypatch.setattr(Path, "resolve", forbidden)
    assert m8.run(path) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "invalid_input"}


def test_invalid_arguments_do_not_echo_private_paths(capsys):
    assert m8.main(["--project-root", ".", r"C:\private\fixture"]) == 2
    output = capsys.readouterr()
    assert json.loads(output.out) == {"error": "invalid_input"}
    assert output.err == ""
    with pytest.raises(SystemExit) as exit_info:
        m8.main(["--help"])
    assert exit_info.value.code == 0


def test_top_ten_entirely_unjudged():
    ranking = [f"external-{i}" for i in range(10)]
    result = m8.evaluate_ranking(ranking, {"judged": 2})
    assert result == {
        "precision_at_5": 0.0,
        "ndcg_at_10": 0.0,
        "retrieved_at_10": 10,
        "judged_at_10": 0,
        "unjudged_at_10": 10,
        "judged_coverage_at_10": 0.0,
    }


def test_full_corpora_must_share_ids_even_with_complete_sample(dataset):
    write_jsonl(
        dataset / "data/processed/corpus_b.jsonl",
        [{"doc_id": d, "text": ""} for d in [*IDS, "outside-a", "another-extra"]],
    )
    assert m8.run(dataset) == 2
    assert not outputs(dataset)


def test_macro_count_totals(dataset):
    assert m8.run(dataset) == 0
    macros = read_csv(dataset / "data/processed/evaluation_macro.csv")
    expected = {
        ("bm25", "A50"): (17, 17, 0),
        ("bm25", "B50"): (17, 17, 0),
        ("bm25", "C50"): (17, 17, 0),
        ("dense", "A50"): (17, 17, 0),
        ("dense", "B50"): (17, 17, 0),
        ("dense", "C50"): (0, 0, 0),
        ("bm25", "A_full"): (20, 16, 4),
        ("bm25", "B_full"): (20, 16, 4),
    }
    assert {
        (row["model"], row["corpus"]): (
            int(row["retrieved_at_10"]),
            int(row["judged_at_10"]),
            int(row["unjudged_at_10"]),
        )
        for row in macros
    } == expected


def test_output_encoding_and_report_metadata(dataset):
    assert m8.run(dataset) == 0
    files = outputs(dataset)
    assert set(files) == set(OUTPUTS)
    for raw in files.values():
        assert not raw.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in raw and raw.endswith(b"\n")
        decoded = raw.decode("utf-8")
        assert str(dataset) not in decoded
        assert dataset.as_posix() not in decoded
        assert str(dataset).replace("\\", "\\\\") not in decoded

    report = json.loads(files["evaluation_report.json"])
    assert set(report) == {"metric_policy", "counts", "systems", "input_sha256", "output_sha256"}
    assert report["metric_policy"] == {
        "version": "m8-v1",
        "precision_at": 5,
        "relevant_min_grade": 1,
        "ndcg_at": 10,
        "gain": "2^relevance - 1",
        "discount": "log2(rank + 1)",
        "idcg": "all_judged_sample_grades_sorted",
        "idcg_zero": 0,
        "missing_final_positions": "zero_gain",
        "unjudged": "zero_gain_for_metrics_only",
        "full_precision": "conservative_lower_bound",
        "full_ndcg": "partial_sample_normalized_not_guaranteed_lower_bound",
        "judged_coverage": "judged_at_10/retrieved_at_10",
        "coverage_if_empty": 0,
        "macro": "all_queries",
    }
    assert report["systems"] == [
        {
            "corpus": corpus,
            "model": model,
            "ranking_file": f"data/processed/rankings_{model}_{suffix}.csv",
        }
        for model, corpus, suffix in SYSTEMS
    ]
    assert report["counts"] == {
        "query_count": 5,
        "sample_documents": 50,
        "full_documents": 52,
        "qrels_rows": 250,
        "idcg_zero_query_count": 1,
        "ranking_rows": {
            "bm25_a50": 17,
            "bm25_b50": 17,
            "bm25_c50": 17,
            "dense_a50": 17,
            "dense_b50": 17,
            "dense_c50": 0,
            "bm25_a_full": 20,
            "bm25_b_full": 20,
        },
        "by_query_rows": 40,
        "macro_rows": 8,
    }
