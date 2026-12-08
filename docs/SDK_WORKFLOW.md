# SDK workflow

How AgentAmnesia uses the OpenMinion SDK (0.1.24, pinned to 0.1.25, Python 3.11).

1. `Agent(name=..., instructions=..., session_id=...)` as a context manager, one per process.
2. `agent.run(text, thread_id=None, timeout_seconds=...)` returns a result with `.text` and `.thread_id`.
3. Each test question runs in a fresh process (`agentamnesia/worker.py`), so continuity can only come from stored state, never from objects in memory.
4. Two continuity routes are compared: `session_id` only, and `session_id` plus the `thread_id` returned by the first turn.
5. A local capture server sits between OpenMinion and the model endpoint, so we can count how many model requests actually contained a given fact. This makes the probes deterministic: no model has to "remember" for the test to give a verdict.
6. Memory records are read with the SDK's memory store (seeded retrieval, expiry, GC) and with `memctl`.
7. Live runs forward to any OpenAI-compatible endpoint through env vars `AGENTAMNESIA_BASE_URL`, `AGENTAMNESIA_MODEL`, `AGENTAMNESIA_API_KEY`. Keys are never written to the repo.

Practical notes: one turn is about 4 model calls; two parallel turns on one session raise `RuntimeSessionTurnBusyError`, so turns on a session must be sequential; a real model may trigger a `memory.write` policy confirmation, which headless runs should avoid by instruction or handle explicitly.
