"""agentamnesia audit | recall"""
from __future__ import annotations

import argparse
import os
import sys

from . import expected, probes, report
from .exitcodes import EXIT_DEVIATION, EXIT_PREFLIGHT, EXIT_PROBE_ERROR, EXIT_USAGE


def main(argv=None):
    ap = argparse.ArgumentParser(prog="agentamnesia", description="Measure OpenMinion session and memory reliability.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit", help="run the deterministic probes and write a report")
    a.add_argument("--live", action="store_true", help="forward calls to a real endpoint (uses AGENTAMNESIA_API_KEY)")
    a.add_argument("--base-url", default=os.environ.get("AGENTAMNESIA_BASE_URL"))
    a.add_argument("--model", default=os.environ.get("AGENTAMNESIA_MODEL", "stub-model"))
    a.add_argument("--out", default="out")
    r = sub.add_parser("recall", help="scored 30-question recall test against a real model")
    r.add_argument("--base-url", default=os.environ.get("AGENTAMNESIA_BASE_URL"))
    r.add_argument("--model", default=os.environ.get("AGENTAMNESIA_MODEL"))
    r.add_argument("--mode", choices=["session", "thread"], default=None,
                   help="required for a live run; --regrade re-grades every mode found in --out and ignores it")
    r.add_argument("--out", default="out")
    r.add_argument("--budget", type=int, default=90, help="seconds of work per invocation (resumable)")
    r.add_argument("--regrade", action="store_true",
                   help="offline only: re-grade recorded replies with the current grader, "
                        "keeps the old report as RECALL_REPORT.pre-regrade.md")
    w = sub.add_parser("watch", help="re-run the stub probes, log to REGRESSION_LOG.md, "
                                     "flag new SDK versions (exit 2), probe changes (exit 1) "
                                     "and a missing baseline (exit 3)")
    w.add_argument("--simulate-change", metavar="PROBE_ID", default=None,
                   help="CI self-test: pretend this probe changed status (nothing is logged)")
    w.add_argument("--out", default="out")
    w.add_argument("--log", default="REGRESSION_LOG.md")
    args = ap.parse_args(argv)

    if args.cmd == "audit":
        key = os.environ.get("AGENTAMNESIA_API_KEY", "dummy")
        if args.live and not args.base_url:
            print("--live needs --base-url or AGENTAMNESIA_BASE_URL", file=sys.stderr)
            sys.exit(EXIT_USAGE)
        mode = "forward" if args.live else "stub"
        try:
            res = probes.run_all(mode=mode, base_url=args.base_url, model=args.model, api_key=key)
        except probes.PreflightFailed as e:
            print("audit: " + str(e), file=sys.stderr)
            sys.exit(EXIT_PREFLIGHT)
        print(report.save(res, mode, args.model if args.live else "stub (no model)", args.out))
        errors = [r["id"] for r in res if r["status"] == "ERROR"]
        if errors:
            print("audit: probe error(s): " + ", ".join(errors), file=sys.stderr)
            sys.exit(EXIT_PROBE_ERROR)
        if not args.live:
            bad = expected.deviations(res)
            if bad:
                print("audit: probe status differs from the expected table: " + ", ".join(
                    "{} expected {} got {}".format(*b) for b in bad), file=sys.stderr)
                sys.exit(EXIT_DEVIATION)
    else:
        if args.cmd == "watch":
            from . import watch
            sys.exit(watch.run_safe(out_dir=args.out, log_path=args.log, simulate=args.simulate_change))
        from . import recall
        if getattr(args, "regrade", False):
            recall.regrade(args.out)
        else:
            if not args.mode:
                print("recall: --mode session|thread is required unless --regrade is given", file=sys.stderr)
                sys.exit(EXIT_USAGE)
            recall.run(args)


if __name__ == "__main__":
    main()
