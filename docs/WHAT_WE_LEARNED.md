# What we learned

1. The Python SDK has no resume. `Agent.run()` in 0.1.24 accepts only `message, session_id, thread_id, timeout_seconds, approval_callback, cancel_event` (openminion/api/agent.py lines 384-392). The CLI has `--resume`; the Python API's only continuity handle is the `thread_id` returned by the previous `AgentRunResult`. There is no `resume=True` or `continue_thread` option.
2. The docs describe `session_id` as session continuity. In 0.1.24 it names a session but each `run()` without a `thread_id` starts a new thread, so a new process sees nothing. This is the practical core of issue #896 and a documentation gap more than a deep bug. MinionProbe (#324, #541) and Minionbench Ops cover the same area; our addition is payload-per-request proof and the scored recall.
3. With `thread_id`, original facts come back (9/10 vs 0/10 with session_id only, deepseek-v4-flash).
4. Corrections lead, model-dependent: on deepseek-v4-flash the old value won all 6 answered corrections. On glm-5.3-flash (2/2) and kimi-k3 (3/3 valid answers) the NEW value won. So "corrections ignored" is deepseek-specific, not an SDK verdict.
5. Auto-memory does not store what the user says. Only decision records appear, so do not rely on it for user facts.
6. The SDK freshness guard fires on plain recall questions ("what is the cache TTL now?") and replaces answers with a canned "missing live-data evidence" refusal: 6/30 on deepseek-v4-flash, 11/30 on glm-5.3-flash. Headless testers should count it separately.
7. A "task conditions" guard rejected our original setup wording ("Remember these project facts...") on Gemini and glm, but not on deepseek. Neutral phrasing ("for a quiz later, here are facts...") passed on all three.
8. Testing with a capture server (count requests that contain the fact) is far more reliable than judging model answers.
9. memctl cannot run on a standard home in released 0.1.24: `load_config` (modules/memory/config/parser.py) requires memory.yaml; no setup path writes it and there is no `memctl init`. On the dev branch this is already fixed (default-config fallback, verified from source), so we did not report it upstream.
10. Honest scope: one SDK version, three models, 30 questions, single runs. #824 and #677 were already fixed in 0.1.24; we report them as regression checks. The Agent.run() resume gap is now issue #941 with fix PR #942.
