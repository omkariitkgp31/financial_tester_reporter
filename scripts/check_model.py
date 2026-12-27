"""Check that the local model fits on the GPU, is fast enough and can call tools.

Needs a running Ollama server. Uses made-up numbers, not text from either report.
Stops early if the model is not fully on the GPU, because timings would mean little.
Usage: python scripts/check_model.py [model]
"""
import json
import sys
import time
import urllib.request

URL = "http://127.0.0.1:11434"
MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3.5-text:4b"
OPTIONS = {"temperature": 0, "seed": 1, "num_ctx": 8192, "num_predict": 400,
           "num_gpu": 99}  # every layer on the GPU; Ollama otherwise keeps 1 GB in reserve


def tool(name, description, **params):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "required": list(params),
                       "properties": {k: {"type": "string", "description": v}
                                      for k, v in params.items()}}}}


TOOLS = [
    tool("search_report", "Search the annual report for passages and tables.", query="Search words"),
    tool("calculate", "Evaluate an arithmetic expression.", expression="For example (12-10)/10*100"),
]

# (question, tool the model should call first; None means answer without a tool)
CASES = [
    ("What was revenue from operations in FY25?", "search_report"),
    ("Revenue was 1,250 crore in FY25 and 1,000 crore in FY24. What was the growth in percent?", "calculate"),
    ("How much did the company spend on employee benefits?", "search_report"),
    ("Profit was 180 crore on revenue of 1,440 crore. What was the profit margin in percent?", "calculate"),
    ("Reply with only the word READY. Do not use a tool.", None),
]


def call(path, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(URL + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def chat(messages, tools=None):
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False, "options": OPTIONS}
    if tools:
        body["tools"] = tools
    start = time.time()
    reply = call("/api/chat", body)
    return reply, time.time() - start


start = time.time()
call("/api/generate", {"model": MODEL, "options": OPTIONS})  # loads the model without generating
loaded = next(m for m in call("/api/ps")["models"] if m["name"] == MODEL)
on_gpu = 100 * loaded["size_vram"] / loaded["size"]
print(f"{MODEL}: loaded in {time.time() - start:.1f}s, {loaded['size'] / 1e9:.2f} GB, {on_gpu:.0f}% on GPU")
if on_gpu < 100:
    sys.exit("STOP: not fully on the GPU. Close other apps to free GPU memory and RAM, then retry.")

passed = 0
for question, expected in CASES:
    reply, seconds = chat([{"role": "system", "content": "Use a tool whenever the answer needs the report or arithmetic."},
                           {"role": "user", "content": question}], TOOLS)
    calls = reply["message"].get("tool_calls") or []
    got = calls[0]["function"]["name"] if calls else None
    passed += got == expected
    shown = calls[0]["function"] if calls else reply["message"]["content"][:80]
    print(f"{'PASS' if got == expected else 'FAIL'} {seconds:5.1f}s  expected {expected}, got {shown}")
print(f"tool choice: {passed}/{len(CASES)}")

# About 3 passages of context, the size of a real baseline prompt.
passage = "\n".join(f"Line item {i} | {1000 + 7 * i} | {900 + 5 * i}" for i in range(1, 161))
reply, seconds = chat([{"role": "user", "content": f"Item | FY25 | FY24\n{passage}\n\n"
                        "What is the FY24 value of Line item 90? Reply with the number only."}])
answer = reply["message"]["content"].strip()
rate = reply["eval_count"] / (reply["eval_duration"] / 1e9)
prompt_rate = reply["prompt_eval_count"] / (reply["prompt_eval_duration"] / 1e9)
print(f"{'PASS' if answer.replace(',', '') == '1350' else 'FAIL'} table lookup: got {answer!r}, expected 1350, "
      f"{seconds:.1f}s for {reply['prompt_eval_count']} prompt tokens "
      f"({prompt_rate:.0f} tokens/s reading, {rate:.0f} tokens/s writing)")
