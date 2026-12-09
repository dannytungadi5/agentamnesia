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


def test_run_all_stops_spawned_daemons_and_sweeps_home_skeletons(monkeypatch, tmp_path):
    # daemons spawned during the run are stopped at the end (never a daemon that
    # was already running), then the home skeletons are swept once more
    events = []
    monkeypatch.setattr(probes, "preflight", lambda: None)
    monkeypatch.setattr(probes, "PROBES",
                        [lambda srv, env: probes.result("PX", "t", "", "", "PASS")])

    class _FakeSrv:
        base_url = "http://127.0.0.1:1/v1"
        total = 1
        requests = []
        def start(self): return self
        def stop(self): pass
        def clear(self): pass
        def count_mentions(self, n): return 0

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr(probes, "CaptureServer", lambda **k: _FakeSrv())
    monkeypatch.setattr(probes, "make_home",
                        lambda *a, **k: {"HOME": str(home), "OPENMINION_HOME": str(home / "om")})
    pid_snapshots = iter([{1}, {1, 2}])  # daemon 1 pre-existed; daemon 2 spawned during the run
    monkeypatch.setattr(probes, "_daemon_pids", lambda: next(pid_snapshots))
    monkeypatch.setattr(probes, "_stop_daemons", lambda pids: events.append(("stop", sorted(pids))))
    monkeypatch.setattr(probes.shutil, "rmtree", lambda p, **k: events.append(("rmtree", p)))
    out = probes.run_all(log=lambda *a: None)
    assert out[0]["status"] == "PASS"
    assert events == [("rmtree", str(home)),   # per-probe cleanup
                      ("stop", [2]),           # only the daemon spawned during the run
                      ("rmtree", str(home))]   # skeleton sweep after the stop


def test_make_home_setup_timeout_removes_the_fresh_home(monkeypatch, tmp_path):
    # a timed-out `openminion setup` used to leak the fresh home (it bypassed the sweep)
    home = tmp_path / "mk-home-x"
    home.mkdir()
    monkeypatch.setattr(env.tempfile, "mkdtemp", lambda prefix="": str(home))

    def fake_run(*a, **k):
        raise subprocess.TimeoutExpired("openminion", 60)

    monkeypatch.setattr(env.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="timed out"):
        env.make_home("http://127.0.0.1:1/v1", "m")
    assert not home.exists()


def test_daemon_cleanup_tolerates_missing_psutil(monkeypatch):
    # psutil comes in transitively via the SDK; without it daemon cleanup must be a no-op
    import builtins
    import sys

    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "psutil":
            raise ImportError("No module named 'psutil'")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.delitem(sys.modules, "psutil", raising=False)
    assert probes._daemon_pids() == set()
    assert probes._stop_daemons({12345}) is None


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


def test_watch_simulate_id_without_a_result_row_exits_6(monkeypatch, tmp_path, capsys):
    # the id is known but produced no result row: the flip used to be a silent no-op
    res = [r for r in _results() if r["id"] != "P3"]
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res)
    code = watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"), simulate="P3")
    assert code == exitcodes.EXIT_USAGE
    assert "no result row" in capsys.readouterr().err
    assert not (tmp_path / "L.md").exists()


def test_watch_warns_when_a_probe_is_not_in_the_baseline(monkeypatch, tmp_path, capsys):
    # a probe missing from the baseline used to vanish from the match count silently
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res + [dict(id="P99", status="PASS", evidence={})])
    code = watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"))
    assert code == exitcodes.EXIT_DEVIATION  # an unknown probe also deviates from EXPECTED
    assert "1 probe(s) not in the baseline (P99)" in capsys.readouterr().err


def test_make_home_missing_openminion_removes_the_fresh_home(monkeypatch, tmp_path):
    # openminion missing or not executable raises OSError, not TimeoutExpired;
    # the fresh home used to leak
    home = tmp_path / "mk-home-y"
    home.mkdir()
    monkeypatch.setattr(env.tempfile, "mkdtemp", lambda prefix="": str(home))

    def fake_run(*a, **k):
        raise FileNotFoundError(2, "No such file or directory", "openminion")

    monkeypatch.setattr(env.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="could not start"):
        env.make_home("http://127.0.0.1:1/v1", "m")
    assert not home.exists()


def test_missing_psutil_prints_one_stderr_note(monkeypatch, capsys):
    import builtins
    import sys

    real_import = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "psutil":
            raise ImportError("No module named 'psutil'")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.delitem(sys.modules, "psutil", raising=False)
    monkeypatch.setattr(probes, "_PSUTIL_NOTE_SHOWN", False)
    assert probes._daemon_pids() == set()
    assert probes._daemon_pids() == set()
    err = capsys.readouterr().err
    assert err.count("psutil is not installed") == 1


def test_watch_match_count_does_not_double_subtract_unknown_probe(monkeypatch, tmp_path, capsys):
    # an unknown probe that also deviates from EXPECTED was subtracted twice
    res = _results()
    _write_baseline(tmp_path, res)
    _patch(monkeypatch, res + [dict(id="P99", status="PASS", evidence={})])
    watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"))
    n = len(res)
    assert "probes:        {}/{} match baseline".format(n, n + 1) in capsys.readouterr().out


def test_exit_code_docs_name_both_exit_6_paths():
    assert "without a result row" in exitcodes.__doc__
    assert "exit 6" in watch.__doc__
