"""Write a Markdown review sheet from a question file.

Usage: python scripts/make_review_sheet.py questions.jsonl review.md
"""
import json
import sys

rows = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8")]
out = ["# Question review sheet", "",
       "Open the report at the **PDF page** (the number your PDF viewer shows, not the printed one).",
       "Each value was checked against its row, column and year by an AI assistant (Claude) on 2026-12-28.",
       "No person has independently checked them yet.", "",
       "Figures are consolidated unless the question says standalone. FY25 ends on 31 March 2025.", "",
       "| ID | Question | Answer | Evidence | Working / note |", "|---|---|---|---|---|"]
for r in rows:
    answer = "Can't tell" if r["type"] == "unanswerable" else f"{r['answer']:,}" if isinstance(r["answer"], (int, float)) else r["answer"]
    evidence = "; ".join(f"{e['value']} (p. {e['pdf_page']})" for e in r["evidence"]) or "None"
    working = ". ".join(x for x in (r["formula"] and f"`{r['formula']}`", r["note"]) if x)
    out.append(f"| {r['id']} | {r['question']} | {answer} {r['unit'] or ''} | {evidence} | {working} |")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
