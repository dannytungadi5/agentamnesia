# AgentAmnesia - final review brief for Muse (v8)

Please give an honest score per official criterion (25 / 20 / 20 / 25 / 10) and say what would move each one up. Treat every claim below as a claim to check, not a fact.

## Links (all public, checked anonymously)

- Repo: https://github.com/dannytungadi5/agentamnesia
- Issue (Agent.run has no resume): https://github.com/openminion/openminion/issues/941
- PR (adds resume=True, base dev): https://github.com/openminion/openminion/pull/942 (open, mergeable)
- Issue (timeout orphans the thread): https://github.com/openminion/openminion/issues/943
- PR (TurnTimeoutError carries session_id/thread_id, base dev): https://github.com/openminion/openminion/pull/945 (open, mergeable, +62/-2, 3 files)
- Issue (foreign thread_id silently accepted across sessions): https://github.com/openminion/openminion/issues/944
- PR (reject cross-session thread_id with TurnRequestError, base dev): https://github.com/openminion/openminion/pull/946 (open, mergeable, +69/-0, 2 files)
- Issue (re-supersede raises raw IntegrityError): https://github.com/openminion/openminion/issues/950
- PR (stale-state guard runs unconditionally, base dev): https://github.com/openminion/openminion/pull/951 (open, mergeable, +38/-0, 2 files)
- Issue (cancel raises bare RuntimeError, no session_id/thread_id): https://github.com/openminion/openminion/issues/952
- PR (TurnCancelledError carries session_id/thread_id, base dev): https://github.com/openminion/openminion/pull/953 (open, base dev)
- Issue (Postgres store: stale re-supersede raises raw sqlalchemy IntegrityError): https://github.com/openminion/openminion/issues/954
- PR (mirrors #951 in postgres/candidate_supersession.py, base dev): https://github.com/openminion/openminion/pull/955 (open, base dev)
- CI: https://github.com/dannytungadi5/agentamnesia/actions (audit + pytest on every push, workflow live on main)
- All PRs: new tests fail on unpatched code and pass with the fix (re-run and confirmed again 3 Dec 08:20 WITA); one-command repro scripts in the issue bodies (stub/echo provider, no API key needed); verified against current dev (4827f41d) right before filing; dup-checked against open issues/PRs (#797 is adjacent to #943 but different: session unusable vs thread identity lost).
- P9 (memctl fails on standard home layout): NO issue or PR. Broken on released 0.1.24 (parser raises, modules/memory/config/parser.py L58-65) but already fixed on dev (default-config fallback). Filing would have been wrong, so it is documented as "fixed on dev" only.
- Demo video: 2m05s, narrated, with a live terminal segment. Not uploaded yet; Alex uploads it himself. Transcript of the live segment: out/demo-live.txt

Event: Cortensor Hackathon #5, building-block findings. SDK: OpenMinion 0.1.24, Python 3.11+.

## What it is

"Does your OpenMinion agent actually remember? Measure it in one minute, without trusting the model's answers."
- `agentamnesia audit`: 10 deterministic probes on session and memory behaviour (5 pass, 5 fail, 1 info on 0.1.24).
- `agentamnesia recall`: scored 30-question recall test against a real model, with grading rules for past-framing and trap guesses, and one reworded retry when the SDK freshness guard refuses.

## What changed since v2

- Packaging: `pip install .` from a fresh anonymous clone into a clean Python 3.11 venv works, pulls openminion 0.1.24, `agentamnesia audit` runs and reproduces the same result (verified 3 Dec 01:30 WITA).
- Third model run (kimi-k3, updated-only, 10 questions): 3 correct (all with the NEW value), 3 confabulated, 1 missing, 3 provider errors. No answer returned the old value.
- Corrections verdict, full counts (10 corrected-fact questions each, thread mode): old value came back only on deepseek-v4-flash (6/10 old, 0/10 correct); glm-5.3-flash 2/10 correct (both new, 8 guard refusals); kimi-k3 3/10 correct (all new). Evidence on glm/kimi is thin (2 and 3 usable answers), so "deepseek-specific" is the current evidence, not a settled verdict. WHAT_WE_LEARNED and the README state it this way (v3 said "3/3 valid answers", which overclaimed; fixed in v4).
- Guard refusals after one retry: deepseek 6/30 overall, glm 8/10 on the updated set. The guard canned-refuses plain recall questions.
- Issues #941, #943, #944, #950, #952, #954 and PRs #942, #945, #946, #951, #953, #955 filed (Alex approved each). #950: re-superseding a stale memory record raised raw sqlite3.IntegrityError on the public path. #943: timed-out turn persists under a thread id the error never reveals. #944: a thread_id from another session is silently accepted with no history. #952: cancel_event raises a bare RuntimeError with no session_id/thread_id though the inbound message is persisted. All confirmed on 0.1.24, present on dev (4827f41d), with fix PRs whose tests fail before and pass after.
- Review round 2 (Sakti, 8 points): all 8 checked against source and real, all fixed (title, dead --workers flag, grading edges, sqlite note, out-gemini marked excluded, video intermediates removed, 3.11+ stated, SSE limitation documented).
- Bug hunt (~2h box): 4 processes x 50 concurrent puts on one SQLite store, 200/200, 0 errors. backup_to / restore_from roundtrip OK. supersede_by_contradiction basic path OK. Nothing new filed. Notes: docs/HUNT_NOTES.md.

## Self-score vs official criteria

| Criterion | Weight | Self-score | Evidence | Why not higher |
|---|---|---|---|---|
| Functionality | 25% | 7.5 | audit + recall CLIs, pip-installable, unit tests, 4 live model runs committed under out*/ | Single SDK version; recall test is 30 questions, English only; guard refusals inflate the "unknown" bucket on glm |
| SDK usage | 20% | 8 | Agent, memory store, MemoryRecord, memctl, session/thread ids, cancel_event, approval/policy paths, the reference-sqlite (sophiagraph) external adapter via MemoryService, and the Postgres memory backend (storage.backend=postgres, full parity probe on local PostgreSQL 16, 0.1.24 and dev); docs/BUILDING_BLOCKS_TESTED.md | Remote transport not exercised; reference-sqlite is library-only (no runtime config reaches it, documented) |
| Reproducibility + demo | 20% | 8.5 | Clean anonymous clone + pip install + audit reproduces; keys only via env; live transcript committed; CI workflow live on main (audit + pytest on every push/PR, first run triggered) | Video not yet uploaded; recall runs need a paid model key |
| Building-block findings | 25% | 8 | 6 issues + 6 fix PRs (#941/#942, #943/#945, #944/#946, #950/#951, #952/#953, #954/#955), each with one-command repro and fail-before/pass-after tests re-run by us; #944 is a silent correctness bug (cross-session thread acceptance), #943 and #952 are recoverability gaps (timeout and cancel), #950 and #954 are error-type bugs (sqlite and postgres stores); guard-refusal finding with rates; 3-model corrections verdict with full counts | PRs pending review, none merged. Corrections lead turned out model-specific. Competitor overlap on session resumption stands |
| Relevance | 10% | 7 | Directly about OpenMinion memory/session reliability; README now has a "Use it on your own agent" section (your model, your SDK version, local-only) | Narrow scope |
| Weighted | | ~7.8 / 10 | | |

## Known weaknesses (said plainly)

1. The most interesting early lead (corrections ignored) turned out model-specific. We report it that way.
2. #944 (cross-session thread_id accepted silently) is a genuine correctness bug; #941 and #943 are API/recoverability gaps. None is crash-level. The guard refusing plain recall questions is a behavior finding, not a filed issue.
3. Competitor overlap on session resumption is real; our differentiator is memory-record probes and scored recall, not breadth.
4. The cancel_event path had the same thread-recoverability gap as #943 (plain RuntimeError, no thread_id) and was not covered by #945. Now filed: issue #952, fix PR #953 (TurnCancelledError carries session_id/thread_id).
5. First Gemini run failed (SDK task-conditions guard rejected the original setup wording); excluded and marked in out-gemini/README.md. Neutral phrasing works on all later models.
6. Shortlist numbers (15 of 82, 232 builders) not verified; not repeated.

## NOT tested

Other SDK versions (0.1.24 only); models beyond deepseek-v4-flash, glm-5.3-flash, kimi-k3 (gemini excluded); Postgres backend; concurrency beyond 4 processes; long-context recall distance; long-horizon memory; non-English content; streaming (SSE) path; the Cortensor network itself.

## Added since v5 (SDK depth round)

- reference-sqlite (sophiagraph 0.0.12) external adapter exercised end to end through MemoryService: write/get, search, supersede, bundle export, import with scope rewrite all pass (examples/sophiagraph_parity.py). Two documented parity notes: the adapter is library-only (no runtime config selects it in 0.1.24 or dev), and the sophiagraph engine silently accepts re-superseding an already-superseded record, rewriting the old record's superseded_by pointer to the newest superseder.
- cancel_event probed (examples/cancel_probe.py): pre-set cancel aborts immediately with nothing persisted; mid-turn cancel aborts promptly but raised a plain RuntimeError("Turn cancelled.") with no thread_id although the inbound message is persisted - the #943 recoverability gap applied to cancel too. Filed as issue #952 with fix PR #953 (TurnCancelledError carries both ids; test fails on unpatched dev, passes with the fix).

## Still open before submission

1. Alex: upload video, paste link in README.
2. Alex: fork + star OpenMinion, follow Cortensor (docs/SUBMISSION_CHECKLIST.md).
3. Confirm submission repo URL and deadline in Cortensor Discord (rules page still says TBD).
4. Alex's explicit go for the final submission (planned 4 Dec).
## New since v6 (3 Dec morning)

- cancel_event finding filed: issue #952, fix PR #953 (TurnCancelledError carries session_id/thread_id; test fails on unpatched dev, passes with fix).
- CI live: .github/workflows/audit.yml on main runs the free audit + pytest on every push/PR (workflow scope token obtained via device flow, self-approved in Alex's signed-in browser session).
- Postgres backend exercised: full parity with builtin SQLite, and it reproduces the #950 bug class - filed as issue #954, fix PR #955 (mirrors #951; conformance test fails before with raw sqlalchemy IntegrityError, passes after; full postgres conformance file 26 passed, local PostgreSQL 16 via pgserver, verified on 0.1.24 and dev 4827f41d).
- README: new "Use it on your own agent" section (relevance).
