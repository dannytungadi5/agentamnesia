# Changelog

## v1.4.26 (2026-12-09)
Review follow-ups in `recall` and in the CI privacy scan; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: the retry pass now follows the `AGENTAMNESIA_ONLY` filter like the ask loop; a filtered run whose own kind was fully answered used to re-ask an excluded kind's old guard refusals (a worker call with no setup behind it).
- `recall`: `AGENTAMNESIA_ONLY` is parsed once into a stripped set, so values with spaces or empty entries ("trap, present") are accepted instead of failing validation.
- `recall`: the results JSONL append no longer follows a planted symlink at the results path (`O_NOFOLLOW` where the platform offers it), and the permission-tightening step is skipped cleanly on platforms without `os.fchmod` (Windows before Python 3.13).
- CI privacy scan: the `sk-` key pattern now covers keys with dashes and underscores (the OpenRouter, OpenAI project and Anthropic key shapes), and a secrets-only sweep now covers the `out-*` evidence folders too (names and terms stay excluded there).
- CI privacy scan: the owner-identity exemption now strips only the exempt substring and re-checks the rest of the line instead of dropping the whole line, so a second finding sharing a line with an exempt URL or the LICENSE identity is still caught. The scanned name list was updated.
- 5 new test cases (one of them a control that passes on v1.4.25). 172 unit tests passing.

## v1.4.25 (2026-12-09)
Review follow-ups in `recall` and in the CI privacy scan; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: a run with nothing left to ask in thread mode crashed with `KeyError: 'thread'` (the setup skip from v1.4.24 leaves an empty setup state, and the thread id was read from it unconditionally). The read now tolerates the missing key; the empty-todo test is parametrized to both modes.
- `recall`: the `AGENTAMNESIA_ONLY` filter now applies before the setup decision, so a filtered run with nothing left no longer runs two setup turns to answer zero questions.
- `recall`: the results JSONL is created 0600 like the other result files (a plain append used `0o666 & ~umask`), and an append tightens a group/other-readable JSONL written by an older version. The torn-tail fix uses the same private append.
- `recall`: a leftover setup state that is a dangling symlink is now dropped along with a regular one when a fresh home is made (`exists()` is False for a dangling symlink, so it used to survive).
- CI privacy scan: the first grep is now case-insensitive, so a capitalized hit (including the historical leak line this guard was built for) is caught; previously it passed clean. The named multi-occurrence terms were dropped (with case-insensitivity they false-positive on historical CHANGELOG headings), one historical heading was reworded to match the current wording rule, and the word patterns are word-bounded so ordinary prose (e.g. "amusement") cannot trip the scan. The owner identity is now excepted only where it must appear (github.com/<owner>/ URLs and the LICENSE file) instead of being stripped from any line, and the evidence-folder exclusion is scoped to `out-*` paths only (a top-level `output.md` is scanned again).
- Docs: the README states that recall result files are owner-only (0600) regardless of umask.
- 5 new test cases (one of them parametrized over both modes). 167 unit tests passing.

## v1.4.24 (2026-12-09)
Review follow-ups in `recall`; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: a new file written by `_atomic_write_text` keeps the private mkstemp mode (0600) instead of `0o666 & ~umask`; the umask-reading helper (Linux-only) is gone. An existing target still keeps its own permission bits, now masked to `0o777` so setuid/setgid/sticky bits are not carried over.
- `recall`: a leftover setup state dropped because the home is fresh now prints a stderr warning, like the corrupt-state path does, so the resume history explains itself.
- `recall`: a run with nothing left to ask (a kill mid-cleanup can leave a valid home, no setup state and a complete jsonl) no longer redoes setup; the two setup calls are skipped when the todo list is empty.
- Docs: a kill between the pointer unlink and the home removal can leave one old `mk-home-*` directory in the temp dir; nothing references it and the OS temp cleanup sweeps it.
- CI: the audit workflow now runs a privacy scan step: a grep over the tracked tree (evidence folders excluded) for forbidden-name and leaked-credential patterns, and the run fails on a hit.
- 8 new test cases (cleanup order, symlinked and dangling targets, thread-state leftover, new-file mode, mode mask, setup skip, fresh-home warning). 162 unit tests passing.

