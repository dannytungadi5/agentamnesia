# MemoryKeeper - review brief for Muse

Repo (public): https://github.com/dannytungadi5/memorykeeper
Event: Cortensor Hackathon #5, building-block findings track. Target SDK: OpenMinion 0.1.24, Python 3.11.
Demo video: 1m47s narrated walkthrough (Alex has the mp4; he uploads it himself).

## USP

"Does your OpenMinion agent actually remember? Measure it in one minute, without trusting the model's answers."

MemoryKeeper puts a capture server between the SDK and the model and counts which model requests actually contain a fact. Most agent memory claims are tested by asking the model and trusting its reply; this harness measures what the SDK really sends.

## Features (all working, verified)

1. `python -m memorykeeper.cli audit` - 11 deterministic probes (P1-P10), stub model, zero cost, ~1 minute. Writes out/AUDIT_REPORT.md.
2. `python -m memorykeeper.cli recall` - scored 30-question recall test (10 facts, 10 corrected facts, 10 traps) against any OpenAI-compatible endpoint, two modes: session_id only vs session_id + thread_id. Resumable, budget-bounded. Writes out/RECALL_REPORT.md.
3. Per-turn fresh processes: continuity can only come from stored state.
4. Regression checks for already-fixed bugs #824/#677 (expiry on read, GC with timezone offsets).
5. Grader separates "wrong answer" from the SDK's canned freshness-guard refusal.
6. examples/continuity_check.py - minimal reproduction anyone can run.
7. pytest suite (5 tests) over grading logic.

## Verified vs lead

VERIFIED (deterministic, model-free):
- session_id alone does not continue a conversation across processes (P1, P2). Each run() without thread_id starts a new thread.
- thread_id passed to run() restores continuity (P3). CLI needs --resume (P4).
- Auto-memory stores decision records, not user facts (P5).
- No duplicate inbound storage (P6). Seeded memory reaches the prompt (P7). Expiry + GC correct (P8a/P8b). memctl fails in a standard home layout (P9). Scopes user:default and global rejected (P10).

LEAD (one model - deepseek-v4-flash, one run, 30 questions):
- Facts recalled: 0/10 session-only, 9/10 with thread_id.
- Corrections: 0/10 new values in both modes. With thread_id the model returned the OLD value in 6/10; the SDK freshness guard refused the other 4.
- Traps: 9/10 abstain in both modes.
This may be model behavior, not SDK behavior. Both setup turns were in one thread. Needs more models and repeats before calling it a bug.

## Honest score vs the official criteria (25/20/20/25/10)

| Criterion | Weight | Self-score | Why |
|---|---|---|---|
| Functionality | 25% | 7/10 | Everything runs; it is a test tool, not an end-user product |
| SDK usage | 20% | 7/10 | Agent/run/thread_id/memory store/memctl; no deeper surfaces (tools, policies) |
| Reproducibility + demo | 20% | 8/10 | One-command free audit, resumable recall, narrated video, raw evidence files |
| Building-block findings | 25% | 7/10 | Confirms #896/#556 at payload level, adds corrections lead; mostly known issues |
| Relevance | 10% | 7/10 | Memory reliability matters to every agent user |
| Weighted | | ~7.2/10 | |

## Novelty risk (be blunt)

- #896 and #556 are already reported. Our contribution is payload-level proof + a repeatable harness, not discovery.
- The session_id/thread_id confusion may be judged "documentation gap", not a bug.
- Corrections-not-picked-up could be new, but is only a lead until tested on more models.
- A judge could build this harness in a day; moat is the evidence and honesty, not the code.

## Known weaknesses

1. Live recall tested on one model, one run. No repeats, no second model.
2. Trap/correction grading is token-based; paraphrases can misgrade (edge cases exist).
3. No CI, no packaging (no pyproject.toml), runs from source.
4. Video is slides + voiceover, not a live terminal recording.
5. memctl failure (P9) observed but root cause not fully diagnosed.
6. #896's "confabulation" was not reproduced with this model (it honestly says no record); confabulation is model-dependent.

## NOT tested

- Other SDK versions (only 0.1.24), other models, concurrent sessions at scale, long-horizon memory (30 questions only), non-English content, Cortensor network integration itself (this tests OpenMinion, not Cortensor routers/miners).

## Must-fix before submission (numbered)

1. Decide repo identity/name and add repo topics/description polish.
2. Add a second model to the recall run (cheap endpoint) or state "one model" prominently everywhere, including video description.
3. Add requirements.txt reference in every place the docs say to install (done in README; check docs).
4. Re-run the full audit from a clean clone to prove reproducibility claims.
5. Fill in the demo video link in README once uploaded.

## Nice-to-have

6. pyproject.toml + console entry point (`memorykeeper` command).
7. GitHub Action running the free audit on push.
8. Second-run statistics (variance) for the recall table.
9. Root-cause note for P9 (memctl memory.yaml).
10. Live terminal recording segment in the video.
