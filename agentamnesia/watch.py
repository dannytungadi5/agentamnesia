"""Watch mode: re-run the deterministic probes and log regressions over time.

Checks the installed OpenMinion version against PyPI, runs the stub probes
(no model calls, no cost) and compares each probe's status with the committed
baseline (out/audit.json), appends one row to REGRESSION_LOG.md, and exits
non-zero when something changed that a human should look at:

  exit 0: probes match the baseline and the expected table, no newer SDK on PyPI
  exit 1: a probe CHANGED status vs the baseline or the expected table
          (real regression or fix), or a probe errored
  exit 2: probes match, but PyPI has a newer openminion than the installed one
  exit 3: there is no usable baseline (out/audit.json missing or empty)
  exit 4: preflight failed, the environment cannot run the probes (none ran)
  exit 5: watch could not complete (unexpected error)
  exit 6: bad usage: --simulate-change names an unknown probe id, or a known id
          that produced no result row (nothing to flip)

When both a probe change and a newer SDK apply, exit 1 wins: a status change is
reported first, the SDK version is still printed and logged.

Known findings (e.g. P1/P2/P4/P5 FAIL) are in the baseline, so they do not
count as regressions. Re-run `agentamnesia audit` and commit out/audit.json
to bless a new baseline.
"""
from __future__ import annotations

import datetime
import importlib.metadata
import json
import re
import sys
import urllib.request
from pathlib import Path

from . import expected, probes, report
from .exitcodes import (EXIT_DEVIATION, EXIT_NEW_SDK, EXIT_NO_BASELINE, EXIT_OK,
                        EXIT_PREFLIGHT, EXIT_PROBE_ERROR, EXIT_USAGE)

PYPI_URL = "https://pypi.org/pypi/openminion/json"
PACKAGE = "openminion"

LOG_HEADER = (
    "# Regression log\n\n"
    "One row per `agentamnesia watch` run. Probes are deterministic and run in stub mode\n"
    "(no model calls). `pypi` is the newest openminion on PyPI at check time.\n\n"
    "| date (UTC) | sdk installed | pypi latest | probes | result |\n"
    "|---|---|---|---|---|\n"
)


def latest_version(timeout=10):
    try:
        with urllib.request.urlopen(PYPI_URL, timeout=timeout) as r:
            return json.load(r)["info"]["version"]
    except Exception:
        return None


def installed_version():
    try:
        return importlib.metadata.version(PACKAGE)
    except importlib.metadata.PackageNotFoundError:
        return None


_semver_warned = set()


