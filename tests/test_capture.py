"""Forward-mode behaviour of the capture server: redirects, hostile paths, upstream errors."""
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from agentamnesia.capture import CaptureServer, _safe_path


class _Upstream:
    """Tiny local upstream. `behavior` is 'ok', 'redirect' or 'error503'."""

    def __init__(self, behavior="ok", redirect_to=None):
        self.seen = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("content-length", 0))
                self.rfile.read(n)
                outer.seen.append({"path": self.path, "auth": self.headers.get("authorization")})
                if behavior == "redirect":
                    self.send_response(302)
                    self.send_header("location", redirect_to)
                    self.send_header("content-length", "0")
                    self.end_headers()
                    return
                code = 503 if behavior == "error503" else 200
                data = b'{"ok": true}'
                self.send_response(code)
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def _post(cap, path="/v1/chat/completions"):
    req = urllib.request.Request(
        cap.base_url.rsplit("/v1", 1)[0] + path,
        data=json.dumps({"model": "m"}).encode(),
        headers={"authorization": "Bearer SECRET", "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture
def servers():
    made = []
    yield made
    for s in made:
        s.stop()


def test_forward_sends_authorization_to_configured_upstream(servers):
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, _ = _post(cap)
    assert code == 200
    assert up.seen == [{"path": "/chat/completions", "auth": "Bearer SECRET"}]


def test_forward_does_not_follow_redirect_or_leak_authorization(servers):
    target = _Upstream(); servers.append(target)
    up = _Upstream("redirect", target.url + "/elsewhere"); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, _ = _post(cap)
    assert code == 502
    assert target.seen == []  # the redirect target never received the request or the key


def test_forward_upstream_error_status_is_relayed(servers):
    up = _Upstream("error503"); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, _ = _post(cap)
    assert code == 503


def test_forward_unreachable_upstream_returns_502(servers):
    dead = _Upstream(); dead.stop()  # port is now closed
    cap = CaptureServer("forward", dead.url).start(); servers.append(cap)
    code, body = _post(cap)
    assert code == 502
    assert b"unreachable" in body


@pytest.mark.parametrize("path", ["/v1@evil.example/x", "/v1//evil.example/x", "/v1/http://evil.example"])
def test_hostile_paths_are_refused(servers, path):
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, _ = _post(cap, path)
    assert code == 400
    assert up.seen == []


def test_safe_path_accepts_normal_paths():
    assert _safe_path("/v1/chat/completions") == "/chat/completions"
    assert _safe_path("/v1/models") == "/models"


def test_plain_http_remote_upstream_still_refused():
    with pytest.raises(ValueError):
        CaptureServer("forward", "http://example.com/v1")
