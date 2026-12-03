# What we learned

1. The Python SDK has no resume. `Agent.run()` in 0.1.24 accepts only `message, session_id, thread_id, timeout_seconds, approval_callback, cancel_event` (openminion/api/agent.py lines 384-392). The CLI has `--resume`; the Python API's only continuity handle is the `thread_id` returned by the previous `AgentRunResult`. There is no `resume=True` or `continue_thread` option.
2. The docs describe `session_id` as session continuity. In 0.1.24 it names a session but each `run()` without a `thread_id` starts a new thread, so a new process sees nothing. This is the practical core of issue #896 and a documentation gap more than a deep bug. MinionProbe (#324, #541) and Minionbench Ops cover the same area; our addition is payload-per-request proof and the scored recall.
3. With `thread_id`, original facts come back (9/10 vs 0/10 with session_id only, deepseek-v4-flash).
4. Timed-out turns orphan their thread (filed as issue #943, fix PR #945): `TurnTimeoutError` carried no `session_id`/`thread_id` even though the turn's message and events were already persisted under a real thread id. Verified on 0.1.24 and current dev source; reproduced with a local stub provider, no API key needed.
5. Foreign thread ids are silently accepted across sessions (filed as issue #944, fix PR #946): a `thread_id` minted by session A runs in session B with no history and no error, tagged with A's thread id. Verified live (deepseek-v4-flash: "I don't have any codeword on record") and with the echo provider.

6. Corrections lead, model-dependent, full counts (10 corrected-fact questions per model, thread mode):
   - deepseek-v4-flash: 0/10 correct. 6 of 10 answers returned the OLD value verbatim; the other 4 were canned non-answers. No answer returned the new value.
   - glm-5.3-flash: 2/10 correct, both with the NEW value; 8/10 were SDK guard refusals even after one reworded retry. No answer returned the old value.
   - kimi-k3: 3/10 correct, all 3 with the NEW value; 3 confabulated, 1 missing, 3 provider errors. No answer returned the old value.
   So the old-value recurrence reproduced only on deepseek-v4-flash. The glm/kimi samples are small (2 and 3 usable answers), so treat "deepseek-specific" as the current evidence, not a settled verdict.
7. Auto-memory does not store what the user says. Only decision records appear, so do not rely on it for user facts.
8. The SDK freshness guard fires on plain recall questions ("what is the cache TTL now?") and replaces answers with a canned "missing live-data evidence" refusal: 6/30 on deepseek-v4-flash, 11/30 on glm-5.3-flash. Headless testers should count it separately.
9. A "task conditions" guard rejected our original setup wording ("Remember these project facts...") on Gemini and glm, but not on deepseek. Neutral phrasing ("for a quiz later, here are facts...") passed on all three.
10. Testing with a capture server (count requests that contain the fact) is far more reliable than judging model answers.
11. memctl cannot run on a standard home in released 0.1.24: `load_config` (modules/memory/config/parser.py) requires memory.yaml; no setup path writes it and there is no `memctl init`. On the dev branch this is already fixed (default-config fallback, verified from source), so we did not report it upstream.
12. Re-superseding an already-superseded memory record raised a raw `sqlite3.IntegrityError` instead of `InvalidArgumentError` (filed as issue #950, fix PR #951): the stale-state guard only ran on the consolidation path (`expected_scope`), not the public one.
13. Honest scope: one SDK version, three models, 30 questions, single runs. #824 and #677 were already fixed in 0.1.24; we report them as regression checks. The Agent.run() resume gap is now issue #941 with fix PR #942.