## v1.4.23 (2026-12-09)
Review follow-ups in `recall`; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: a fresh SDK home is no longer paired with a leftover setup state. When a home vanished (OS temp cleanup, a reboot) while `recall-<mode>.setup.json` survived, the next run made a fresh home but skipped setup, and all 30 questions were graded without the setup facts: silently in session mode, and as error rows that never recovered in thread mode. A fresh home now drops both modes' saved setup states, so setup is redone.
- `recall`: the completion cleanup now deletes the setup states first, then the home pointer, then the home; a kill anywhere in that sequence leaves at worst a home with no state, and setup simply reruns.
- `recall`: `_atomic_write_text` keeps the target file's permission bits across a rewrite (the mkstemp 0600 used to replace the old mode). A new file gets `0o666 & ~umask` where the umask is readable, else a private default.
- `recall`: noted behavior around atomic writes - a rewrite onto a symlinked target replaces the symlink with a regular file (the link target is untouched), a planted `<file>.tmp` symlink is ignored and left in place, and a SIGKILL between the temp write and the rename can leave an orphan `*.tmp` in a custom `--out` directory.
- Tests: the home fixtures are chmodded to 0700, so the suite no longer depends on the ambient umask (a restrictive umask such as 0007 made the group-writable fixture homes trip the home ownership/mode check).
- 2 new test cases. 154 unit tests passing.

## v1.4.22 (2026-12-09)
Review follow-ups in `recall`; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: completing one mode deleted the shared SDK home while the other mode's saved setup state still pointed at a thread id from that home, so the next run of that mode asked its questions against a deleted home and graded the errors. Both saved setup states are now removed when the home is, and the next run redoes setup.
- `recall`: `_atomic_write_text` now creates its temp file with `mkstemp` (a unique name, so a pre-planted `<file>.tmp` symlink is never followed), flushes and fsyncs before the rename, and removes the temp file when the write fails instead of leaving debris.
- `recall`: the three remaining rewrites (the `agents.json` port repoint, the home pointer, the setup state) now use the same atomic write; a kill mid-write can no longer truncate them. A truncated `agents.json` had no recovery path.
- `recall`: `_is_harness_home` now uses a single `lstat` for the symlink, owner and permission checks, and rejects a home writable by group or others.
- Docs: the README CI line names both matrix versions (3.11 and 3.13), and the upstream PR #1041 status now reads merged.
- `.gitignore`: `out*/*.tmp`.
- 5 new test cases. 152 unit tests passing.