def _semver_key(v):
    """Sort key for versions like 0.1.25 or 0.1.26rc1: a pre-release sorts below its release."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$", (v or "").strip())
    if not m:
        # anything outside X.Y.Z[a|b|rcN] (e.g. 0.1.26.post1) sorts below every
        # release, so it could never trigger exit 2; say so once per value instead
        # of failing silent (the key is computed in both the outcome and exit paths)
        if v not in _semver_warned:
            _semver_warned.add(v)
            print("watch: warning: cannot parse version {!r} as X.Y.Z[a|b|rcN]; "
                  "treating it as older than any release".format(v), file=sys.stderr)
        return (-1, -1, -1, -1, -1)
    major, minor, patch = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if m.group(4) is None:
        return (major, minor, patch, 1, 0)
    order = {"a": 0, "b": 1, "rc": 2}
    return (major, minor, patch, 0, order[m.group(4)] * 1000 + int(m.group(5)))


def load_baseline(out_dir="out"):
    """Probe id -> status from out/audit.json; {} when missing, unreadable or malformed."""
    path = Path(out_dir) / "audit.json"
    try:
        data = json.loads(path.read_text())
        rows = data["results"] if isinstance(data, dict) and "results" in data else data
        return {r["id"]: r["status"] for r in rows}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _natural_key(s):
    """Natural sort key so probe ids order P1, P2, ..., P10 instead of P1, P10, P2."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def run(out_dir="out", log_path="REGRESSION_LOG.md", simulate=None):
    # a usage error fails fast: validate the simulate id before any probe runs
    if simulate and simulate not in expected.EXPECTED:
        print("--simulate-change: unknown probe id {} (known: {})".format(
            simulate, ", ".join(sorted(expected.EXPECTED, key=_natural_key))), file=sys.stderr)
        return EXIT_USAGE
    installed = installed_version()
    if installed is None:
        print("openminion is not installed in this environment: nothing to probe "
              "(pip install --require-hashes -r requirements.txt)", file=sys.stderr)
        return EXIT_PREFLIGHT
    latest = latest_version()
    try:
        res = probes.run_all(mode="stub", base_url=None, model="stub-model", api_key="dummy")
    except probes.PreflightFailed as e:
        print("watch: " + str(e), file=sys.stderr)
        return EXIT_PREFLIGHT
    baseline = load_baseline(out_dir)
    if simulate:
        flipped = False
        for r in res:
            if r["id"] == simulate:
                r["status"] = "PASS" if r["status"] != "PASS" else "FAIL"
                flipped = True
        if not flipped:
            # the id validated against EXPECTED, but no result row carries it:
            # a silent no-op flip would report an all-match as if nothing happened
            print("--simulate-change: probe id {} is known but produced no result row; nothing to flip".format(
                simulate), file=sys.stderr)
            return EXIT_USAGE
    changes = {r["id"]: r for r in res if baseline.get(r["id"]) not in (None, r["status"])}
    for pid, _want, _got in expected.deviations(res):
        changes.setdefault(pid, next(r for r in res if r["id"] == pid))
    changes = [r for r in res if r["id"] in changes]
    unknown = [r for r in res if r["id"] not in baseline]
    changed_ids = {r["id"] for r in changes}
    # count directly: a probe missing from the baseline can also deviate from the
    # expected table, so subtracting both lists would count it twice
    matches = sum(1 for r in res if r["id"] in baseline and r["id"] not in changed_ids)
    if unknown:
        # a probe missing from the baseline is never a match; name it instead
        print("watch: warning: {} probe(s) not in the baseline ({}); they are reported as changes and excluded from the match count".format(
            len(unknown), ", ".join(sorted((r["id"] for r in unknown), key=_natural_key))), file=sys.stderr)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")

    exp = {pid: (w, g) for pid, w, g in expected.deviations(res)}
    if not baseline:
        outcome = "NO BASELINE: {} missing, empty or unreadable, cannot tell a regression from a change".format(
            Path(out_dir) / "audit.json")
    elif changes:
        outcome = "CHANGED vs baseline: " + ", ".join(
            "{} {}->{}".format(r["id"], baseline.get(r["id"]) or exp.get(r["id"], ("?", "?"))[0], r["status"])
            for r in changes)
    elif latest and installed and _semver_key(latest) > _semver_key(installed):
        outcome = "new SDK available"
    elif latest is None:
        outcome = "ok (pypi check failed)"
    else:
        outcome = "ok"
    if simulate:
        outcome += " (simulated)"

    if not simulate:
        log = Path(log_path)
        if not log.exists() or LOG_HEADER not in log.read_text():
            log.write_text(LOG_HEADER + ("" if not log.exists() else "\n" + log.read_text()))
        with log.open("a") as f:
            f.write("| {} | {} | {} | {}/{} match baseline | {} |\n".format(
                stamp, installed or "not installed", latest or "unknown", matches, len(res), outcome))

        # keep a full machine-readable copy of this run's probe results
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "watch-last.json").write_text(json.dumps(
            dict(date=stamp, sdk_installed=installed, pypi_latest=latest,
                 # status only: probe evidence and observed text can hold local paths
                 results=[dict(id=r["id"], status=r["status"]) for r in res]), indent=2))

    print("sdk installed: {}".format(installed or "not installed"))
    print("pypi latest:   {}".format(latest or "unknown"))
    print("probes:        {}/{} match baseline".format(matches, len(res)))
    print("result:        {}".format(outcome))
    if not simulate:
        print("logged to {}".format(log_path))
    return exit_code(baseline, changes, installed, latest)


def run_safe(**kw):
    """run() that turns an unexpected exception into exit 5 instead of a bare traceback exit 1."""
    try:
        return run(**kw)
    except Exception as e:
        print("watch: could not complete: {}: {}".format(type(e).__name__, e), file=sys.stderr)
        return EXIT_PROBE_ERROR


def exit_code(baseline, changes, installed, latest):
    if not baseline:
        return EXIT_NO_BASELINE
    if changes:
        return EXIT_DEVIATION
    if latest and installed and _semver_key(latest) > _semver_key(installed):
        return EXIT_NEW_SDK
    return EXIT_OK
