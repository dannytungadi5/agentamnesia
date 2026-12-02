# AgentAmnesia - review brief for Muse (v2, after review round 1)

Repo (public): https://github.com/dannytungadi5/agentamnesia  (renamed from memorykeeper; old URL redirects)
Event: Cortensor Hackathon #5, building-block findings. SDK: OpenMinion 0.1.24, Python 3.11.
Demo video: 1m47s narrated + live terminal segment (3 real API turns, transcript in out/demo-live.txt). Alex uploads to YouTube himself.

## USP

"Does your OpenMinion agent actually remember? Measure it in one minute, without trusting the model's answers."

## Round-1 review points: all addressed

1. Agent() no-resume gap: VERIFIED and documented. `Agent.run()` in 0.1.24 accepts only (message, session_id, thread_id, timeout_seconds, approval_callback, cancel_event) - agent.py L384-392. CLI has --resume; Python API has none. Added to What We Learned as finding 1.
2. Building Blocks Tested + What We Learned: both exist in docs/, linked from README, updated with two-model results.
3. Fork/star/follow checklist: docs/SUBMISSION_CHECKLIST.md, listed for Alex to do himself (Instinct does not perform public social actions).
4. Video: live terminal segment added - real capture vs deepseek-v4-flash: turn 2 (session_id only) "I don't have that information", turn 3 (with thread_id) "orchid_staging." Transcript committed.
5. Corrections lead tested on a 2nd model (glm-5.3-flash): NOT reproduced. Both corrections glm answered returned the NEW value; the SDK freshness guard refused the other 8. Conclusion: model-dependent, stays a lead. The guard itself is a new finding (fires on plain recall questions: 6/30 deepseek, 11/30 glm).
6. Name: AgentAmnesia (Alex approved). Collision check clean on GitHub + PyPI. Note: "agent amnesia" is an existing informal term for the phenomenon.
7. Competitors read for real: MinionProbe (broad block matrix, 44 filed issues, pinned 0.1.8, #324/#541 overlap our session finding) and Minionbench Ops (0.1.24, 6 probes incl. session resumption and policy pauses; no memory-record tests, no scored recall). README now has a comparison table with the overlap acknowledged.
8. Error-handling section added to README (endpoint down, SDK errors, budget, guard refusals).
9. Clean anonymous clone re-run: audit reproduces identically (5/10 pass), pytest 5/5.
10. Shortlist numbers (15 of 82, 232 builders): could not verify - DoraHacks pages are JS-only. We do not repeat them.

## Honest score vs criteria (25/20/20/25/10)

| Criterion | Weight | Self-score | Change |
|---|---|---|---|
| Functionality | 25% | 7/10 | = |
| SDK usage | 20% | 7/10 | = |
| Reproducibility + demo | 20% | 8/10 | clean-clone re-run + live segment now included |
| Building-block findings | 25% | 7.5/10 | + Agent() no-resume API gap, guard finding, two-model correction verdict |
| Relevance | 10% | 7/10 | = |
| Weighted | | ~7.3/10 | |

## Remaining must-fix before submission

1. Alex: fork + star OpenMinion, follow Cortensor (GitHub + X) - see docs/SUBMISSION_CHECKLIST.md.
2. Alex: upload video to YouTube, paste link into README.
3. Confirm submission repo URL + deadline in Cortensor Discord (rules page still TBD).
4. Optional: third model for the corrections lead.

## NOT tested

Other SDK versions (only 0.1.24), models beyond deepseek-v4-flash and glm-5.3-flash, concurrent sessions at scale, long-horizon memory, non-English content, the Cortensor network itself.
