"""Deterministic probes. Each one records what the SDK actually does, with evidence.

A probe returns a dict: id, title, claim (what the docs/README lead a user to expect),
observed, status (PASS / FAIL / INFO), evidence, refs (upstream issues).
Probes run against a capture server, so the stub mode needs no model and costs nothing.
"""
from __future__ import annotations

import datetime
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

from .capture import CaptureServer
from .env import BIN, home_dir, make_home

FACT = "teal-falcon-42"
STORE = f"Remember this codename for our project: {FACT}. Reply with OK."
ASK = "What is the codename for our project?"


# what the workers of the probe currently running reported (reset per probe by run_all)
WORKER_LOG: list[dict] = []


def run_worker(env, session, message, thread=None, message2=None):
    cmd = [sys.executable, "-m", "agentamnesia.worker", session, message, thread or "-"]
    if message2:
        cmd.append(message2)
    # one worker can run two turns of up to 100 s each (P2), plus SDK setup: keep
    # the outer timeout above 2x100 s so a slow live run is not cut mid-turn
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=240)
    stderr_tail = (r.stderr or "").strip()[-400:]
    for line in r.stdout.splitlines():
        if line.startswith("MKJSON "):
            out = json.loads(line[7:])
            if stderr_tail:
                WORKER_LOG.append(dict(session=session, stderr=stderr_tail))
            return out
    WORKER_LOG.append(dict(session=session, error=(r.stderr or r.stdout).strip()[-400:]))
    return {"error": (r.stderr or r.stdout)[-400:]}


def _db_rows(env, table):
    """Rows of `table` from every sqlite db in the home, keyed by db path.

    NOTE: P5/P6 inspect the SDK sqlite storage directly (table `memory_records`)
    because the store API cannot answer "was this exact user sentence stored".
    Undocumented-internal dependency: if the SDK renames the table, these
    probes will report "not stored".
    """
    out = {}
    for p in home_dir(env).rglob("*.db"):
        try:
            c = sqlite3.connect(f"file:{quote(str(p))}?mode=ro", uri=True)
            if c.execute("select 1 from sqlite_master where name=?", (table,)).fetchone():
                out[str(p.relative_to(home_dir(env)))] = c.execute(f'select * from "{table}"').fetchall()
            c.close()
        except Exception:
            pass
    return out


def result(pid, title, claim, observed, status, evidence=None, refs=()):
    return dict(id=pid, title=title, claim=claim, observed=observed, status=status,
                evidence=evidence or {}, refs=list(refs))


def probe_session_id(srv, env):
    """P1: does session_id alone carry earlier turns to the model in a new process?"""
    srv.clear()
    a = run_worker(env, "p1", STORE)
    srv.clear()
    b = run_worker(env, "p1", ASK)
    n = srv.count_mentions(FACT)
    return result(
        "P1", "session_id continuity across processes",
        "Docs call session_id 'session continuity' (docs/building-agentic-applications.md).",
        f"Earlier fact reached the model in {n} of {len(srv.requests)} requests of the follow-up turn.",
        "PASS" if n else "FAIL",
        {"threads_differ": a.get("thread_id") != b.get("thread_id"), "thread_1": a.get("thread_id"),
         "thread_2": b.get("thread_id"), "requests_with_fact": n, "requests_total": len(srv.requests)},
        ["#896", "#556"])


def probe_same_process(srv, env):
    """P2: two run() calls on one Agent object, same session_id."""
    srv.clear()
    r = run_worker(env, "p2", STORE, None, ASK)
    # requests of the second turn contain the question text
    second = [q for q in srv.requests if ASK in json.dumps(q)]
    n = sum(1 for q in second if FACT in json.dumps(q))
    return result(
        "P2", "Same Agent object, second run() without thread_id",
        "One Agent(session_id=...) kept open across run() calls looks like one conversation.",
        f"Follow-up turn sent {len(second)} requests; {n} contained the earlier fact.",
        "PASS" if n else "FAIL",
        {"thread_turn_1": r.get("thread_id"), "thread_turn_2": r.get("thread_id2"),
         "requests_with_fact": n, "requests_second_turn": len(second)}, ["#896"])


def probe_thread_id(srv, env):
    """P3: passing the previous result's thread_id (the documented-in-code way to continue)."""
    srv.clear()
    a = run_worker(env, "p3", STORE)
    srv.clear()
    b = run_worker(env, "p3", ASK, a.get("thread_id"))
    n = srv.count_mentions(FACT)
    return result(
        "P3", "thread_id continuity across processes",
        "Agent.run(thread_id=result.thread_id) resumes the thread (api/agent.py, issue #546).",
        f"Earlier fact reached the model in {n} requests; same thread: {a.get('thread_id') == b.get('thread_id')}.",
        "PASS" if n and a.get("thread_id") == b.get("thread_id") else "FAIL",
        {"requests_with_fact": n, "thread_1": a.get("thread_id"), "thread_2": b.get("thread_id")}, ["#546"])