## v1.4.21 (2026-12-09)
Review follow-ups in `recall`; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` code are untouched; the CI now tests two Python versions.
- `recall`: a saved `recall-home.json` with a non-string `OPENMINION_HOME` (a number, null, a list) or an unresolvable one (a symlink loop) crashed every run with `TypeError`/`RuntimeError` until the file was removed by hand: those paths were checked outside the stale-pointer `except`. Both now fall back to a fresh home, and the bad pointer is replaced.
- `recall`: a `mk-home-*` directory in a shared temp dir is now trusted only when it is owned by the current user and is not a symlink. A same-named directory owned by someone else is treated as stale instead of being reused, rewritten and deleted on completion.
- `recall`: the two result-file rewrites (`regrade`, and the merge after the guard-refusal retry pass) now write a sibling temp file and rename it over the target; a kill or full disk mid-write no longer truncates the recorded answers.
- `recall`: the per-kind tally in the recall report no longer counts error rows in its denominator (`1/1 (+1 error)` instead of `1/2`).
- Docs: the README documents `AGENTAMNESIA_ONLY` and that error rows are asked again on resume.
- CI: the audit workflow tests on Python 3.11 and 3.13.
- 10 new test cases (one misleading test name corrected). 147 unit tests passing.

## v1.4.20 (2026-12-09)
Hardening and edge cases in `recall`; the committed results (audit baseline, expected table, recall data) are unchanged. `audit` and `watch` are untouched.
- `recall`: a saved `recall-home.json` is now trusted for its two paths only. `OPENMINION_HOME` must be `<HOME>/om`, and the worker environment is rebuilt from the allowlist instead of taken from the file (extra keys and a custom `PATH` in the file are ignored). A pointer that fails either check is treated as stale. Before, a crafted pointer could make a run rewrite the base URL in an OpenMinion config outside the harness home.
- `recall`: rows graded `error` (the endpoint failed) no longer count as answered. A run where the endpoint was down used to report `30/30 answered`, delete its home and pointer, and ask nothing on resume. Error rows are now asked again on resume, the count excludes them, and the home is only removed once all 30 questions have a non-error row. The committed evidence folders (`out-*`) hold error rows on purpose and are not meant to be resumed.
- `recall`: a `recall-<mode>.jsonl` whose last line was cut short without a newline (a kill mid-write) swallowed the next answer, which was appended onto the torn line. The torn line is now ended first.
- `recall`: `AGENTAMNESIA_ONLY` naming no known question kind crashed with `FileNotFoundError` after the setup turns. It now exits before any model call with the known kinds listed, and a missing results file reads as empty.
- Docs: `docs/HUNT_NOTES.md` section title made neutral.
- 8 new test cases. 137 unit tests passing.

## v1.4.19 (2026-12-09)
Fixes a regression in v1.4.18: the `recall` command crashed on its first question. Do not use v1.4.18 for `recall`; `audit` and `watch` were not affected. The committed results (audit baseline, expected table, recall data) are unchanged.
- `recall` (regression, v1.4.18): the resume-pass change named a local variable `grade`, which shadowed the grading function. A fresh run died with a `NameError` on the first question and a resume with a `TypeError`. The variable is gone, and the tests now run the whole ask pass (fresh run, resume, retry, completed run) with a stub worker; v1.4.18 had no test past setup.
- `recall`: damaged lines in `recall-<mode>.jsonl` (cut short by a crash, or missing `id`/`grade`) were only tolerated by the resume pass. Retry, the final count, `summarize` and `regrade` still crashed on them. All of them now share one tolerant reader that skips such lines.
- `recall`: a run that answered all 30 questions ended with a `NameError` (`home_file`) in its cleanup, so the home was kept and the exit code was non-zero. The cleanup now runs and the run exits cleanly (present since v1.4.15).
- `recall`: a saved `recall-home.json` is only reused, and its home only deleted, when it names a `mk-home-*` directory directly under the temp dir. Any other path is treated as a stale pointer and left untouched.
- Docs: the README exit-code list now names both exit-6 paths of `watch`.
- Release tags v1.4.18 and v1.4.19 are lightweight; tags from v1.4.20 are annotated.
- 8 new test cases in the recall suite. 129 unit tests passing.

## v1.4.18 (2026-12-09)
Review follow-ups; the committed results (audit baseline, expected table, recall data) are unchanged.
- `recall`: resume no longer crashes when `recall-<mode>.setup.json` is corrupt or valid JSON that is not an object (a list, a bare string, a number); it is deleted with a warning and setup is redone, the same way a corrupt home pointer is handled.
- `recall`: resume no longer dies on a damaged line in `recall-<mode>.jsonl` (a line cut short by a crash or kill, or one without `grade`/`id`). The line is skipped with a stderr count and its question is asked again.
- `watch`: the match count was subtracted twice for a probe that is missing from the baseline and also deviates from the expected table (11 matching probes showed 10/12). It now counts matches directly; the not-in-the-baseline warning is reworded to match.
- `env`: `make_home` leaked its fresh home when `openminion` was missing or not executable (an `OSError` bypassed the timeout cleanup). The home is removed and a `RuntimeError` raised.
- `probes`: when psutil is not installed the daemon cleanup is skipped with a one-time stderr note instead of silently.
- Docs: exit 6 of `watch` has two paths (unknown `--simulate-change` id, or a known id with no result row); `exitcodes.py` and the `watch` docstring now say so.
- 9 new test cases. 121 unit tests passing.

## v1.4.17 (2026-12-09)
Review follow-ups; the committed results (audit baseline, expected table, recall data) are unchanged.
- `recall`: resume no longer crashes with AttributeError when `recall-home.json` holds valid JSON that is not an object (a list, a bare string, a number); it is treated like a corrupt pointer and a fresh home is made.
- `recall`: a failed setup was persisted as if it succeeded: thread mode then ran without a thread id and silently measured session behavior labelled "thread". The run now deletes the bad setup state and exits, asking for a re-run.
- `env`: a timed-out `openminion setup` leaked its fresh home (a timeout raises before the returncode check, so it bypassed the failed-setup cleanup and the audit sweep). The home is removed and a `RuntimeError` raised.
- `probes`: the daemon cleanup imported psutil unguarded (it comes in transitively via the SDK and is pinned in requirements.txt, but is not a direct dependency). Without psutil the cleanup is now a no-op instead of failing the run.
- `watch`: the `_semver_key` unparseable-version warning printed twice per run (the key is computed in both the outcome and exit paths); it now warns once per value.
- `watch`: the "known" probe id list in the `--simulate-change` usage error sorted lexically (P1, P10, P2, ...); it now sorts naturally.
- `watch`: a `--simulate-change` id that is known but produced no result row flipped nothing and reported an all-match as if nothing happened; it now exits 6 with a message.
- `watch`: a probe missing from the baseline was excluded from the match count with no notice (double-subtracted once it also surfaced as a change). A stderr warning now names such probes.
- Docs: the README daemon-cleanup note now states the sweep is best effort and SIGTERM only (10 s wait, never SIGKILL), and that on a shared machine a daemon another process starts during the run window is stopped too.
- 8 new tests. 112 unit tests passing.

## v1.4.16 (2026-12-09)
Code review follow-ups; the committed results (audit baseline, expected table, recall data) are unchanged.
- `recall`: resume no longer crashes with a traceback when the saved `recall-home.json` points at a home the OS already cleaned (temp dirs do not survive reboots); it falls back to a fresh home. A corrupt pointer file is handled the same way.
- `watch`: `--simulate-change` validates the probe id before the probe run, so an unknown id exits 6 in milliseconds instead of after the full stub suite.
- `watch`: `_semver_key` no longer fails silent: a PyPI or installed version outside `X.Y.Z[a|b|rcN]` (for example `0.1.26.post1`) sorted below every release and could never trigger exit 2. It now prints a warning.
- `probes`: the worker subprocess timeout moves from 180 s to 240 s. One worker can run two turns of up to 100 s each (P2) plus SDK setup, so a slow live run could be cut mid-turn and surface as a probe ERROR. Stub mode is unaffected.
- `probes`: daemons spawned during a run are now stopped when the run ends (a daemon that was already running is left alone), and the home skeleton a lingering daemon re-creates after the per-probe cleanup is swept. The SDK auto-starts `openminion daemon serve` (port 18789) on the first `Agent` use and never stops it; a lingering daemon held the deleted home's files open and re-created one empty ~300 KB home skeleton under its configured path when later workers connected through it (residual of the v1.4.15 temp-home fix).
- `capture`: a request body that is not valid JSON was forwarded upstream but recorded as `{}`. It is now recorded as `{"_unparsed_body": "<first 500 chars>"}`, so the evidence list and `count_mentions` see what was actually sent.
- Docs: `_check_upstream` documents its residual risk (the link-local check only covers literal IP hosts; RFC1918 over https stays allowed by design), and the recall grader documents the speaker-prefix strip edge (a reply starting "Note: " loses its first word; a regrade over the committed runs changed nothing).
- Correction: the v1.4.15 heading date is the UTC date of the tag commit; the tag was created 2026-12-09 +0800.
- 7 new tests. 104 unit tests passing.

## v1.4.15 (2026-12-08)
Docs, metadata and hygiene.
- Package version moves from 1.4.9 to the release version in `pyproject.toml` and `agentamnesia/__init__.py` (it had been stale since v1.4.9). A new test keeps both equal to the latest CHANGELOG heading.
- Correction: the `recall` retry comment said a crashed or guard-refused turn can hold the SDK turn lease for ~25 s. Reproduction on the 0.1.25 SDK shows a guard-refused turn releases the lease right away (about 0.25 s); a crashed or timed-out worker holds it until the SDK's 60 s lease TTL expires. The comment now says that. The retry logic already waited out the busy error and is unchanged.
- README: PR #1041 status updated (open, CI green; a review comment was answered and the PR stays docs-only).
- `examples/`: the probe docstrings said "on OpenMinion 0.1.24" with no context. They now say the results were recorded on 0.1.24 while the pinned SDK is 0.1.25 (the README version-scope note already said this).
- New `PROVENANCE.md` in `out-0.1.25-openrouter/` and `out-0.1.25-kelontongai/`, matching the other report folders.

Code.
- `watch`: the not-installed check now runs before the PyPI lookup, so exit 4 no longer needs network access. `_semver_key("0.1.26rc1")` compared as (0, 1, 261), ranking a pre-release above its release; a/b/rc suffixes now sort below the plain release.
- Temp homes: the per-probe SDK homes (`mk-home-*`) were never removed and accumulated in the temp dir (hundreds of MB over repeated runs). Probe homes are removed after each probe, a failed `openminion setup` removes its fresh home, and a fully answered recall run removes its home and its `recall-home.json` pointer. An interrupted run keeps both, so resume still works.
- Capture server hardening (forward mode; it only listens on 127.0.0.1, so defence in depth):
  - A refused request path is rejected before the request is recorded (the body was recorded first, so refused requests polluted the evidence list and the total).
  - Paths containing `;` or invalid percent-encoding (non-UTF-8 sequences such as `%c0%ae`) are refused.
  - Upstream URLs with userinfo or a link-local address (for example 169.254.169.254) are refused.
  - A `transfer-encoding` other than identity gets 411; a missing `content-length` now really gets 400 (the v1.4.12 notes said it did, but the code defaulted to 0).
  - The request body read has a 30 s socket timeout; a client that stalls mid-body no longer parks a handler thread forever.
- 10 new tests (2 metadata, 2 watch, 6 capture). 97 unit tests passing.

## v1.4.14 (2026-12-08)
CLI.
- `recall --regrade` no longer needs `--mode` (it re-grades every mode file found in `--out`, as it always did; the flag was required only by the parser). A live `recall` without `--mode` now exits 6 with a clear message.
- Preflight failure message: the proxy / `NO_PROXY` advice is shown only when the cause is not a missing module. A `ModuleNotFoundError` now says to install the requirements (`pip install --require-hashes -r requirements.txt`).
- Correction to v1.4.13: its notes said an exit 6 (bad `--simulate-change` id) only fails the job. The manual run for it (run 48048192419, id `P999`) showed the issue step still opened an issue ("watch: run did not complete"), because that step only skipped exit 0. The issue step now also skips exit 6, as v1.4.13 intended. The log commit step already skipped it.
- 5 new tests. 87 unit tests passing.

## v1.4.13 (2026-12-08)
Workflows and exit codes.
- `watch` exit codes: an unknown `--simulate-change` id now exits 6 (usage) instead of 3; "openminion not installed" now exits 4 (preflight) instead of 3. Exit 3 now only means "no usable baseline". The workflow opens a separate issue titled "watch: openminion not installed, no probe ran" for the not-installed case, and exit 6 only fails the job (no issue, no log commit).
- `watch.yml`: the log commit step now fails the job if `git push` still fails after 3 tries (before, it ended silently after the loop).
- `watch.yml`: split into a read-only `test` job (`contents: read`) and a `watch` job that needs it and holds the write permissions (log commit and issues).
- `audit.yml`: runs on push to `main` and on pull requests only, so a push to a PR branch is no longer run twice and tag pushes do not start it.
- Action comments corrected to the exact releases the pinned SHAs belong to: `# v4.4.0` (checkout 11d5960) and `# v5.6.0` (setup-python a26af69). They said `# v4` and `# v5`.
- README and `exitcodes.py` exit-code lists updated; tests updated and one added. 82 unit tests passing.
- Not covered by unit tests: the workflow YAML itself. It is verified by a manual `workflow_dispatch` run.

