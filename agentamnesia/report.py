from __future__ import annotations

import datetime
import json
from importlib import metadata


def to_markdown(results, meta):
    n = len(results)
    c = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "INFO", "ERROR")}
    scored = c["PASS"] + c["FAIL"]
    lines = [
        "# AgentAmnesia audit report", "",
        f"- OpenMinion version: {meta['openminion']}",
        f"- Environment: Python {meta['environment']['python']}, httpx {meta['environment']['httpx']}, "
        f"proxy variables set: {'yes' if meta['environment']['proxy_vars_set'] else 'no'}",
        f"- Run: {meta['when']}  |  mode: {meta['mode']}  |  model: {meta['model']}",
        f"- Result: **{c['PASS']} of {scored} checks pass**, {c['FAIL']} fail, {c['INFO']} info"
        + (f", {c['ERROR']} error" if c["ERROR"] else ""), "",
        "| ID | Check | Status | Upstream refs |", "|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['id']} | {r['title']} | {r['status']} | {', '.join(r['refs']) or '-'} |")
    lines += ["", "## Evidence", ""]
    for r in results:
        lines += [f"### {r['id']} {r['title']}  [{r['status']}]", "",
                  f"- Expectation: {r['claim']}", f"- Observed: {r['observed']}", ""]
    return "\n".join(lines)


def build(results, mode, model):
    from .env import environment_info
    meta = dict(openminion=metadata.version("openminion"), mode=mode, model=model,
                environment=environment_info(),
                when=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    return meta, to_markdown(results, meta)


def save(results, mode, model, outdir):
    from pathlib import Path
    meta, md = build(results, mode, model)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    (Path(outdir) / "audit.json").write_text(json.dumps(dict(meta=meta, results=results), indent=2))
    (Path(outdir) / "AUDIT_REPORT.md").write_text(md)
    return md
