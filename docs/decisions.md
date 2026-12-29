# Design decisions

"Proposed" means not yet confirmed. Any change is recorded here with its reason.

| Decision | Choice | Status | Reason |
|---|---|---|---|
| Control flow | LangGraph | Built | Retries, limits and state are explicit |
| Tool access | MCP server: `search_report`, `read_table`, `read_chart`, `calculate` | Built | Tools can be tested alone and reused |
| Search | BM25 over table rows and paragraphs, later compared with BM25 + dense | Built | Evidence in the top 3 for 21 of 27 development questions, against 6 for plain BM25 |
| Model replies | A JSON form with a true/false `found` box, every box explained in the prompt | Starting choice | A `status` box made the model say "cannot tell" to questions it had answered correctly |
| Checker | Rules only: each number is printed on a cited page, or calculated from numbers that are | Built | Needs no LLM. It cannot spot a real number that answers a different question |
| Numbers a formula may use without a page | 1, 10, 100 and larger unit changes; exponents; dividing by a whole number up to 12; numbers given in the question | Chosen | Percentages, growth rates and averages need them |
| Units | The checker does not judge them | Chosen | A rule could be written for `dev-lookup-08`, but that would be tuning to one question |
| Model | `qwen3.5:4b` through Ollama 0.40.26, text only (`qwen3.5-text:4b`) | Tested | Fits fully on a 4 GB GTX 1650 with an 8,192-token context. Same weights without the image reader, so `read_chart` must read labels and colours from the PDF itself |
| Development report | Infosys FY2024-25 | Confirmed | 368 of 369 PDF pages have selectable text |
| Locked report | Hindustan Unilever FY2024-25 | Confirmed | Different industry; 463 of 468 PDF pages have selectable text. Only text counts were read |
| Page numbers | PDF page, not printed page | Chosen | Some PDF pages hold two printed pages |
| Default figures | Consolidated unless the question says standalone | Chosen | The report gives both; both systems will be told this rule |
| Development question mix | 9 lookup, 9 calculation, 5 chart, 4 two-place, 3 unanswerable | Chosen | Leaves 6, 6, 3, 2 and 3 for the locked set |
| Search tool results | Top 3, as in the pipeline, but tables show only matching rows | Chosen | Keeps the search equal in both systems, and leaves room for several steps in 8,192 tokens |
| Chart values | Match by position and colour; report "could not match" when unsure | Chosen | The model cannot see images, and a wrong match would look like a fact |
| Agent's extra evidence | `read_table` and `read_chart` read the PDF again; the pipeline only gets the extracted text | Chosen | Part of what an agent with tools gains. The comparison must say that this, not only the agent's choices, may explain a difference |
| Limits | 2 retries, 8 tool calls per question, retries included | Built | Prevents endless loops |
| Repeated tool call | Not carried out, but counted. The model is told the result is above | Built | The answer would be the same, and counting it keeps the limit firm |
| Long conversations | Oldest tool results are cut to their headings above about 6,000 tokens | Built | Ollama silently drops the start of a conversation that is too long. No development question reached this |
| Agent's time | Whole question, tools included; the pipeline's is model time only | Chosen | Counts against the agent, and the pipeline's search takes very little time |
| Systems compared | Pipeline; pipeline + checker; agent + checker | Proposed | Separates the checker's effect from the agent's |
| Locked test | Freeze the code, then 3 runs in one session | Proposed | Shows variation without tuning between runs. Three pipeline development runs gave identical replies, so expect little or no variation from the pipeline |
