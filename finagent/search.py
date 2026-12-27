"""BM25 keyword search over report regions.

Options beyond plain BM25, each measured separately in eval_search.py:
rows          index tables and charts row by row; a region scores as its best row
consolidated  skip standalone sections unless the question asks for standalone figures
synonyms      also match common finance terms, at half weight
"""
import collections
import json
import math
import re

STOPWORDS = set("a an and are as at be been by did do does for from had has have how if in into is it its "
                "many much of on one or s so than that the their them they this to was were what when "
                "where which who will with would".split())

SYNONYMS = {  # general finance vocabulary, in token form (no plural s)
    "attrition": ["turnover"], "capitalisation": ["capitalization"], "dso": ["outstanding", "sale"],
    "spend": ["expense", "cost"], "spent": ["expense", "cost"], "spending": ["expense", "cost"],
    "pay": ["expense"], "cost": ["expense"], "staff": ["employee"], "region": ["geography"],
    "grew": ["growth"], "grow": ["growth"], "sale": ["revenue"], "debtor": ["receivable"],
    "borrowing": ["debt"], "loan": ["borrowing"], "dividend": ["payout"], "headcount": ["employee"],
}


def tokens(text):
    """Lower-case words and numbers. FY25 becomes 2025, commas go, plurals lose their s."""
    text = re.sub(r"\bfy\s?(\d\d)\b", r"20\1", text.lower().replace("’", "'"))
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    out = []
    for t in re.findall(r"\d+(?:\.\d+)?|[a-z]+", text):
        if t in STOPWORDS:
            continue
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def index_tokens(text):
    """Tokens worth indexing: words and years. Other numbers only make a row look long."""
    return [t for t in tokens(text) if not t[0].isdigit() or re.fullmatch(r"(19|20)\d\d", t)]


def row_texts(region):
    """One text per row, each with the table's title, header and nearest sub-heading."""
    lines = region["text"].split("\n")
    header, heading, out = " ".join(lines[:3]), "", []
    for line in lines:
        if re.search(r"\d", line):
            out.append(f"{region['title'][-100:]} {header} {heading} {line}")
        else:
            heading = line  # a sub-heading, or the first half of a wrapped row label
    return out or [f"{region['title']} {region['text']}"]


class BM25:
    def __init__(self, regions, k1=1.5, b=0.75, rows=True, consolidated=True, synonyms=True):
        self.regions, self.k1, self.b = regions, k1, b
        self.consolidated, self.synonyms = consolidated, synonyms
        self.owner, self.counts = [], []
        for i, r in enumerate(regions):
            if rows and r["kind"] != "text":
                units = [index_tokens(f"{r['section']} {t}") for t in row_texts(r)]
            else:
                units = [(index_tokens if rows else tokens)(f"{r['section']} {r['title']} {r['text']}")]
            for unit in units:
                self.owner.append(i)
                self.counts.append(collections.Counter(unit))
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = sum(self.lengths) / max(len(self.lengths), 1)
        self.postings = collections.defaultdict(list)
        for u, c in enumerate(self.counts):
            for t in c:
                self.postings[t].append(u)

    def query_weights(self, query):
        weights = {t: 1.0 for t in tokens(query)}
        if self.synonyms:
            for t in list(weights):
                for s in SYNONYMS.get(t, []):
                    weights.setdefault(s, 0.5)
        return weights

    def search(self, query, k=3):
        """The k best regions, best first, as (score, region)."""
        scores = collections.Counter()
        for t, weight in self.query_weights(query).items():
            found = self.postings.get(t, [])
            idf = math.log(1 + (len(self.counts) - len(found) + 0.5) / (len(found) + 0.5))
            for u in found:
                tf = self.counts[u][t]
                norm = self.k1 * (1 - self.b + self.b * self.lengths[u] / self.average)
                scores[u] += weight * idf * tf * (self.k1 + 1) / (tf + norm)
        best = {}
        skip = self.consolidated and "standalone" not in query.lower()
        for u, s in scores.items():
            i = self.owner[u]
            if not (skip and "standalone" in self.regions[i]["section"].lower()):
                best[i] = max(best.get(i, 0), s)
        order = sorted(best, key=lambda i: (-best[i], i))
        return [(best[i], self.regions[i]) for i in order[:k]]


def load_regions(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]
