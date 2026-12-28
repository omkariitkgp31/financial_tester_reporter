"""The four tools the agent can use. Plain Python here; finagent/server.py offers them over MCP.

search_report   the 3 best places in the report, with the rows that match
read_table      every row of one table
read_chart      every value of one chart, matched to its label where that is certain
calculate       the same safe calculator the pipeline uses
"""
import math

import pymupdf

from finagent import charts
from finagent.calculator import CalculatorError, calculate
from finagent.extract import NUMBER
from finagent.pipeline import TOP_K
from finagent.search import BM25, load_regions, tokens

HEADER_ROWS = 3
MATCHING_ROWS = 4
MAX_CHARS = 4000  # longest table or chart; the model holds 8,192 tokens and numbers use many


class ToolError(ValueError):
    """The tool cannot do what was asked. The message tells the model what to try instead."""


class Toolbox:
    def __init__(self, regions_path, pdf_path):
        self.regions = load_regions(regions_path)
        self.by_id = {r["id"]: r for r in self.regions}
        self.index = BM25(self.regions)  # the same search as the pipeline
        self.doc = pymupdf.open(pdf_path)
        self.texts = {}
        if self.regions and max(r["page"] for r in self.regions) > len(self.doc):
            raise ValueError(f"{regions_path} was not made from {pdf_path}")

    def kind(self, region):
        """Tables on sideways pages were extracted as 'chart', because their lines run the other way."""
        if region["kind"] == "chart" and self.doc[region["page"] - 1].rotation:
            return "table"
        return region["kind"]

    def text(self, region):
        if region["id"] not in self.texts:
            page, text = self.doc[region["page"] - 1], region["text"]
            if region["kind"] == "chart":
                read = charts.rows if self.kind(region) == "table" else charts.chart
                text = read(page, region["box"])
            self.texts[region["id"]] = charts.rupee(text)
        return self.texts[region["id"]]

    def heading(self, region):
        name = " - ".join(x for x in (region["section"], region["title"]) if x)
        return charts.rupee(f"[{region['id']}] page {region['page']}, {self.kind(region)}: {name}")

    def matching_rows(self, query, lines):
        """Line numbers of the rows sharing the rarest words with the query, and of their headings."""
        total = len(self.index.counts)
        weights = {t: w * math.log(1 + total / (1 + len(self.index.postings.get(t, []))))
                   for t, w in self.index.query_weights(query).items()}
        scored, label = [], None  # label: the heading, or first half of a wrapped name, above a row
        for n, line in enumerate(lines):
            if NUMBER.search(line):
                words = set(tokens(line)) | (set(tokens(lines[label])) if label is not None else set())
                scored.append((sum(weights.get(t, 0) for t in words), -n, label))
            else:
                label = n
        best = sorted((s for s in scored if s[0] > 0), key=lambda s: s[:2], reverse=True)[:MATCHING_ROWS]
        return {x for _, n, label in best for x in (-n, label) if x is not None}

    def search_report(self, query):
        if not query.strip():
            raise ToolError("The query is empty. Give a few search words.")
        hits = [r for _, r in self.index.search(query, TOP_K)]
        if not hits:
            raise ToolError("Nothing found. Try different words.")
        parts = []
        for region in hits:
            text = self.text(region)
            if self.kind(region) != "text":
                lines = text.split("\n")
                keep = sorted({*range(min(HEADER_ROWS, len(lines))), *self.matching_rows(query, lines)})
                # "..." marks a gap, so that a row is not read as part of the heading above the gap.
                text = "\n".join(("...\n" if n and n - 1 not in keep else "") + lines[n] for n in keep)
                if len(keep) < len(lines):
                    text += (f"\n({len(lines) - len(keep)} more rows: "
                             f"read_{self.kind(region)} with region_id {region['id']})")
            elif others := [f"{self.kind(r)} {r['id']}" for r in self.regions
                            if r["page"] == region["page"] and r["kind"] != "text"]:
                text += f"\n(Also on this page: {', '.join(others)})"
            parts.append(f"{self.heading(region)}\n{text}")
        return "\n\n".join(parts)

    def _read(self, region_id, kind):
        wanted = region_id.strip().strip("[]").lower()
        region = self.by_id.get(wanted)
        if region is None:
            same_page = [r["id"] for r in self.regions
                         if wanted and r["id"].startswith(wanted.split("-")[0] + "-") and self.kind(r) == kind]
            hint = f"That page has: {', '.join(same_page)}." if same_page else "Use an id from search_report."
            raise ToolError(f"There is no {kind} called {region_id!r}. {hint}")
        actual = self.kind(region)
        if actual == "text":
            raise ToolError(f"{wanted} is a paragraph, and search_report already shows all of it.")
        if actual != kind:
            raise ToolError(f"{wanted} is a {actual}. Use read_{actual}.")
        text = self.text(region)
        if len(text) > MAX_CHARS:
            kept = text[:MAX_CHARS].rsplit("\n", 1)[0]
            left = text.count("\n") - kept.count("\n")
            text = f"{kept}\n({left} more rows not shown. search_report shows the rows that match your words.)"
        return f"{self.heading(region)}\n{text}"

    def read_table(self, region_id):
        return self._read(region_id, "table")

    def read_chart(self, region_id):
        return self._read(region_id, "chart")

    def calculate(self, expression):
        try:
            value = calculate(expression)
        except CalculatorError as error:
            raise ToolError(f"Cannot calculate: {error}") from None
        return format(value, ".6g") if 0 < abs(value) < 1 else f"{value:.4f}".rstrip("0").rstrip(".")
