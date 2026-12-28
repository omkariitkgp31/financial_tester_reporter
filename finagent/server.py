"""MCP server that offers the four report tools to any MCP client, over stdin and stdout.

Usage: python -m finagent.server build/infosys.jsonl infosys-ar-25.pdf
"""
import functools
import sys
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as MCPToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from finagent.tools import Toolbox, ToolError

RegionId = Annotated[str, Field(description="Id shown in square brackets by search_report, for example p12-0")]


def reported(function):
    """Pass our own error messages on to the model, so that it can try something else."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except ToolError as error:
            raise MCPToolError(str(error)) from None
    return wrapper


def build_server(box):
    server = MCPServer("financial-report")
    tool = server.tool(structured_output=False,
                       annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))

    @tool
    @reported
    def search_report(query: Annotated[str, Field(description="Search words, for example: employee benefit expenses 2025")]) -> str:
        """Search the annual report. Returns the 3 best places, each with an id, page number and matching rows."""
        return box.search_report(query)

    @tool
    @reported
    def read_table(region_id: RegionId) -> str:
        """Read every row of one table found by search_report."""
        return box.read_table(region_id)

    @tool
    @reported
    def read_chart(region_id: RegionId) -> str:
        """Read the values and labels of one chart found by search_report."""
        return box.read_chart(region_id)

    @tool
    @reported
    def calculate(expression: Annotated[str, Field(description="Numbers with + - * / ** and brackets, for example (120 - 100) / 100 * 100")]) -> str:
        """Work out arithmetic exactly. Use it for every sum, difference, percentage or ratio."""
        return box.calculate(expression)

    return server


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build_server(Toolbox(*sys.argv[1:])).run()
