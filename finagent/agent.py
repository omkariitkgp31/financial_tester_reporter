"""The agent: the model picks its own tools, and code checks its answer.

    think -> act -> think ... -> answer -> check -> finished
      ^                                      |
      +---------- told what is wrong --------+

The model does "think" and "answer". Ordinary code does "act" (over MCP) and "check" (by rule).
One question:  python -m finagent.agent --ask "What was revenue in FY25?" build/infosys.jsonl report.pdf
Question file: python -m finagent.agent questions.jsonl regions.jsonl report.pdf results.jsonl
"""
import asyncio
import json
import operator
import os
import re
import sys
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from mcp import Client, StdioServerParameters

from finagent import llm
from finagent.calculator import CalculatorError, calculate
from finagent.checker import Checker
from finagent.pipeline import FORM, FORM_HELP, RULES, plain_value, summary
from finagent.search import load_regions

MAX_TOOL_CALLS = 8     # for the whole question, retries included
MAX_RETRIES = 2        # new attempts after a failed check
MESSAGE_TOKENS = 6000  # of the model's 8,192; the rest is for tool descriptions and the reply

INSTRUCTIONS = f"""{RULES}

Get the evidence with the tools. Never answer from memory.
Start with search_report. If the results do not show what you need, search again with other words, or read a table or chart they name.
If the question needs several numbers, find each one. Use calculate for all arithmetic.
You can make at most {MAX_TOOL_CALLS} tool calls. When you have the evidence, reply with a short answer and its page number."""

HEADING = re.compile(r"^\[(p(\d+)-\d+)\] page .*$", re.M)  # starts each result of the report tools
TOKEN = re.compile(r"\d|[^\W\d]{1,6}|[^\w\s]|\n")            # the model reads numbers digit by digit


class State(TypedDict):
    question: str
    messages: Annotated[list, operator.add]  # the conversation so far
    steps: Annotated[list, operator.add]     # what happened and what it cost, saved with the result
    wanted: list                             # tool calls the model has just asked for
    calls: int
    attempts: int
    form: dict | None
    problems: list


def tokens_in(messages):
    """Roughly how many tokens the messages take."""
    return sum(len(TOKEN.findall(m["content"])) for m in messages)


def fit(messages, limit=MESSAGE_TOKENS):
    """Cut the oldest tool results down to their headings until the messages fit.

    Without this, Ollama silently drops the start of a conversation that is too long.
    """
    messages = list(messages)
    results = [n for n, m in enumerate(messages) if m["role"] == "tool"]
    for n in results[:-1]:
        if tokens_in(messages) <= limit:
            break
        headings = [m[0] for m in HEADING.finditer(messages[n]["content"])]
        if headings:
            messages[n] = {**messages[n], "content": "\n".join(headings) + "\n(Shortened. Call the tool again to see it.)"}
    return messages


def same_call(messages, name, arguments):
    """Whether this call was already made and its full result is still in front of the model."""
    shown, asked = fit(messages), []
    for original, message in zip(messages, shown):
        asked += [c["function"] for c in message.get("tool_calls", [])]
        if message["role"] == "tool":
            call = asked.pop(0)
            if (call["name"], call["arguments"]) == (name, arguments) and message == original:
                return True
    return False


