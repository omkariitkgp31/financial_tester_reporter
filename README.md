# Financial report agent

Does an agent that picks its own tools and checks its own work beat a fixed
pipeline on questions about annual reports?

Both systems use the same model, documents, questions and search. Every answer
must cite a page, or say that the evidence isn't in the report. A "no gain"
result is a valid outcome and will be published too.

## Status

Both systems work. On the development questions the agent got 25 of 30 right and the pipeline 17, but
the agent took about 3 times as long and read about 5 times as many tokens.

| Development questions (n = 30) | Fixed pipeline (run 3) | Agent (run 1) |
|---|---|---|
| Correct | 17 (57%) | 25 (83%) |
| Wrong answers given | 9 | 4 |
| Missed ("can't tell" or an error) | 4 | 1 |
| Correct "can't tell" | 2 of 3 | 2 of 3 |
| Median tool calls per question | - | 2 |
| Median seconds per question | 6.5 | 22.2 |
| Median tokens per question (in / out) | 893 / 46.5 | 4,562.5 / 165.5 |

These are not final scores. Search was tuned on these questions, one tool feature was prompted by one
of them, and the agent has been run on them only once. The locked test decides.

| Phase | State |
|---|---|
| 1. Repository setup | Done |
| 2. Choose two annual reports | Done |
| 3. Write the questions (30 development, 20 locked) | 30 development questions done, checked by an AI assistant but not by a person; locked set not written |
| 4. Extraction and BM25 search | Done |
| 5. Fixed pipeline (baseline) | Done: 17 of 30 on the development questions |
| 6. MCP tools, then the agent | Done: 25 of 30 on the development questions, first run |
| 7. Compare, then fix the biggest failure group | Not started |
| 8. Locked test and final results | Not started |

## Local setup

Tested on Windows 11 with a 4 GB GTX 1650. Needs Python 3.12+, uv, and Ollama 0.40.26
in `D:\ollama\app`. Put the two report PDFs in the project folder.

1. Start the server: `powershell -ExecutionPolicy Bypass -File scripts/start_ollama.ps1`
2. First time only, with `OLLAMA_MODELS` set to `D:\ollama\models`: `ollama pull qwen3.5:4b`,
   then `python scripts/make_text_model.py`
3. Check the model: `python scripts/check_model.py`

## Run the search

```
uv sync
uv run python -m finagent.extract infosys-ar-25.pdf build/infosys.jsonl
uv run python -m finagent.eval_search data/dev/questions.jsonl build/infosys.jsonl
uv run pytest
```

With the model server running, ask the pipeline a question:

```
uv run python -m finagent.pipeline --ask "What was revenue in FY25?" build/infosys.jsonl
```

## The tools

`finagent/server.py` offers four tools over MCP, so the agent, or any MCP client, can call them:

| Tool | What it does |
|---|---|
| `search_report` | The same search as the pipeline: the 3 best places, with page numbers and matching rows |
| `read_table` | Every row of one table, including tables printed sideways |
| `read_chart` | Chart values matched to their year or legend colour, using the PDF's own shapes. It says so when a match is not certain |
| `calculate` | The same safe calculator as the pipeline |

```
uv run python -m finagent.server build/infosys.jsonl infosys-ar-25.pdf
uv run python scripts/check_tools.py build/infosys.jsonl infosys-ar-25.pdf
```

The first command waits for an MCP client. The second starts the server itself and checks that the
model can use it (the model server must be running).

## The checker

`finagent/checker.py` tests an answer by rule, without a model: every number must be printed on a
cited page, or be calculated from numbers that are. It proves a number is in the report, not that it
answers the question, so a value from the wrong column, year or company passes.

```
uv run python -m finagent.checker infosys-ar-25.pdf data/dev/questions.jsonl results/pipeline-dev-3.jsonl
```

On the pipeline's 24 saved answers it stopped 2 of the 9 wrong ones, and 1 of the 15 right ones,
which cited the wrong pages.

## The agent

`finagent/agent.py` is a LangGraph loop around the same model:

1. **Think:** the model asks for a tool, or says it is ready.
2. **Act:** code calls the tool over MCP. At most 8 calls per question, retries included.
3. **Answer:** the model fills in the same form as in the pipeline.
4. **Check:** the checker passes it, or the model is told what is wrong and tries again, at most twice.
   After that the answer is "can't tell".

```
uv run python -m finagent.agent --ask "What was revenue in FY25?" build/infosys.jsonl infosys-ar-25.pdf
```

This prints every step. Results files keep the steps too.

## Rules for a fair test

- The baseline's outputs are saved before work on the agent starts.
- Nothing is tuned on the locked questions. They stay out of this repository
  until the final run.
- Every score is reported with its number of questions.
- Every change is logged the same day, including failures, in
  [docs/experiment-log.md](docs/experiment-log.md).

Design choices and their reasons are in [docs/decisions.md](docs/decisions.md).

## Credit

The idea was inspired by
[multimodal-doc-intelligence-model](https://github.com/rishu1947-ops/multimodal-doc-intelligence-model).
No code has been copied from it. Any results it reports belong to that project,
not this one.
