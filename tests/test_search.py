import pymupdf

from finagent.eval_search import found
from finagent.extract import page_regions, table_text
from finagent.search import BM25, tokens


def region(i, text, page=1):
    return {"id": str(i), "page": page, "kind": "text", "section": "", "title": "", "text": text}


def test_tokens_normalise_years_commas_and_plurals():
    assert tokens("Revenues in FY25: 1,62,990") == ["revenue", "2025", "162990"]


def test_bm25_ranks_the_matching_region_first():
    index = BM25([region(0, "board of directors"), region(1, "insurance expense 301"), region(2, "travel expense")])
    assert index.search("insurance expense")[0][1]["id"] == "1"


def test_bm25_returns_nothing_for_unknown_words():
    assert BM25([region(0, "board of directors")]).search("xylophone") == []


def test_short_numbers_only_count_on_the_cited_page():
    evidence = [{"pdf_page": 5, "value": "69"}]
    assert not found(evidence, [region(0, "DSO 69", page=4)], any_page=True)
    assert found(evidence, [region(0, "DSO 69", page=5)], any_page=True)


def test_value_must_match_a_whole_number():
    evidence = [{"pdf_page": 1, "value": "585"}]
    assert not found(evidence, [region(0, "15,856")], any_page=True)


def test_every_value_is_needed():
    evidence = [{"pdf_page": 1, "value": "1,223"}, {"pdf_page": 1, "value": "1,007"}]
    assert not found(evidence, [region(0, "1,223")], any_page=True)


def test_table_text_keeps_rows_and_cells():
    words = [(10, 10, 60, 20, "Insurance"), (200, 10, 220, 20, "301"), (10, 30, 50, 40, "Travel"), (200, 30, 220, 40, "99")]
    assert table_text(words) == "Insurance | 301\nTravel | 99"


def test_narrow_gap_between_headings_still_splits_cells():
    words = [(10, 10, 40, 22, "Retail"), (45, 10, 90, 22, "Energy,"), (92.5, 10, 130, 22, "Utilities"), (136, 10, 170, 22, "Hi-Tech")]
    assert table_text(words) == "Retail | Energy, Utilities | Hi-Tech"


def test_ruled_table_is_extracted_as_one_region():
    page = pymupdf.open().new_page()
    for i, (name, a, b) in enumerate([("Particulars", "2025", "2024"), ("Insurance", "301", "210"), ("Fuel", "222", "199")]):
        y = 100 + 20 * i
        page.draw_line((50, y), (400, y))
        page.insert_text((55, y + 14), name)
        page.insert_text((250, y + 14), a)
        page.insert_text((350, y + 14), b)
    page.draw_line((50, 160), (400, 160))
    tables = [r for r in page_regions(page) if r[0] == "table"]
    assert len(tables) == 1
    assert "Insurance | 301 | 210" in tables[0][3]


def table(i, text, section="", page=1):
    return {"id": str(i), "page": page, "kind": "table", "section": section, "title": "Expenses", "text": text}


def test_long_table_is_found_by_one_row():
    items = "\n".join(f"Item{chr(97 + n % 26)} | {n} | {n}" for n in range(60))
    long_table = table(9, f"Particulars\n2025 | 2024\n{items}\nInsurance | 301 | 210")
    paragraph = region(0, "The directors met four times and reviewed the insurance policy, risk controls, audit plans, "
                          "succession, training, supplier contracts, office safety and other matters raised by members")
    texts = [paragraph, long_table] + [region(n, f"unrelated paragraph {n}") for n in range(1, 9)]
    assert BM25(texts, rows=True).search("insurance")[0][1]["id"] == "9"
    assert BM25(texts, rows=False).search("insurance")[0][1]["id"] == "0"  # the problem rows solve


def test_standalone_section_is_skipped_unless_asked_for():
    index = BM25([table(0, "Insurance | 100", "Standalone Financial Statements"),
                  table(1, "Insurance | 301", "Consolidated Financial Statements")])
    assert [r["id"] for _, r in index.search("insurance")] == ["1"]
    assert index.search("standalone insurance")[0][1]["id"] == "0"
