# AgentAmnesia

**Does your OpenMinion agent actually remember? Measure it.**

AgentAmnesia is a small test harness for the OpenMinion SDK. It checks session and memory behavior two ways: deterministic probes that need no real model, and a scored 30-question recall test against a real model. Built for Cortensor Hackathon #5 (building-block findings).

## What it found (OpenMinion 0.1.24)

- `session_id` alone does not carry a conversation into a new process. Pass the `thread_id` from the previous result, or use CLI `--resume`. The SDK docs call `session_id` "session continuity", so this is mostly a documentation gap. It matches the behavior reported in issue #896.
- With `thread_id`, original facts are recalled 9/10 (0/10 with `session_id` only), on deepseek-v4-flash.
- Corrections lead, not reproduced on a second model: on deepseek-v4-flash the old value won 6/6 answered corrections; on glm-5.3-flash both answered corrections returned the NEW value, and the SDK freshness guard refused the other 8. So the "corrections ignored" behavior is model-dependent, not an SDK verdict.
- Corrections verdict across 3 models: old values ONLY on deepseek-v4-flash (6/6 answered). glm-5.3-flash and kimi-k3 returned the new value in every valid answer (2/2 and 3/3). The "corrections ignored" behavior is deepseek-specific.
- The SDK freshness guard itself is a finding: it replaced plain recall answers with a canned "missing live-data evidence" refusal: 6/30 on deepseek-v4-flash, 8/10 updated questions on glm-5.3-flash even after one reworded retry. The harness reports the refusal rate before and after the retry and keeps guard refusals as their own bucket.
- `memctl` is unusable on the released 0.1.24: it requires a `memory.yaml` that no setup path generates, and there is no `memctl init` (repro: `OPENMINION_HOME=$(mktemp -d)/om memctl stats` -> FileNotFoundError). Already fixed on the dev branch (default-config fallback), so not reported upstream.
- Auto-memory stores decision records, not user facts.
- `memctl` fails in a standard home layout (memory.yaml not found).
- Already fixed in 0.1.24 and kept as regression checks: expiry on read and GC with timezone offsets (#824, #677). Duplicate inbound storage (reported as 5x) did not reproduce.

Details: [docs/BUILDING_BLOCKS_TESTED.md](docs/BUILDING_BLOCKS_TESTED.md), [docs/WHAT_WE_LEARNED.md](docs/WHAT_WE_LEARNED.md), [docs/SDK_WORKFLOW.md](docs/SDK_WORKFLOW.md).

## Requirements

Python 3.11+ (the OpenMinion SDK requires it; 3.10 does not work).

Known limitation: the capture server buffers full upstream responses, so streaming (SSE) endpoints are recorded after the final chunk, not token by token.

## Quick start

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt   # or: pip install .  (adds the `agentamnesia` command)
python -m agentamnesia.cli audit --out out          # deterministic, free, about 1 minute
```

Real-model recall (any OpenAI-compatible endpoint, key from env only):

```bash
export MEMORYKEEPER_BASE_URL=https://your-endpoint/v1
export MEMORYKEEPER_MODEL=your-model
export MEMORYKEEPER_API_KEY=...        # never commit this
python -m agentamnesia.cli recall --mode session --budget 90   # resumable, rerun until 30/30
python -m agentamnesia.cli recall --mode thread  --budget 90
```

Reports land in `out/AUDIT_REPORT.md` and `out/RECALL_REPORT.md`. Tests: `python -m pytest tests`.

## How it works

A local capture server sits between OpenMinion and the model and counts how many model requests contained a given fact. Each probe or question runs in a fresh process, so only stored state can carry information. That gives a yes/no verdict without trusting model answers.

## Scoring against the hackathon criteria (our own estimate)

| Criterion | Weight | Where |
|---|---|---|
| Functionality | 25% | audit + recall commands, 5 unit tests |
| SDK usage | 20% | Agent, run, thread_id, memory store, memctl |
| Reproducibility and demo | 20% | one command audit, fixed questions, demo video |
| Building-block findings | 25% | docs/BUILDING_BLOCKS_TESTED.md, docs/WHAT_WE_LEARNED.md |
| Relevance | 10% | tests the memory layer that agents depend on |

## Upstream impact

- Issue [#941](https://github.com/openminion/openminion/issues/941): `Agent.run()` has no resume option (the API gap this project documented).
- Fix PR [#942](https://github.com/openminion/openminion/pull/942): adds `resume=True` to `Agent.run()`/`run_stream()` (CLI `--resume` parity), 3 new tests, one-command repro. Pending review.

## Error handling

- Model or endpoint down: the capture server fails the turn, the question is graded `error` (not wrong), and the run can be resumed: answered questions are skipped on the next invocation.
- SDK errors (timeouts, `RuntimeSessionTurnBusyError`): recorded as `error` with the message in the JSONL, run stays resumable.
- Budget exhausted: `--budget` stops starting new questions; rerun the same command to continue.
- SDK freshness-guard refusals ("missing live-data evidence") are bucketed separately as `guard_refusal`, never counted as correct or confabulated.

## How it compares

| | AgentAmnesia | MinionProbe | Minionbench Ops |
|---|---|---|---|
| Focus | memory + session continuity, deep | one probe per building block, broad | release triage + 6 runtime probes |
| SDK version | 0.1.24 | 0.1.8 (pinned) | 0.1.24 |
| How it proves | capture server counts model requests containing the fact | redacted HTTP traces, issue drafts | live receipts + loopback fault probes |
| Scored recall (30 questions, facts/corrections/traps) | yes, two modes, two models | no | no |
| Memory records (expiry, GC, memctl, scopes, auto-memory content) | yes | partially (memory block) | no |
| session_id vs thread_id | yes (also covered by MinionProbe #324/#541 and Minionbench Ops) | yes | yes |
| Upstream impact | findings documented, none filed yet | 44 issues filed, 54 fix PRs merged | fix proposals in docs |

Session resumption overlap is acknowledged: MinionProbe (#324, #541) and Minionbench Ops both cover it. AgentAmnesia's distinct parts are the payload-per-request proof, the scored corrections/traps recall, and the memory-record tests.

## CI

A GitHub Actions workflow that runs the free audit on every push is ready in the project history but not enabled: the publishing token may not carry the `workflow` scope. To enable, add `.github/workflows/audit.yml` with `pip install -r requirements.txt`, `python -m agentamnesia.cli audit --out out`, and `python -m pytest -q tests` on Python 3.11.

## Who it is for

Teams shipping agents on OpenMinion who want a regression check for "does it remember" before each SDK upgrade. Free and MIT licensed. A hosted version that runs the audit on every release would be the natural next step.

## License

MIT
