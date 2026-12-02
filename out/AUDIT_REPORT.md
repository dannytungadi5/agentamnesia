# MemoryKeeper audit report

- OpenMinion version: 0.1.24
- Run: 2026-12-02 16:24 UTC  |  mode: stub  |  model: stub (no model)
- Result: **5 of 10 checks pass**, 5 fail, 1 info

| ID | Check | Status | Upstream refs |
|---|---|---|---|
| P1 | session_id continuity across processes | FAIL | #896, #556 |
| P2 | Same Agent object, second run() without thread_id | FAIL | #896 |
| P3 | thread_id continuity across processes | PASS | #546 |
| P4 | CLI run --session, with and without --resume | FAIL | #556 |
| P5 | Auto-memory writes the user's stated fact | FAIL | #896 |
| P6 | One inbound message stored once per turn | PASS | #896 |
| P7 | Seeded memory record reaches the model (read side) | PASS | - |
| P8a | Expired record is not returned on read | PASS | #677 |
| P8b | GC purges expired, keeps live records (offset-aware) | PASS | #824 |
| P9 | memctl works in a standard home layout | FAIL | #805 |
| P10 | Accepted memory scopes | INFO | - |

## Evidence

### P1 session_id continuity across processes  [FAIL]

- Expectation: Docs call session_id 'session continuity' (docs/building-agentic-applications.md).
- Observed: Earlier fact reached the model in 0 of 4 requests of the follow-up turn.

### P2 Same Agent object, second run() without thread_id  [FAIL]

- Expectation: One Agent(session_id=...) kept open across run() calls looks like one conversation.
- Observed: Follow-up turn sent 4 requests; 0 contained the earlier fact.

### P3 thread_id continuity across processes  [PASS]

- Expectation: Agent.run(thread_id=result.thread_id) resumes the thread (api/agent.py, issue #546).
- Observed: Earlier fact reached the model in 1 requests; same thread: True.

### P4 CLI run --session, with and without --resume  [FAIL]

- Expectation: `openminion run --session X` continues session X.
- Observed: Without --resume the fact reached the model in 0 requests; with --resume in 1.

### P5 Auto-memory writes the user's stated fact  [FAIL]

- Expectation: A 'Remember this' turn should leave the fact in the memory store.
- Observed: memory_records rows per db: {'memory/memory.db': 1, 'state/openminion.db': 0, 'state/brain/memory.db': 0}. Fact stored in: none. Record titles seen: ['Decision: respond'].

### P6 One inbound message stored once per turn  [PASS]

- Expectation: One user message should appear once in the transcript.
- Observed: 1 inbound row(s) for 1 user message (stub model, no retries).

### P7 Seeded memory record reaches the model (read side)  [PASS]

- Expectation: A fact in the memory store is retrievable into the prompt.
- Observed: Seeded record appeared in 2 of 4 model requests.

### P8a Expired record is not returned on read  [PASS]

- Expectation: expires_at means the record stops being served.
- Observed: list() returned ['live_future_neg_offset']; retrieve_by_entities() returned ['live_future_neg_offset'].

### P8b GC purges expired, keeps live records (offset-aware)  [PASS]

- Expectation: Purge removes expired records only.
- Observed: After purge, still present: {'live_future_neg_offset': True, 'expired_pos_offset': False, 'expired_3_days_ago': False}.

### P9 memctl works in a standard home layout  [FAIL]

- Expectation: memctl stats runs after normal setup.
- Observed: exit code 1. Tail: ╰──────────────────────────────────────────────────────────────────────────────╯ FileNotFoundError: config file not found: /tmp/mk-home-s8b11emv/om/memory.yaml 

### P10 Accepted memory scopes  [INFO]

- Expectation: n/a (informational)
- Observed: {"agent:openminion": "accepted", "session:x": "accepted", "user:default": "InvalidArgumentError", "global": "InvalidArgumentError"}
