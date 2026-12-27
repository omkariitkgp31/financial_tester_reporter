import json
from pathlib import Path

import pytest

from finagent.calculator import CalculatorError, calculate

QUESTIONS = Path(__file__).parent.parent / "data/dev/questions.jsonl"


@pytest.mark.parametrize("expression, expected", [
    ("2 + 3 * 4", 14),
    ("(2 + 3) * 4", 20),
    ("-5 + 2", -3),
    ("21.1 - 20.7", 0.4),
    ("1,62,990 / 1,53,670", 162990 / 153670),
    ("162,990 - 2,990", 160000),
    ("(1,223 - 1,007) / 1,007 * 100", 21.4499),
    ("(162990 / 100472) ** (1 / 4)", 1.12857),
    ("(162990 / 100472)^(1/4)", 1.12857),
    ("6 × 4 ÷ 3 − 1", 7),
])
def test_arithmetic(expression, expected):
    assert calculate(expression) == pytest.approx(expected, rel=1e-4)


@pytest.mark.parametrize("expression", [
    "", "   ", None, "revenue / 2", "10 %", "1 +", "1,2", "[1, 2]", "True + 1", "'a' * 3", "1 < 2",
    "10 / 0", "10 % 3", "9 ** 9 ** 9", "1e308 * 10", "(-8) ** 0.5", "1 + " * 100 + "1",
    "__import__('os').system('echo unsafe')", "(1).__class__", "abs(-1)", "lambda: 1",
])
def test_rejected(expression):
    with pytest.raises(CalculatorError):
        calculate(expression)


def test_every_development_formula():
    lines = QUESTIONS.read_text(encoding="utf-8").splitlines()
    checked = 0
    for q in map(json.loads, lines):
        if q["formula"]:
            places = len(str(q["answer"]).partition(".")[2])
            assert round(calculate(q["formula"]), places) == q["answer"], q["id"]
            checked += 1
    assert checked == 13
