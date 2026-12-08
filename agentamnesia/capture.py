"""Local OpenAI-compatible server that records every request the SDK sends to the model.

Two modes:
  stub     answers every call with a fixed reply (no model, no cost, fully deterministic)
  forward  relays the call to a real upstream endpoint and records it on the way
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: the Authorization header must only go to the configured upstream."""

    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _safe_path(path: str) -> str | None:
    """Return the path to append to the upstream, or None if it could change the target host."""
    if path.startswith("/v1"):
        path = path[3:]
    if not path.startswith("/") or path.startswith("//") or "@" in path or "://" in path or "\\" in path:
        return None
    return path


class CaptureServer:
    def __init__(self, mode: str = "stub", upstream: str | None = None, reply: str = "OK."):
        self.mode = mode
        self.upstream = (upstream or "").rstrip("/")
        if mode == "forward":
            host = urllib.parse.urlparse(self.upstream).hostname or ""
            if self.upstream.lower().startswith("http://") and host not in ("127.0.0.1", "localhost", "::1"):
                raise ValueError(f"refusing plain-http upstream {self.upstream!r}: "
                                 "API keys would be sent in cleartext")
        self.reply = reply
        self.requests: list[dict] = []
        self.total = 0  # every request ever received; clear() does not reset it
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def do_POST(self):
                n = int(self.headers.get("content-length", 0))
                raw = self.rfile.read(n) or b"{}"
                try:
                    body = json.loads(raw)
                except Exception:
                    body = {}
                with outer._lock:
                    outer.requests.append(body)
                    outer.total += 1
                if outer.mode == "forward":
                    path = _safe_path(self.path)
                    if path is None:
                        data, code = b'{"error": "capture server refused this request path"}', 400
                    else:
                        req = urllib.request.Request(
                            outer.upstream + path,
                            data=raw,
                            headers={
                                "content-type": "application/json",
                                "authorization": self.headers.get("authorization", ""),
                            },
                        )
                        try:
                            with _OPENER.open(req, timeout=120) as r:
                                data, code = r.read(), r.status
                        except urllib.error.HTTPError as e:
                            if 300 <= e.code < 400:
                                data, code = b'{"error": "upstream redirect refused"}', 502
                            else:
                                data, code = e.read(), e.code
                        except Exception as e:  # timeout, DNS, TLS, connection reset
                            msg = json.dumps({"error": f"upstream unreachable: {type(e).__name__}"})
                            data, code = msg.encode(), 502
                    self.send_response(code)
                else:
                    out = {
                        "id": "mk", "object": "chat.completion", "created": 0,
                        "model": body.get("model", "stub"),
                        "choices": [{"index": 0, "finish_reason": "stop",
                                     "message": {"role": "assistant", "content": outer.reply}}],
                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    }
                    data = json.dumps(out).encode()
                    self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()

    def clear(self):
        with self._lock:
            self.requests.clear()

    def count_mentions(self, needle: str) -> int:
        """Number of recorded model requests whose payload contains `needle`."""
        with self._lock:
            return sum(1 for r in self.requests if needle in json.dumps(r))
