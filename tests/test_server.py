"""The MCP server, called the way the agent will call it: through an MCP client."""
import asyncio
import json
import sys

import pymupdf
import pytest
from mcp import Client, StdioServerParameters


@pytest.fixture
def report(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "r.pdf")
    region = {"id": "p1-0", "page": 1, "kind": "table", "section": "Notes", "title": "Costs (In ₹ crore)",
              "box": [0, 0, 1, 1], "text": "Item | 2025\nRent | 12"}
    (tmp_path / "r.jsonl").write_text(json.dumps(region) + "\n", encoding="utf-8")
    return StdioServerParameters(command=sys.executable, args=[
        "-m", "finagent.server", str(tmp_path / "r.jsonl"), str(tmp_path / "r.pdf")])


def test_all_four_tools_work_through_a_real_server_process(report):
    async def session():
        async with Client(report, read_timeout_seconds=60) as client:
            listed = (await client.list_tools()).tools
            calls = [("search_report", {"query": "rent"}), ("read_table", {"region_id": "p1-0"}),
                     ("read_chart", {"region_id": "p1-0"}), ("calculate", {"expression": "12 * 2"}),
                     ("calculate", {"expression": "import os"}), ("read_table", {})]
            return listed, [await client.call_tool(name, args) for name, args in calls]

    listed, results = asyncio.run(session())
    assert [t.name for t in listed] == ["search_report", "read_table", "read_chart", "calculate"]
    assert all(t.description for t in listed)
    assert all(p.get("description") for t in listed for p in t.input_schema["properties"].values())

    texts = [r.content[0].text for r in results]
    assert [bool(r.is_error) for r in results] == [False, False, True, False, True, True]
    assert "₹" in texts[0] and "Rent | 12" in texts[0]
    assert "Rent | 12" in texts[1]
    assert "Use read_table" in texts[2]
    assert texts[3] == "24"
    assert "Cannot calculate" in texts[4]
    assert "region_id" in texts[5]
