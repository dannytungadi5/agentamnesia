# Changelog

## v1.2 (2026-12-08)
- Recall harness now performs the guard-refusal retry itself: each guard-refused question is re-asked once with a reworded prompt, the retried row is marked `retried: true`, and a resumed run re-asks guard-refused rows that were never retried. Previously the "before/after retry" numbers came from a manual re-ask with a prompt prefix; the report now only prints a before/after line when retried rows exist.
- Grader w2 (every row records its grader version; a report mixing versions prints a warning; `recall --regrade` re-grades recorded replies offline, no model calls, and keeps the old report as RECALL_REPORT.pre-regrade.md):
  - token boundaries extended: `1,120` no longer matches `120`, `02:40:15` no longer matches `02:40`, `-5` no longer matches `5`; word tokens still allow a plural `s`.
  - an abstention must appear near the start of the reply: a "don't know" trailing an invented answer no longer rescues a trap answer; wider hedge vocabulary (perhaps/possibly/assume/approximately/roughly) flips a hedged trap answer to confabulated.
  - for corrected facts, the past framing must sit near the old value, not anywhere in the reply.
  - guard detection keys on the canned phrase "missing live-data evidence" only.
  - offline re-grade of the recorded 0.1.24 runs: 13 rows reclassified confabulated -> guard_refusal (canned guard text recorded before the bucket existed); no other grade changes.
- Capture server refuses plain-http upstreams that are not localhost (API keys would be sent in cleartext).
- Worker subprocess receives an allowlisted environment instead of the full parent environment, so unrelated secrets never leak into it.
- CI workflow runs with `permissions: contents: read`; pytest pinned to 9.2.0. 16 unit tests passing.


## v1.1 (2026-12-08)
- Grader: word-boundary token matching (a fact like "8472" no longer matches inside "18472"; "90" no longer matches "900"/"90.5"); new regression tests for these cases. A previously self-skipping grading assertion is now strict.
- Recall reports use the grade stored at write time; re-summarizing no longer re-grades historical rows.
- Pinned `openminion==0.1.25` and re-verified: deterministic audit re-run (P1-P8, P10 unchanged; P9 memctl now passes - the fix shipped in 0.1.25). 9 unit tests passing.
- README upstream status corrected: PR #942 and #951 are merged into dev; PR #946 was closed after maintainer review; #945, #953, #955 remain open.
- Live-model recall on 0.1.25 attempted with gemini-3.5-flash-lite: both setup turns were refused by the SDK task-conditions guard, so no valid Gemini recall rows; the deterministic audit is the 0.1.25 regression gate.

## v1.0.0 (2026-12-03)
- Submitted snapshot for Cortensor Hackathon #5: deterministic probes P1-P10, scored 30-question recall (deepseek-v4-flash, glm-5.3-flash, kimi-k3), 6 upstream issues with 6 fix PRs.