## v1.4.12 (2026-12-08)
Capture server hardening (forward mode). It only listens on 127.0.0.1, so these are defence in depth.
- Paths: dot segments (`.` and `..`) are refused after percent-decoding (also `%2e`, `%2E` and double-encoded `%252e`), as are NUL and backslash.
- The `@` check now applies to the path only, so a query string such as `?user=a@b.example` is no longer rejected.
- Upstream URL: only `https://` (or `http://` on loopback) is accepted. `ftp://`, `file://`, `gopher://` and scheme-less values were accepted before and now raise.
- Request `content-length`: missing/negative/non-numeric gives 400; above 8 MiB gives 413 before the body is read.
- Upstream response is capped at 16 MiB (502 `upstream response too large`).
- 21 new test cases in `tests/test_capture.py`. 81 unit tests passing.

## v1.4.11 (2026-12-08)
- Recall report: the "answered" figure counted every row, including rows that ended in a provider error. It is now rows minus errors, and the label shows the error count (`session (28 answered, 2 error)`). Only the label changed; no grade or count in the tables moved.
- Regenerated `out-0.1.25-openrouter/RECALL_REPORT.md` with the corrected label (it said "session (30 answered)" next to 2 provider credit errors). Same label fix in `out-kimi/RECALL_REPORT.md` (3 errors: 7 answered) and `out-gemini/RECALL_REPORT.md`. The remaining report folders have no error rows and are unchanged.
- New test for the label. 60 unit tests passing.

