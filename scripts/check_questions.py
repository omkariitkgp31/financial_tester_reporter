"""Check a question file against its report.

For each question: every evidence value is printed on its cited PDF page, the formula
uses only those values, and it gives the stated answer. This cannot tell whether a value
comes from the right row or year, so a person still has to review each one.
Usage: uv run scripts/check_questions.py questions.jsonl report.pdf
"""
# /// script
# requires-python = ">=3.12"
# dependencies = ["pymupdf"]
# ///
import collections
import json
import re
import sys

import pymupdf

CONSTANTS = {1, 4, 100}  # unit conversion, years, percent


def numbers(text):
    return {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


questions = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
doc = pymupdf.open(sys.argv[2])
cache, problems = {}, []
for q in questions:
    values = set()
    for e in q["evidence"]:
        page = e["pdf_page"]
        cache.setdefault(page, numbers(doc[page - 1].get_text()))
        value = float(e["value"].replace(",", ""))
        values.add(value)
        if value not in cache[page]:
            problems.append(f"{q['id']}: {e['value']} is not on PDF page {page}")
    if q["formula"]:
        extra = numbers(q["formula"]) - values - CONSTANTS
        if extra:
            problems.append(f"{q['id']}: formula uses numbers without evidence: {extra}")
        if not re.fullmatch(r"[\d\s.+\-*/()]+", q["formula"]):
            problems.append(f"{q['id']}: formula has unexpected characters")
            continue
        result = eval(q["formula"])  # only digits and operators, checked above
        places = len(str(q["answer"]).partition(".")[2])
        if round(result, places) != q["answer"]:
            problems.append(f"{q['id']}: formula gives {result}, answer says {q['answer']}")
    elif isinstance(q["answer"], (int, float)) and q["answer"] not in values:
        problems.append(f"{q['id']}: answer {q['answer']} is not in its evidence")
    if q["type"] == "two-place" and len({e["pdf_page"] for e in q["evidence"]}) < 2:
        problems.append(f"{q['id']}: needs evidence from two pages")

print(len(questions), "questions:", dict(collections.Counter(q["type"] for q in questions)))
print("\n".join(problems) or "All evidence values and calculations check out.")
sys.exit(bool(problems))
