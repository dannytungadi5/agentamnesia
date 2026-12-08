"""Watch mode: re-run the deterministic probes and log regressions over time.

Checks the installed OpenMinion version against PyPI, runs the stub probes
(no model calls, no cost) and compares each probe's status with the committed
baseline (out/audit.json), appends one row to REGRESSION_LOG.md, and exits
non-zero when something changed that a human should look at:

  exit 0: probes match the baseline, no newer SDK on PyPI
  exit 1: a probe CHANGED status vs the baseline (real regression or fix)
  exit 2: probes match, but PyPI has a newer openminion than the installed one

Known findings (e.g. P1/P2/P4/P5 FAIL) are in the baseline, so they do not
count as regressions. Re-run `agentamnesia audit` and commit out/audit.json
to bless a new baseline.
"""
from __future__ import annotations

import datetime
import importlib.metadata
import json
import sys
import urllib.request
from pathlib import Path

from . import probes, report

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


def _semver_key(v):
    parts = []
    for piece in (v or "").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def load_baseline(out_dir="out"):
    path = Path(out_dir) / "audit.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    rows = data["results"] if isinstance(data, dict) and "results" in data else data
    return {r["id"]: r["status"] for r in rows}


def run(out_dir="out", log_path="REGRESSION_LOG.md"):
    installed = installed_version()
    latest = latest_version()
    res = probes.run_all(mode="stub", base_url=None, model="stub-model", api_key="dummy")
    baseline = load_baseline(out_dir)
    changes = [r for r in res if baseline.get(r["id"]) not in (None, r["status"])]
    unknown = [r for r in res if r["id"] not in baseline]
    matches = len(res) - len(changes) - len(unknown)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")

    if changes:
        outcome = "CHANGED vs baseline: " + ", ".join(
            "{} {}->{}".format(r["id"], baseline[r["id"]], r["status"]) for r in changes)
    elif latest and installed and _semver_key(latest) > _semver_key(installed):
        outcome = "new SDK available"
    elif latest is None:
        outcome = "ok (pypi check failed)"
    else:
        outcome = "ok"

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
        dict(date=stamp, sdk_installed=installed, pypi_latest=latest, results=res), indent=2))

    print("sdk installed: {}".format(installed or "not installed"))
    print("pypi latest:   {}".format(latest or "unknown"))
    print("probes:        {}/{} match baseline".format(matches, len(res)))
    print("result:        {}".format(outcome))
    print("logged to {}".format(log_path))
    if changes:
        return 1
    if latest and installed and _semver_key(latest) > _semver_key(installed):
        return 2
    return 0