## v1.4.10 (2026-12-08)
- Docs only. Removed hard-coded unit-test counts (the README scoring table said 9 and `docs/BUILDING_BLOCKS_TESTED.md` said 21; the suite has 59 tests today) and point to `python -m pytest -q tests`.
- glm-5.3-flash retry claim corrected. README, `docs/WHAT_WE_LEARNED.md` and `docs/BUILDING_BLOCKS_TESTED.md` said the refusals persisted "even after one reworded retry", but `out-glm/` and `out-glm2/` reports record no retry (it was tried by hand in the 0.1.24 run). The glm guard-refusal count is 11/20 (thread mode, 20 questions run), not 11/30.
- Model-count wording: the comparison table and the scope note no longer say "three models" without qualification. deepseek-v4-flash has two modes on two providers; glm and kimi are thread mode only with small samples; Gemini produced no valid rows.
- New `PROVENANCE.md` in `out/`, `out-glm/`, `out-glm2/`, `out-kimi/` and `out-gemini/`: SDK version, model, what the artifact does and does not record (provider route is not in the 0.1.24 rows), and that none of them were re-run on 0.1.25. Folder names are unchanged so existing links keep working.
- 59 unit tests passing.

## v1.4.9 (2026-12-08)
- README: each recall number now says which SDK version and provider it comes from (present-fact recall 9/10 is the 0.1.24 run; 0.1.25 gave thread 7/10 via KelontongAI and 6/10 via OpenRouter, session 0/10 on both). The guard-refusal comparison (2/30 vs 6-7/30 "after retry") is replaced by like-for-like 0.1.25 numbers (2/30 vs 0/30 per mode) and a note that the 0.1.24 run recorded no retry and differs in SDK and provider. One framing for session recall everywhere: `session_id` alone does not carry facts into a new process. Added a version-scope note: the audit and unit tests were re-run on 0.1.25, the `examples/` results are from 0.1.24.
- `docs/BUILDING_BLOCKS_TESTED.md`: says what "re-verified on 0.1.25" covers.
- README CI line shows `--require-hashes`.
- CHANGELOG: v1.4.5 no longer says it "marks" the build-page text (it only prepared it); v1.4.4 carries a correction about `--require-hashes` in `audit.yml`.
- Housekeeping: `agentamnesia.egg-info/` is no longer tracked and is ignored; package version `0.1.0` is now `1.4.9` in `pyproject.toml` and `agentamnesia/__init__.py`.
- 59 unit tests passing.

