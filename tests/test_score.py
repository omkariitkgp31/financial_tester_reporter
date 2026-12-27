import pytest

from finagent.score import is_right, mark, parse_number, score


@pytest.mark.parametrize("value, expected", [
    ("1,62,990", 162990), ("₹ 301 crore", 301), (21.4498, 21.4498), ("(0.8)%", -0.8), ("-5", -5),
    ("FY25: 222", 222), ("no number", None), ("222 and 199", None),
])
def test_parse_number(value, expected):
    assert parse_number(value) == expected


@pytest.mark.parametrize("expected, unit, value, given_unit, right", [
    (162990, "crore", "1,62,990", "₹ crore", True),
    (162990, "crore", "1,62,990 crore", "", True),
    (162990, "crore", "1629900", "million", True),      # same amount, different scale
    (162990, "crore", "1,62,990", "", False),           # crore must be stated
    (162990, "crore", "1,62,990", "lakh", False),
    (162990, "crore", "162990", "US$ crore", False),
    (21.4, "%", 21.44985, "%", True),
    (21.4, "%", 21.46, "%", False),
    (21.4, "%", 0.2145, "", False),
    (0.4, "percentage points", 0.4000000000000021, "%", True),
    (0.4, "percentage points", 1.93, "%", False),
    (26.6, "lakh", 0.26562, "crore", True),
    (69, "days", "69", "", True),                       # a count needs no unit
    (69, "days", "71", "days", False),
    ("FY24", None, "FY24", "", True),
    ("FY24", None, "2024", "", True),
    ("FY24", None, "FY25", "", False),
    ("FY24", None, "FY24 and FY25", "", False),
    ("India", None, "india", "", True),
    ("India", None, "Europe", "", False),
])
def test_is_right(expected, unit, value, given_unit, right):
    assert is_right(expected, unit, value, given_unit) is right


def record(i="q", found=True, value="301", unit="crore", error=None, pages=(7,)):
    return {"id": i, "found": found, "value": value if found else None, "unit": unit, "error": error,
            "pages": list(pages), "seconds": 2.0, "prompt_tokens": 100, "reply_tokens": 10}


ANSWERABLE = {"id": "q", "type": "lookup", "answer": 301, "unit": "crore", "evidence": [{"pdf_page": 7, "value": "301"}]}
UNANSWERABLE = {"id": "u", "type": "unanswerable", "answer": None, "unit": None, "evidence": []}


@pytest.mark.parametrize("question, given, expected", [
    (ANSWERABLE, record(), "correct"),
    (ANSWERABLE, record(value="210"), "wrong"),
    (ANSWERABLE, record(found=False), "missed"),
    (ANSWERABLE, record(error="division by zero"), "missed"),
    (UNANSWERABLE, record(found=False), "correct"),
    (UNANSWERABLE, record(), "wrong"),
    (UNANSWERABLE, record(error="cut off"), "missed"),  # a crash is not good judgement
])
def test_mark(question, given, expected):
    assert mark(question, given) == expected


def test_score_totals():
    s = score([ANSWERABLE, UNANSWERABLE], [record(), record("u", value="5")])
    assert (s["correct"], s["wrong"], s["missed"]) == (1, 1, 0)
    assert (s["correct_cannot_tell"], s["unanswerable"]) == (0, 1)
    assert (s["expected_page_cited_when_right"], s["right_answers"]) == (1, 1)


@pytest.mark.parametrize("records", [[record()], [record(), record()], [record(), record("u"), record("x")]])
def test_incomplete_or_repeated_results_are_refused(records):
    with pytest.raises(ValueError):
        score([ANSWERABLE, UNANSWERABLE], records)
