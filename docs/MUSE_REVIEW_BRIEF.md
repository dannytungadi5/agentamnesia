# AgentAmnesia - final review brief for Muse (v3)

Please give an honest score per official criterion (25 / 20 / 20 / 25 / 10) and say what would move each one up. Treat every claim below as a claim to check, not a fact.

## Links (all public, checked anonymously)

- Repo: https://github.com/dannytungadi5/agentamnesia
- Issue (Agent.run has no resume, session_id vs thread_id): https://github.com/openminion/openminion/issues/941
- PR (adds resume=True to Agent.run / run_stream, base dev): https://github.com/openminion/openminion/pull/942 (3 files +98/-1, 3 new tests, 57 existing pass locally, mergeable; still open, not merged)
- P9 (memctl fails on standard home layout): NO issue or PR. Broken on released 0.1.24 (parser raises, modules/memory/config/parser.py L58-65) but already fixed on dev (default-config fallback). Filing would have been wrong, so it is documented as "fixed on dev" only.
- Demo video: 2m05s, narrated, with a live terminal segment. Not uploaded yet; Alex uploads it himself. Transcript of the live segment: out/demo-live.txt

Event: Cortensor Hackathon #5, building-block findings. SDK: OpenMinion 0.1.24, Python 3.11+.

## What it is

"Does your OpenMinion agent actually remember? Measure it in one minute, without trusting the model's answers."
- `agentamnesia audit`: 10 deterministic probes on session and memory behaviour (5 pass, 5 fail, 1 info on 0.1.24).
- `agentamnesia recall`: scored 30-question recall test against a real model, with grading rules for past-framing and trap guesses, and one reworded retry when the SDK freshness guard refuses.

## What changed since v2

- Packaging: `pip install .` from a fresh anonymous clone into a clean Python 3.11 venv works, pulls openminion 0.1.24, `agentamnesia audit` runs and reproduces the same result (verified 3 Dec 01:30 WITA).
- Third model run (kimi-k3, updated-only): 3/3 valid answers returned the new value.
- Corrections verdict: "agent ignores corrections" is deepseek-specific (deepseek 6/6 old values, glm 2/2 new, kimi 3/3 new). It is NOT a general SDK bug and we do not claim it is.
- Guard refusals after one retry: deepseek 6/30 overall, glm 8/10 on the updated set. The guard canned-refuses plain recall questions.
- Issue #941 and PR #942 filed (Alex approved).
- Review round 2 (Sakti, 8 points): all 8 checked against source and real, all fixed (title, dead --workers flag, grading edges, sqlite note, out-gemini marked excluded, video intermediates removed, 3.11+ stated, SSE limitation documented).
- Bug hunt (~2h box): 4 processes x 50 concurrent puts on one SQLite store, 200/200, 0 errors. backup_to / restore_from roundtrip OK. supersede_by_contradiction basic path OK. Nothing new filed. Notes: docs/HUNT_NOTES.md.

## Self-score vs official criteria

| Criterion | Weight | Self-score | Evidence | Why not higher |
|---|---|---|---|---|
| Functionality | 25% | 7.5 | audit + recall CLIs, pip-installable, unit tests, 4 live model runs committed under out*/ | Single SDK version; recall test is 30 questions, English only; guard refusals inflate the "unknown" bucket on glm |
| SDK usage | 20% | 7.5 | Agent, memory store, MemoryRecord, memctl, session/thread ids, approval/policy paths; docs/BUILDING_BLOCKS_TESTED.md | Did not exercise reference-sqlite (sophiagraph) backend, Postgres, remote transport |
| Reproducibility + demo | 20% | 8.5 | Clean anonymous clone + pip install + audit reproduces; keys only via env; live transcript committed | Video not yet uploaded; recall runs need a paid model key; CI workflow could not be pushed (token scope), CI is documented only |
| Building-block findings | 25% | 7.5 | #941 + #942 (real API gap with a patch), guard-refusal finding with rates, 3-model corrections verdict, 8 review fixes | Modest novelty. session_id vs thread_id is largely a documentation/API gap. Competitors (MinionProbe, Minionbench Ops) overlap on session resumption. P9 was already fixed on dev, so it is not a finding. PR not merged yet |
| Relevance | 10% | 7 | Directly about OpenMinion memory/session reliability | Narrow scope |
| Weighted | | ~7.6 / 10 | | |

## Known weaknesses (said plainly)

1. The most interesting early lead (corrections ignored) turned out model-specific. We report it that way.
2. No finding here is a crash-level SDK bug. The strongest items are the resume gap (#941/#942) and the guard refusing plain recall questions.
3. Competitor overlap on session resumption is real; our differentiator is memory-record probes and scored recall, not breadth.
4. Minor edge, same on 0.1.24 and dev, deliberately not filed: re-superseding an already-superseded record without expected_scope raises a raw sqlite3.IntegrityError instead of InvalidArgumentError.
5. First Gemini run failed (SDK task-conditions guard rejected the original setup wording); excluded and marked in out-gemini/README.md. Neutral phrasing works on all later models.
6. Shortlist numbers (15 of 82, 232 builders) not verified; not repeated.

## NOT tested

Other SDK versions (0.1.24 only); models beyond deepseek-v4-flash, glm-5.3-flash, kimi-k3 (gemini excluded); the reference-sqlite / sophiagraph backend end to end; Postgres; concurrency beyond 4 processes; long-context recall distance; long-horizon memory; non-English content; streaming (SSE) path; the Cortensor network itself.

## Still open before submission

1. Alex: upload video, paste link in README.
2. Alex: fork + star OpenMinion, follow Cortensor (docs/SUBMISSION_CHECKLIST.md).
3. Confirm submission repo URL and deadline in Cortensor Discord (rules page still says TBD).
4. Alex's explicit go for the final submission (planned 4 Dec).
