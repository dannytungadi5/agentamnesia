# Provenance of this folder

`out/` holds two different things.

- `audit.json`, `AUDIT_REPORT.md`, `watch-last.json`: the deterministic audit baseline, regenerated in v1.4.8 on OpenMinion 0.1.25 (environment recorded in `audit.json`).
- `recall-session.jsonl`, `recall-thread.jsonl`, `RECALL_REPORT.md`, `RECALL_REPORT.pre-regrade.md`, `demo-live.txt`: a live recall run on OpenMinion 0.1.24 with deepseek-v4-flash (the SDK version is shown in `demo-live.txt`; the model name is in the README). First committed 2026-12-03. The JSONL rows and reports do not record the provider route, so the provider cannot be proven from this folder. The README refers to it as the 0.1.24 OpenRouter run; treat that label as README prose, not as artifact data.

Reports here say "no reworded retry recorded for these rows": the harness did not record retries in this run. The grader field on every row is `w3` after the offline re-grade in v1.4.4 (no grade changed). The 0.1.25 runs, with provider named in the folder name, are in `out-0.1.25-kelontongai/` and `out-0.1.25-openrouter/`.
