# Design decisions

"Proposed" means not yet confirmed. Any change is recorded here with its reason.

| Decision | Choice | Status | Reason |
|---|---|---|---|
| Control flow | LangGraph | Starting choice | Retries, limits and state are explicit |
| Tool access | MCP server: `search_report`, `read_table`, `read_chart`, `calculate` | Starting choice | Tools can be tested alone and reused |
| Search | BM25, later compared with BM25 + dense | Starting choice | Financial line items are often exact words |
| Checker | Rules first | Starting choice | Checking that a number is on a page needs no LLM |
| Model | `qwen3.5:4b` through Ollama | Proposed | Small and open; must be tested on a 4 GB GPU |
| Development report | Infosys FY2024-25 | Proposed | Text must be checked as selectable |
| Locked report | Hindustan Unilever FY2024-25 | Proposed | Different industry; same text check needed |
| Limits | 2 retries, 8 tool calls per question | Proposed | Prevents endless loops |
| Systems compared | Pipeline; pipeline + checker; agent + checker | Proposed | Separates the checker's effect from the agent's |
| Locked test | Freeze the code, then 3 runs in one session | Proposed | Shows variation without tuning between runs |
