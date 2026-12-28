"""Check that the local model can use the MCP tools. A smoke test, not a project result.

Starts finagent.server, gives the model the tools it lists, and carries out up to 6 tool calls
per question. None of these questions is in the development set.
Usage: python scripts/check_tools.py build/infosys.jsonl infosys-ar-25.pdf
"""
import asyncio
import sys

from mcp import Client, StdioServerParameters

from finagent import llm
from finagent.pipeline import RULES

CASES = [  # (question, text that a right answer contains)
    ("What was the Communication segment's revenue in FY24?", "17,991"),
    ("What were basic earnings per share in FY23?", "57.63"),
    ("How much revenue came from Europe in FY24?", "42,267"),
    ("What is 15% of 2,400?", "360"),
    ("Read table p161-0. What was the total energy consumed in FY24, in GJ?", "839,448"),
    ("Read chart p75-1. How much revenue came from India in FY24?", "3,881"),
]


async def main(regions, pdf):
    server = StdioServerParameters(command=sys.executable, args=["-m", "finagent.server", regions, pdf])
    async with Client(server, read_timeout_seconds=60) as client:
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in (await client.list_tools()).tools]
        right = 0
        for question, expected in CASES:
            print(f"\n{question}")
            messages = [{"role": "system", "content": RULES + "\nUse the tools. Then give a short answer and its page."},
                        {"role": "user", "content": question}]
            for _ in range(7):
                reply = llm.ask(messages, tools=tools)
                if not reply.tool_calls:
                    break
                messages.append({"role": "assistant", "content": reply.text, "tool_calls": reply.tool_calls})
                for call in reply.tool_calls:
                    name, arguments = call["function"]["name"], call["function"]["arguments"]
                    result = await client.call_tool(name, arguments)
                    text = result.content[0].text
                    print(f"  {name} {arguments} -> {'ERROR ' + text if result.is_error else f'{len(text)} characters'}"
                          f" ({reply.seconds}s, {reply.prompt_tokens} tokens in)")
                    messages.append({"role": "tool", "tool_name": name, "content": text})
            ok = expected.replace(",", "") in reply.text.replace(",", "")
            right += ok
            print(f"  {'RIGHT' if ok else 'WRONG'}: {reply.text[:300]!r}")
        print(f"\n{right}/{len(CASES)} right")


if __name__ == "__main__":
    try:
        asyncio.run(main(*sys.argv[1:]))
    except* llm.ModelError as group:  # the MCP client wraps errors in a group
        sys.exit(f"Error: {group.exceptions[0]}")
