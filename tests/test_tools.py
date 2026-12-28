"""The four tools, on a small report made here so that no company's PDF is needed."""
import json

import pymupdf
import pytest

from finagent.tools import MAX_CHARS, Toolbox, ToolError

BLUE, GREEN = (0.0, 0.4, 0.8), (0.2, 0.7, 0.3)
TABLE = "Particulars | 2025 | 2024\nTravel cost | 300 | 280\nInsurance cost | 45 | 40\nRent cost | 12 | 11\nPower | 7 | 6"


def bars(page):
    page.insert_text((50, 75), "Free cash flows")
    page.insert_text((50, 95), "In crore")
    for x, year, value, top in ((60, "2023", "204", 160), (120, "2024", "238", 140), (180, "2025", "345", 110)):
        page.insert_text((x, 200), year)
        page.insert_text((x, top), value)
        page.draw_rect((x, top + 5, x + 10, 188), fill=BLUE)


def pie(page, second=GREEN):
    """Two half-slices, each joined to its number by a line. The order on the page is not the legend's."""
    page.insert_text((100, 280), "2025")
    page.draw_rect((130, 300, 180, 320), color=None, fill=second)
    page.draw_rect((130, 330, 180, 350), color=None, fill=BLUE)
    for y, value in ((310, "111"), (340, "222")):
        page.insert_text((80, y + 4), value)
        page.draw_line((103, y), (131, y), color=(0.8, 0.8, 0.8))
    for y, name, colour in ((400, "North", BLUE), (420, "South", GREEN)):
        page.draw_rect((80, y - 8, 88, y), color=None, fill=colour)
        page.insert_text((92, y), name)


@pytest.fixture
def make(tmp_path):
    def build(draw_pie=pie, table=TABLE):
        doc = pymupdf.open()
        doc.new_page()
        bars(doc.new_page())
        draw_pie(doc.new_page())
        side = doc.new_page()
        side.set_rotation(90)
        for text, x, y in (("Region", 50, 50), ("Staff", 200, 50), ("Asia", 50, 80), ("41", 200, 80)):
            point = pymupdf.Point(x, y) * side.derotation_matrix  # where it must go to look upright
            side.insert_text(point, text, rotate=90)
        doc.save(tmp_path / "r.pdf")
        page = [0, 0, 612, 850]
        regions = [
            ("p1-0", 1, "table", "Expenses", table), ("p1-1", 1, "text", "", "Travel resumed during the year."),
            ("p2-0", 2, "chart", "Cash", "204 238 345 flows"), ("p3-0", 3, "chart", "Regions", "111 222 North South"),
            ("p4-0", 4, "chart", "Staff", "41 Region Asia")]
        with open(tmp_path / "r.jsonl", "w", encoding="utf-8") as f:
            for i, number, kind, title, text in regions:
                f.write(json.dumps({"id": i, "page": number, "kind": kind, "section": "Notes", "title": title,
                                    "box": page, "text": text}) + "\n")
        return Toolbox(tmp_path / "r.jsonl", tmp_path / "r.pdf")
    return build


def test_search_shows_id_page_and_the_matching_row(make):
    text = make().search_report("rent")
    assert text.startswith("[p1-0] page 1, table: Notes - Expenses")
    assert "Rent cost | 12 | 11" in text and "Power" not in text
    assert "read_table with region_id p1-0" in text


def test_search_shows_the_first_half_of_a_wrapped_row_name(make):
    table = TABLE + "\nLegal fees and\nother charges | 99 | 98"
    assert "Legal fees and\nother charges | 99 | 98" in make(table=table).search_report("legal fees")


def test_search_keeps_each_row_under_its_own_heading(make):
    table = ("Segment | Retail | Energy\nIn crore\nYear ended March\nRevenue\n2025 | 90 | 80\n2024 | 70 | 60\n"
             "Growth | 1 | 2\nMargin (%)\n2025 | 9 | 8\n2024 | 7 | 6")
    text = make(table=table).search_report("margin 2024")
    assert "...\nMargin (%)\n2025 | 9 | 8\n2024 | 7 | 6" in text


