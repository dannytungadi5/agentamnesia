"""Exit-code contract of `audit` and `watch` (see agentamnesia/exitcodes.py)."""
import pytest

from agentamnesia import cli, exitcodes, expected, probes, watch


def _res(status_by_id):
    return [dict(id=i, title=i, status=s, evidence="", observed="") for i, s in status_by_id.items()]


def _raise_preflight(*a, **k):
    raise probes.PreflightFailed("preflight failed, no probe was run: test")


def test_audit_preflight_failure_exits_4(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(probes, "run_all", _raise_preflight)
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "--out", str(tmp_path)])
    assert e.value.code == exitcodes.EXIT_PREFLIGHT
    assert "preflight failed" in capsys.readouterr().err


def test_audit_probe_error_exits_5(monkeypatch, tmp_path):
    monkeypatch.setattr(probes, "run_all", lambda **k: _res({"P1": "ERROR"}))
    monkeypatch.setattr(cli.report, "save", lambda *a, **k: "saved")
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "--out", str(tmp_path)])
    assert e.value.code == exitcodes.EXIT_PROBE_ERROR


def test_audit_deviation_exits_1(monkeypatch, tmp_path):
    monkeypatch.setattr(probes, "run_all", lambda **k: _res({"P1": "PASS"}))
    monkeypatch.setattr(cli.report, "save", lambda *a, **k: "saved")
    monkeypatch.setattr(cli.expected, "deviations", lambda res: [("P1", "FAIL", "PASS")])
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "--out", str(tmp_path)])
    assert e.value.code == exitcodes.EXIT_DEVIATION


def test_audit_live_without_base_url_exits_6(monkeypatch, tmp_path):
    monkeypatch.delenv("AGENTAMNESIA_BASE_URL", raising=False)
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "--live", "--out", str(tmp_path)])
    assert e.value.code == exitcodes.EXIT_USAGE


def test_watch_preflight_failure_exits_4_and_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(watch, "installed_version", lambda: "0.1.25")
    monkeypatch.setattr(watch, "latest_version", lambda: "0.1.25")
    monkeypatch.setattr(probes, "run_all", _raise_preflight)
    log = tmp_path / "LOG.md"
    code = watch.run(out_dir=str(tmp_path), log_path=str(log))
    assert code == exitcodes.EXIT_PREFLIGHT
    assert not log.exists()
    assert not (tmp_path / "watch-last.json").exists()


def test_watch_unexpected_error_exits_5(monkeypatch, tmp_path):
    def boom(**k):
        raise ValueError("boom")
    monkeypatch.setattr(watch, "run", boom)
    assert watch.run_safe(out_dir=str(tmp_path)) == exitcodes.EXIT_PROBE_ERROR


def test_status_change_wins_over_new_sdk():
    changes = [dict(id="P3", status="FAIL")]
    assert watch.exit_code({"P3": "PASS"}, changes, "0.1.25", "0.1.26") == exitcodes.EXIT_DEVIATION
    assert watch.exit_code({"P3": "PASS"}, [], "0.1.25", "0.1.26") == exitcodes.EXIT_NEW_SDK
    assert watch.exit_code({}, [], "0.1.25", "0.1.25") == exitcodes.EXIT_NO_BASELINE
    assert watch.exit_code({"P3": "PASS"}, [], "0.1.25", "0.1.25") == exitcodes.EXIT_OK
