"""Create an isolated OpenMinion home pointed at a given endpoint."""
from __future__ import annotations

import os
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
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
    "http_proxy", "https_proxy", "no_proxy",
}


def make_home(base_url: str, model: str, api_key: str = "dummy") -> dict:
    """Return an env dict for a fresh, isolated OpenMinion home using an OpenAI-compatible endpoint."""
    home = Path(tempfile.mkdtemp(prefix="mk-home-"))
    env = {k: v for k, v in os.environ.items() if k in ENV_ALLOWLIST}
    env.update({
        "HOME": str(home),
        "OPENMINION_HOME": str(home / "om"),
        "OPENAI_COMPATIBLE_API_KEY": api_key,
        "PATH": f"{BIN}:{env.get('PATH', '')}",
    })
    (home / "om").mkdir()
    r = subprocess.run(
        [str(BIN / "openminion"), "setup", "--no-chat", "--provider", "custom-openai-compatible",
         "--base-url", base_url, "--model", model, "--api-format", "openai-compatible"],
        env=env, capture_output=True, text=True, timeout=60,
    )
    if r.returncode != 0:
        raise RuntimeError("openminion setup failed: " + r.stdout[-300:] + r.stderr[-300:])
    return env


def home_dir(env: dict) -> Path:
    return Path(env["OPENMINION_HOME"]) / ".openminion"
