"""The checker, on a three-page report made here."""
import pymupdf
import pytest

from finagent.checker import Checker

PAGES = [
    ["Segment revenue 2025 2024", "Retail 1,250.5 1,000", "Energy 2,40,000 (300)", "Margin 24.6% 22.5%"],
    ["Staff 80", "Asia grew fastest"],
    ["Total revenue 5,000"],
]


@pytest.fixture(scope="module")
def checker(tmp_path_factory):
    path = tmp_path_factory.mktemp("report") / "r.pdf"
    doc = pymupdf.open()
    for lines in PAGES:
        page = doc.new_page()
        for n, line in enumerate(lines):
            page.insert_text((50, 50 + 20 * n), line)
    doc.save(path)
    return Checker(path)


def form(value="", formula="", pages=(1,), found=True, unit=""):
    return {"value": value, "formula": formula, "pages": list(pages), "found": found, "unit": unit}


def check(checker, *args, question="What was it?", calculations=(), seen=(), **fields):
    return checker.check(question, form(*args, **fields), calculations, seen)


@pytest.mark.parametrize("value", ["1,250.5", "1250.50", "₹1,250.5 crore", "240000", "24.6%", "-300", "(300)",
                                   "24.6% and 22.5%", "1,000 in FY24"])
def test_printed_numbers_pass(checker, value):
    assert check(checker, value) == []


@pytest.mark.parametrize("value", ["1,250", "250.5", "24", "1,251", "24.6% and 23.5%"])
def test_numbers_that_are_not_printed_are_stopped(checker, value):
    problems = check(checker, value)
    assert len(problems) == 1 and "is not on page 1" in problems[0]


def test_the_message_says_where_a_number_was_seen(checker):
    problem, = check(checker, "5,000", seen=[1, 2, 3])
    assert problem == "5,000 is not on page 1. It is on page 3, which you have seen."
    assert "It is on" not in check(checker, "5,000", seen=[1, 2])[0]


@pytest.mark.parametrize("formula", [
    "(1,250.5 - 1,000) / 1,000 * 100", "(1250.5 + 1000) / 2", "((1250.5/1000)^(1/4) - 1) * 100",
    "240000 / 10000000 * 100", "-300 + 1000"])
def test_formulas_using_printed_numbers_pass(checker, formula):
    assert check(checker, formula=formula) == []


@pytest.mark.parametrize("formula, missing", [
    ("(1,250.5 - 999) / 999 * 100", "999"), ("5000 / 80", "5,000"), ("1250.5 * 2", "2"), ("1000 / 13", "13")])
def test_formulas_using_other_numbers_are_stopped(checker, formula, missing):
    problem = check(checker, formula=formula)[0]
    assert problem.startswith(f"{missing} is not on page 1")


def test_a_formula_can_use_several_cited_pages(checker):
    assert check(checker, formula="5000 / 80", pages=(2, 3)) == []


def test_a_formula_can_use_numbers_from_the_question_but_not_its_year(checker):
    assert check(checker, formula="1000 * 15 / 100", question="What is 15% of FY24 Retail revenue?") == []
    assert check(checker, formula="1000 * 23 / 100", question="What was Retail revenue in FY23?")


def test_broken_formulas_are_reported(checker):
    assert "cannot be calculated" in check(checker, formula="1000 / 0")[0]
    assert "cannot be calculated" in check(checker, formula="revenue - cost")[0]


def test_calculator_results_pass_when_their_numbers_are_printed(checker):
    sums = ["1000 / 7", "(1250.5 - 1000) / 1000 * 100"]
    assert check(checker, "25.05", calculations=sums) == []
    assert check(checker, "25.1%", calculations=sums) == []  # rounded in the answer
    assert check(checker, "25.2", calculations=sums)
    assert "put the arithmetic in formula" in check(checker, "25.05")[0]


def test_calculator_results_are_stopped_when_their_numbers_are_not_printed(checker):
    assert check(checker, "62.5", calculations=["5000 / 80"])[0].startswith("5,000 is not on page 1")


def test_names_and_years_must_be_printed_too(checker):
    assert check(checker, "Asia", pages=(2,)) == []
    assert check(checker, "FY24") == []
    assert "europe not found" in check(checker, "Europe", pages=(2,))[0]
    assert "2023 not found" in check(checker, "FY23")[0]
    assert check(checker, "Yes") == []


@pytest.mark.parametrize("pages, message", [((), "No page is cited"), ((0,), "no page 0"), ((1, 9), "no page 9"),
                                            ((-1,), "no page -1")])
def test_pages_must_exist(checker, pages, message):
    assert message in check(checker, "1,000", pages=pages)[0]


def test_cannot_tell_has_nothing_to_check(checker):
    assert check(checker, found=False, pages=()) == []


def test_empty_answers_are_stopped(checker):
    assert check(checker) == ["The form has no value and no formula."]


def test_known_limit_the_wrong_column_passes(checker):
    """Energy's margin is 22.5%. The checker cannot know that 24.6% belongs to Retail."""
    assert check(checker, "24.6%", question="What was Energy's margin?") == []