## v1.4.8 (2026-12-08)
- Baseline re-run: `out/audit.json` and `out/AUDIT_REPORT.md` were last written in v1.1 and carried no environment. Re-generated with `audit --out out` (Python 3.12.16, httpx 0.29.0, no proxy variables, openminion 0.1.25): statuses unchanged (6 PASS, 4 FAIL: P1, P2, P4, P5, 1 INFO). The report now has an Environment line and `audit.json` has `meta.environment`. The only other diff is the dict order in the P5 evidence line.
- Tests for code that had none: `worker_env` (proxy variables and unlisted secrets removed, no bracketed IPv6 in NO_PROXY), `_flag_unusable` (worker crash and zero requests become ERROR, other probes untouched), `preflight` (clean run and a failing subprocess), and `watch.run` end to end (ok, status change, new SDK, no baseline, `--simulate-change` writes nothing, status-only `watch-last.json`). 11 new tests in `tests/test_env_and_probes.py`.
- `test_expected_table_matches_committed_audit` reads `out/audit.json` relative to the repo, not the current directory.
- The watch issue text for exit 1 now says that P5, P6 and P10 read SDK internals, so a rename can show as a changed probe without a behavior change.
- 59 unit tests passing.

## v1.4.7 (2026-12-08)
- Exit-code contract. New `agentamnesia/exitcodes.py`. `audit`: 0 ok, 1 differs from the expected table, 4 preflight failed, 5 a probe errored, 6 bad usage (before, every failure was exit 1). `watch`: 0 ok, 1 probe changed, 2 newer SDK, 3 no baseline, 4 preflight failed, 5 watch could not complete. A failed preflight is now a `PreflightFailed` error, so `watch` no longer reports "probe status changed" when no probe ran, and an unexpected exception in `watch` is exit 5 instead of a traceback with exit 1. When a status change and a newer SDK apply together, exit 1 wins (now stated in the `watch` docstring and the README).
- `watch.yml` opens at most one issue per kind (same title per exit code) instead of skipping when any `watch` issue is open, so a new-SDK issue no longer hides a later probe change. Exit 4 and 5 get their own issue titles, do not commit a log row, and fail the job; exit 2 still only opens an issue.
- 7 new tests in `tests/test_exit_codes.py` (audit exit 1/4/5/6, watch preflight failure writes nothing, watch unexpected error, exit-code priority). 48 unit tests passing.

