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
