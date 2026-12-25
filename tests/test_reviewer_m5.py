"""Independent M5 reviewer cases based on the specification and dictionary."""

import pytest

from books_scraping_ri import validation

GOLD_A = {
    "book_id": "000071",
    "title": "Winter Garden",
    "category": "Travel",
    "description": "",
    "price": "17.40",
    "currency": "GBP",
    "rating": "3",
    "available_stock": "0",
    "number_of_reviews": "0",
    "image_url": "https://example.test/a.jpg",
}
GOLD_B = {
    "book_id": "000072",
    "title": "River Paths",
    "category": "Nature",
    "description": "",
    "price": "9.25",
    "currency": "GBP",
    "rating": "4",
    "available_stock": "6",
    "number_of_reviews": "2",
    "image_url": "https://example.test/b.jpg",
}
OUTPUT_A = {
    **GOLD_A,
    "category": "History",
    "description": "An invented description.",
    "price": "17.4",
}
SUPPORT_A = {field: field not in {"category", "description", "available_stock"} for field in GOLD_A}


def _original(dataset: str = "original") -> list[dict]:
    # Second record failed extraction: no row, but all ten comparisons must remain.
    return validation._doc_comparisons(
        dataset, "llm", "a", GOLD_A, OUTPUT_A, SUPPORT_A
    ) + validation._doc_comparisons(dataset, "llm", "b", GOLD_B, None, None)


def test_reviewer_m5_counts_and_denominators() -> None:
    rows = _original("sample")
    assert len(rows) == 20
    assert [row["outcome"] for row in rows[:10]] == [
        "correct",
        "correct",
        "wrong",
        "invented",
        "correct",
        "correct",
        "correct",
        "correct",
        "correct",
        "correct",
    ]
    assert [row["outcome"] for row in rows[10:]] == [
        "omission",
        "omission",
        "omission",
        "correct",
        "omission",
        "omission",
        "omission",
        "omission",
        "omission",
        "omission",
    ]
    assert all(row["output"] == "" and row["supports_value"] is None for row in rows[10:])
    summary = validation.summarize(rows)
    # A contributes 8 correct, B contributes 1 (null/null); 18 gold values are present.
    # Nine of those present fields have output, eight are correct. Three of 10
    # nonempty outputs lack evidence, one each correct / wrong / invented.
    assert summary["overall"] == {
        "total": 20,
        "correct": 9,
        "omission": 9,
        "wrong": 1,
        "invented": 1,
        "accuracy": {"numerator": 9, "denominator": 20, "value": 0.45},
        "accuracy_present": {"numerator": 8, "denominator": 18, "value": 8 / 18},
        "completeness": {"numerator": 9, "denominator": 18, "value": 0.5},
        "unsupported_rate": {"numerator": 3, "denominator": 10, "value": 0.3},
        "unsupported_by_outcome": {"correct": 1, "wrong": 1, "invented": 1},
    }
    description = summary["by_field"]["description"]
    assert description["accuracy"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert description["accuracy_present"] == {"numerator": 0, "denominator": 0, "value": None}
    assert description["completeness"] == {"numerator": 0, "denominator": 0, "value": None}
    stock = summary["by_field"]["available_stock"]
    assert stock["accuracy_present"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert stock["unsupported_by_outcome"] == {"correct": 1, "wrong": 0, "invented": 0}


def test_reviewer_m5_classical_evidence_is_not_applicable() -> None:
    rows = validation._doc_comparisons("sample", "classical", "a", GOLD_A, OUTPUT_A, None)
    rows += validation._doc_comparisons("sample", "classical", "b", GOLD_B, None, None)
    summary = validation.summarize(rows)
    assert summary["overall"]["accuracy"] == {"numerator": 9, "denominator": 20, "value": 0.45}
    assert summary["overall"]["unsupported_rate"] is None
    assert summary["overall"]["unsupported_by_outcome"] is None
    assert all(group["unsupported_rate"] is None for group in summary["by_field"].values())


def test_reviewer_m5_robustness_delta_and_transitions() -> None:
    original = _original()
    variant_a = {**OUTPUT_A, "category": "travel", "available_stock": ""}
    support_a = {**SUPPORT_A, "category": True, "available_stock": None}
    variant_b = dict.fromkeys(GOLD_B, "")
    variant_b["title"] = GOLD_B["title"]
    support_b = dict.fromkeys(GOLD_B)
    support_b["title"] = True
    variant = validation._doc_comparisons(
        "variant", "llm", "a", GOLD_A, variant_a, support_a
    ) + validation._doc_comparisons("variant", "llm", "b", GOLD_B, variant_b, support_b)

    before, after = validation.summarize(original), validation.summarize(variant)
    # Category and title recover; zero stock is lost. Net gain: 1 of 20.
    assert before["overall"]["accuracy"]["value"] == 0.45
    assert after["overall"]["accuracy"]["value"] == 0.5
    delta = validation._delta_accuracy(before, after)
    assert delta["overall"] == pytest.approx(0.05)
    assert delta["by_field"] == {
        "book_id": 0.0,
        "title": 0.5,
        "category": 0.5,
        "description": 0.0,
        "price": 0.0,
        "currency": 0.0,
        "rating": 0.0,
        "available_stock": -0.5,
        "number_of_reviews": 0.0,
        "image_url": 0.0,
    }
    transitions = validation._transitions(original, variant)
    assert transitions["overall"] == {
        "unchanged_correct": 8,
        "correct_to_incorrect": 1,
        "incorrect_to_correct": 2,
        "unchanged_incorrect": 9,
    }
    assert transitions["by_field"]["available_stock"]["correct_to_incorrect"] == 1
    assert transitions["by_field"]["category"]["incorrect_to_correct"] == 1
    assert transitions["by_field"]["title"]["incorrect_to_correct"] == 1