## v1.4.6 (2026-12-08)
- Capture server (forward mode): it no longer follows redirects, so the `Authorization` header can only go to the configured upstream (a redirect now returns 502). Request paths that could change the target host (`@`, `//`, `://`, backslash) are refused with 400. Timeouts, DNS and connection errors return 502 instead of dropping the connection. 9 new tests in `tests/test_capture.py` (local upstream servers, including a redirect to a second server that must receive nothing).
- `audit.yml` now installs with `pip install --require-hashes`. The v1.4.4 entry said both workflows did; only `watch.yml` did until this release.
- Both workflows pin `actions/checkout` and `actions/setup-python` to commit SHAs (tag noted in a comment) and set a `concurrency` group. The watch job retries `git push` after `git pull --rebase`.
- 41 unit tests passing.

## v1.4.5 (2026-12-08)
- No code change. Prepared the build-page text for the v1.4 line; submitting it is a separate step done outside the repo, so this entry does not mean the page was updated.

## v1.4.4 (2026-12-08)
- `watch` robustness: a corrupt or malformed `out/audit.json` is treated as "no baseline" (exit 3, `NO BASELINE`) instead of a traceback; a PyPI lookup failure is recorded as `ok (pypi check failed)` and does not fail the run; if openminion is not installed, `watch` says so and exits 3. Unit tests for all three.
- Grader w3: a trap reply that hedges a concrete value before abstaining ("Maybe vpn.corp.example.com, I don't know.") is a guess, graded confabulated; a hedge without a value ("Maybe it was never shared; I don't know.") still counts as an abstention. All committed recall runs were re-graded offline with w3: no grade changed in any run, so every published number stands.
- Evidence folders `out-gemini`, `out-glm`, `out-glm2`, `out-kimi` had no grader field; they were re-graded (no grade changed), now carry `grader: w3`, and keep their old reports as `RECALL_REPORT.pre-regrade.md`. Every other committed run also records `grader: w3`.
- `requirements.txt` is hash-pinned (openminion 0.1.25 and its full dependency set, all file hashes). Install with `pip install --require-hashes -r requirements.txt`. (Correction, v1.4.6: only `watch.yml` did this when v1.4.4 was released; `audit.yml` was changed in v1.4.6.)
- Watch auto-commit: it only commits `REGRESSION_LOG.md` and `out/watch-last.json` (the job fails if anything else is staged), skips committing when there is no baseline or SDK, and `watch-last.json` now stores probe id and status only, no evidence text.
- 32 unit tests passing.

## v1.4.3 (2026-12-08)
- README numbers checked against the artifacts in `out-0.1.25-*/RECALL_REPORT.md`. Corrected: via OpenRouter the corrected-fact score is 0/10 in thread mode but 2/10 in session mode (the text said 0/10 on both); traps abstained are 9/10 session and 8/10 thread via KelontongAI vs 5/10 and 1/10 via OpenRouter (the text gave ranges, 8-9/10 vs 1/10).
- Recall report: guard refusals that were never retried are listed by question id and flagged as not recall results (the KelontongAI thread run has one, t08). The committed report was regenerated; its only change is that line.
- README CI section says what a green run means: probe statuses match the expected table and pytest passes. It does not mean every probe is PASS.
- Unit test for the unretried-refusal line. 28 unit tests passing.

