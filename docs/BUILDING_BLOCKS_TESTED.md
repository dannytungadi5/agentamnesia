# Building blocks tested (OpenMinion 0.1.24)

| Block | Result | Probe |
|---|---|---|
| `thread_id` continuity across processes | Works | P3 |
| `session_id` continuity across processes | Does not continue a conversation; each run starts a new thread | P1 |
| Second `run()` on the same Agent without `thread_id` | New thread | P2 |
| CLI `run --session X` | Needs `--resume` to continue | P4 |
| Python `Agent.run()` resume option | None exists in 0.1.24; only `thread_id` (agent.py L384-392) | P1-P4 |
| Auto-memory of user facts | Not stored; only "Decision: respond" records | P5 |
| Inbound message stored once per turn | Works (5x duplicate from the issue not reproduced) | P6 |
| Seeded memory record retrieval into prompt | Works | P7 |
| Expiry on read, GC with timezone offsets | Works (#824 / #677 are fixed in 0.1.24, kept as regression checks) | P8a, P8b |
| `memctl` in a standard home | Fails: memory.yaml required but never generated, no init command, no template (parser.py L58-65) | P9 |
| Memory scopes | agent and session accepted; user:default and global rejected | P10 |

Live recall, 30 questions, each in a fresh process. Model 1 deepseek-v4-flash (full run), model 2 glm-5.3-flash (present + updated questions):

| Route | Correct | Confabulated | Missing | SDK guard refusal |
|---|---|---|---|---|
| session_id only | 9 | 0 | 14 | 7 |
| session_id + thread_id | 18 | 6 | 0 | 6 |

Facts: session only 0/10, thread 9/10. Later corrections: 0/10 in both routes. Traps (never stated): 9/10 abstain in both.
Full per-probe output: `out/AUDIT_REPORT.md`, `out/RECALL_REPORT.md`, `out/*.jsonl`.

Model 2 (glm-5.3-flash, thread route): present facts 7/10 correct (3 guard refusals); corrected facts 2 answered, both NEW value, 8 guard refusals (retry did not recover any).
Model 3 (kimi-k3, thread route, paraphrased questions): corrected facts 3 correct (NEW value), 3 misformatted/abstaining, 1 missing, 3 SDK errors; no old values.
Conclusion: corrections-ignored is deepseek-v4-flash specific. Guard refusal rates (before/after one reworded retry) are reported per run in out/RECALL_REPORT.md.
