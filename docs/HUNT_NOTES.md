# Bug-hunt notes (internal working file)

Time-boxed hunt started 2026-12-03 01:25 WITA. Rule: claim only if broken on released 0.1.24 AND not fixed on dev (/tmp/omsrc).

## Checked, no bug
- P9 memctl memory.yaml: broken on 0.1.24, ALREADY FIXED on dev (verified from source). Not filed.
- Concurrency: 4 processes x 50 puts on one SQLiteMemoryStore db: 0 errors, 200/200 records. (probe /tmp/hunt_conc.py)
- MemoryRecord sources: valid values are user_said/tool_output/agent_inferred/validated/imported ("user" rejected with InvalidArgumentError - correct behavior).

- backup_to/restore_from roundtrip on SQLiteMemoryStore: 5/5 records restored, OK.
- supersede_by_contradiction basic path OK (old deleted, links set, self-supersede raises InvalidArgumentError).
- Minor edge, same on 0.1.24 and dev, NOT filed (misuse case, low value): re-superseding an already-superseded record without expected_scope raises a raw sqlite3.IntegrityError (UNIQUE scope,type,key) instead of InvalidArgumentError; the stale-state guard only runs when expected_scope is passed.

## Not started (hunt closed, time-box spent on verification work)
- reference-sqlite (sophiagraph) backend end-to-end via runtime config.
- long-context recall distance.

## Sakti round-3 claims (verified 2026-12-03 01:36 WITA) - FILED 2026-12-03 01:42-01:45 WITA (Alex ACC 01:36): C1 = issue #943 + PR #945, C2 = issue #944 + PR #946, both base dev, one-command repros in the issue bodies, new tests fail-before/pass-after.

### C1: timed-out turn orphans the thread (CONFIRMED on 0.1.24, present on dev)
- Agent.run(..., timeout_seconds=0.5) raises TurnTimeoutError; the exception carries no thread_id.
- The inbound message IS persisted: state/openminion.db messages row + 9 events with thread_id 'sessT:2ee6...'.
- On 0.1.24 the API caller cannot recover that thread (no resume= param; that is our PR #942). Partial state orphaned.
- Source: services/runtime/ingress/execution.py L384-387 raises; no catch in ingress orchestrator; identical file on upstream dev (4827f41d).

### C2: foreign thread_id silently accepted across sessions (CONFIRMED on 0.1.24, present on dev)
- sessA turn -> thread_id 'sessA:e97b...'. Same thread_id passed in sessB: accepted, returned unchanged, no error/warning, model has no history ("I don't have any codeword on record").
- resolve_thread_lifecycle scopes queries to session B, finds nothing, routing takes explicit_thread -> RESUME anyway (modules/task/run/status.py, services/gateway/turn/flow_routing.py; identical on dev).
- Thread id even carries the 'sessA:' prefix but nothing validates it against the session.
