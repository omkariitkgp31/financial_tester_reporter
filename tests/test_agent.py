"""The agent's loop and limits. The model and the tools are faked, so neither Ollama nor a GPU is needed."""
import asyncio
import json

import pymupdf
import pytest

from finagent import llm
from finagent.agent import INSTRUCTIONS, MAX_RETRIES, MAX_TOOL_CALLS, Agent, fit, same_call, tokens_in
from finagent.checker import Checker

GOOD = {"pages": [1], "value": "301", "formula": "", "unit": "crore", "found": True}
BAD = {**GOOD, "value": "999"}
CANNOT_TELL = {"pages": [], "value": "", "formula": "", "unit": "", "found": False}
RESULT = "[p1-0] page 1, table: Expenses\nInsurance | 301"


@pytest.fixture(scope="module")
def checker(tmp_path_factory):
    path = tmp_path_factory.mktemp("report") / "r.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "Insurance 301 210")
    doc.new_page().insert_text((50, 50), "Rent 12")
    doc.save(path)
    return Checker(path)


def tool(name, **arguments):
    return {"function": {"name": name, "arguments": arguments}}


def search(query="insurance"):
    return tool("search_report", query=query)


class Run:
    """Plays a script: thoughts are lists of tool calls (empty: ready to answer), forms are answers.

    The last entry of each list repeats for as long as the agent keeps asking.
    """

    def __init__(self, monkeypatch, checker, thoughts, forms, result=RESULT):
        self.thoughts, self.forms, self.result = list(thoughts), list(forms), result
        self.asked, self.called = [], []
        monkeypatch.setattr(llm, "ask", self.ask)
        self.record = asyncio.run(Agent(["tools"], self.call_tool, checker).run("How much was insurance?"))

    def ask(self, messages, schema=None, tools=None):
        self.asked.append(messages)
        script = self.forms if schema else self.thoughts
        item = script.pop(0) if len(script) > 1 else script[0]
        if isinstance(item, Exception):
            raise item
        if schema:
            return llm.Reply("", 1.0, 100, 10, data=item)
        assert tools == ["tools"]
        return llm.Reply("", 1.0, 100, 10, tool_calls=item)

    async def call_tool(self, name, arguments):
        self.called.append((name, arguments))
        return self.result, False

    @property
    def path(self):
        return [s["step"] for s in self.record["steps"]]


@pytest.fixture
def run(monkeypatch, checker):
    return lambda thoughts, forms, **more: Run(monkeypatch, checker, thoughts, forms, **more)


def test_a_right_answer_goes_straight_through(run):
    r = run([[search()], []], [GOOD])
    assert r.path == ["think", "tool", "think", "answer", "check"]
    assert (r.record["found"], r.record["value"], r.record["unit"], r.record["pages"]) == (True, "301", "crore", [1])
    assert (r.record["tool_calls"], r.record["retries"], r.record["regions"]) == (1, 0, ["p1-0"])
    assert (r.record["prompt_tokens"], r.record["reply_tokens"]) == (300, 30)


def test_the_model_sees_the_tool_result_and_then_the_reason_a_check_failed(run):
    r = run([[search()], [], []], [BAD, GOOD])
    assert r.asked[1][-1] == {"role": "tool", "tool_name": "search_report", "content": RESULT}
    assert "999 is not on page 1." in r.asked[3][-1]["content"]
    assert r.record["value"] == "301" and r.record["retries"] == 1


def test_it_gives_up_after_the_last_retry(run):
    r = run([[search()], []], [BAD])
    assert r.path.count("answer") == MAX_RETRIES + 1
    assert r.record["found"] is False and r.record["value"] is None and r.record["error"] is None
    assert "999" in r.record["stopped"][0]


def test_tool_calls_stop_at_the_limit_and_it_still_answers(run):
    r = run([[search(f"insurance {n}")] for n in range(20)], [GOOD])
    assert len(r.called) == r.record["tool_calls"] == MAX_TOOL_CALLS
    assert r.path[-2:] == ["answer", "check"] and r.record["found"]