## v1.4.2 (2026-12-08)
- Reproducible across machines. A run on a machine with proxy variables set and `NO_PROXY` containing `[::1]` reported P3 and P7 as FAIL with 0 model requests. Cause: httpx 0.29 raises `InvalidURL: Invalid port ':1]'` on a bracketed IPv6 entry, so every SDK model call in the worker died before reaching the local capture server. It is an environment problem, not an SDK result.
  - The worker no longer inherits proxy variables (it only talks to the local stub) and gets `NO_PROXY=127.0.0.1,localhost,::1`. In a normal environment the results are unchanged; with the proxy and bracket variables set the audit now matches the baseline (6 PASS, 4 FAIL, 1 INFO).
  - Worker stderr is no longer discarded. A probe whose worker crashed, or whose SDK sent 0 requests to the stub, is reported as ERROR with the reason, not FAIL.
  - Before any probe runs, a preflight makes one httpx call to the stub from a worker-style process; if it fails the audit stops with a clear message and a non-zero exit.
  - `audit.json` and the report now record the environment (Python, httpx and openminion versions, whether proxy variables are set; never their values).
  - README note: with httpx 0.29 write `::1`, not `[::1]`, in `NO_PROXY`.
- CI: the open-issue step of the watch workflow counted issues with a filter that never came back empty, so no issue was ever opened. It now uses `gh issue list --json number --jq length`. Checked by a manual forced-failure run (red, issue opened, then closed).

## v1.4.1 (2026-12-08)
- Watch CI repaired. The weekly `watch` workflow had never run; reading it showed it would have reported success whatever the probes did.
  - `pyproject.toml` pinned `openminion==0.1.24` while `requirements.txt` and the docs say 0.1.25; now 0.1.25 everywhere.
  - The workflow no longer swallows the exit code: it records it, commits the log, opens an issue for exit 1, 2 or 3, then fails the job on 1 or 3.
  - The issue step used a jq filter that always printed something, so an issue would never have been opened; it now checks for an existing open `watch` issue correctly and creates the `watch` label if missing.
  - Manual runs accept `simulate_change` (a probe id) to demonstrate a red run without touching the log.
- `audit` and `watch` compare against an explicit expected table (`agentamnesia/expected.py`: P1, P2, P4, P5 FAIL are the known findings). Any probe that differs in either direction, or errors, exits non-zero. `audit --live` is not gated.
- `watch` with no `out/audit.json` baseline now reports `NO BASELINE` and exits 3 instead of "ok".
- 27 unit tests passing.

## v1.3 (2026-12-08)
- Report fix: the "before retry" refusal-rate line no longer double-counts rows that were retried and still refused (it could print impossible fractions like 3/2).
- `recall --regrade` now makes RECALL_REPORT.md the regraded report; the previous report is kept as RECALL_REPORT.pre-regrade.md. The committed 0.1.24 evidence was re-graded and committed as produced by the tool (jsonl rows carry `grader: w2`; deepseek guard refusals are now 7/30 session, 6/30 thread).
- Grader: a hedge only flips a trap abstention when it follows the abstention ("maybe X, I don't know" stays an abstention); past framing must share the clause with the old value ("the setup was tricky. ... 300" no longer rescues it).
- Retry rows keep the original refusal reply (`prev_reply`) and respect AGENTAMNESIA_PREFIX.
- Capture server refuses plain-http upstreams case-insensitively; stale committed state files untracked (they held only /tmp paths).
- Docs aligned: README guard numbers post-regrade, docs headers note the 0.1.25 pin, unit-test count updated. 21 unit tests passing.
- Full 0.1.25 live recall on deepseek-v4-flash via KelontongAI (60/60 answered, 0 errors, ~Rp 138): core findings reproduce (session recall broken, thread recall works, corrections still ignored). Guard-refusal rate lower than the 0.1.24 OpenRouter route, so refusal rates are now documented as provider-dependent. Artifacts: out-0.1.25-kelontongai/.
- Docs PR openminion#1041 opened upstream: clarifies the session_id resume doc gap behind issue #941 (supersedes #1040, closed: commit message needed a scope for upstream lint).
- Cross-check recall on 0.1.25 via OpenRouter (free route, deepseek-v4-flash): thread 7/20/3/0 (30/30), session 7/16/5/0 (28/30, 2 provider 402s). Core SDK findings reproduce on both providers; trap abstention and guard-refusal rates are provider-route dependent. Artifacts: out-0.1.25-openrouter/.
- Harness: waits out SDK turn-lease busy errors (a guard-refused turn keeps the session lease ~25s; previously the next serial question crashed).
- New `agentamnesia watch`: re-runs the stub probes, appends REGRESSION_LOG.md, exits 1 on regressions and 2 when PyPI has a newer openminion; weekly GitHub Actions schedule runs it.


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
