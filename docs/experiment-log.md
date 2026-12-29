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
| 2026-12-30 | The model did not load: "unable to allocate CUDA_Host buffer" | Other apps were using most of the memory | Nothing; it loaded on a later try | - | - | - |
| 2026-12-30 | First agent run on 12 trial questions outside the 30 (`data/trial/questions.jsonl`) | Wrong: gave Infosys's revenue for Wipro, and named a business segment when asked for a region | Nothing, so the first development run tests the design as planned | - | 10/12 (not a project result) | - |
| 2026-12-30 | First agent run on the 30 development questions | See "Agent, first development run" below | The agent instead of the pipeline | 17/30 | 25/30 | Yes |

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

## Agent, first development run

`results/agent-dev-1.jsonl`, on a freshly started server, with the code committed beforehand (082a583).
25 of 30 correct, 4 wrong, 1 missed. Median 22.2 s, 4,562.5 tokens in and 165.5 out; 80 tool calls in
total, median 2. Other apps were open, so the times are not official. One run only: repeatability is not
yet known.

Against pipeline run 3, nine questions went from not correct to correct (lookup-02, -05, -06, -08,
calculation-01, -03, two-place-01, -03, -04) and one the other way (calculation-07).

| Remaining failure | What happened |
|---|---|
| calculation-04 | Gave the growth in crore (216); the expected answer is a percentage. The question does not say which, but the marking stays as it is |
| calculation-07 | Averaged four yearly growth rates instead of using the compound rate. The checker stopped it (13.12%), so it became "can't tell". The pipeline got this right |
| chart-05 | Took the 16,384 shares held today as the number after the 2007 bonus issue |
| two-place-02 | Used the number of shares as the number of employees |
| unanswerable-02 | Searched for "operating margin" without "TCS", then gave Infosys's margin as TCS's |

What the checker did: five questions had a failed check. In two it only corrected the cited page
(lookup-05, two-place-04). In calculation-05 it led to a right answer after a wrong one (35.6%, then
28.9%). In calculation-07 it turned a wrong answer into "can't tell". In two-place-02 the answer stayed
wrong. Without the checker the same run would have scored 24.

Pipeline + checker, worked out from saved results without a model run: 16 of 30 correct, 7 wrong, 7
missed. The checker can only turn an answer into "can't tell" there, because the pipeline never retries.

Limits of this comparison: `lookup-02` was answered from a sideways table that the pipeline only has as
jumbled text, through a hint added to the tools because of that same question. The other eight gains came
from searching again, better search words, reading a whole table or using the calculator.
