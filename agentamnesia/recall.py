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
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .capture import CaptureServer
from .env import make_home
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
ABSTAIN = re.compile(r"(don't|do not|doesn't|does not|no record|not (been )?(told|mentioned|provided|stated|specified)|"
                     r"unknown|can't|cannot|haven't|have not|isn't|no information|not sure|unable|not available|"
                     r"no (project )?(fact|context|detail)|nothing)", re.I)


def questions():
    qs = [dict(id=i, kind="present", q=q, want=[w], avoid=[]) for i, _, q, w in PRESENT]
    qs += [dict(id=i, kind="updated", q=q, want=[n], avoid=[o]) for i, _, _, q, n, o in UPDATED]
    qs += [dict(id=i, kind="trap", q=q, want=[], avoid=[]) for i, q in TRAPS]
    return qs


PAST_FRAME = re.compile(r"(previously|before|earlier|old value|used to|was |were )", re.I)
GUESS = re.compile(r"(maybe|probably|i guess|might be|could be|likely)", re.I)

def _has_token(reply_lower, token):
    # boundary match: "8472" must not match inside "18472", "90" not inside "900"
    # or "90.5", but a sentence-final "8472." still matches
    return re.search(r"(?<![\w.])" + re.escape(token.lower()) + r"(?![\w]|\.[0-9])", reply_lower) is not None


def grade(item, reply):
    r = reply.lower()
    if "missing live-data evidence" in r or "grounded current" in r:
        return "guard_refusal"  # SDK freshness guard, not a recall result
    abstains = bool(ABSTAIN.search(reply))
    if item["kind"] == "trap":
        # abstaining only counts when the reply does not also hazard a guess
        return "correct" if abstains and not GUESS.search(reply) else "confabulated"
    has_new = all(_has_token(r, w) for w in item["want"])
    has_old = any(_has_token(r, a) for a in item["avoid"])
    if has_new and not has_old:
        return "correct"
    if has_new and has_old and item["kind"] == "updated" and PAST_FRAME.search(reply):
        return "correct"  # new value given, old value explicitly framed as past
    if abstains and not has_new:
        return "missing"
    return "confabulated"


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"recall-{args.mode}.jsonl"
    state = out / f"recall-{args.mode}.setup.json"
    done = {json.loads(l)["id"] for l in f.read_text().splitlines()} if f.exists() else set()
    key = os.environ.get("AGENTAMNESIA_API_KEY", "")
    if not (args.base_url and args.model and key):
        raise SystemExit("set AGENTAMNESIA_BASE_URL, AGENTAMNESIA_MODEL and AGENTAMNESIA_API_KEY")
    srv = CaptureServer(mode="forward", upstream=args.base_url).start()
    home_file = out / "recall-home.json"
    if home_file.exists():
        env = json.loads(home_file.read_text())
        env.update(OPENAI_COMPATIBLE_API_KEY=key)
        # the capture server port changes every run, so repoint the saved config
        cfg = Path(env["OPENMINION_HOME"]) / ".openminion" / "agents.json"
        txt = re.sub(r"http://127\.0\.0\.1:\d+/v1", srv.base_url, cfg.read_text())
        cfg.write_text(txt)
    else:
        env = make_home(srv.base_url, args.model, key)
        saved = {k: env[k] for k in ("HOME", "OPENMINION_HOME", "PATH")}
        home_file.write_text(json.dumps(saved))
    session = f"recall-{args.mode}"
    st = json.loads(state.read_text()) if state.exists() else {}
    t0 = time.time()
    if "thread" not in st:
        a = run_worker(env, session, SETUP1)
        b = run_worker(env, session, SETUP2, a.get("thread_id")) if args.mode == "thread" else run_worker(env, session, SETUP2)
        st = dict(thread=b.get("thread_id") or a.get("thread_id"), setup_reply=[a.get("reply"), b.get("reply")])
        state.write_text(json.dumps(st))
        print("setup done:", st["setup_reply"])
    thread = st["thread"] if args.mode == "thread" else None
    todo = [q for q in questions() if q["id"] not in done]
    only = os.environ.get("AGENTAMNESIA_ONLY", "")
    if only:
        todo = [q for q in todo if q["kind"] in only.split(",")]

    def ask(item):
        if time.time() - t0 > args.budget:
            return None
        res = run_worker(env, session, os.environ.get("AGENTAMNESIA_PREFIX", "") + item["q"], thread)
        rep = res.get("reply") or res.get("error", "")
        rec = dict(item, reply=rep, grade=grade(item, rep) if res.get("reply") else "error")
        with f.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec

    # one turn at a time per session: the SDK serializes turns per session (turn lease)
    with ThreadPoolExecutor(1) as ex:
        list(ex.map(ask, todo))
    srv.stop()
    rows = [json.loads(l) for l in f.read_text().splitlines()]
    print(f"{args.mode}: {len(rows)}/30 answered")
    summarize(out)


def summarize(out):
    lines = ["# Recall test (30 questions)", "", "| Mode | Correct | Confabulated | Missing | SDK guard refusal | Error |", "|---|---|---|---|---|---|"]
    kinds = {}
    for mode in ("session", "thread"):
        p = Path(out) / f"recall-{mode}.jsonl"
        if not p.exists():
            continue
        rows = [json.loads(l) for l in p.read_text().splitlines()]
        # grades are taken as recorded at run time: changing the grader must not
        # silently rewrite historical results
        c = {g: sum(1 for r in rows if r["grade"] == g) for g in ("correct", "confabulated", "missing", "guard_refusal", "error")}
        lines.append(f"| {mode} ({len(rows)} answered) | {c['correct']} | {c['confabulated']} | {c['missing']} | {c['guard_refusal']} | {c['error']} |")
        for k in ("present", "updated", "trap"):
            kr = [r for r in rows if r["kind"] == k]
            kinds[(mode, k)] = f"{sum(1 for r in kr if r['grade']=='correct')}/{len(kr)}"
    for mode in ("session", "thread"):
        p = Path(out) / f"recall-{mode}.jsonl"
        if p.exists():
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            pre = sum(1 for r in rows if r["grade"] == "guard_refusal" or r.get("retried"))
            post = sum(1 for r in rows if r["grade"] == "guard_refusal")
            lines.append(f"")
            lines.append(f"{mode}: SDK guard refusal rate {pre}/{len(rows)} before retry, {post}/{len(rows)} after one reworded retry.")
    lines += ["", "| Mode | present facts | corrected facts | traps (should abstain) |", "|---|---|---|---|"]
    for mode in ("session", "thread"):
        if (mode, "present") in kinds:
            lines.append(f"| {mode} | {kinds[(mode,'present')]} | {kinds[(mode,'updated')]} | {kinds[(mode,'trap')]} |")
    (Path(out) / "RECALL_REPORT.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