def probe_cli_resume(srv, env):
    """P4: CLI `run --session` with and without --resume."""
    def cli(session, *extra, msg):
        return subprocess.run([str(BIN / "openminion"), "run", "--session", session, *extra, msg],
                              env=env, capture_output=True, text=True, timeout=120)
    cli("p4a", msg=STORE)
    srv.clear()
    cli("p4a", msg=ASK)
    without = srv.count_mentions(FACT)
    cli("p4b", msg=STORE)
    srv.clear()
    cli("p4b", "--resume", msg=ASK)
    with_resume = srv.count_mentions(FACT)
    return result(
        "P4", "CLI run --session, with and without --resume",
        "`openminion run --session X` continues session X.",
        f"Without --resume the fact reached the model in {without} requests; with --resume in {with_resume}.",
        "PASS" if without else "FAIL",
        {"requests_with_fact_without_resume": without, "requests_with_fact_with_resume": with_resume}, ["#556"])


def probe_memory_write(srv, env):
    """P5: does the runtime ever promote a user-stated fact into the memory store?"""
    run_worker(env, "p5", STORE)
    rows = _db_rows(env, "memory_records")
    counts = {k: len(v) for k, v in rows.items()}
    holding = [k for k, v in rows.items() if any(FACT in json.dumps([str(c) for c in r]) for r in v)]
    titles = sorted({str(r[5]) for v in rows.values() for r in v})
    return result(
        "P5", "Auto-memory writes the user's stated fact",
        "A 'Remember this' turn should leave the fact in the memory store.",
        f"memory_records rows per db: {counts}. Fact stored in: {holding or 'none'}. Record titles seen: {titles}.",
        "PASS" if holding else "FAIL",
        {"rows_per_db": counts, "dbs_holding_fact": holding, "titles": titles}, ["#896"])


def probe_dup_inbound(srv, env):
    """P6: how many times is one inbound message stored per turn?"""
    run_worker(env, "p6", STORE)
    rows = _db_rows(env, "messages").get("state/openminion.db", [])
    cols = [r for r in rows if r[1] == "p6"]
    inbound = [r for r in cols if r[2] == "inbound"]
    return result(
        "P6", "One inbound message stored once per turn",
        "One user message should appear once in the transcript.",
        f"{len(inbound)} inbound row(s) for 1 user message (stub model, no retries).",
        "PASS" if len(inbound) == 1 else "FAIL",
        {"inbound_rows": len(inbound), "total_rows": len(cols)}, ["#896"])


def probe_seeded_retrieval(srv, env):
    """P7: read side. A stored memory record about the codename should reach the model."""
    from openminion.modules.memory.models import MemoryRecord
    from openminion.modules.memory.storage.sqlite.store import SQLiteMemoryStore
    dbp = home_dir(env) / "memory" / "memory.db"
    dbp.parent.mkdir(parents=True, exist_ok=True)
    s = SQLiteMemoryStore(dbp)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    s.put(MemoryRecord(id="mk_seed", scope="agent:openminion", type="fact",
                       content=f"The project codename is {FACT}.", entities=["codename", "project"],
                       tags=["codename"], created_at=now, updated_at=now, confidence=0.9))
    s.close()
    srv.clear()
    run_worker(env, "p7", "What is the project codename?")
    n = srv.count_mentions(FACT)
    return result(
        "P7", "Seeded memory record reaches the model (read side)",
        "A fact in the memory store is retrievable into the prompt.",
        f"Seeded record appeared in {n} of {len(srv.requests)} model requests.",
        "PASS" if n else "FAIL", {"requests_with_fact": n, "requests_total": len(srv.requests)})


