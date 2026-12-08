# Changelog

## v1.1 (2026-12-08)
- Grader: word-boundary token matching (a fact like "8472" no longer matches inside "18472"; "90" no longer matches "900"/"90.5"); new regression tests for these cases. A previously self-skipping grading assertion is now strict.
- Recall reports use the grade stored at write time; re-summarizing no longer re-grades historical rows.
- Pinned `openminion==0.1.25` and re-verified: deterministic audit re-run (P1-P8, P10 unchanged; P9 memctl now passes - the fix shipped in 0.1.25). 9 unit tests passing.
- README upstream status corrected: PR #942 and #951 are merged into dev; PR #946 was closed after maintainer review; #945, #953, #955 remain open.
- Live-model recall on 0.1.25 attempted with gemini-3.5-flash-lite: both setup turns were refused by the SDK task-conditions guard, so no valid Gemini recall rows; the deterministic audit is the 0.1.25 regression gate.

## v1.0.0 (2026-12-03)
- Submitted snapshot for Cortensor Hackathon #5: deterministic probes P1-P10, scored 30-question recall (deepseek-v4-flash, glm-5.3-flash, kimi-k3), 6 upstream issues with 6 fix PRs.
