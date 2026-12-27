# Financial report agent

Does an agent that picks its own tools and checks its own work beat a fixed
pipeline on questions about annual reports?

Both systems use the same model, documents, questions and search. Every answer
must cite a page, or say that the evidence isn't in the report. A "no gain"
result is a valid outcome and will be published too.

## Status

The fixed pipeline works and its baseline is saved. The agent has not been built, so there is no
comparison yet.

| Development questions (n = 30) | Fixed pipeline | Agent |
|---|---|---|
| Correct | 17 (57%) | - |
| Wrong answers given | 9 | - |
| Missed ("can't tell" or an error) | 4 | - |
| Correct "can't tell" | 2 of 3 | - |
| All evidence in the top 3 | 21 of 27 | - |
| Median seconds per question | 6.8 | - |
| Median tokens per question (in / out) | 893 / 46.5 | - |

Search was tuned on these questions, so these are not final scores. The locked test decides.

| Phase | State |
|---|---|
| 1. Repository setup | Done |
| 2. Choose two annual reports | Done |
| 3. Write the questions (30 development, 20 locked) | 30 development questions done, checked by an AI assistant but not by a person; locked set not written |
| 4. Extraction and BM25 search | Done |
| 5. Fixed pipeline (baseline) | Done: 17 of 30 on the development questions |
| 6. MCP tools, then the agent | Next |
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
