# AgentAmnesia

**Does your OpenMinion agent actually remember? Measure it.**

AgentAmnesia is a small test harness for the OpenMinion SDK. It checks session and memory behavior two ways: deterministic probes that need no real model, and a scored 30-question recall test against a real model. Built for Cortensor Hackathon #5 (building-block findings).

## What it found (OpenMinion 0.1.24, deterministic probes re-verified on 0.1.25)

All findings below reproduce on the released 0.1.25 except the `memctl` issue, which is fixed there (see the P9 note). Recall numbers are from 0.1.24 live-model runs unless noted; the deterministic audit and unit tests were re-run on 0.1.25 on 2026-12-08.

- `session_id` alone does not carry a conversation into a new process. Pass the `thread_id` from the previous result, or use CLI `--resume`. The SDK docs call `session_id` "session continuity", so this is mostly a documentation gap. It matches the behavior reported in issue #896.
- With `thread_id`, original facts are recalled 9/10 (0/10 with `session_id` only) in the 0.1.24 run on deepseek-v4-flash. On 0.1.25 the same test gave thread 7/10 and session 0/10 via KelontongAI, thread 6/10 and session 0/10 via OpenRouter (see the 0.1.25 sections below).
- Corrections verdict across 3 models (10 corrected-fact questions each, thread mode): the OLD value came back only on deepseek-v4-flash (6 of 10 answers, 0/10 correct). glm-5.3-flash: 2/10 correct, both new value, 8 guard refusals. kimi-k3: 3/10 correct, all new value, 3 confabulated, 1 missing, 3 provider errors. No model besides deepseek returned an old value, so "corrections ignored" is deepseek-specific on current evidence; the glm/kimi samples are small (2 and 3 usable answers).
- The SDK freshness guard itself is a finding: it replaced plain recall answers with a canned "missing live-data evidence" refusal: 7/30 (session mode) and 6/30 (thread mode) on deepseek-v4-flash, 8/10 updated questions on glm-5.3-flash (a manual retry was tried in that 0.1.24 run, but the artifact records no retry). The harness re-asks guard-refused questions once with a reworded prompt, reports the refusal rate before and after that retry, and keeps guard refusals as their own bucket.
- `memctl` was unusable on the released 0.1.24: it required a `memory.yaml` that no setup path generated, and there was no `memctl init`. Fixed in the released 0.1.25 (default-config fallback); kept as regression check P9, which now passes.
- Auto-memory stores decision records, not user facts.
- Already fixed in 0.1.24 and kept as regression checks: expiry on read and GC with timezone offsets (#824, #677). Duplicate inbound storage (reported as 5x) did not reproduce.

Version scope: the deterministic audit and the unit tests were re-run on 0.1.25. The scripts in `examples/` and the memory-backend rows in `docs/BUILDING_BLOCKS_TESTED.md` record 0.1.24 results; no 0.1.25 re-run of them is recorded in this repo. OpenMinion 0.1.26 was released on 2026-12-10; nothing in this repo has been re-run against it, so 0.1.25 stays the verification baseline.

Details: [docs/BUILDING_BLOCKS_TESTED.md](docs/BUILDING_BLOCKS_TESTED.md), [docs/WHAT_WE_LEARNED.md](docs/WHAT_WE_LEARNED.md), [docs/SDK_WORKFLOW.md](docs/SDK_WORKFLOW.md).

Re-verified on OpenMinion 0.1.25 (2026-12-08), deepseek-v4-flash via KelontongAI (OpenAI-compatible endpoint), 60/60 answered, 0 errors, raw artifacts in `out-0.1.25-kelontongai/`: session 9 correct / 4 confabulated / 15 missing / 2 guard refusals, thread 15 / 13 / 0 / 2 (one thread guard refusal, t08, was never retried and is not a recall result; the report lists it separately). Present-fact recall: session 0/10, thread 7/10. Corrected facts: the old value still came back (0/10 correct in both modes). Guard refusals were 2/30 per mode here and 0/30 per mode via OpenRouter on the same SDK version, so refusal rates are provider-dependent. (The 0.1.24 OpenRouter run had 6/30 thread and 7/30 session refusals; that run recorded no reworded retry and differs in SDK version and provider, so it is not a like-for-like comparison.) The core findings reproduce: `session_id` alone does not carry facts into a new process, `thread_id` recall works for most present facts, and corrected-away values still come back on deepseek. Total provider cost for the full run: 0.459 Coin (~Rp 138 at the Standard pack rate).

Cross-checked on OpenMinion 0.1.25 (2026-12-08), deepseek-v4-flash via OpenRouter (free route), thread 30/30 answered, session 28/30 (2 provider credit errors), artifacts in `out-0.1.25-openrouter/`: thread 7 correct / 20 confabulated / 3 missing / 0 guard refusals, session 7 / 16 / 5 / 0. The core SDK findings hold on both providers: `session_id` alone carries no facts into a new process (present facts 0/10 on both), corrections mostly ignored (corrected facts 0/10 on both in thread mode; session mode 0/10 via KelontongAI and 2/10 via OpenRouter), thread recall partially works (6-7/10 present facts). Trap handling and guard-refusal rates differ by provider route even with the same model name: traps abstained 9/10 (session) and 8/10 (thread) via KelontongAI vs 5/10 and 1/10 via OpenRouter, guard refusals 2/30 vs 0/30 per mode. Two harness-level SDK findings surfaced here: a guard-refused turn leaves the session turn lease busy for ~25s (the next serial run crashes with RuntimeSessionTurnBusyError; the harness now waits it out), and the free route intermittently rejects requests with HTTP 402 while in-flight requests settle.

## Demo

Demo video: https://youtu.be/Tkzdg66VS3w (1:12)

## Requirements

Python 3.11+ (the OpenMinion SDK requires it; 3.10 does not work).

Known limitation: the capture server buffers full upstream responses, so streaming (SSE) endpoints are recorded after the final chunk, not token by token.

The SDK auto-starts `openminion daemon serve` (port 18789) on the first `Agent` use and never stops it; one daemon serves every probe of a run. `audit` and `watch` stop daemons spawned during the run when it ends (a daemon that was already running is left alone) and sweep the empty home skeleton a lingering daemon re-creates after the per-probe cleanup. A live `recall` run keeps its home for resume, so one daemon can outlive it until the next run or a manual `openminion daemon stop`.

This daemon cleanup is best effort and SIGTERM only (10 s wait, never SIGKILL), and it keys on "spawned during the run", not on ownership: on a shared machine, a daemon another process starts while a run is in flight is stopped too. On shared machines prefer `openminion daemon stop` after a run instead of relying on the sweep.

## Quick start

```bash
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt   # hash-pinned, pip verifies every file; or: pip install .  (adds the `agentamnesia` command)
python -m agentamnesia.cli audit --out out          # deterministic, free, about 1 minute
```

Real-model recall (any OpenAI-compatible endpoint, key from env only):

```bash
export AGENTAMNESIA_BASE_URL=https://your-endpoint/v1
export AGENTAMNESIA_MODEL=your-model
export AGENTAMNESIA_API_KEY=...        # never commit this
export AGENTAMNESIA_ONLY=present,trap  # optional: run only these question kinds (present, updated, trap)
python -m agentamnesia.cli recall --mode session --budget 90   # resumable, rerun until 30/30
python -m agentamnesia.cli recall --mode thread  --budget 90
```

Reports land in `out/AUDIT_REPORT.md` and `out/RECALL_REPORT.md`. The recall result files (the JSONL, the setup state, the home pointer) are created owner-only (0600) regardless of umask. Tests: `python -m pytest tests`.

## How it works

A local capture server sits between OpenMinion and the model and counts how many model requests contained a given fact. Each probe or question runs in a fresh process, so only stored state can carry information. That gives a yes/no verdict without trusting model answers.

## Scoring against the hackathon criteria (our own estimate)

| Criterion | Weight | Where |
|---|---|---|
| Functionality | 25% | audit, recall, regrade and watch commands, unit tests (run `python -m pytest -q tests`) |
| SDK usage | 20% | Agent, run, thread_id, memory store, memctl |
| Reproducibility and demo | 20% | one command audit, fixed questions, demo video |
| Building-block findings | 25% | docs/BUILDING_BLOCKS_TESTED.md, docs/WHAT_WE_LEARNED.md |
| Relevance | 10% | tests the memory layer that agents depend on; see [Use it on your own agent](#use-it-on-your-own-agent) |

## Upstream impact

- Issue [#941](https://github.com/openminion/openminion/issues/941): `Agent.run()` has no resume option (the API gap this project documented).
- Fix PR [#942](https://github.com/openminion/openminion/pull/942): adds `resume=True` to `Agent.run()`/`run_stream()` (CLI `--resume` parity), 3 new tests, one-command repro. **Merged into dev**; Cortensor's own DevLog lists "resume existing threads directly through the Python SDK" as an upcoming SDK feature.
- Issue [#943](https://github.com/openminion/openminion/issues/943): a timed-out turn persists its message and events under a real thread id, but `TurnTimeoutError` carries no `session_id`/`thread_id`, so the partial turn is unrecoverable from the API.
- Fix PR [#945](https://github.com/openminion/openminion/pull/945): the timeout error now carries both, recovered best-effort from the session store. New test fails before, passes after. Pending review.
- Issue [#944](https://github.com/openminion/openminion/issues/944): a `thread_id` minted by another session is silently accepted and runs with no history, tagged with the foreign thread id.
- Fix PR [#946](https://github.com/openminion/openminion/pull/946): closed without merge after maintainer review - the prefix-shape ownership check inferred ownership from a naming convention, which the established suite pins as supported behavior. The bounded proposal based on stored session/conversation associations is recorded on the issue. Issue #944 stays open; impact is integrity (silent resume failure), not cross-session data access: all session-store reads are scoped by `session_id`.
- Issue [#950](https://github.com/openminion/openminion/issues/950): re-superseding an already-superseded memory record raises a raw `sqlite3.IntegrityError` instead of `InvalidArgumentError`.
- Fix PR [#951](https://github.com/openminion/openminion/pull/951): the stale-state guard now runs unconditionally (consolidation path unchanged). New test fails before, passes after. **Merged into dev** ("SQLite memory updates receive stronger protection against stale changes" in Cortensor's DevLog).
- Issue [#952](https://github.com/openminion/openminion/issues/952): cancelling a turn via `cancel_event` raises a bare `RuntimeError("Turn cancelled.")` with no `session_id`/`thread_id`, though the inbound message is already persisted.
- Fix PR [#953](https://github.com/openminion/openminion/pull/953): raises a dedicated `TurnCancelledError` carrying both ids. New test fails before, passes after. Pending review.
- Issue [#954](https://github.com/openminion/openminion/issues/954): the Postgres memory store has the same stale re-supersede crash as #950 (raw `sqlalchemy.exc.IntegrityError` on the public path); #951 patched only the SQLite store.
- Fix PR [#955](https://github.com/openminion/openminion/pull/955): mirrors #951 in `postgres/candidate_supersession.py`. New conformance test fails before, passes after. Pending review.
- Docs PR [#1041](https://github.com/openminion/openminion/pull/1041): clarifies that `session_id` alone does not resume a thread (the doc gap behind #941), and points to the two working continuity paths. Merged 2026-12-08; CI was green and a review comment was answered before merge.

## Error handling

- Model or endpoint down: the capture server fails the turn, the question is graded `error` (not wrong), and the run can be resumed: answered questions are skipped on the next invocation, and error rows are asked again.
- SDK errors (timeouts, `RuntimeSessionTurnBusyError`): recorded as `error` with the message in the JSONL, run stays resumable.
- Budget exhausted: `--budget` stops starting new questions; rerun the same command to continue.
- SDK freshness-guard refusals ("missing live-data evidence") are bucketed separately as `guard_refusal`, never counted as correct or confabulated. A guard-refused question is re-asked once with a reworded prompt (`retried: true` in the JSONL) and is re-asked again if the run is resumed before any retry happened; the report shows the refusal rate before and after the retry.

## How it compares

| | AgentAmnesia | MinionProbe | Minionbench Ops |
|---|---|---|---|
| Focus | memory + session continuity, deep | one probe per building block, broad | release triage + 6 runtime probes |
| SDK version | 0.1.25 (pinned; findings filed against 0.1.24) | 0.1.8 (pinned) | 0.1.24 |
| How it proves | capture server counts model requests containing the fact | redacted HTTP traces, issue drafts | live receipts + loopback fault probes |
| Scored recall (30 questions, facts/corrections/traps) | yes, two modes on deepseek-v4-flash; glm and kimi thread mode only, small samples | no | no |
| Memory records (expiry, GC, memctl, scopes, auto-memory content) | yes | partially (memory block) | no |
| session_id vs thread_id | yes (also covered by MinionProbe #324/#541 and Minionbench Ops) | yes | yes |
| Upstream impact | 6 issues filed (#941, #943, #944, #950, #952, #954); 11 PRs opened (#942, #945, #946, #951, #953, #955, #1040, #1041, #1056, #1058, #1079) - 6 merged, 2 closed, 3 open | 44 issues filed, 54 fix PRs merged | fix proposals in docs |

Session resumption overlap is acknowledged: MinionProbe (#324, #541) and Minionbench Ops both cover it. AgentAmnesia's distinct parts are the payload-per-request proof, the scored corrections/traps recall, and the memory-record tests.

## CI

GitHub Actions runs the free audit and the unit tests on every push and pull request ([audit.yml](.github/workflows/audit.yml)): `pip install --require-hashes -r requirements.txt`, `python -m agentamnesia.cli audit --out out`, `python -m pytest -q tests` on Python 3.11 and 3.13. A green run means two things: the audit's probe statuses match the expected table in `agentamnesia/expected.py`, and pytest passes. It does not mean every probe is PASS: P1, P2, P4 and P5 are expected FAIL, they are the documented findings. Before v1.4.1 the audit step always exited 0, so a green run only showed that pytest passed.

## Use it on your own agent

The harness drives the OpenMinion SDK the same way your app does (`Agent`, `APIRuntime`, thread ids), so results transfer to any agent built on it.

1. **Your model.** Point the recall test at the endpoint your agent uses and score how that model + SDK combination retains facts, applies corrections and resists planted traps:
   ```bash
   export AGENTAMNESIA_BASE_URL=https://your-endpoint/v1
   export AGENTAMNESIA_MODEL=your-model
   export AGENTAMNESIA_API_KEY=...        # env only, never committed
   python -m agentamnesia.cli recall --mode thread --budget 90
   ```
   The 30 fixed questions (10 facts, 10 corrections, 10 traps) grade from stored state and capture counts, not from trusting the model's own answers. The run is resumable: a flaky endpoint costs retries, not the run.
2. **Your SDK version.** `pip install openminion==<version>` (or a dev checkout) and rerun `python -m agentamnesia.cli audit --out out`. The deterministic probes (session resume, memory records, expiry, GC, memctl) need no model and take about a minute, so they work as a regression gate before each SDK upgrade.
   Exit codes (`agentamnesia/exitcodes.py`). `audit`: 0 ok, 1 a probe differs from the expected table in `agentamnesia/expected.py` (P1, P2, P4, P5 FAIL are the known findings), 4 preflight failed (no probe ran), 5 a probe errored, 6 bad usage. `watch`: 0 ok, 1 a probe changed status, 2 a newer openminion on PyPI (probes match), 3 no usable baseline, 4 preflight failed (also when openminion is not installed), 5 watch could not complete, 6 bad usage (a `--simulate-change` id that is unknown, or known but produced no result row). When a probe change and a newer SDK both apply, exit 1 wins. `audit --live` does not check the expected table.
   If you run behind a proxy: the probes talk to a local stub, so the worker process ignores your proxy variables and sets `NO_PROXY=127.0.0.1,localhost,::1`. With httpx 0.29 a bracketed `[::1]` in `NO_PROXY` makes every request fail with `Invalid port`; write `::1` without brackets. A probe whose worker crashes or sends no request is reported as ERROR, and `audit.json` records the Python and httpx versions and whether proxy variables were set.
3. **Your data stays local.** Keys come from the environment only, state lives in a temp dir, and the capture server binds to localhost.

If a probe fails on your setup, the issue bodies linked under "Upstream impact" each carry a one-command repro you can adapt.

## Who it is for

Teams shipping agents on OpenMinion who want a regression check for "does it remember" before each SDK upgrade. Free and MIT licensed. A hosted version that runs the audit on every release would be the natural next step.

## License

MIT