class Agent:
    def __init__(self, tools, call_tool, checker):
        """tools: descriptions for the model. call_tool(name, arguments) -> (text, is_error)."""
        self.tools, self.call_tool, self.checker = tools, call_tool, checker
        graph = StateGraph(State)
        for node in (self.think, self.act, self.answer, self.check):
            graph.add_node(node.__name__, node)
        graph.add_edge(START, "think")
        graph.add_conditional_edges("think", lambda s: "act" if s["wanted"] else "answer", ["act", "answer"])
        graph.add_conditional_edges("act", self.next_attempt, ["think", "answer"])
        graph.add_edge("answer", "check")
        graph.add_conditional_edges("check", self.after_check, ["think", "answer", END])
        self.graph = graph.compile()

    @staticmethod
    def next_attempt(state):
        """With no tool calls left, all the model can do is answer."""
        return "think" if state["calls"] < MAX_TOOL_CALLS else "answer"

    def after_check(self, state):
        if not state["problems"] or state["attempts"] > MAX_RETRIES:
            return END
        return self.next_attempt(state)

    @staticmethod
    def ask(step, messages, **options):
        """Ask the model. Returns the reply, or None if it is unusable, and a record of the step."""
        start = time.perf_counter()
        try:
            reply = llm.ask(messages, **options)
        except llm.ServerError:
            raise  # a setup problem must stop the run, not count as a wrong answer
        except llm.ModelError as error:
            return None, {"step": step, "error": str(error), "seconds": round(time.perf_counter() - start, 2)}
        return reply, {"step": step, "seconds": reply.seconds, "prompt_tokens": reply.prompt_tokens,
                       "reply_tokens": reply.reply_tokens}

    async def think(self, state):
        reply, step = self.ask("think", fit(state["messages"]), tools=self.tools)
        if reply is None:
            return {"wanted": [], "steps": [step]}
        wanted = reply.tool_calls[:MAX_TOOL_CALLS - state["calls"]]
        message = {"role": "assistant", "content": reply.text}
        if wanted:
            message["tool_calls"] = wanted
        return {"wanted": wanted, "messages": [message], "steps": [{**step, "text": reply.text}]}

    async def act(self, state):
        messages, steps = [], []
        for call in state["wanted"]:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            if same_call(state["messages"], name, arguments):
                text, is_error = "You already made this call and its result is above. Try something else.", True
            else:
                text, is_error = await self.call_tool(name, arguments)
            messages.append({"role": "tool", "tool_name": name, "content": text})
            steps.append({"step": "tool", "name": name, "arguments": arguments,
                          "regions": [m[1] for m in HEADING.finditer(text)], "error": text if is_error else None})
        return {"messages": messages, "steps": steps, "calls": state["calls"] + len(steps), "wanted": []}

    async def answer(self, state):
        request = {"role": "user", "content": f"{FORM_HELP}\n\nQuestion: {state['question']}"}
        reply, step = self.ask("answer", fit(state["messages"]) + [request], schema=FORM)
        form = reply.data if reply else None
        return {"form": form, "attempts": state["attempts"] + 1, "steps": [{**step, "form": form}]}

    async def check(self, state):
        form = state["form"]
        if form is None:
            problems = [f"The form could not be used: {state['steps'][-1]['error']}."]
        else:
            tools = [s for s in state["steps"] if s["step"] == "tool"]
            problems = self.checker.check(
                state["question"], form,
                calculations=[s["arguments"]["expression"] for s in tools if s["name"] == "calculate" and not s["error"]],
                seen_pages=[int(r[1:].split("-")[0]) for s in tools for r in s["regions"]])  # p15-0 is on page 15
        update = {"problems": problems, "steps": [{"step": "check", "problems": problems}]}
        if problems:
            given = json.dumps(form, ensure_ascii=False) if form else "nothing usable"
            update["messages"] = [{"role": "user", "content":
                                   f"You answered: {given}\nA check found: {' '.join(problems)}\nCorrect this."}]
        return update

    async def run(self, question):
        """Answer one question. The record has the pipeline's fields, plus the steps taken."""
        start = time.perf_counter()
        state = await self.graph.ainvoke(
            {"question": question, "steps": [], "wanted": [], "calls": 0, "attempts": 0, "form": None, "problems": [],
             "messages": [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": question}]},
            {"recursion_limit": 100})  # above anything the two limits allow
        steps, form = state["steps"], state["form"]
        record = {"question": question, "found": False, "value": None, "unit": "", "pages": [], "error": None,
                  "regions": list(dict.fromkeys(r for s in steps for r in s.get("regions", []))), "form": form,
                  "seconds": round(time.perf_counter() - start, 2),
                  "prompt_tokens": sum(s.get("prompt_tokens", 0) for s in steps),
                  "reply_tokens": sum(s.get("reply_tokens", 0) for s in steps),
                  "tool_calls": state["calls"], "retries": state["attempts"] - 1,
                  "stopped": state["problems"], "steps": steps}
        if form and form["found"] and not state["problems"]:
            try:
                value = calculate(form["formula"]) if form["formula"].strip() else plain_value(form["value"])
                record.update(found=True, value=value, unit=form["unit"], pages=form["pages"])
            except CalculatorError as error:
                record["error"] = str(error)
        return record


async def with_agent(regions_path, pdf_path, use):
    """Start the MCP server, build an agent on it, and pass it to use()."""
    server = StdioServerParameters(command=sys.executable, args=["-m", "finagent.server", regions_path, pdf_path])
    async with Client(server, read_timeout_seconds=60) as client:
        tools = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                   "parameters": t.input_schema}}
                 for t in (await client.list_tools()).tools]

        async def call_tool(name, arguments):
            result = await client.call_tool(name, arguments)
            return result.content[0].text, bool(result.is_error)

        await use(Agent(tools, call_tool, Checker(pdf_path)))


async def run_file(questions_path, regions_path, pdf_path, out_path):
    if os.path.exists(out_path):
        sys.exit(f"{out_path} already exists. Choose a new name so earlier results are kept.")
    questions = load_regions(questions_path)

    async def use(agent):
        with open(out_path, "w", encoding="utf-8", newline="\n") as out:
            for n, q in enumerate(questions, 1):
                # Only the question text goes in: never the expected answer, type or page.
                record = {"id": q["id"], "system": "agent", "model": llm.MODEL, **await agent.run(q["question"])}
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                print(f"{n}/{len(questions)} {q['id']}: {summary(record)}, {record['tool_calls']} tool calls, "
                      f"{record['retries']} retries", flush=True)

    await with_agent(regions_path, pdf_path, use)


def show(step):
    if step["step"] == "tool":
        return f"act     {step['name']} {step['arguments']} -> {step['error'] or ', '.join(step['regions']) or 'done'}"
    if step["step"] == "check":
        return f"check   {' '.join(step['problems']) or 'passed'}"
    said = step.get("error") or (step["text"] if step["step"] == "think" else json.dumps(step["form"], ensure_ascii=False))
    return f"{step['step']:<7} {said or '(asks for a tool)'}  [{step['seconds']}s, {step.get('prompt_tokens')} tokens in]"


async def ask_one(question, regions_path, pdf_path):
    async def use(agent):
        record = await agent.run(question)
        for step in record["steps"]:
            print(show(step))
        print("Answer:", summary(record))

    await with_agent(regions_path, pdf_path, use)


def main(args):
    if len(args) != 4:
        sys.exit(__doc__)
    problem = None
    try:
        asyncio.run(ask_one(*args[1:]) if args[0] == "--ask" else run_file(*args))
    except* llm.ServerError as group:  # the MCP client wraps errors in a group
        problem = group
    if problem:
        while isinstance(problem, BaseExceptionGroup):
            problem = problem.exceptions[0]
        sys.exit(f"Error: {problem}")


if __name__ == "__main__":
    main(sys.argv[1:])
