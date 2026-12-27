"""Mark a results file against the question file. The same rules apply to every system.

correct          right value and unit (or "can't tell" on an unanswerable question)
wrong            an answer was given, but it is not right
missed           "can't tell" or an error on a question the report does answer

Numbers are rounded to the decimals of the expected answer. Units that differ only in scale
(crore, lakh, million, billion) are converted. A missing unit is accepted only for counts.
Usage: python -m finagent.score questions.jsonl results.jsonl [summary.json]
"""
import collections
import json
import re
import statistics
import sys

from finagent.search import load_regions

SCALES = {"lakh": 1e5, "million": 1e6, "crore": 1e7, "billion": 1e9}
COUNTS = {"days", "shares"}
NUMBER = re.compile(r"[-−]?\d[\d,]*(?:\.\d+)?")


def parse_number(value):
    """The single number in a value, or None if there is none or more than one."""
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"\b(?:FY|fiscal|year)\s?'?\d{2,4}\b", " ", str(value), flags=re.I)
    found = NUMBER.findall(text)
    if len(found) != 1:
        return None
    number = float(found[0].replace(",", "").replace("−", "-"))
    return -number if re.search(r"\(\s*" + re.escape(found[0]) + r"\s*%?\s*\)", text) else number


def parse_unit(text):
    """crore, lakh, million, billion, %, days, shares, or '' when no unit is recognised."""
    text = text.lower()
    if re.search(r"us\s?\$|\busd\b|dollar", text):
        return "us$"
    for name, pattern in (("crore", r"crore|\bcrs?\b"), ("lakh", r"lakh|lac\b"), ("million", r"million|\bmn\b"),
                          ("billion", r"billion|\bbn\b"), ("%", r"%|percent|per cent|\bpoints?\b|\bpp\b"),
                          ("days", r"\bdays?\b"), ("shares", r"\bshares?\b")):
        if re.search(pattern, text):
            return name
    return ""


def is_right(expected, unit, value, given_unit):
    if isinstance(expected, str):
        return text_matches(expected, str(value))
    number = parse_number(value)
    if number is None:
        return False
    wanted, given = parse_unit(unit or ""), parse_unit(given_unit) or parse_unit(str(value))
    if wanted in SCALES and given in SCALES:
        number *= SCALES[given] / SCALES[wanted]
    elif wanted != given and not (wanted in COUNTS and given == ""):
        return False
    places = len(str(expected).partition(".")[2])
    return round(number + 1e-9, places) == expected


def text_matches(expected, value):
    year = re.fullmatch(r"FY(\d\d)", expected)
    if year:
        found = {y[-2:] for y in re.findall(r"(?:FY|fiscal|\b)\s?'?((?:20)?\d\d)\b", value, flags=re.I)}
        return found == {year[1]}
    return len(value.split()) <= 5 and re.search(rf"\b{re.escape(expected)}\b", value, flags=re.I) is not None


def mark(question, record):
    answerable = question["type"] != "unanswerable"
    if record["error"]:
        return "missed"
    if not record["found"]:
        return "missed" if answerable else "correct"
    if answerable and is_right(question["answer"], question["unit"], record["value"], record["unit"]):
        return "correct"
    return "wrong"


def score(questions, records):
    by_id = {r["id"]: r for r in records}
    ids = [q["id"] for q in questions]
    if len(records) != len(by_id) or set(by_id) != set(ids):
        raise ValueError("the results file must hold every question exactly once")
    rows = []
    for q in questions:
        r = by_id[q["id"]]
        expected_pages = {e["pdf_page"] for e in q["evidence"]}
        rows.append({"id": q["id"], "type": q["type"], "mark": mark(q, r), "expected": q["answer"],
                     "expected_unit": q["unit"], "value": r["value"], "unit": r["unit"], "error": r["error"],
                     "pages": r["pages"], "expected_page_cited": bool(expected_pages & set(r["pages"]))})
    unanswerable = [x for x in rows if x["type"] == "unanswerable"]
    right = [x for x in rows if x["mark"] == "correct" and x["type"] != "unanswerable"]
    marks = collections.Counter(x["mark"] for x in rows)
    timed = [r for r in records if r["seconds"] is not None]

    def median(key):
        return statistics.median(r[key] for r in timed) if timed else None

    return {
        "questions": len(rows),
        "correct": marks["correct"], "wrong": marks["wrong"], "missed": marks["missed"],
        "correct_cannot_tell": sum(x["mark"] == "correct" for x in unanswerable), "unanswerable": len(unanswerable),
        "errors": sum(bool(x["error"]) for x in rows),
        "expected_page_cited_when_right": sum(x["expected_page_cited"] for x in right), "right_answers": len(right),
        "median_seconds": median("seconds"), "total_seconds": round(sum(r["seconds"] for r in timed), 1),
        "median_prompt_tokens": median("prompt_tokens"), "median_reply_tokens": median("reply_tokens"),
        "by_type": {t: dict(collections.Counter(x["mark"] for x in rows if x["type"] == t))
                    for t in dict.fromkeys(x["type"] for x in rows)},
        "rows": rows,
    }


def report(s):
    n = s["questions"]
    print(f"Correct: {s['correct']}/{n} ({100 * s['correct'] / n:.0f}%)   Wrong: {s['wrong']}   "
          f"Missed: {s['missed']} (errors: {s['errors']})")
    print(f"Correct \"can't tell\": {s['correct_cannot_tell']}/{s['unanswerable']}")
    print(f"Expected page cited: {s['expected_page_cited_when_right']}/{s['right_answers']} right answers")
    print(f"Median per question: {s['median_seconds']}s, {s['median_prompt_tokens']} tokens in, "
          f"{s['median_reply_tokens']} out")
    for kind, marks in s["by_type"].items():
        print(f"  {kind:<13} {marks.get('correct', 0)}/{sum(marks.values())} correct, "
              f"{marks.get('wrong', 0)} wrong, {marks.get('missed', 0)} missed")
    for x in s["rows"]:
        if x["mark"] != "correct":
            wanted = "can't tell" if x["type"] == "unanswerable" else f"{x['expected']} {x['expected_unit'] or ''}"
            given = x["error"] or (f"{x['value']} {x['unit']}" if x["value"] is not None else "can't tell")
            print(f"  {x['mark']:<6} {x['id']}: expected {wanted.strip()}, got {given.strip()}")


if __name__ == "__main__":
    summary = score(load_regions(sys.argv[1]), load_regions(sys.argv[2]))
    report(summary)
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
