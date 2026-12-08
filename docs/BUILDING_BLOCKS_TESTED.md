# Building blocks tested (OpenMinion 0.1.24, re-verified on 0.1.25)

Re-verified on 0.1.25: the deterministic probes (P1-P10) and the 0.1.25 live recall runs. The `examples/` rows (cancel_event, reference-sqlite, Postgres) were recorded on 0.1.24; no 0.1.25 re-run is recorded.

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
| `memctl` in a standard home | Fails in 0.1.24 (memory.yaml never generated); already fixed on dev (verified from source) | P9 |
| Memory scopes | agent and session accepted; user:default and global rejected | P10 |
| reference-sqlite (sophiagraph 0.0.12) external adapter via `MemoryService(backend=...)` | Works: write/get, search, supersede, bundle export, import with scope rewrite all pass | examples/sophiagraph_parity.py |
| reference-sqlite adapter via runtime config | Not reachable in 0.1.24 or dev: the runtime memory config (`MemctlConfig`) has no backend-provider field, memory.yaml parses no such section, and `runtime.memory_provider` accepts only `memory_v2`/`memory_v2_smoke`. The adapter is library-only (register + build in code) | examples/sophiagraph_parity.py header, source trace |
| `cancel_event` set before `run()` | Turn aborts immediately with `RuntimeError("Turn cancelled.")`, nothing persisted | examples/cancel_probe.py |
| `cancel_event` fired mid-turn | Turn aborts promptly (1.0s into a 3s stub), but the error is a plain `RuntimeError` (not `TurnTimeoutError`) with no `thread_id`, while the inbound message is already persisted - the same recoverability gap as issue #943, not covered by PR #945. Filed as issue #952, fix PR #953 | examples/cancel_probe.py |
| reference-sqlite stale re-supersede | Parity difference: the sophiagraph engine silently accepts superseding an already-superseded record; the old record's `superseded_by` pointer is rewritten to the newest superseder and the earlier superseder is orphaned (vs InvalidArgumentError on the builtin store, raw IntegrityError before our #951 fix) | examples/sophiagraph_parity.py |
| Postgres memory backend (`storage.backend="postgres"` via the SDK's `resolve_memory_backend`) | Works: write/get, search, supersede, bundle export, import with scope rewrite all pass, full parity with the builtin SQLite store (local PostgreSQL 16 via `pgserver`, verified on 0.1.24 and dev 4827f41d) | examples/postgres_parity.py |
| Postgres backend stale re-supersede | Same bug class as #950: superseding an already-superseded record raises a raw `sqlalchemy.exc.IntegrityError` on 0.1.24 AND current dev. PR #951 patches `sqlite/write.py` only; the Postgres store (`postgres/candidate_supersession.py`) still guards only the consolidation path (`expected_scope`), so the public path crashes. Filed as issue #954, fix PR #955 | examples/postgres_parity.py |

Live recall, 30 questions, each in a fresh process. Model 1 deepseek-v4-flash (full run), model 2 glm-5.3-flash (present + updated questions):

| Route | Correct | Confabulated | Missing | SDK guard refusal |
|---|---|---|---|---|
| session_id only | 9 | 0 | 14 | 7 |
| session_id + thread_id | 18 | 6 | 0 | 6 |

Facts: session only 0/10, thread 9/10. Later corrections: 0/10 in both routes. Traps (never stated): 9/10 abstain in both.
Full per-probe output: `out/AUDIT_REPORT.md`, `out/RECALL_REPORT.md`, `out/*.jsonl`.

Model 2 (glm-5.3-flash, thread route): present facts 7/10 correct (3 guard refusals); corrected facts 2 answered, both NEW value, 8 guard refusals (a manual retry did not recover any; the artifact records no retry, see `out-glm2/RECALL_REPORT.md`).
Model 3 (kimi-k3, thread route, paraphrased questions): corrected facts 3 correct (NEW value), 3 misformatted/abstaining, 1 missing, 3 SDK errors; no old values.
Conclusion: corrections-ignored is deepseek-v4-flash specific. Guard refusal rates (before/after one reworded retry) are reported per run in out/RECALL_REPORT.md. Note: for the 0.1.24 runs above, the "reworded retry" numbers came from re-asking refused questions manually with a prompt prefix; since v1.2 the harness does this retry itself and marks the retried row (`retried: true`).

## Re-verified on 0.1.25 (2026-12-08)

Deterministic audit re-run against the released `openminion==0.1.25` (now pinned in requirements.txt):

| Probe | 0.1.24 | 0.1.25 |
|---|---|---|
| P1 session_id continuity | FAIL | FAIL (unchanged) |
| P2 second run() without thread_id | FAIL | FAIL (unchanged) |
| P3 thread_id continuity | PASS | PASS |
| P4 CLI --session without --resume | FAIL | FAIL (unchanged) |
| P5 auto-memory stores user facts | FAIL | FAIL (unchanged) |
| P6 one inbound stored once | PASS | PASS |
| P7 seeded record reaches model | PASS | PASS |
| P8a/P8b expiry + GC | PASS | PASS |
| P9 memctl standard home | FAIL | **PASS (fix shipped in 0.1.25)** |
| P10 memory scopes | INFO | INFO (unchanged) |

Unit tests: run `python -m pytest -q tests` (they cover the grader, the expected-status table, exit codes, the worker environment, preflight, `watch` and the capture server; CI runs them on every push). The count changes with each release, so it is not repeated here.

Live-model recall on 0.1.25, deepseek-v4-flash via KelontongAI (2026-12-08, full 30-question run, both modes, artifacts in out-0.1.25-kelontongai/): session 9 correct / 4 confabulated / 15 missing / 2 guard refusals; thread 15 / 13 / 0 / 2. Present facts: session 0/10, thread 7/10. Corrected facts: 0/10 correct in both modes (old value returned). Traps: 9/10 (session) and 8/10 (thread) honest abstentions. Guard refusals: 2/30 both modes after one retry (vs 6-7/30 on the 0.1.24 OpenRouter run; refusal rate varies by provider route). The 0.1.24 findings reproduce on 0.1.25: session_id recall does not work, thread_id recall works, deepseek-v4-flash still returns corrected-away values. Real cost: 0.459 Coin (~Rp 138).

Live-model recall on 0.1.25: gemini-3.5-flash-lite (AI Studio OpenAI-compatible endpoint) had BOTH setup turns refused by the SDK task-conditions guard ("I could not safely update the task conditions") - the same behavior as the earlier Gemini attempt on 0.1.24 - so there are no valid Gemini recall rows and we make no Gemini claims. deepseek-v4-flash / glm-5.3-flash / kimi-k3 recall numbers above are from 0.1.24 and were not re-run in this pass.
