"""Measure how often search finds the evidence for each question.

cited page: every evidence value is in the top k regions, on its cited page.
any page:   as above, but numbers of four or more digits may come from another page,
            because the report repeats key figures. Shorter numbers match by chance too easily.
Usage: python -m finagent.eval_search questions.jsonl regions.jsonl [out.json]
"""
import json
import re
import sys

from finagent.search import BM25, load_regions


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", text)))


def found(evidence, regions, any_page):
    for e in evidence:
        value = e["value"].replace(",", "")
        loose = any_page and len(re.sub(r"\D", "", value)) >= 4
        if not any((loose or r["page"] == e["pdf_page"]) and value in numbers(r["text"]) for r in regions):
            return False
    return True


def evaluate(questions, search, ks=(1, 3, 5, 10)):
    rows = []
    for q in questions:
        if not q["evidence"]:
            continue
        hits = search(q["question"], max(ks))
        rows.append({"id": q["id"], "type": q["type"], "top": [r["id"] for _, r in hits[:3]],
                     **{f"cited@{k}": found(q["evidence"], [r for _, r in hits[:k]], False) for k in ks},
                     **{f"any@{k}": found(q["evidence"], [r for _, r in hits[:k]], True) for k in ks}})
    return rows


if __name__ == "__main__":
    questions = load_regions(sys.argv[1])
    regions = load_regions(sys.argv[2])
    ceiling = [q["id"] for q in questions if q["evidence"] and not found(q["evidence"], regions, False)]
    options = ("rows", "consolidated", "synonyms")
    for count in range(len(options)):  # add one change at a time
        on = {o: i < count for i, o in enumerate(options)}
        part = evaluate(questions, BM25(regions, **on).search)
        print(f"{'+ ' + options[count - 1] if count else 'plain BM25':<15} any page, top 3: "
              f"{sum(r['any@3'] for r in part)}  top 10: {sum(r['any@10'] for r in part)}")
    print("+ synonyms (all changes):")
    rows = evaluate(questions, BM25(regions).search)
    n = len(rows)
    print(f"n = {n} answerable questions. Evidence missing from extraction: {ceiling or 'none'}")
    for name in ("cited", "any"):
        print(f"{name:>5} page: " + "  ".join(
            f"top {k}: {sum(r[f'{name}@{k}'] for r in rows)}/{n}" for k in (1, 3, 5, 10)))
    for kind in dict.fromkeys(r["type"] for r in rows):
        part = [r for r in rows if r["type"] == kind]
        print(f"  {kind}: any page, top 3: {sum(r['any@3'] for r in part)}/{len(part)}")
    for r in rows:
        if not r["any@3"]:
            print("  miss", r["id"], "top 3:", r["top"], "found by top 10:", r["any@10"])
    if len(sys.argv) > 3:
        with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
            json.dump(rows, f, indent=1)