def test_many_calls_in_one_reply_cannot_pass_the_limit(run):
    r = run([[search(f"insurance {n}") for n in range(20)]], [GOOD])
    assert len(r.called) == MAX_TOOL_CALLS
    asked = [m for m in r.asked[-1] if m.get("tool_calls")]
    assert len(asked[0]["tool_calls"]) == MAX_TOOL_CALLS


def test_the_limit_covers_retries_too(run):
    r = run([[search(f"insurance {n}")] for n in range(20)], [BAD])
    assert len(r.called) == MAX_TOOL_CALLS
    assert r.path[-6:] == ["answer", "check"] * 3


def test_a_repeated_call_is_not_carried_out_but_counts(run):
    r = run([[search()], [search()], []], [GOOD])
    assert len(r.called) == 1 and r.record["tool_calls"] == 2
    assert "already made" in r.record["steps"][3]["error"]


def test_cannot_tell_ends_without_a_retry(run):
    r = run([[search()], []], [CANNOT_TELL])
    assert r.record["found"] is False and r.record["retries"] == 0 and r.record["stopped"] == []


def test_formula_is_calculated_by_code(run):
    r = run([[search()], []], [{**GOOD, "value": "", "formula": "301 - 210"}])
    assert r.record["value"] == 91


def test_a_number_from_the_calculate_tool_is_accepted(run):
    r = run([[search()], [tool("calculate", expression="301 - 210")], []], [{**GOOD, "value": "91"}])
    assert r.record["value"] == "91" and r.record["retries"] == 0


def test_an_unusable_form_is_retried(run):
    r = run([[search()], []], [llm.ModelError("reply was cut off"), GOOD])
    assert r.record["value"] == "301" and r.record["retries"] == 1
    assert "cut off" in r.asked[3][-1]["content"]


def test_only_unusable_forms_end_as_cannot_tell(run):
    r = run([[]], [llm.ModelError("reply was cut off")])
    assert r.record["found"] is False and r.record["form"] is None


def test_a_failed_thought_moves_on_to_the_answer(run):
    r = run([llm.ModelError("no reply")], [CANNOT_TELL])
    assert r.path == ["think", "answer", "check"]


def test_a_setup_problem_stops_the_run(run):
    with pytest.raises(llm.ServerError):
        run([llm.ServerError("Ollama is not running")], [GOOD])


def test_the_record_can_be_saved(run):
    json.dumps(run([[search()], []], [BAD]).record)


def test_instructions_state_the_real_limit():
    assert f"at most {MAX_TOOL_CALLS} tool calls" in INSTRUCTIONS


def conversation(*contents):
    messages = [{"role": "system", "content": "Rules"}, {"role": "user", "content": "Question"}]
    for n, content in enumerate(contents):
        messages += [{"role": "assistant", "content": "", "tool_calls": [search(str(n))]},
                     {"role": "tool", "tool_name": "search_report", "content": content}]
    return messages


def test_oldest_results_are_shortened_first_and_the_newest_never():
    big = "[p1-0] page 1, table: Costs\n" + "Rent | 12\n" * 100
    messages = conversation(big, big, big)
    before = json.dumps(messages)
    short = fit(messages, tokens_in(messages) - 1)
    assert short[3]["content"].startswith("[p1-0] page 1, table: Costs\n(Shortened.")
    assert short[5] == messages[5] and short[7] == messages[7]
    assert fit(messages, 1)[7] == messages[7]
    assert json.dumps(messages) == before
    assert fit(messages, 10**6) == messages


def test_a_shortened_result_may_be_asked_for_again():
    big = "[p1-0] page 1, table: Costs\n" + "Rent | 12\n" * 800
    messages = conversation(big, big)
    assert not same_call(messages, "search_report", {"query": "0"})
    assert same_call(messages, "search_report", {"query": "1"})