def test_search_shows_whole_paragraphs_and_names_tables_on_that_page(make):
    text = make().search_report("travel resumed")
    assert "Travel resumed during the year.\n(Also on this page: table p1-0)" in text


@pytest.mark.parametrize("query", ["", "  ", "xylophone"])
def test_search_explains_when_there_is_nothing(make, query):
    with pytest.raises(ToolError):
        make().search_report(query)


def test_read_table_returns_every_row(make):
    assert make().read_table("p1-0").endswith(TABLE)


def test_read_table_accepts_brackets_and_capitals(make):
    assert make().read_table(" [P1-0] ").endswith(TABLE)


def test_long_tables_are_cut_at_a_row_and_say_so(make):
    table = "\n".join(f"Item {n} | {n}" for n in range(1000))
    lines = make(table=table).read_table("p1-0").split("\n")
    assert len("\n".join(lines)) < MAX_CHARS + 200
    shown = lines[1:-1]
    assert shown == table.split("\n")[:len(shown)]
    assert lines[-1].startswith(f"({1000 - len(shown)} more rows not shown")


def test_sideways_tables_are_turned_upright(make):
    box = make()
    assert "Region | Staff\nAsia | 41" in box.read_table("p4-0")
    with pytest.raises(ToolError, match="Use read_table"):
        box.read_chart("p4-0")


def test_bar_values_are_matched_to_their_years(make):
    assert "Free cash flows (In crore): 2023 = 204; 2024 = 238; 2025 = 345" in make().read_chart("p2-0")


def test_pie_values_are_matched_by_colour_not_order(make):
    line = next(x for x in make().read_chart("p3-0").split("\n") if x.startswith("2025: "))
    assert set(line.removeprefix("2025: ").split("; ")) == {"South = 111", "North = 222"}


def test_pie_values_that_cannot_be_matched_are_not_guessed(make):
    text = make(draw_pie=lambda page: pie(page, second=(0.9, 0.1, 0.1))).read_chart("p3-0")
    assert "2025: North = 222 (could not match: South)" in text
    assert "= 111" not in text and "111" in text


def test_two_labels_on_one_colour_are_not_guessed(make):
    assert "North =" not in make(draw_pie=lambda page: pie(page, second=BLUE)).read_chart("p3-0")


@pytest.mark.parametrize("tool, region, hint", [
    ("read_table", "p2-0", "Use read_chart"), ("read_chart", "p1-0", "Use read_table"),
    ("read_table", "p1-1", "paragraph"), ("read_table", "p1-9", "That page has: p1-0"),
    ("read_table", "", "search_report"), ("read_chart", "page 3", "search_report")])
def test_wrong_ids_get_a_useful_message(make, tool, region, hint):
    with pytest.raises(ToolError, match=hint):
        getattr(make(), tool)(region)


@pytest.mark.parametrize("expression, result", [
    ("(1,223 - 1,007) / 1,007 * 100", "21.4499"), ("2 + 2", "4"), ("1,62,990 * 1", "162990"),
    ("1 / 3000", "0.000333333"), ("5 - 5", "0"), ("3 - 10", "-7")])
def test_calculate(make, expression, result):
    assert make().calculate(expression) == result


def test_calculate_refuses_code(make):
    with pytest.raises(ToolError, match="Cannot calculate"):
        make().calculate("__import__('os')")


def test_regions_from_another_report_are_refused(make, tmp_path):
    make()
    short = pymupdf.open()
    short.new_page()
    short.save(tmp_path / "short.pdf")
    with pytest.raises(ValueError, match="was not made from"):
        Toolbox(tmp_path / "r.jsonl", tmp_path / "short.pdf")
