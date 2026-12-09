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


@pytest.mark.parametrize("path", [
    "/v1/../admin", "/v1/a/../../b", "/v1/./x", "/v1/%2e%2e/admin", "/v1/%2E%2E/admin",
    "/v1/.%2e/x", "/v1/%252e%252e/x", "/v1/a/%2e/b", "/v1/x%00y", "/v1/%5cevil",
])
def test_dot_segments_are_refused(path):
    assert _safe_path(path) is None


def test_dot_segments_refused_end_to_end(servers):
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    for p in ("/v1/../x", "/v1/%2e%2e/x", "/v1/%2E%2E/x"):
        assert _post(cap, p)[0] == 400
    assert up.seen == []


def test_at_sign_is_only_checked_in_the_path_not_the_query():
    assert _safe_path("/v1/chat/completions?user=a@b.example") == "/chat/completions?user=a@b.example"
    assert _safe_path("/v1/a@b") is None
    assert _safe_path("/v1/x?next=/../y") == "/x?next=/../y"  # dots in a query are not path segments


@pytest.mark.parametrize("url", ["ftp://example.com/v1", "file:///etc/passwd", "gopher://example.com", "example.com/v1", "https://"])
def test_non_http_upstreams_refused(url):
    with pytest.raises(ValueError):
        CaptureServer("forward", url)


def test_https_and_loopback_http_upstreams_accepted():
    CaptureServer("forward", "https://api.example.com/v1")
    CaptureServer("forward", "http://127.0.0.1:9/v1")
    CaptureServer("forward", "http://localhost:9/v1")


def _raw_post(cap, content_length, body=b"{}"):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", cap.port, timeout=10)
    c.putrequest("POST", "/v1/chat/completions")
    c.putheader("content-length", content_length)
    c.endheaders()
    if body:
        try:
            c.send(body)
        except OSError:
            pass
    r = c.getresponse()
    out = r.status
    c.close()
    return out


def test_bad_content_length_is_400(servers):
    cap = CaptureServer("stub").start(); servers.append(cap)
    assert _raw_post(cap, "abc", b"") == 400
    assert _raw_post(cap, "-5", b"") == 400


def test_oversized_request_body_is_413(servers, monkeypatch):
    from agentamnesia import capture
    monkeypatch.setattr(capture, "MAX_REQUEST_BYTES", 10)
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    assert _raw_post(cap, "11", b"") == 413
    assert up.seen == []
    assert cap.total == 0


def test_oversized_upstream_response_is_502(servers, monkeypatch):
    from agentamnesia import capture
    monkeypatch.setattr(capture, "MAX_RESPONSE_BYTES", 5)  # upstream replies with 12 bytes
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, body = _post(cap)
    assert code == 502 and b"too large" in body


def test_semicolon_and_bad_percent_encoding_refused():
    assert _safe_path("/v1/x;y") is None
    assert _safe_path("/v1/..;/x") is None
    assert _safe_path("/v1/%c0%ae/x") is None  # overlong encoding is not valid UTF-8


def test_refused_path_is_not_recorded(servers):
    up = _Upstream(); servers.append(up)
    cap = CaptureServer("forward", up.url).start(); servers.append(cap)
    code, _ = _post(cap, "/v1/../x")
    assert code == 400
    assert up.seen == []
    assert cap.requests == []
    assert cap.total == 0


def test_userinfo_and_link_local_upstreams_refused():
    import pytest as _pytest
    for url in ("https://user:pw@api.example.com/v1", "https://user@api.example.com/v1",
                "https://169.254.169.254/latest/meta-data", "https://[fe80::1]/v1"):
        with _pytest.raises(ValueError):
            CaptureServer("forward", url)
    CaptureServer("forward", "https://api.example.com/v1")  # still fine


def _raw_request(cap, headers):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", cap.port, timeout=10)
    c.putrequest("POST", "/v1/chat/completions")
    for k, v in headers:
        c.putheader(k, v)
    c.endheaders()
    return c


def test_chunked_transfer_gets_411(servers):
    cap = CaptureServer("stub").start(); servers.append(cap)
    c = _raw_request(cap, [("transfer-encoding", "chunked")])
    assert c.getresponse().status == 411
    c.close()
    assert cap.total == 0


def test_missing_content_length_is_400(servers):
    cap = CaptureServer("stub").start(); servers.append(cap)
    c = _raw_request(cap, [])
    assert c.getresponse().status == 400
    c.close()
    assert cap.total == 0


def test_stalled_body_read_is_dropped(servers, monkeypatch):
    import http.client
    from agentamnesia import capture
    monkeypatch.setattr(capture, "READ_TIMEOUT", 0.5)
    cap = CaptureServer("stub").start(); servers.append(cap)
    c = _raw_request(cap, [("content-length", "10")])  # promises a body, never sends it
    with __import__("pytest").raises(Exception):
        c.getresponse().read()
    c.close()
    code, _ = _post(cap)  # the server still answers the next request
    assert code == 200


def test_non_json_body_is_recorded_as_unparsed_marker(servers):
    cap = CaptureServer("stub").start(); servers.append(cap)
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", cap.port, timeout=10)
    payload = b"not-json{"
    c.request("POST", "/v1/chat/completions", body=payload,
              headers={"content-type": "application/json", "content-length": str(len(payload))})
    assert c.getresponse().status == 200
    c.close()
    assert cap.requests == [{"_unparsed_body": "not-json{"}]
    assert cap.count_mentions("not-json") == 1
