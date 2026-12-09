"""Create an isolated OpenMinion home pointed at a given endpoint."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BIN = Path(sys.executable).parent

# the worker subprocess gets only these variables from the parent environment,
# so unrelated secrets in the caller's env never leak into it
ENV_ALLOWLIST = {
    "PATH", "HOME", "USER", "LOGNAME", "TMPDIR", "TEMP", "TMP", "TZ",
    "LANG", "LC_ALL", "LC_CTYPE",
    "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
}

# The worker only ever talks to the capture server on this machine, so it must
# not go through a proxy. (The capture server itself runs in the parent process
# and keeps the caller's own proxy settings for its upstream in live mode.)
# NO_PROXY is set without brackets: httpx 0.29 raises InvalidURL ("Invalid port")
# on a "[::1]" entry and every SDK model call in the worker then fails.
PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
              "http_proxy", "https_proxy", "all_proxy", "no_proxy")
LOCAL_NO_PROXY = "127.0.0.1,localhost,::1"


def worker_env() -> dict:
    """Allowlisted copy of os.environ for subprocesses that talk to the local stub."""
    env = {k: v for k, v in os.environ.items() if k in ENV_ALLOWLIST}
    for k in PROXY_VARS:
        env.pop(k, None)
    env["NO_PROXY"] = env["no_proxy"] = LOCAL_NO_PROXY
    return env


def environment_info() -> dict:
    """Facts about this machine that can change probe results. Never values of proxy vars."""
    import platform
    from importlib import metadata

    def ver(name):
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    return dict(
        python=platform.python_version(), platform=platform.system(),
        httpx=ver("httpx"), openminion=ver("openminion"),
        proxy_vars_set=sorted(k for k in PROXY_VARS if k in os.environ and k.lower() != "no_proxy"),
        no_proxy_set="NO_PROXY" in os.environ or "no_proxy" in os.environ,
        no_proxy_has_bracketed_ipv6=any("[" in os.environ.get(k, "") for k in ("NO_PROXY", "no_proxy")),
    )


def make_home(base_url: str, model: str, api_key: str = "dummy") -> dict:
    """Return an env dict for a fresh, isolated OpenMinion home using an OpenAI-compatible endpoint."""
    home = Path(tempfile.mkdtemp(prefix="mk-home-"))
    env = worker_env()
    env.update({
        "HOME": str(home),
        "OPENMINION_HOME": str(home / "om"),
        "OPENAI_COMPATIBLE_API_KEY": api_key,
        "PATH": f"{BIN}:{env.get('PATH', '')}",
    })
    (home / "om").mkdir()
    try:
        r = subprocess.run(
            [str(BIN / "openminion"), "setup", "--no-chat", "--provider", "custom-openai-compatible",
             "--base-url", base_url, "--model", model, "--api-format", "openai-compatible"],
            env=env, capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        # a timed-out setup must not leak the fresh home (it bypasses the audit sweep)
        shutil.rmtree(home, ignore_errors=True)
        raise RuntimeError("openminion setup timed out after 60s")
    except OSError as e:
        # openminion missing or not executable (FileNotFoundError, PermissionError):
        # the fresh home must not leak either
        shutil.rmtree(home, ignore_errors=True)
        raise RuntimeError("openminion setup could not start: {}: {}".format(type(e).__name__, e))
    if r.returncode != 0:
        shutil.rmtree(home, ignore_errors=True)
        raise RuntimeError("openminion setup failed: " + r.stdout[-300:] + r.stderr[-300:])
    return env


def home_dir(env: dict) -> Path:
    return Path(env["OPENMINION_HOME"]) / ".openminion"
