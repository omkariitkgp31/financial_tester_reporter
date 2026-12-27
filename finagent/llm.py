"""Send messages to the local model and record what each reply cost.

The fixed pipeline and the agent both use this file, so they share the same model and settings.
Usage: python -m finagent.llm "your question"     (the Ollama server must be running)
"""
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3.5-text:4b"
TIMEOUT = 180  # seconds
OPTIONS = {
    "temperature": 0,    # always pick the likeliest word, so runs are repeatable
    "seed": 1,
    "num_ctx": 8192,     # tokens the model can hold: prompt plus reply
    "num_predict": 512,  # longest reply
    "num_gpu": 99,       # every layer on the GPU
}


class ModelError(RuntimeError):
    """The model could not be reached, or its reply cannot be used."""


class ServerError(ModelError):
    """Ollama is not running or refused the request: a setup problem, not a wrong answer."""


@dataclass
class Reply:
    text: str
    seconds: float
    prompt_tokens: int
    reply_tokens: int
    data: dict | None = None                        # the filled-in form, when a schema was given
    tool_calls: list = field(default_factory=list)  # used by the agent


def ask(messages, schema=None, tools=None):
    """Send chat messages and return a Reply. With a schema, the reply is parsed JSON."""
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False, "options": OPTIONS}
    if schema:
        body["format"] = schema
    if tools:
        body["tools"] = tools
    start = time.perf_counter()
    raw = _post(body)
    seconds = time.perf_counter() - start

    message = raw["message"]
    reply = Reply(message.get("content", "").strip(), round(seconds, 2), raw.get("prompt_eval_count", 0),
                  raw.get("eval_count", 0), tool_calls=message.get("tool_calls") or [])
    if raw.get("done_reason") == "length":
        raise ModelError(f"reply was cut off after {reply.reply_tokens} tokens")
    if schema:
        try:
            reply.data = json.loads(reply.text)
        except json.JSONDecodeError:
            raise ModelError(f"reply is not valid JSON: {reply.text[:200]}") from None
    return reply


def _post(body):
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise ServerError(f"Ollama refused the request: {error.read().decode(errors='replace')[:300]}") from None
    except TimeoutError:
        raise ModelError(f"no reply within {TIMEOUT} seconds") from None
    except urllib.error.URLError as error:
        raise ServerError(f"cannot reach Ollama; start it with scripts/start_ollama.ps1 ({error.reason})") from None


if __name__ == "__main__":
    try:
        answer = ask([{"role": "user", "content": " ".join(sys.argv[1:])}])
    except ModelError as problem:
        sys.exit(f"Error: {problem}")
    print(answer.text)
    print(f"[{answer.seconds}s, {answer.prompt_tokens} tokens in, {answer.reply_tokens} tokens out]")
