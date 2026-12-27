# Experiment log

Add a row for every change on the day it is made. Keep failed attempts.

| Date | What I saw | Why I think it happened | What I changed | Before | After | Kept? |
|---|---|---|---|---|---|---|
| 2026-12-28 | `qwen3.5:4b` took 131 s to load and gave no reply within 280 s; 14 of 33 layers on the GPU | The image reader used about 0.9 GB of GPU memory and only about 1 GB of RAM was free | Removed the image reader | 14/33 layers | 23/33 layers, 10 s load | Yes |
| 2026-12-28 | Still 63% on the GPU although the model needed 2,905 MiB and 3,294 MiB was free | Ollama keeps 1 GB of GPU memory in reserve | Set `num_gpu` to 99 | 23/33 layers | 33/33 layers. Tool choice 5/5 and table lookup 1/1 on made-up smoke tests, which are not project results; 153 tokens/s reading, 45 writing | Yes |
