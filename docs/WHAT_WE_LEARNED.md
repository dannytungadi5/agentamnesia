# What we learned

- The Python SDK has no resume. `Agent.run()` in 0.1.24 accepts only `message, session_id, thread_id, timeout_seconds, approval_callback, cancel_event` (openminion/api/agent.py lines 384-392). The CLI has `--resume`; the Python API's only continuity handle is the `thread_id` returned by the previous `AgentRunResult`. There is no `resume=True` or `continue_thread` option.
- The docs describe `session_id` as session continuity. In 0.1.24 it names a session but each `run()` without a `thread_id` starts a new thread, so a new process sees nothing. Pass the `thread_id` from the previous result (or use CLI `--resume`). This is the practical core of issue #896 and a documentation gap more than a deep bug.
- Passing `thread_id` fixes recall of original facts (9/10 vs 0/10) but not of corrections: the model returned the old value in 6 of 10 corrected cases and the SDK freshness guard refused the other 4; none returned the new value. We tested one model, with both setup turns in one thread, so this may be partly model behavior. It is a lead, not a verdict.
- Auto-memory does not store what the user says. Only decision records appear, so do not rely on it for user facts.
- A freshness guard in the SDK sometimes replaces an answer with a canned "missing live-data evidence" refusal on plain recall questions. We count it separately.
- Testing with a capture server (count requests that contain the fact) is far more reliable than judging model answers.
- Honest scope: one SDK version, one model, 30 questions, single run. #824 and #677 were already fixed in 0.1.24; we report them as regression checks.
