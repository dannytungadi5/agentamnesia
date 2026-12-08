"""worker_env, _flag_unusable, preflight and watch.run end to end (no model, no network)."""
import json
import subprocess

import pytest

from agentamnesia import env, exitcodes, expected, probes, watch


def test_worker_env_drops_proxy_vars_and_unlisted_secrets(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "[::1],example.com")
    monkeypatch.setenv("SOME_API_SECRET", "do-not-leak")
    e = env.worker_env()
    assert "HTTP_PROXY" not in e and "https_proxy" not in e
    assert "SOME_API_SECRET" not in e
    assert e["NO_PROXY"] == e["no_proxy"] == env.LOCAL_NO_PROXY
    assert "[" not in e["NO_PROXY"]  # httpx 0.29 rejects a bracketed IPv6 entry


class _Srv:
    def __init__(self, total):
        self.total = total


def _item(pid):
    return dict(id=pid, status="FAIL", observed="x")


@pytest.fixture(autouse=True)
def _clear_log():
    probes.WORKER_LOG.clear()
    yield
    probes.WORKER_LOG.clear()


def test_flag_unusable_worker_crash_becomes_error():
    probes.WORKER_LOG.append(dict(session="s", error="Traceback\nValueError: boom"))
    r = probes._flag_unusable(_item("P3"), _Srv(total=5))
    assert r["status"] == "ERROR" and "worker failed" in r["observed"]


def test_flag_unusable_zero_requests_becomes_error():
    r = probes._flag_unusable(_item("P1"), _Srv(total=0))
    assert r["status"] == "ERROR" and "0 model requests" in r["observed"]


def test_flag_unusable_leaves_normal_and_non_model_probes_alone():
    assert probes._flag_unusable(_item("P1"), _Srv(total=3))["status"] == "FAIL"
    probes.WORKER_LOG.append(dict(session="s", error="boom"))
    assert probes._flag_unusable(_item("P9"), _Srv(total=0))["status"] == "FAIL"


def test_preflight_passes_in_a_clean_environment():
    assert probes.preflight() is None


def test_preflight_reports_a_failing_subprocess(monkeypatch):
    def fake_run(*a, **k):
        return subprocess.CompletedProcess(a, 1, stdout="", stderr="httpx.InvalidURL: Invalid port")
    monkeypatch.setattr(probes.subprocess, "run", fake_run)
    msg = probes.preflight()
    assert msg and "InvalidURL" in msg


def _results(**over):
    base = dict(expected.EXPECTED)
    base.update(over)
    return [dict(id=k, status=v, evidence={}) for k, v in base.items()]


def _write_baseline(tmp_path, results):
    (tmp_path / "audit.json").write_text(json.dumps(dict(meta={}, results=results)))


def _patch(monkeypatch, results, installed="0.1.25", latest="0.1.25"):
    monkeypatch.setattr(probes, "run_all", lambda **k: results)
    monkeypatch.setattr(watch, "installed_version", lambda: installed)
    monkeypatch.setattr(watch, "latest_version", lambda: latest)


def test_watch_run_ok_logs_a_row_and_writes_status_only(monkeypatch, tmp_path):
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res)
    log = tmp_path / "LOG.md"
    assert watch.run(out_dir=str(tmp_path), log_path=str(log)) == exitcodes.EXIT_OK
    assert "| ok |" in log.read_text()
    last = json.loads((tmp_path / "watch-last.json").read_text())
    assert set(last["results"][0]) == {"id", "status"}


def test_watch_run_status_change_exits_1(monkeypatch, tmp_path):
    _write_baseline(tmp_path, _results())
    _patch(monkeypatch, _results(P3="FAIL"))
    assert watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md")) == exitcodes.EXIT_DEVIATION
    assert "CHANGED vs baseline" in (tmp_path / "L.md").read_text()


def test_watch_run_new_sdk_only_exits_2(monkeypatch, tmp_path):
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res, latest="0.1.26")
    assert watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md")) == exitcodes.EXIT_NEW_SDK


def test_watch_run_without_baseline_exits_3(monkeypatch, tmp_path):
    _patch(monkeypatch, _results())
    assert watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md")) == exitcodes.EXIT_NO_BASELINE


def test_watch_simulate_writes_nothing(monkeypatch, tmp_path):
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res)
    code = watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"), simulate="P3")
    assert code == exitcodes.EXIT_DEVIATION
    assert not (tmp_path / "L.md").exists() and not (tmp_path / "watch-last.json").exists()


def test_watch_unknown_simulate_id_exits_6(monkeypatch, tmp_path, capsys):
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res)
    code = watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"), simulate="P999")
    assert code == exitcodes.EXIT_USAGE
    assert "unknown probe id P999" in capsys.readouterr().err
    assert not (tmp_path / "L.md").exists()
