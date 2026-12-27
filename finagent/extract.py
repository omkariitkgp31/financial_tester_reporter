"""Split a report into searchable regions: tables, charts and paragraphs.

Tables are found by their horizontal rules, charts by clusters of short number labels
over drawn shapes. Everything else becomes paragraph regions.
Usage: python -m finagent.extract report.pdf regions.jsonl
"""
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import pymupdf

MAX_WORDS = 120        # paragraph region size
RULE_GAP = 90          # largest gap in points between two rules of one table
CELL_GAP = 0.35        # gap between table cells, as a share of text height; a space is about 0.2
LABEL_GAP = 45         # largest gap in points between labels of one chart
NUMBER = re.compile(r"\d")


def clean(text):
    return " ".join(text.replace("\u00a0", " ").split())


def horizontal_rules(drawings):
    """Join touching line segments at the same height into full-width rules."""
    segments = []
    for d in drawings:
        r = d["rect"]
        if r.width > 15 and r.height < 2:
            segments.append((r.y0, r.x0, r.x1))
        elif r.width > 40 and 8 < r.height < 60:  # a table cell drawn as a box
            segments += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
    rules = []
    for y, x0, x1 in sorted((round(y), x0, x1) for y, x0, x1 in segments):
        last = rules[-1] if rules else None
        if last and abs(last[0] - y) <= 1 and x0 <= last[2] + 3:
            last[2] = max(last[2], x1)
        else:
            rules.append([y, x0, x1])
    return [r for r in rules if r[2] - r[1] > 100]


def table_boxes(rules):
    """Three or more stacked rules with the same left and right ends form a table."""
    stacks = []
    for y, x0, x1 in sorted(rules):
        for s in stacks:
            if abs(s["x0"] - x0) < 8 and abs(s["x1"] - x1) < 8 and y - s["ys"][-1] <= RULE_GAP:
                s["ys"].append(y)
                break
        else:
            stacks.append({"x0": x0, "x1": x1, "ys": [y]})
    return [pymupdf.Rect(s["x0"] - 3, s["ys"][0] - 3, s["x1"] + 3, s["ys"][-1] + 3)
            for s in stacks if len(s["ys"]) >= 3]


def table_text(words):
    """Rebuild rows from word positions, with ' | ' between cells."""
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        middle = (w[1] + w[3]) / 2
        if rows and abs(rows[-1][0] - middle) < 4:
            rows[-1][1].append(w)
        else:
            rows.append([middle, [w]])
    lines = []
    for _, row in rows:
        row.sort(key=lambda w: w[0])
        line = row[0][4]
        for before, after in zip(row, row[1:]):
            gap = after[0] - before[2]
            line += (" | " if gap > CELL_GAP * (after[3] - after[1]) else " ") + after[4]
        lines.append(clean(line))
    return "\n".join(lines)


def gap_between(a, b):
    return max(a.x0 - b.x1, b.x0 - a.x1, a.y0 - b.y1, b.y0 - a.y1, 0)


def is_label(lines):
    """Short text, or a legend: several short lines that mostly hold numbers."""
    words = sum(len(x.split()) for x in lines)
    return words <= 8 or (words <= 40 and words <= 5 * len(lines)
                          and 2 * sum(bool(NUMBER.search(x)) for x in lines) >= len(lines))


def chart_groups(blocks, shapes, label_flags):
    """Group nearby short labels; keep groups with several numbers over several shapes."""
    labels = [i for i, flag in enumerate(label_flags) if flag]
    groups = []
    for i in labels:
        near = [g for g in groups if any(gap_between(blocks[i][0], blocks[j][0]) < LABEL_GAP for j in g)]
        groups = [g for g in groups if g not in near] + [sum(near, []) + [i]]
    found = []
    for g in groups:
        box = pymupdf.Rect(blocks[g[0]][0])
        for i in g[1:]:
            box |= blocks[i][0]
        if (sum(bool(NUMBER.search(blocks[i][1])) for i in g) >= 4
                and sum(box.contains(s) for s in shapes) >= 3):
            found.append((box, sorted(g)))
    return found