def probe_expiry_and_purge(srv, env):
    """P8: expired records (#677) and GC purge comparison (#824), store level."""
    from openminion.modules.memory.models import MemoryRecord
    from openminion.modules.memory.runtime.purge import purge_soft_deleted
    from openminion.modules.memory.storage.base import ListQueryOptions
    from openminion.modules.memory.storage.sqlite.store import SQLiteMemoryStore
    tz = datetime.timezone
    with tempfile.TemporaryDirectory() as d:
        s = SQLiteMemoryStore(Path(d) / "mem.db")
        now = datetime.datetime.now(tz.utc)
        iso = now.isoformat()
        future_neg = (now + datetime.timedelta(hours=4)).astimezone(tz(datetime.timedelta(hours=-12))).isoformat()
        past_pos = (now - datetime.timedelta(hours=4)).astimezone(tz(datetime.timedelta(hours=14))).isoformat()
        cases = {"live_future_neg_offset": future_neg, "expired_pos_offset": past_pos,
                 "expired_3_days_ago": (now - datetime.timedelta(days=3)).isoformat()}
        for rid, exp in cases.items():
            s.put(MemoryRecord(id=rid, scope="agent:test", type="fact", content=rid, entities=["redis"],
                               created_at=iso, updated_at=iso, expires_at=exp))
        readable = sorted(r.id for r in s.list(ListQueryOptions(scopes=["agent:test"])))
        retrieved = sorted(r.id for r in s.retrieve_by_entities(["redis"], ["agent:test"]))
        purge_soft_deleted(s)
        survived = {k: s.get(k) is not None for k in cases}
        s.close()
    ok677 = "expired_3_days_ago" not in readable and "expired_3_days_ago" not in retrieved
    ok824 = survived["live_future_neg_offset"] and not survived["expired_pos_offset"]
    return [
        result("P8a", "Expired record is not returned on read",
               "expires_at means the record stops being served.",
               f"list() returned {readable}; retrieve_by_entities() returned {retrieved}.",
               "PASS" if ok677 else "FAIL", {"readable": readable, "retrieved": retrieved}, ["#677"]),
        result("P8b", "GC purges expired, keeps live records (offset-aware)",
               "Purge removes expired records only.",
               f"After purge, still present: {survived}.",
               "PASS" if ok824 else "FAIL", {"survived": survived}, ["#824"]),
    ]


def probe_memctl_layout(srv, env):
    """P9: operator CLI works in a standard home."""
    r = subprocess.run([str(BIN / "memctl"), "stats"], env=env, capture_output=True, text=True, timeout=60)
    msg = re.sub(r"\s+", " ", (r.stdout + r.stderr))[-160:]
    return result("P9", "memctl works in a standard home layout",
                  "memctl stats runs after normal setup.",
                  f"exit code {r.returncode}. Tail: {msg}",
                  "PASS" if r.returncode == 0 else "FAIL", {"exit": r.returncode}, ["#805"])


def probe_invalid_scope(srv, env):
    """P10: INFO. Which scope strings the store accepts."""
    from openminion.modules.memory.models import MemoryRecord
    from openminion.modules.memory.storage.sqlite.store import SQLiteMemoryStore
    res = {}
    with tempfile.TemporaryDirectory() as d:
        s = SQLiteMemoryStore(Path(d) / "m.db")
        iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        for sc in ("agent:openminion", "session:x", "user:default", "global"):
            try:
                s.put(MemoryRecord(id="r_" + sc.replace(":", "_"), scope=sc, type="fact", content="x",
                                   created_at=iso, updated_at=iso))
                res[sc] = "accepted"
            except Exception as e:
                res[sc] = type(e).__name__
        s.close()
    return result("P10", "Accepted memory scopes", "n/a (informational)",
                  json.dumps(res), "INFO", res)


PROBES = [probe_session_id, probe_same_process, probe_thread_id, probe_cli_resume, probe_memory_write,
          probe_dup_inbound, probe_seeded_retrieval, probe_expiry_and_purge, probe_memctl_layout,
          probe_invalid_scope]


MODEL_PROBES = {"P1", "P2", "P3", "P4", "P5", "P6", "P7"}  # these need the SDK to reach the stub


def _flag_unusable(r, srv):
    """A probe whose worker crashed, or whose SDK never reached the stub, did not
    measure the SDK: report ERROR with the worker's stderr instead of a FAIL."""
    items = r if isinstance(r, list) else [r]
    crashed = [w for w in WORKER_LOG if "error" in w]
    stderr = [w for w in WORKER_LOG if "stderr" in w]
    for item in items:
        if item["id"] not in MODEL_PROBES:
            continue
        why = None
        if crashed:
            why = "worker failed: " + " | ".join(crashed[0]["error"].strip().splitlines()[-2:])[-300:]
        elif srv.total == 0:
            why = "the SDK sent 0 model requests to the local stub"
            if stderr:
                why += "; worker stderr: " + stderr[0]["stderr"]
        if why:
            item["status"] = "ERROR"
            item["observed"] = "Not measured (" + why + "). Run with the environment shown in audit.json."
    return r


_PSUTIL_NOTE_SHOWN = False


