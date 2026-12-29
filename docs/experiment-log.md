# Experiment log

Add a row for every change on the day it is made. Keep failed attempts.

| Date | What I saw | Why I think it happened | What I changed | Before | After | Kept? |
|---|---|---|---|---|---|---|
| 2026-12-28 | `qwen3.5:4b` took 131 s to load and gave no reply within 280 s; 14 of 33 layers on the GPU | The image reader used about 0.9 GB of GPU memory and only about 1 GB of RAM was free | Removed the image reader | 14/33 layers | 23/33 layers, 10 s load | Yes |
| 2026-12-28 | Still 63% on the GPU although the model needed 2,905 MiB and 3,294 MiB was free | Ollama keeps 1 GB of GPU memory in reserve | Set `num_gpu` to 99 | 23/33 layers | 33/33 layers. Tool choice 5/5 and table lookup 1/1 on made-up smoke tests, which are not project results; 153 tokens/s reading, 45 writing | Yes |
| 2026-12-28 | Question review found two corporate social responsibility figures (585 and 526 crore) | One is for the group, one for the company | Replaced `dev-two-place-04`; reworded `dev-lookup-03` | 30 questions | 30 questions | Yes |
| 2026-12-28 | Plain BM25 had the evidence in the top 3 for only 6 of 27 questions | Long tables are marked down against short paragraphs, although a question usually matches one row | Baseline, nothing changed | - | 6/27 | Baseline |
| 2026-12-28 | Labels of two charts were split from the chart | Legends and line charts were not recognised | Wider chart label rule | 6/27 | 7/27 | Yes |
| 2026-12-28 | Expense table ranked 119th for "insurance" | As above | Search tables and charts row by row | 7/27 | 15/27 | Yes |
| 2026-12-28 | Some top 3 lists held only paragraphs | Paragraphs match everyday wording better | Reserved one place for a table or chart | 15/27 | 15/27 | No, removed |
| 2026-12-28 | Standalone notes came up for group questions | The two sets of notes are nearly identical | Skip standalone sections unless the question says standalone | 15/27 | 18/27 | Yes |
| 2026-12-28 | "Spend" did not match "expenses" | Users and reports use different words | Short list of finance synonyms at half weight | 18/27 | 21/27 | Yes |
| 2026-12-28 | The model filled in the right number or formula but always set `status` to `cannot_tell` | The prompt only ever mentioned `cannot_tell`; the model does not see the form's other choice | Explained every box in the prompt and replaced `status` with a true/false `found` box | 1 of 3 made-up questions handled correctly | 6 of 6 made-up questions (smoke test, not a project result) | Yes, for the pipeline prompt |
| 2026-12-28 | The pipeline gave the Energy margin (28.1%) for Hi-Tech (24.6%) | Narrow gaps between table headings were missed, so column names ran together | Split cells at smaller gaps | Wrong column; search 21/27 | Right column; search 21/27 | Yes |
| 2026-12-28 | A value came back as `{"FY25": 222}` | The model adds its own structure inside the form | Asked for a plain value in the prompt, which did not help; then unwrapped single values in code | Unusable value | 222 | Yes |
| 2026-12-28 | Seven trial questions outside the 30: five right, two wrong. It gave the FY25 figure for FY24, and an FY24 figure for FY23 when FY23 was not in the evidence | Model reading errors | Nothing, on purpose: these are the errors the comparison measures | - | - | - |
| 2026-12-28 | Pipeline run 1: a correct formula using `^` was refused | The calculator only read `**` as a power | Accepted `^` before starting the agent, because both systems share the calculator | 16/30 | 17/30 (run 2) | Yes |
| 2026-12-28 | Run 2 took 2.6 s per question against 6.8 s in run 1, with identical model replies | Ollama reused prompts cached from run 1 | Nothing; report run 1 timing, and restart the server before every timed run | - | - | - |
| 2026-12-29 | 66 of the 86 regions called "chart" were tables on sideways pages, stored as jumbled text | Their lines run down the page, so the table rule missed them | `read_table` turns them upright. The extracted regions were not changed, so search and the pipeline baseline stay as they were | Jumbled text | Rows and columns | Yes |
| 2026-12-29 | Search found the paragraph introducing a table (`dev-lookup-02`) but not its numbers | The numbers are in another region of the same page | Paragraph results name the tables and charts on their page. Prompted by a development question | - | - | Yes |
| 2026-12-29 | The first chart reader left one slice out of each pie | Thin slices and white borders | Look slightly further along and beside the leader line; list anything not matched | 6 of 8 values | 8 of 8 values on PDF page 75, all correct | Yes |
| 2026-12-29 | Search previews could put a row under the wrong heading | Skipped rows were not marked | Show each row's own heading, and "..." where rows are skipped | - | - | Yes |
| 2026-12-29 | First check of the model with the MCP tools | - | Nothing | - | 6 of 6 trial questions outside the 30 (smoke test, not a project result). Two name the region to read, and two are ones the pipeline got wrong earlier | - |
| 2026-12-29 | Checker tried on the 24 answers given in pipeline run 3 (no new model run) | It checks that numbers are in the report, not that they are the right ones | Nothing | - | Stopped 2 of 9 wrong answers (`calculation-01`, `calculation-03`: sums done without the calculator) and 1 of 15 right ones (`lookup-09`: right number, wrong pages cited). 7 wrong answers passed | - |

Search scores count the 27 answerable development questions. A hit means every number the
answer needs is in the top 3 regions; numbers of four or more digits may come from any page.
The changes, including the synonym list, were chosen while looking at these questions, so
expect a lower score on the locked set.

## Pipeline baseline (development questions)

Official run: run 3, `results/pipeline-dev-3.jsonl`, on a freshly started server with other apps closed.
17 of 30 correct, 9 wrong, 4 missed. Median 6.5 s, 893 tokens in and 46.5 out per question. All 30 model
replies were the same in all three runs. Run 1 scored 16 because of the calculator gap; run 2 scored 17,
but its timing is not usable because of cached prompts.

| Cause of the 13 failures | Count | Questions |
|---|---|---|
| Search: the evidence was not in the top 3 | 6 | lookup-02, lookup-06, chart-05, two-place-02, two-place-03, two-place-04 |
| Calculation: did the sum itself, or used the wrong formula | 4 | calculation-01, calculation-03, calculation-04, two-place-01 |
| Reading: wrong column | 1 | lookup-05 |
| Units: right number, no unit | 1 | lookup-08 |
| Wrong company: gave the Infosys figure for TCS | 1 | unanswerable-02 |

The marking rules were pushed before run 1 and have not changed. `lookup-08` stays wrong under them.
