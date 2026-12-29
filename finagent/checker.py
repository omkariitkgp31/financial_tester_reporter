"""Check an answer form by rule, without a model.

Every number must be printed on a cited page, or come from the calculator using numbers that are.
This shows that a number is in the report. It cannot show that it is the right number: a value
from the wrong column, year or company passes.
Try it on saved results: python -m finagent.checker report.pdf questions.jsonl results.jsonl
"""
import ast
import re
import sys

import pymupdf

from finagent.calculator import CalculatorError, calculate, parse
from finagent.score import mark
from finagent.search import load_regions, tokens

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
YEAR_NAME = re.compile(r"\b(?:(?:FY|fiscal)\s?'?\d{2,4}|(?:19|20)\d\d)\b", re.I)
CONSTANTS = {1.0, 10.0, 100.0, 1e3, 1e5, 1e6, 1e7, 1e9}  # for percentages and changes of unit
YES_NO = {"yes", "no"}


def numbers(text):
    """Every number in a text, without commas or signs: 1,62,990 is 162990.0."""
    return {float(n.replace(",", "")) for n in NUMBER.findall(text)}


def show(number):
    return f"{number:,.10g}"


def operands(tree):
    """The numbers in a formula that must come from the report.

    Left out: exponents, such as the 4 in a yearly growth rate, and whole numbers up to 12 that
    divide, such as the 2 in an average.
    """
    if isinstance(tree, ast.Constant):
        return [float(tree.value)] if type(tree.value) in (int, float) else []
    if isinstance(tree, ast.UnaryOp):
        return operands(tree.operand)
    if isinstance(tree, ast.BinOp):
        right = tree.right
        small = (isinstance(tree.op, ast.Div) and isinstance(right, ast.Constant)
                 and type(right.value) in (int, float) and right.value in range(1, 13))
        return operands(tree.left) + ([] if small or isinstance(tree.op, ast.Pow) else operands(right))
    return []


class Checker:
    def __init__(self, pdf_path):
        self.doc = pymupdf.open(pdf_path)
        self.texts = {}

    def page_text(self, page):
        if page not in self.texts:
            self.texts[page] = self.doc[page - 1].get_text()
        return self.texts[page]

    def check(self, question, form, calculations=(), seen_pages=()):
        """A list of problems, each written so that the model can act on it. Empty means it passed.

        calculations: expressions already worked out with the calculate tool.
        seen_pages: pages the model was shown, used only to suggest where a number is.
        """
        if not form["found"]:
            return []  # "can't tell" makes no claim to check
        value, formula = str(form["value"]).strip(), form["formula"].strip()
        if not value and not formula:
            return ["The form has no value and no formula."]
        pages = list(dict.fromkeys(form["pages"]))
        bad = [p for p in pages if not 1 <= p <= len(self.doc)]
        if bad:
            return [f"The report has no page {bad[0]}. Its pages are 1 to {len(self.doc)}."]
        if not pages:
            return ["No page is cited. Give the page each number came from."]

        printed = set().union(*(numbers(self.page_text(p)) for p in pages))
        if formula:  # the calculator works out the answer, so the value box is not used
            return self.check_formula(formula, question, pages, printed, seen_pages)
        text = YEAR_NAME.sub(" ", value)
        claimed = numbers(text)
        if not claimed:
            return self.check_words(value, pages)
        problems = []
        for number in sorted(claimed - printed):
            source = next((c for c in calculations if self.gives(c, number, text)), None)
            if source:
                problems += self.check_formula(source, question, pages, printed, seen_pages)
            else:
                problem = self.missing(number, pages, seen_pages)
                if "which you have seen" not in problem:
                    problem += " If you worked it out, put the arithmetic in formula instead."
                problems.append(problem)
        return problems

    @staticmethod
    def gives(expression, number, text):
        """Whether a calculation gives this number, rounded as it is written in the answer."""
        try:
            result = abs(calculate(expression))
        except CalculatorError:
            return False
        written = next(n for n in NUMBER.findall(text) if float(n.replace(",", "")) == number)
        places = len(written.partition(".")[2])
        return abs(result - number) <= 0.5 * 10 ** -places + 1e-9

    def check_formula(self, formula, question, pages, printed, seen_pages):
        try:
            calculate(formula)
            needed = operands(parse(formula))
        except CalculatorError as error:
            return [f"The formula cannot be calculated: {error}."]
        given = numbers(YEAR_NAME.sub(" ", question))  # such as the 15 in "what is 15% of revenue"
        return [self.missing(n, pages, seen_pages)
                for n in dict.fromkeys(needed) if n not in printed | CONSTANTS | given]

    def check_words(self, value, pages):
        """A name or a year must be printed on a cited page too."""
        wanted = [t for t in dict.fromkeys(tokens(value)) if t not in YES_NO]
        there = set().union(*(tokens(self.page_text(p)) for p in pages))
        absent = [t for t in wanted if t not in there]
        return [f"{value!r} is not on {name(pages)}: {', '.join(absent)} not found."] if absent else []

    def missing(self, number, pages, seen_pages):
        text = f"{show(number)} is not on {name(pages)}."
        elsewhere = [p for p in dict.fromkeys(seen_pages)
                     if p not in pages and number in numbers(self.page_text(p))]
        return text + (f" It is on {name(elsewhere)}, which you have seen." if elsewhere else "")


def name(pages):
    return ("page " if len(pages) == 1 else "pages ") + ", ".join(map(str, pages))


def try_on_results(pdf_path, questions_path, results_path):
    """Which saved answers the checker would have stopped, against how they were marked."""
    checker = Checker(pdf_path)
    questions = {q["id"]: q for q in load_regions(questions_path)}
    counts = {}
    for record in load_regions(results_path):
        if record["error"] or not record["found"]:
            continue
        question = questions[record["id"]]
        shown = [int(r[1:].split("-")[0]) for r in record["regions"]]  # p15-0 is on page 15
        problems = checker.check(question["question"], record["form"], seen_pages=shown)
        key = (mark(question, record), "stopped" if problems else "passed")
        counts[key] = counts.get(key, 0) + 1
        print(f"{key[0]:<8}{key[1]:<8} {record['id']}  {' '.join(problems)}")
    for given in ("correct", "wrong"):
        print(f"{given} answers: {counts.get((given, 'passed'), 0)} passed, {counts.get((given, 'stopped'), 0)} stopped")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try_on_results(*sys.argv[1:])
