"""Read tables and charts straight from the PDF page, using positions and colours.

The model cannot see images, so number labels are matched to their meaning by rule:
bars       a number belongs to the year printed below it
pies       a number belongs to the legend entry whose colour its leader line touches
A number that fits neither rule is left in the plain rows, never guessed.
"""
import itertools
import re

import pymupdf

from finagent.extract import NUMBER, clean, table_text

YEAR = re.compile(r"(?:FY\s?\d\d|(?:19|20)\d\d)")
VALUE = re.compile(r"\(?[₹`]?\s?-?\d[\d,]*(?:\.\d+)?%?\)?(?:\(\d\))?")
UNIT = re.compile(r"\(?In\b", re.I)
AXIS_REACH = 140    # how far above its years a bar chart can start, in points
COLOUR_GAP = 30     # largest total red + green + blue difference that counts as the same colour


def middle(rect):
    return (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2


def rupee(text):
    return text.replace("`", "₹")  # the report's font stores the rupee sign as a backtick


def upright_words(page, box):
    """Words inside the box, turned upright if the page is stored sideways."""
    words = []
    for w in page.get_text("words"):
        rect = pymupdf.Rect(w[:4])
        if not pymupdf.Rect(box).contains(pymupdf.Point(middle(rect))):
            continue
        if page.rotation:
            rect = (rect * page.rotation_matrix).normalize()
            if len(w[4]) > 3 and rect.height > rect.width:
                continue  # the page footer, which runs down the side
        words.append((*rect, w[4]))
    return words


def rows(page, box):
    """The region as rows of cells."""
    return rupee(table_text(upright_words(page, box)))


def phrases(page):
    """(rect, text) for each run of words that belong together on one line."""
    out, last = [], None
    for w in page.get_text("words"):
        rect, line = pymupdf.Rect(w[:4]), (w[5], w[6])
        if last == line and -1 <= rect.x0 - out[-1][0].x1 < 0.6 * rect.height:
            out[-1] = (out[-1][0] | rect, out[-1][1] + " " + w[4])
        else:
            out.append((rect, w[4]))
        last = line
    return [(rect, rupee(clean(text))) for rect, text in out]


def year_axes(labels):
    """Rows of two or more rising years, each the axis of one bar chart."""
    years = sorted((round(r.y0), r.x0, r, t) for r, t in labels if YEAR.fullmatch(t))
    axes = []
    for y, _, rect, text in years:
        last = axes[-1] if axes else None
        if last and abs(last[-1][0].y0 - rect.y0) < 3 and last[-1][1] < text:
            last.append((rect, text))
        else:
            axes.append([(rect, text)])
    return [a for a in axes if len(a) > 1]


def bar_charts(labels, box):
    """One line per bar chart touching the box, such as 'Free cash flows: 2023 = 20,443'."""
    lines = []
    for axis in year_axes(labels):
        top, left, right = axis[0][0].y0, axis[0][0].x0 - 30, axis[-1][0].x1 + 30
        above = [(r, t) for r, t in labels
                 if top - AXIS_REACH < r.y0 and r.y1 <= top + 2 and r.x0 < right and r.x1 > left]
        titles = [(r, t) for r, t in above if not NUMBER.search(t) and not UNIT.match(t)]
        if not titles:
            continue
        title_rect, title = max(titles, key=lambda x: x[0].y0)
        above = [(r, t) for r, t in above if r.y0 > title_rect.y0]
        pairs = []
        for rect, year in axis:
            values = [(r, t) for r, t in above if VALUE.fullmatch(t) and abs(middle(r)[0] - middle(rect)[0]) < 12]
            if len(values) == 1:
                pairs.append((values[0][0], year, values[0][1]))
        if len(pairs) == len(axis) and any(r.intersects(box) for r, _, _ in pairs):
            unit = next((f" ({t.strip('()')})" for _, t in above if UNIT.match(t)), "")
            lines.append(f"{title}{unit}: " + "; ".join(f"{year} = {value}" for _, year, value in pairs))
    return lines


def legend(labels, drawings):
    """(name, colour) for each small filled square with text just to its right."""
    out = []
    for d in drawings:
        r = d["rect"]
        if d.get("fill") and 3 < r.width < 15 and abs(r.width - r.height) < 2:
            beside = [(x.x0, t) for x, t in labels
                      if 0 <= x.x0 - r.x1 < 12 and abs(middle(x)[1] - middle(r)[1]) < 5]
            if beside:
                name = re.sub(r"\s*[–-]\s*\(?[\d.]+%\)?$", "", min(beside)[1])
                out.append((name, tuple(round(255 * c) for c in d["fill"])))
    return out


def beside_line(labels, x, y, step):
    """Number labels that sit in a row ending at one end of a leader line."""
    found = []
    while True:
        near = [(r, t) for r, t in labels if VALUE.fullmatch(t) and (r, t) not in found
                and abs(middle(r)[1] - y) < 4 and -2 <= ((x - r.x1) if step < 0 else (r.x0 - x)) < 6]
        if not near:
            return " ".join(t for r, t in sorted(found, key=lambda f: f[0].x0))
        found.append(near[0])
        x = near[0][0].x0 if step < 0 else near[0][0].x1


def touched(pixels, zoom, end, step, names):
    """The legend entry whose colour lies just past the end of a leader line."""
    # The first points can fall on a white border, and a thin slice can lie just above or below.
    for beyond, down in itertools.product((1.5, 2.5, 3.5, 4.5), (0, -1, 1)):
        x, y = int((end.x - beyond * step) * zoom), int((end.y + down) * zoom)
        if 0 <= x < pixels.width and 0 <= y < pixels.height:
            gap, name = min((sum(abs(a - b) for a, b in zip(pixels.pixel(x, y), colour)), name)
                            for name, colour in names)
            if gap <= COLOUR_GAP:
                return name
    return None


def pie_charts(page, labels, box):
    """One line per pie, such as '2025: Europe = 48,595 (29.8%)'."""
    # Compared by centre, because PyMuPDF treats a flat line's box as empty and says it touches nothing.
    drawings = [d for d in page.get_drawings() if box.contains(pymupdf.Point(middle(d["rect"])))]
    names = legend(labels, drawings)
    if len(names) < 2:
        return []
    zoom, pixels, pies = 4, None, {}
    for d in drawings:
        if d["type"] != "s":
            continue
        for item in d["items"]:
            if item[0] != "l" or abs(item[1].y - item[2].y) > 1 or not 4 < abs(item[1].x - item[2].x) < 80:
                continue
            for near, far in (item[1:3], item[2:0:-1]):
                step = 1 if near.x > far.x else -1  # the side of the line the label is on
                value = beside_line(labels, near.x, near.y, step)
                if not value:
                    continue
                pixels = pixels or page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                name = touched(pixels, zoom, far, step, names)
                if name:
                    years = [(abs(middle(r)[0] - far.x), t) for r, t in labels
                             if YEAR.fullmatch(t) and 0 < near.y - r.y1 < 100]
                    pies.setdefault(min(years)[1] if years else "Chart", {}).setdefault(name, []).append(value)
    lines = []
    for title, values in pies.items():
        # Two labels on one colour means the match is not certain, so neither is reported.
        sure = [f"{name} = {found[0]}" for name, found in values.items() if len(found) == 1]
        unsure = [name for name, _ in names if len(values.get(name, [])) != 1]
        note = f" (could not match: {', '.join(unsure)})" if unsure else ""
        lines.append(f"{title}: " + "; ".join(sure) + note)
    return lines


def chart(page, box):
    """Matched values first, then every label in rows."""
    box, labels = pymupdf.Rect(box), phrases(page)
    matched = [] if page.rotation else bar_charts(labels, box) + pie_charts(page, labels, box)
    text = rows(page, box)
    if matched:
        return "Values matched to their labels:\n" + "\n".join(matched) + "\n\nAll labels as printed:\n" + text
    return "Labels as printed, row by row:\n" + text
