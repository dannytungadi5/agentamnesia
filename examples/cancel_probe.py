"""cancel_event behavior on Agent.run: pre-set and mid-turn cancel.

Recorded on OpenMinion 0.1.24; the pinned SDK is 0.1.25 (see the README version-scope note).
"""
import json, os, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from openminion import Agent, APIRuntime
from openminion.base.config import AgentProfileConfig, OpenMinionConfig, save_config

class SlowHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        time.sleep(3)
        body = json.dumps({"id":"r","object":"chat.completion","model":"stub",
            "choices":[{"index":0,"message":{"role":"assistant","content":"late"},"finish_reason":"stop"}],
            "usage":{"prompt_tokens":1,"completion_tokens":1,"total_tokens":2}}).encode()
        try:
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError): pass
    def log_message(self,*a): pass

server = ThreadingHTTPServer(("127.0.0.1",0), SlowHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
root = Path(tempfile.mkdtemp(prefix="om-cancel-"))
config = OpenMinionConfig()
p = AgentProfileConfig(name="openminion"); p.default_channel="console"; p.provider="openai"
config.agents={"openminion":p}; config.default_agent="openminion"
config.providers.openai.api_key_env="REPRO_KEY"
config.providers.openai.base_url=f"http://127.0.0.1:{server.server_port}/v1"
config.action_policy.mode="bypass"; config.runtime.process_mode="single-process"; config.runtime.daemon_auto_start=False
config.storage.path=str(root/"state.db")
save_config(config, str(root/"agents.json")); os.environ["REPRO_KEY"]="dummy"
runtime = APIRuntime.from_config_path(str(root/"agents.json"), home_root=root, data_root=root/"data")
try:
    # A: cancel_event set BEFORE the run
    ev = threading.Event(); ev.set()
    t0=time.monotonic()
    try:
        Agent(runtime=runtime, session_id="cancel-pre").run("hi", timeout_seconds=30, cancel_event=ev)
        print("A pre-set cancel: completed normally")
    except Exception as e:
        print(f"A pre-set cancel: {type(e).__name__} after {time.monotonic()-t0:.1f}s: {str(e)[:80]}")
    # B: cancel mid-turn (after 1s of a 3s stub)
    ev2 = threading.Event()
    threading.Timer(1.0, ev2.set).start()
    t0=time.monotonic()
    try:
        Agent(runtime=runtime, session_id="cancel-mid").run("hi", timeout_seconds=30, cancel_event=ev2)
        print("B mid-turn cancel: completed normally")
    except Exception as e:
        print(f"B mid-turn cancel: {type(e).__name__} after {time.monotonic()-t0:.1f}s: {str(e)[:80]}")
    for sid in ("cancel-pre","cancel-mid"):
        msgs = runtime.sessions.list_recent_messages(session_id=sid, limit=5)
        print(f"  persisted {sid}:", [(m.role, getattr(m,'thread_id','')[:14]) for m in msgs])
finally:
    runtime.close(); server.shutdown()
