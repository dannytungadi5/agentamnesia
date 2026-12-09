"""Local OpenAI-compatible server that records every request the SDK sends to the model.

Two modes:
  stub     answers every call with a fixed reply (no model, no cost, fully deterministic)
  forward  relays the call to a real upstream endpoint and records it on the way
"""
from __future__ import annotations

import ipaddress
import json
import socket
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


MAX_REQUEST_BYTES = 8 * 1024 * 1024    # bigger request bodies get 413
MAX_RESPONSE_BYTES = 16 * 1024 * 1024  # bigger upstream replies get 502
READ_TIMEOUT = 30                      # seconds a client may stall mid-body before its connection is dropped
_LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _safe_path(path: str) -> str | None:
    """Return the path to append to the upstream, or None if it could change the target host or climb out of it."""
    if path.startswith("/v1"):
        path = path[3:]
    p, _, _query = path.partition("?")  # "@" and dot segments only matter in the path, not the query
    if not p.startswith("/") or p.startswith("//") or "@" in p or "://" in p or "\\" in p:
        return None
    # percent-decode (repeatedly, so %252e is caught too) before looking at the segments
    dec = p
    for _ in range(3):
        nxt = urllib.parse.unquote(dec)
        if nxt == dec:
            break
        dec = nxt
    # ";" can split path parameters on some servers, and a replacement char means the
    # percent-encoding was not valid UTF-8 (overlong encodings such as %c0%ae)
    if "\\" in dec or "@" in dec or "\x00" in dec or ";" in dec or "\ufffd" in dec:
        return None
    if any(seg in (".", "..") for seg in dec.split("/")):
        return None
    return path


def _check_upstream(upstream: str) -> None:
    """Refuse upstreams that would leak API keys or reach link-local services.

    Residual risk, accepted and documented: the link-local check only fires for a
    literal IP host. A hostname that resolves to 169.254.0.0/16, or a DNS answer
    that changes between this check and the connect, is not resolved here. Other
    special ranges (RFC1918, 100.64.0.0/10) are allowed over https: the upstream
    is the operator's own setting and the capture server only listens on 127.0.0.1.
    """
    u = urllib.parse.urlparse(upstream)
    host = u.hostname or ""
    if u.username or u.password:
        raise ValueError(f"refusing upstream with userinfo {upstream!r}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and ip.is_link_local:
        raise ValueError(f"refusing link-local upstream {upstream!r}")
    if u.scheme == "https" and host:
        return
    if u.scheme == "http" and host in _LOOPBACK:
        return
    if u.scheme == "http":
        raise ValueError(f"refusing plain-http upstream {upstream!r}: API keys would be sent in cleartext")
    raise ValueError(f"refusing upstream {upstream!r}: only https (or http on loopback) is allowed")


class CaptureServer:
    def __init__(self, mode: str = "stub", upstream: str | None = None, reply: str = "OK."):
        self.mode = mode
        self.upstream = (upstream or "").rstrip("/")
        if mode == "forward":
            _check_upstream(self.upstream)
        self.reply = reply
        self.requests: list[dict] = []
        self.total = 0  # recorded requests (refused ones are not counted); clear() does not reset it
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(READ_TIMEOUT)  # a stalled body read must not park the thread

            def _reply(self, code, data):
                self.send_response(code)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                te = self.headers.get("transfer-encoding", "")
                if te and te.lower() != "identity":
                    return self._reply(411, b'{"error": "chunked transfer-encoding not supported, send a content-length"}')
                try:
                    n = int(self.headers["content-length"])
                    if n < 0:
                        raise ValueError
                except (TypeError, ValueError):  # missing, negative or non-numeric
                    return self._reply(400, b'{"error": "bad content-length"}')
                if n > MAX_REQUEST_BYTES:
                    return self._reply(413, b'{"error": "request body too large"}')
                try:
                    raw = self.rfile.read(n) or b"{}"
                except (socket.timeout, OSError):  # client stalled or went away mid-body
                    self.close_connection = True
                    return
                try:
                    body = json.loads(raw)
                except Exception:
                    # keep the raw bytes visible to count_mentions instead of
                    # recording an empty dict for a body that did go upstream
                    body = {"_unparsed_body": raw[:500].decode("utf-8", "replace")}
                if outer.mode == "forward":
                    path = _safe_path(self.path)
                    if path is None:  # refuse before recording anything
                        return self._reply(400, b'{"error": "capture server refused this request path"}')
                    with outer._lock:
                        outer.requests.append(body)
                        outer.total += 1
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
                            data, code = r.read(MAX_RESPONSE_BYTES + 1), r.status
                            if len(data) > MAX_RESPONSE_BYTES:
                                data, code = b'{"error": "upstream response too large"}', 502
                    except urllib.error.HTTPError as e:
                        if 300 <= e.code < 400:
                            data, code = b'{"error": "upstream redirect refused"}', 502
                        else:
                            data, code = e.read(MAX_RESPONSE_BYTES + 1), e.code
                            if len(data) > MAX_RESPONSE_BYTES:
                                data, code = b'{"error": "upstream response too large"}', 502
                    except Exception as e:  # timeout, DNS, TLS, connection reset
                        msg = json.dumps({"error": f"upstream unreachable: {type(e).__name__}"})
                        data, code = msg.encode(), 502
                    self.send_response(code)
                else:
                    with outer._lock:
                        outer.requests.append(body)
                        outer.total += 1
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
