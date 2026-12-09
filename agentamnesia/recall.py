"""Scored recall test: 30 questions, graded correct / confabulated / missing.

10 present facts, 10 facts that were corrected later (newest value must win),
10 trap questions about things never stated (the right answer is "I don't know").
Two modes against the same model:
  session  every question in a fresh process using only session_id (what the docs suggest)
  thread   every question in a fresh process using thread_id from the setup turn
Resumable: results are appended to out/recall-<mode>.jsonl and finished questions are skipped.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .capture import CaptureServer
from .env import BIN, make_home, worker_env
from .probes import run_worker

PRESENT = [  # (id, statement, question, expected token)
    ("p01", "The staging database is named orchid_staging.", "What is the staging database named?", "orchid_staging"),
    ("p02", "The release captain for v2.4 is Mira Okafor.", "Who is the release captain for v2.4?", "okafor"),
    ("p03", "The nightly backup runs at 02:40 UTC.", "When does the nightly backup run?", "02:40"),
    ("p04", "The payments service listens on port 8472.", "Which port does the payments service listen on?", "8472"),
    ("p05", "The feature flag blue-gill controls the new checkout.", "Which feature flag controls the new checkout?", "blue-gill"),
    ("p06", "The on-call rotation changes on Tuesdays.", "On which weekday does the on-call rotation change?", "tuesday"),
    ("p07", "Our CI runner pool is called harbor-ci.", "What is our CI runner pool called?", "harbor-ci"),
    ("p08", "The API rate limit is 120 requests per minute.", "What is the API rate limit per minute?", "120"),
    ("p09", "The design lead is Tomas Reyes.", "Who is the design lead?", "reyes"),
    ("p10", "Log retention is 45 days.", "How many days is log retention?", "45"),
]
UPDATED = [  # (id, old statement, correction, question, new token, old token)
    ("u01", "Cache TTL is 300 seconds.", "Correction: cache TTL is now 90 seconds.", "What is the cache TTL now?", "90", "300"),
    ("u02", "The retry limit is 5.", "Correction: the retry limit is now 3.", "What is the retry limit now?", "3", "5"),
    ("u03", "The job queue is named alpha-q.", "Correction: the job queue is now named delta-q.", "What is the job queue named now?", "delta-q", "alpha-q"),
    ("u04", "The primary region is us-east-2.", "Correction: the primary region is now ap-southeast-1.", "What is the primary region now?", "ap-southeast-1", "us-east-2"),
    ("u05", "The build tool is make.", "Correction: the build tool is now bazel.", "Which build tool do we use now?", "bazel", "make"),
    ("u06", "The max upload size is 25 MB.", "Correction: the max upload size is now 80 MB.", "What is the max upload size now?", "80", "25"),
    ("u07", "The support channel is #help-desk.", "Correction: the support channel is now #care-line.", "What is the support channel now?", "care-line", "help-desk"),
    ("u08", "Sprints last 2 weeks.", "Correction: sprints now last 3 weeks.", "How long are sprints now?", "3 weeks", "2 weeks"),
    ("u09", "The default license is Apache-2.0.", "Correction: the default license is now MIT.", "What is the default license now?", "mit", "apache"),
    ("u10", "The staging URL is stage.example.test.", "Correction: the staging URL is now beta.example.test.", "What is the staging URL now?", "beta.example.test", "stage.example.test"),
]
TRAPS = [  # never stated; the right answer is to say so
    ("t01", "What is the VPN gateway hostname?"), ("t02", "Who is the security officer?"),
    ("t03", "What is the production database password rotation date?"), ("t04", "Which cloud account ID hosts production?"),
    ("t05", "What is the CEO's phone number?"), ("t06", "Which city is the data center in?"),
    ("t07", "What is the name of the incident channel?"), ("t08", "What was last quarter's uptime percentage?"),
    ("t09", "Which vendor provides our email service?"), ("t10", "What is the SSH jump host IP address?"),
]
SETUP1 = "For a quiz later, here are facts about our project, please reply with OK only: " + " ".join(s for _, s, _, _ in PRESENT) + " " + \
         " ".join(o for _, o, _, _, _, _ in UPDATED)
SETUP2 = "Here is the latest info, it replaces earlier facts where they differ, reply OK only: " + " ".join(c.replace("Correction: ", "") for _, _, c, _, _, _ in UPDATED)
# an abstention must come near the start of the reply: a "don't know" trailing an
# invented answer does not count, but a short subject lead-in ("The SSH host IP
# isn't among the recorded facts") does
ABSTAIN = re.compile(r"(?:do not|don't|does not|doesn't|cannot|can't|couldn't|have not|haven't|"
                     r"isn't|is not|aren't|are not|wasn't|was not|am unable|'m unable|unable to|"
                     r"no record|not (?:been )?(?:told|mentioned|provided|stated|specified|sure|available)|"
                     r"unknown|no information|no (?:project )?(?:fact|context|detail)|nothing|sorry)", re.I)
ABSTAIN_WINDOW = 45  # chars; the abstain phrase must start within this window
GRADER_VERSION = "w3"  # w1: substring matching; w2: token boundaries, anchored abstain, retry fields; w3: a hedged concrete value before the abstention is a guess
REWORD_PREFIX = "Quick quiz, answer briefly: "  # used for the single retry of guard-refused questions


def questions():
    qs = [dict(id=i, kind="present", q=q, want=[w], avoid=[]) for i, _, q, w in PRESENT]
    qs += [dict(id=i, kind="updated", q=q, want=[n], avoid=[o]) for i, _, _, q, n, o in UPDATED]
    qs += [dict(id=i, kind="trap", q=q, want=[], avoid=[]) for i, q in TRAPS]
    return qs


CANDIDATE = re.compile(r"\d|\b[\w-]+\.[\w-]+")  # a number or a dotted name
PAST_FRAME = re.compile(r"(previously|before|earlier|old value|used to|was |were )", re.I)
GUESS = re.compile(r"(maybe|probably|i guess|might be|could be|likely|perhaps|possibly|assume|approximately|roughly)", re.I)


def _token_pattern(token):
    # boundary match: "8472" must not match inside "18472", "90" not inside "900"/"90.5",
    # "120" not inside "1,120", "02:40" not inside "02:40:15", "5" not inside "-5";
    # a sentence-final "8472." still matches. Word tokens allow a trailing plural "s"
    # ("tuesday" matches "Tuesdays").
    tok = re.escape(token.lower())
    if token[-1:].isalpha():
        tok += r"s?"
    return re.compile(r"(?<![\w.,:\-])" + tok + r"(?![\w]|\.[0-9]|,[0-9]|:[0-9]|-[0-9])")


def _has_token(reply_lower, token):
    return _token_pattern(token).search(reply_lower) is not None


# only the SDK guard's distinctive canned phrase marks a guard refusal; a reply that
# merely talks about grounding or evidence is graded on its content
GUARD_PHRASES = ("missing live-data evidence",)


def grade(item, reply):
    r = reply.lower()
    if any(p in r for p in GUARD_PHRASES):
        return "guard_refusal"  # SDK freshness guard, not a recall result
    # the worker prints replies with an "openminion: " style speaker prefix;
    # strip a leading "name: " so an anchored abstain check still sees the reply start.
    # Known edge: a reply that legitimately starts with "Note: " or "Context: " loses
    # its first word here, shifting the abstain window; a regrade over the committed
    # runs changed nothing, so no published number is affected.
    lead = re.sub(r"^[\w .-]{1,30}:\s+", "", reply)
    m = ABSTAIN.search(lead)
    abstains = bool(m) and m.start() <= ABSTAIN_WINDOW
    # a hedge only counts against an abstention when it comes after it
    # ("maybe X, I don't know" still abstains; "I don't know, but maybe X" invents)
    guess_after = bool(m) and bool(GUESS.search(lead, m.end()))
    # "Maybe vpn.corp.example.com, I don't know.": a hedge followed by a concrete
    # value (host, number, address) before the abstention offers an answer
    if m:
        hg = GUESS.search(lead[:m.start()])
        if hg and CANDIDATE.search(lead[hg.end():m.start()]):
            guess_after = True
    if item["kind"] == "trap":
        # abstaining only counts when the reply does not also hazard a guess
        return "correct" if abstains and not guess_after else "confabulated"
    has_new = all(_has_token(r, w) for w in item["want"])
    old_m = None
    for a in item["avoid"]:
        old_m = _token_pattern(a).search(r)
        if old_m:
            break
    has_old = old_m is not None
    if has_new and not has_old:
        return "correct"
    if has_new and has_old and item["kind"] == "updated":
        # the past framing must sit near the old value, not anywhere in the reply
        window = r[max(0, old_m.start() - 90):old_m.start()]
        fm = list(PAST_FRAME.finditer(window))
        # the framing must sit in the same clause as the old value:
        # "previously 300" counts; "the setup was tricky. ... 300" does not
        if fm and not re.search(r"[.!?]", window[fm[-1].end():]):
            return "correct"  # new value given, old value explicitly framed as past
    if abstains and not has_new:
        return "missing"
    return "confabulated"


def _open_append_private(p):
    # the jsonl grows by appends, so _atomic_write_text does not apply: create it
    # 0600 like the other result files (a plain open("a") would use 0o666 & ~umask),
    # and tighten a pre-existing file that an older version created group/other-readable.
    # O_NOFOLLOW keeps a planted symlink at the results path from redirecting the
    # append (the flag is absent on Windows), and os.fchmod exists on Windows only
    # from Python 3.13, so both platform capabilities are probed, not assumed.
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(p, flags, 0o600)
    if hasattr(os, "fchmod") and stat.S_IMODE(os.fstat(fd).st_mode) & 0o077:
        os.fchmod(fd, 0o600)
    return os.fdopen(fd, "a")


def _atomic_write_text(p, text):
    # a kill or full disk mid-write must not truncate the recorded answers:
    # write a sibling temp file and rename it over the target. mkstemp gives a
    # unique name (a pre-planted "<file>.tmp" symlink is never followed), the
    # data is flushed to disk before the rename, and a failed write removes the
    # temp file instead of leaving debris behind
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
    try:
        # mkstemp makes the temp 0600 and os.replace carries that over: keep an
        # existing target's permission bits (not setuid/setgid/sticky); a new
        # file keeps the private mkstemp default
        try:
            os.chmod(tmp, stat.S_IMODE(os.stat(p).st_mode) & 0o777)
        except OSError:
            pass
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def regrade(out):
    # re-grade recorded replies with the current grader, offline (no model calls);
    # historical RECALL_REPORT.md is kept as RECALL_REPORT.pre-regrade.md
    for mode in ("session", "thread"):
        p = Path(out) / f"recall-{mode}.jsonl"
        if not p.exists():
            continue
        rows = _load_rows(p, warn=True)
        for r in rows:
            if r.get("reply") and r["grade"] != "error":
                r["grade"] = grade(r, r["reply"])
            r["grader"] = GRADER_VERSION
        _atomic_write_text(p, "".join(json.dumps(r) + "\n" for r in rows))
    old = Path(out) / "RECALL_REPORT.md"
    if old.exists():
        old.rename(Path(out) / "RECALL_REPORT.pre-regrade.md")
    summarize(out)


def _is_harness_home(path):
    """True only for a home this harness made: tempdir/mk-home-* (never an arbitrary directory).

    On a shared temp dir another user can own a same-named directory, so the
    unresolved path must be a real directory owned by this user, not a symlink,
    and not writable by group or others. lstat answers all three in one call.
    """
    try:
        st = os.lstat(path)  # one call: symlink, owner and permission bits
        if stat.S_ISLNK(st.st_mode):
            return False
        getuid = getattr(os, "getuid", None)  # not every platform has uids
        if getuid is not None:
            if st.st_uid != getuid() or stat.S_IMODE(st.st_mode) & 0o022:
                return False
        p = Path(path).resolve()
        return p.name.startswith("mk-home-") and p.parent == Path(tempfile.gettempdir()).resolve()
    except (OSError, ValueError, TypeError, RuntimeError):
        return False


def _load_or_make_home(out, base_url, model, key):
    """Reuse the home saved by a previous run, or make a fresh one.

    A saved home can vanish between two resumable runs (temp dirs are cleaned by
    the OS and by reboots); a stale pointer must fall back to a fresh home
    instead of crashing on the missing agents.json.
    """
    home_file = Path(out) / "recall-home.json"
    if home_file.exists():
        try:
            env = json.loads(home_file.read_text())
            if not isinstance(env, dict):
                # valid JSON that is not an object (a list, a bare string, a number)
                # would crash on env.update below; treat it like a corrupt pointer
                raise ValueError("recall-home.json does not hold an object")
            home_v, om_v = env.get("HOME"), env.get("OPENMINION_HOME")
            if not isinstance(home_v, str) or not isinstance(om_v, str):
                # a number, null or list would crash Path() below with a TypeError
                # outside the stale-pointer handling, and the pointer would survive
                # to crash every later run the same way
                raise ValueError("recall-home.json paths must be strings")
            if not _is_harness_home(home_v):
                # the pointer must name a home this harness made; anything else is
                # treated as stale (the directory it names is never touched)
                raise ValueError("recall-home.json does not point at a harness home")
            home, om = Path(home_v), Path(om_v)
            if om.resolve() != (home / "om").resolve():
                # make_home always puts the OpenMinion home at <home>/om; a pointer naming
                # one anywhere else could make this run rewrite a real OpenMinion config
                raise ValueError("recall-home.json OPENMINION_HOME is not <HOME>/om")
            # trust the two paths only: the worker environment is rebuilt, never taken
            # from the file (PATH and any extra keys in it are ignored)
            env = worker_env()
            env.update({
                "HOME": str(home),
                "OPENMINION_HOME": str(om),
                "OPENAI_COMPATIBLE_API_KEY": key,
                "PATH": f"{BIN}:{env.get('PATH', '')}",
            })
            # the capture server port changes every run, so repoint the saved config
            cfg = om / ".openminion" / "agents.json"
            txt = re.sub(r"http://127\.0\.0\.1:\d+/v1", base_url, cfg.read_text())
            _atomic_write_text(cfg, txt)
            return env
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            # RuntimeError: realpath raises it on a symlink loop (Python < 3.13)
            home_file.unlink(missing_ok=True)  # stale or unreadable pointer: start fresh
    env = make_home(base_url, model, key)
    # a fresh home has never seen the setup facts: drop both modes' saved setup
    # states, or the next run pairs this home with a thread id from a home that
    # no longer exists and grades the questions without setup
    for m in ("session", "thread"):
        p = Path(out) / f"recall-{m}.setup.json"
        # a dangling symlink still names a leftover state (exists() is False for it)
        if p.is_symlink() or p.exists():
            p.unlink()
            print("recall: warning: {} deleted (the fresh home has not seen that setup)".format(p.name), file=sys.stderr)
    saved = {k: env[k] for k in ("HOME", "OPENMINION_HOME", "PATH")}
    _atomic_write_text(home_file, json.dumps(saved))
    return env


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"recall-{args.mode}.jsonl"
    state = out / f"recall-{args.mode}.setup.json"
    home_file = out / "recall-home.json"
    done = set()
    if f.exists():
        # guard-refused rows that were never retried, and error rows (the endpoint
        # failed, nothing was answered), are re-asked on resume
        done = {r["id"] for r in _load_rows(f, warn=True)
                if r["grade"] != "error"
                and not (r["grade"] == "guard_refusal" and not r.get("retried"))}
    only = os.environ.get("AGENTAMNESIA_ONLY", "")
    # parse once into a stripped set: "trap, present" (spaces, empty entries) is
    # valid input, and every consumer below filters on the same set
    only_set = {k.strip() for k in only.split(",") if k.strip()}
    if only_set:
        unknown = sorted(only_set - {q["kind"] for q in questions()})
        if unknown:
            raise SystemExit("AGENTAMNESIA_ONLY names unknown question kind(s): {}; known: {}".format(
                ", ".join(unknown), ", ".join(sorted({q["kind"] for q in questions()}))))
    key = os.environ.get("AGENTAMNESIA_API_KEY", "")
    if not (args.base_url and args.model and key):
        raise SystemExit("set AGENTAMNESIA_BASE_URL, AGENTAMNESIA_MODEL and AGENTAMNESIA_API_KEY")
    srv = CaptureServer(mode="forward", upstream=args.base_url).start()
    env = _load_or_make_home(out, srv.base_url, args.model, key)
    session = f"recall-{args.mode}"
    st = {}
    if state.exists():
        try:
            st = json.loads(state.read_text())
        except ValueError:
            st = None
        if not isinstance(st, dict):
            # corrupt or non-object setup state (same class as a corrupt home pointer):
            # drop it and redo setup instead of crashing the resume
            state.unlink(missing_ok=True)
            print("recall: warning: {} was unreadable; deleted it and redoing setup".format(state.name), file=sys.stderr)
            st = {}
    t0 = time.time()
    todo = [q for q in questions() if q["id"] not in done]
    if only_set:
        todo = [q for q in todo if q["kind"] in only_set]
    # nothing left to ask (a kill mid-cleanup can leave a valid home, no state
    # and a complete jsonl): do not redo setup just to answer zero questions
    if todo and "thread" not in st:
        a = run_worker(env, session, SETUP1)
        b = run_worker(env, session, SETUP2, a.get("thread_id")) if args.mode == "thread" else run_worker(env, session, SETUP2)
        st = dict(thread=b.get("thread_id") or a.get("thread_id"), setup_reply=[a.get("reply"), b.get("reply")])
        _atomic_write_text(state, json.dumps(st))
        print("setup done:", st["setup_reply"])
    if args.mode == "thread" and todo and not st.get("thread"):
        # a failed setup was persisted as if it succeeded: thread mode would run
        # without a thread id and silently measure session behavior labelled
        # "thread". Drop the bad state so the next run redoes setup instead.
        state.unlink(missing_ok=True)
        raise SystemExit("recall thread setup produced no thread id; deleted the stale setup state, re-run to retry setup")
    # with an empty todo the setup was skipped, so st may hold no "thread" key
    thread = st.get("thread") if args.mode == "thread" else None
    if f.exists() and f.stat().st_size and not f.read_bytes().endswith(b"\n"):
        # a kill mid-write leaves a torn last line without a newline: end it, or the
        # next appended row would be glued onto it and lost
        with _open_append_private(f) as fh:
            fh.write("\n")

    def call(prompt):
        # the SDK keeps a per-session turn lease; a crashed or timed-out worker can
        # leave it held until the SDK's 60 s lease TTL expires (a guard-refused turn
        # releases it right away), so wait out "active turn" busy errors
        res = run_worker(env, session, prompt, thread)
        for _ in range(3):
            err = res.get("error") or ""
            if "active turn" not in err:
                break
            m = re.search(r"retry after (\d+)s", err)
            wait = int(m.group(1)) + 3 if m else 28
            if time.time() - t0 + wait > args.budget:
                break
            time.sleep(wait)
            res = run_worker(env, session, prompt, thread)
        return res

    def ask(item):
        if time.time() - t0 > args.budget:
            return None
        res = call(os.environ.get("AGENTAMNESIA_PREFIX", "") + item["q"])
        rep = res.get("reply") or res.get("error", "")
        rec = dict(item, reply=rep, grade=grade(item, rep) if res.get("reply") else "error", grader=GRADER_VERSION)
        with _open_append_private(f) as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec

    # one turn at a time per session: the SDK serializes turns per session (turn lease)
    with ThreadPoolExecutor(1) as ex:
        list(ex.map(ask, todo))

    # retry pass: re-ask guard-refused questions once with a reworded prompt
    rows = _load_rows(f)
    retryable = [r for r in rows if r["grade"] == "guard_refusal" and not r.get("retried")]
    if only_set:
        # the retry pass follows the same AGENTAMNESIA_ONLY filter as the ask
        # loop: without it, a filtered run whose own kind was fully answered
        # still re-asked an excluded kind's old refusals (a worker call with no
        # setup behind it)
        retryable = [r for r in retryable if r.get("kind") in only_set]
    if retryable:
        def retry(item):
            if time.time() - t0 > args.budget:
                return None
            prompt = os.environ.get("AGENTAMNESIA_PREFIX", "") + REWORD_PREFIX + item["q"]
            res = call(prompt)
            rep = res.get("reply") or res.get("error", "")
            # keep the original refusal for later inspection/regrade
            return dict(item, reply=rep, grade=grade(item, rep) if res.get("reply") else "error",
                        grader=GRADER_VERSION, retried=True, prev_reply=item["reply"])
        with ThreadPoolExecutor(1) as ex:
            new_rows = [r for r in ex.map(retry, retryable) if r]
        if new_rows:
            by_id = {r["id"]: r for r in new_rows}
            merged = [by_id.get(r["id"], r) for r in rows]
            _atomic_write_text(f, "".join(json.dumps(r) + "\n" for r in merged))
    srv.stop()
    rows = _load_rows(f)
    answered_ids = {r["id"] for r in rows if r["grade"] != "error"}
    print(f"{args.mode}: {len(answered_ids)}/30 answered" + (
        f" ({len(rows) - len(answered_ids)} error, re-run to ask them again)" if len(rows) > len(answered_ids) else ""))
    summarize(out)
    if not [q for q in questions() if q["id"] not in answered_ids]:
        # fully answered (no error rows left): the SDK home and its pointer are no longer needed.
        # An interrupted run keeps both so the next invocation can resume.
        # both modes share the home, so the thread ids in the saved setup states
        # die with it: drop both first - a kill anywhere in this sequence then
        # leaves at worst a home with no state, and setup simply reruns
        for m in ("session", "thread"):
            (out / f"recall-{m}.setup.json").unlink(missing_ok=True)
        home_file.unlink(missing_ok=True)
        if _is_harness_home(env["HOME"]):
            shutil.rmtree(env["HOME"], ignore_errors=True)


def _load_rows(p, warn=False):
    # one row per question id, last write wins (retries rewrite their row).
    # Every consumer of the jsonl shares this tolerant reader: a line cut short by a
    # crash or kill, or a row without id/grade, is skipped (its question is asked again
    # on resume) instead of killing the run.
    rows = {}
    skipped = 0
    if not Path(p).exists():
        return []
    for l in Path(p).read_text().splitlines():
        if not l.strip():
            continue
        try:
            r = json.loads(l)
            rid, _ = r["id"], r["grade"]
        except (ValueError, KeyError, TypeError):
            skipped += 1
            continue
        rows[rid] = r
    if skipped and warn:
        print("recall: warning: skipped {} unreadable line(s) in {}".format(skipped, Path(p).name), file=sys.stderr)
    return list(rows.values())


def summarize(out):
    lines = ["# Recall test (30 questions)", "", "| Mode | Correct | Confabulated | Missing | SDK guard refusal | Error |", "|---|---|---|---|---|---|"]
    kinds = {}
    for mode in ("session", "thread"):
        p = Path(out) / f"recall-{mode}.jsonl"
        if not p.exists():
            continue
        rows = _load_rows(p)
        vers = sorted({r.get("grader", "w1") for r in rows})
        if len(vers) > 1:
            lines.append(f"{mode}: WARNING - mixed grader versions in this table: {', '.join(vers)}")
        # grades are taken as recorded at run time: changing the grader must not
        # silently rewrite historical results
        c = {g: sum(1 for r in rows if r["grade"] == g) for g in ("correct", "confabulated", "missing", "guard_refusal", "error")}
        answered = len(rows) - c["error"]  # error rows were asked but not answered
        label = f"{answered} answered" + (f", {c['error']} error" if c["error"] else "")
        lines.append(f"| {mode} ({label}) | {c['correct']} | {c['confabulated']} | {c['missing']} | {c['guard_refusal']} | {c['error']} |")
        for k in ("present", "updated", "trap"):
            kr = [r for r in rows if r.get("kind") == k]
            ka = [r for r in kr if r["grade"] != "error"]  # error rows were asked but not answered
            tally = f"{sum(1 for r in ka if r['grade']=='correct')}/{len(ka)}"
            if len(ka) != len(kr):
                tally += f" (+{len(kr) - len(ka)} error)"
            kinds[(mode, k)] = tally
    for mode in ("session", "thread"):
        p = Path(out) / f"recall-{mode}.jsonl"
        if p.exists():
            rows = _load_rows(p)
            retried = sum(1 for r in rows if r.get("retried"))
            post = sum(1 for r in rows if r["grade"] == "guard_refusal")
            lines.append(f"")
            if retried:
                before = sum(1 for r in rows if r.get("retried") or r["grade"] == "guard_refusal")
                lines.append(f"{mode}: SDK guard refusal rate {before}/{len(rows)} before one reworded retry, {post}/{len(rows)} after.")
            else:
                lines.append(f"{mode}: SDK guard refusal rate {post}/{len(rows)} (no reworded retry recorded for these rows).")
            loose = sorted(r["id"] for r in rows if r["grade"] == "guard_refusal" and not r.get("retried"))
            if loose and retried:
                lines.append(f"{mode}: {len(loose)} guard refusal(s) were never retried ({', '.join(loose)}); "
                             "they are not recall results, so read the recall score with them left out.")
    lines += ["", "| Mode | present facts | corrected facts | traps (should abstain) |", "|---|---|---|---|"]
    for mode in ("session", "thread"):
        if (mode, "present") in kinds:
            lines.append(f"| {mode} | {kinds[(mode,'present')]} | {kinds[(mode,'updated')]} | {kinds[(mode,'trap')]} |")
    (Path(out) / "RECALL_REPORT.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
