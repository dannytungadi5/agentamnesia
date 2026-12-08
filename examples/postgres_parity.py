"""Parity probe: builtin SQLite store vs the SDK's own Postgres memory
backend, both behind MemoryService, on OpenMinion 0.1.24.

Recorded on 0.1.24; the pinned SDK is 0.1.25 (see the README version-scope note).

Needs a Postgres server and the postgres extra (sqlalchemy + psycopg 3).
We used the `pgserver` pip package for a throwaway local PostgreSQL 16.

Run:  python examples/postgres_parity.py "$PGURL"
  PGURL like postgresql://postgres:@/postgres?host=/tmp/pgdata

The probe drives the SDK's own factory (resolve_memory_backend), the same
path the runtime uses when storage.backend = "postgres"."""
import sys
import tempfile
from pathlib import Path

from openminion.modules.memory.service import MemoryService
from openminion.modules.memory.storage.factory import resolve_memory_backend
from openminion.modules.memory.storage.sqlite.store import SQLiteMemoryStore
from openminion.modules.memory.storage.base import SearchQueryOptions
from openminion.modules.memory.portability.models import (
    MemoryBundleExportOptions, MemoryBundleImportOptions,
)

PGURL = sys.argv[1]

def make_builtin(root):
    return MemoryService(store=SQLiteMemoryStore(root / "builtin.db"), owns_store=True)

def make_postgres(root):
    cfg = {"backend": "postgres", "postgres_url": PGURL}
    resolved = resolve_memory_backend(config=cfg, db_path=root / "fallback.db")
    return MemoryService(store=resolved.store, owns_store=True)

def run(svc):
    out = {}
    rid = svc.write_record(scope="agent:x", record_type="fact", key="color", title="c", content="blue")
    r = svc.get(rid)
    out["write_get"] = ("PASS" if getattr(r, "content", None) == "blue" else "FAIL", str(getattr(r,'content',None))[:40])
    try:
        res = svc.search(SearchQueryOptions(query="blue", scopes=["agent:x"]))
        out["search"] = ("PASS" if len(res) >= 1 else "DIFF", f"{len(res)} hits")
    except Exception as e:
        out["search"] = ("FAIL", f"{type(e).__name__}: {e}"[:110])
    rid2 = svc.write_record(scope="agent:x", record_type="fact", key="color2", title="c2", content="red")
    try:
        svc.supersede_by_contradiction(rid, rid2, reason="correction")
        old = svc.get(rid)
        out["supersede"] = ("PASS", f"old superseded_by={getattr(old,'superseded_by_id',None) is not None}")
    except Exception as e:
        out["supersede"] = ("FAIL", f"{type(e).__name__}: {e}"[:110])
    rid3 = svc.write_record(scope="agent:x", record_type="fact", key="color3", title="c3", content="green")
    try:
        svc.supersede_by_contradiction(rid, rid3)
        out["stale_resupersede"] = ("DIFF", "second supersede SUCCEEDED (no error)")
    except Exception as e:
        clean = "InvalidArgumentError" in type(e).__name__
        out["stale_resupersede"] = ("PASS" if clean else "FAIL", f"{type(e).__module__}.{type(e).__name__}"[:90])
    try:
        snap = svc.export_bundle_snapshot(MemoryBundleExportOptions(scopes=["agent:x"]))
        n = len(getattr(snap, "records", []) or [])
        out["export"] = ("PASS", f"{n} records exported") if n else ("DIFF", "0 records in snapshot")
        res = svc.import_bundle_snapshot(snap, MemoryBundleImportOptions(scope_rewrites={"agent:x": "agent:y"}))
        out["import_rewrite"] = ("PASS", str(res)[:80])
    except Exception as e:
        out["export"] = ("FAIL", f"{type(e).__name__}: {e}"[:110])
    return out

root = Path(tempfile.mkdtemp(prefix="parity-pg-"))
for label, maker in (("builtin-sqlite", make_builtin), ("postgres", make_postgres)):
    try:
        res = run(maker(root))
    except Exception as e:
        res = {"__init__": ("FAIL", f"{type(e).__name__}: {e}"[:150])}
    print(f"== {label}")
    for k, (v, d) in res.items():
        print(f"  {k:20s} {v:4s} {d}")
