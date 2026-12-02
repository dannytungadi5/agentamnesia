# MemoryKeeper

**Does your OpenMinion agent actually remember? Measure it.**

MemoryKeeper is a small test harness for the OpenMinion SDK. It checks session and memory behavior two ways: deterministic probes that need no real model, and a scored 30-question recall test against a real model. Built for Cortensor Hackathon #5 (building-block findings).

## What it found (OpenMinion 0.1.24)

- `session_id` alone does not carry a conversation into a new process. Pass the `thread_id` from the previous result, or use CLI `--resume`. The SDK docs call `session_id` "session continuity", so this is mostly a documentation gap. It matches the behavior reported in issue #896.
- With `thread_id`, original facts are recalled 9/10 (0/10 with `session_id` only). Corrections are not: 0/10 new values in both routes (one model, one run, so a lead and not a verdict).
- Auto-memory stores decision records, not user facts.
- `memctl` fails in a standard home layout (memory.yaml not found).
- Already fixed in 0.1.24 and kept as regression checks: expiry on read and GC with timezone offsets (#824, #677). Duplicate inbound storage (reported as 5x) did not reproduce.

Details: [docs/BUILDING_BLOCKS_TESTED.md](docs/BUILDING_BLOCKS_TESTED.md), [docs/WHAT_WE_LEARNED.md](docs/WHAT_WE_LEARNED.md), [docs/SDK_WORKFLOW.md](docs/SDK_WORKFLOW.md).

## Quick start

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m memorykeeper.cli audit --out out          # deterministic, free, about 1 minute
```

Real-model recall (any OpenAI-compatible endpoint, key from env only):

```bash
export MEMORYKEEPER_BASE_URL=https://your-endpoint/v1
export MEMORYKEEPER_MODEL=your-model
export MEMORYKEEPER_API_KEY=...        # never commit this
python -m memorykeeper.cli recall --mode session --budget 90   # resumable, rerun until 30/30
python -m memorykeeper.cli recall --mode thread  --budget 90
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

## Who it is for

Teams shipping agents on OpenMinion who want a regression check for "does it remember" before each SDK upgrade. Free and MIT licensed. A hosted version that runs the audit on every release would be the natural next step.

## License

MIT
