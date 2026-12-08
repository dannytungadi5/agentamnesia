"""Expected stub-probe outcomes for the pinned OpenMinion (0.1.25).

FAIL here means a known upstream finding the audit is built to show (P1/P2/P4/P5).
Anything that differs from this table, in either direction (a new FAIL or a
fixed finding), is something a human should look at, so `audit` and `watch`
exit non-zero on it. Update this table and out/audit.json together when a new
SDK release changes a probe on purpose.
"""
from __future__ import annotations

EXPECTED = {
    "P1": "FAIL", "P2": "FAIL", "P3": "PASS", "P4": "FAIL", "P5": "FAIL",
    "P6": "PASS", "P7": "PASS", "P8a": "PASS", "P8b": "PASS", "P9": "PASS",
    "P10": "INFO",
}


def deviations(results):
    """(id, expected, got) for every probe whose status differs from EXPECTED.

    A probe missing from EXPECTED is reported as unexpected too, so a new probe
    cannot ship without an expectation.
    """
    out = []
    for r in results:
        want = EXPECTED.get(r["id"])
        if want != r["status"]:
            out.append((r["id"], want or "(no expectation)", r["status"]))
    return out
