"""These tests use a fake server reply, so they need neither Ollama nor a GPU."""
import urllib.error

import pytest

from finagent import llm

SCHEMA = {"type": "object", "properties": {"value": {"type": "string"}}, "required": ["value"]}
MESSAGES = [{"role": "user", "content": "Hi"}]


@pytest.fixture
def server(monkeypatch):
    """Replies with `server.raw` and remembers the request in `server.body`."""
    class Server:
        raw = {"message": {"content": '{"value": "301"}'}, "done_reason": "stop",
               "prompt_eval_count": 50, "eval_count": 8}
        body = None

        def post(self, body):
            self.body = body
            return self.raw

    fake = Server()
    monkeypatch.setattr(llm, "_post", fake.post)
    return fake


def test_form_is_parsed_and_costs_are_recorded(server):
    reply = llm.ask(MESSAGES, SCHEMA)
    assert reply.data == {"value": "301"}
    assert (reply.prompt_tokens, reply.reply_tokens) == (50, 8)
    assert reply.seconds >= 0


def test_request_uses_the_shared_settings(server):
    llm.ask(MESSAGES, SCHEMA)
    assert server.body["model"] == llm.MODEL
    assert server.body["options"] == llm.OPTIONS
    assert server.body["think"] is False
    assert server.body["format"] == SCHEMA


def test_plain_text_needs_no_form(server):
    server.raw = {"message": {"content": " READY "}}
    reply = llm.ask(MESSAGES)
    assert reply.text == "READY" and reply.data is None
    assert "format" not in server.body


def test_tool_calls_are_returned(server):
    calls = [{"function": {"name": "calculate", "arguments": {"expression": "1+1"}}}]
    server.raw = {"message": {"content": "", "tool_calls": calls}}
    assert llm.ask(MESSAGES, tools=[{}]).tool_calls == calls


def test_broken_json_is_an_error(server):
    server.raw = {"message": {"content": "the answer is 301"}}
    with pytest.raises(llm.ModelError, match="not valid JSON"):
        llm.ask(MESSAGES, SCHEMA)


def test_cut_off_reply_is_an_error(server):
    server.raw = {"message": {"content": "{"}, "done_reason": "length", "eval_count": 512}
    with pytest.raises(llm.ModelError, match="cut off"):
        llm.ask(MESSAGES, SCHEMA)


def test_missing_server_gives_a_helpful_message(monkeypatch):
    def refuse(*args, **kwargs):
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(llm.urllib.request, "urlopen", refuse)
    with pytest.raises(llm.ModelError, match="start_ollama"):
        llm.ask(MESSAGES)