def title_above(box, blocks):
    """The nearest text within 60 points above a region."""
    above = [(box.y0 - r.y1, t) for r, t in blocks
             if -3 <= box.y0 - r.y1 <= 60 and r.x0 < box.x1 and r.x1 > box.x0]
    return " ".join(t for _, t in sorted(above, reverse=True)[-3:])[-250:]


def page_regions(page):
    drawings = page.get_drawings()
    words = page.get_text("words")
    tables, in_table = [], set()
    for box in table_boxes(horizontal_rules(drawings)):
        inside = [i for i, w in enumerate(words) if i not in in_table
                  and box.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2))]
        if sum(bool(NUMBER.search(words[i][4])) for i in inside) >= 3:
            tables.append((box, table_text([words[i] for i in inside])))
            in_table.update(inside)

    grouped = {}
    for i, w in enumerate(words):
        if i not in in_table:
            grouped.setdefault(w[5], []).append(w)
    blocks, label_flags = [], []
    for ws in grouped.values():
        rect = pymupdf.Rect(min(w[0] for w in ws), min(w[1] for w in ws),
                            max(w[2] for w in ws), max(w[3] for w in ws))
        blocks.append((rect, clean(" ".join(w[4] for w in ws))))
        lines = {}
        for w in ws:
            lines[w[6]] = lines.get(w[6], "") + " " + w[4]
        label_flags.append(is_label(list(lines.values())))

    shapes = [d["rect"] for d in drawings if d["rect"].height >= 2]
    charts = chart_groups(blocks, shapes, label_flags)
    in_chart = {i for _, g in charts for i in g}
    regions = [("table", box, title_above(box, blocks), text) for box, text in tables]
    regions += [("chart", box, title_above(box, blocks), "\n".join(blocks[i][1] for i in g))
                for box, g in charts]

    current = None
    for i, (rect, text) in enumerate(blocks):
        if i in in_chart:
            continue
        same_column = current and abs(current[0].x0 - rect.x0) < 25
        if same_column and len(current[1].split()) + len(text.split()) <= MAX_WORDS:
            current[0] |= rect
            current[1] += "\n" + text
        else:
            if current:
                regions.append(("text", current[0], "", current[1]))
            current = [pymupdf.Rect(rect), text]
    if current:
        regions.append(("text", current[0], "", current[1]))
    return [r for r in regions if len(r[3]) > 20]


def section_names(doc):
    """The bookmark heading that each page falls under."""
    toc = sorted((page, clean(title)) for _, title, page in doc.get_toc() if page > 0)
    names, current = [], ""
    for number in range(1, len(doc) + 1):
        current = next((t for p, t in reversed(toc) if p <= number), "")
        names.append(current)
    return names


def extract_range(args):
    path, first, last = args
    out = []
    with pymupdf.open(path) as doc:
        sections = section_names(doc)
        for index in range(first, min(last, len(doc))):
            for n, (kind, box, title, text) in enumerate(page_regions(doc[index])):
                out.append({"id": f"p{index + 1}-{n}", "page": index + 1, "kind": kind,
                            "section": sections[index], "title": title,
                            "box": [round(v, 1) for v in box], "text": text})
    return out


def extract(path, workers=4):
    with pymupdf.open(path) as doc:
        pages = len(doc)
    jobs = [(path, a, a + 20) for a in range(0, pages, 20)]
    with ProcessPoolExecutor(workers) as pool:
        return [r for part in pool.map(extract_range, jobs) for r in part]


if __name__ == "__main__":
    regions = extract(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in regions)
    kinds = {k: sum(r["kind"] == k for r in regions) for k in ("table", "chart", "text")}
    print(f"{len(regions)} regions: {kinds}")