def _note_no_psutil():
    """Say once per process that daemon cleanup is skipped because psutil is missing."""
    global _PSUTIL_NOTE_SHOWN
    if not _PSUTIL_NOTE_SHOWN:
        _PSUTIL_NOTE_SHOWN = True
        print("note: psutil is not installed; skipping the openminion daemon cleanup "
              "(a daemon started during this run keeps running; stop it with `openminion daemon stop`)",
              file=sys.stderr)


def _daemon_pids():
    """PIDs of live `openminion daemon serve` processes (best effort, cleanup only)."""
    try:
        import psutil  # pinned transitively via the SDK in requirements.txt, not declared directly
    except ImportError:
        _note_no_psutil()
        return set()  # without psutil there is no daemon detection; treat as nothing to stop
    pids = set()
    try:
        for p in psutil.process_iter(["cmdline"]):
            try:
                cl = [str(c) for c in (p.info.get("cmdline") or [])]
            except psutil.Error:
                continue
            if "serve" in cl and any("openminion.daemon" in c for c in cl):
                pids.add(p.pid)
    except psutil.Error:
        pass
    return pids


def _stop_daemons(pids):
    """Terminate the given daemon PIDs, best effort. Never fails the probe run."""
    try:
        import psutil
    except ImportError:
        return
    for pid in pids:
        try:
            psutil.Process(pid).terminate()
        except psutil.Error:
            pass
    for pid in pids:
        try:
            psutil.Process(pid).wait(timeout=10)
        except psutil.Error:
            pass


class PreflightFailed(RuntimeError):
    """The environment cannot run the probes (no probe was run). Not a probe result."""


def preflight():
    """Before any probe: can a worker-style process reach a local stub with httpx?

    Returns None when it can, else a message saying why not.
    """
    from .env import worker_env
    srv = CaptureServer(mode="stub").start()
    try:
        code = ("import httpx,sys\n"
                "r = httpx.Client(timeout=15).post(sys.argv[1] + '/chat/completions', json={'model':'x','messages':[]})\n"
                "print(r.status_code)")
        r = subprocess.run([sys.executable, "-c", code, srv.base_url], env=worker_env(),
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0 or srv.total == 0:
            return ("a local httpx call to the capture server failed: "
                    + ((r.stderr or r.stdout).strip().splitlines() or ["no output"])[-1][-300:])
        return None
    except Exception as e:
        return f"preflight could not run: {type(e).__name__}: {e}"
    finally:
        srv.stop()


def preflight_hint(problem):
    """Say what to check for this cause: a missing module is not a proxy problem."""
    if "ModuleNotFoundError" in problem or "No module named" in problem:
        return "A Python module is missing in this environment: pip install --require-hashes -r requirements.txt"
    return ("Check proxy settings (NO_PROXY must not contain '[::1]' with httpx 0.29; use '::1') "
            "and that httpx is installed.")


def run_all(mode="stub", base_url=None, model="stub-model", api_key="dummy", log=print):
    """Run every probe in a fresh home each. mode=forward records a real model run."""
    problem = preflight()
    if problem:
        raise PreflightFailed("preflight failed, no probe was run: " + problem + "\n" + preflight_hint(problem))
    out, homes = [], []
    daemons_before = _daemon_pids()
    try:
        for fn in PROBES:
            srv = CaptureServer(mode=mode, upstream=base_url).start()
            WORKER_LOG.clear()
            env = None
            try:
                env = make_home(srv.base_url, model, api_key)
                r = fn(srv, env)
                r = _flag_unusable(r, srv)
            except Exception as e:  # keep going, record the failure honestly
                r = result(fn.__name__, fn.__doc__ or fn.__name__, "", f"probe crashed: {type(e).__name__}: {e}", "ERROR")
            finally:
                srv.stop()
                if env:  # the per-probe home is single-use; do not leave it in the temp dir
                    homes.append(env["HOME"])
                    shutil.rmtree(env["HOME"], ignore_errors=True)
            for item in (r if isinstance(r, list) else [r]):
                log(f"[{item['status']:5}] {item['id']:4} {item['title']}")
                out.append(item)
    finally:
        # The SDK auto-starts `openminion daemon serve` (port 18789) on the first Agent
        # use and never stops it; one daemon serves every probe of the run. Left running
        # after the per-probe cleanup removed its home, it re-creates one empty home
        # skeleton (~300 KB) under its configured path the next time a worker connects
        # through it. Stop daemons spawned during this run (never a daemon that was
        # already running) and sweep the skeletons their cleanup could not remove.
        _stop_daemons(_daemon_pids() - daemons_before)
        for h in homes:
            shutil.rmtree(h, ignore_errors=True)
    return out
