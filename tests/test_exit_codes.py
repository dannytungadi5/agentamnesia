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


def test_watch_unknown_simulate_id_validates_before_probe_run(monkeypatch, tmp_path, capsys):
    # a usage error must fail fast: no probe run, no preflight, no network
    def boom(**k):
        raise AssertionError("run_all must not run for an unknown simulate id")
    monkeypatch.setattr(probes, "run_all", boom)
    monkeypatch.setattr(watch, "installed_version", lambda: None)  # would exit 4 if reached
    code = watch.run(out_dir=str(tmp_path), log_path=str(tmp_path / "L.md"), simulate="P999")
    assert code == exitcodes.EXIT_USAGE
    assert "unknown probe id P999" in capsys.readouterr().err
    assert not (tmp_path / "L.md").exists()


def test_semver_key_warns_on_unparseable_version(capsys):
    watch._semver_warned.clear()
    assert watch._semver_key("0.1.26.post1") == (-1, -1, -1, -1, -1)
    assert "cannot parse version" in capsys.readouterr().err
    # the key is computed in both the outcome and exit paths; warn once per value
    watch._semver_key("0.1.26.post1")
    assert capsys.readouterr().err == ""
    # strict shapes still order correctly: a pre-release sorts below its release
    assert watch._semver_key("0.1.26rc1") < watch._semver_key("0.1.26")
    assert watch._semver_key("0.1.26") < watch._semver_key("0.1.27")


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


def test_recall_regrade_does_not_need_mode(tmp_path):
    import json
    (tmp_path / "recall-thread.jsonl").write_text(json.dumps(
        dict(id="t01", kind="trap", want=[], avoid=[], reply="I don't know.", grade="confabulated", grader="w1")) + "\n")
    cli.main(["recall", "--regrade", "--out", str(tmp_path)])  # no --mode, must not exit
    assert "thread (1 answered)" in (tmp_path / "RECALL_REPORT.md").read_text()


def test_recall_live_without_mode_exits_6(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["recall", "--out", str(tmp_path)])
    assert e.value.code == exitcodes.EXIT_USAGE
    assert "--mode" in capsys.readouterr().err


def test_preflight_hint_for_missing_module_does_not_mention_proxy():
    h = probes.preflight_hint("a local httpx call to the capture server failed: ModuleNotFoundError: No module named 'httpx'")
    assert "pip install" in h and "proxy" not in h.lower()


def test_preflight_hint_for_other_causes_keeps_the_proxy_advice():
    h = probes.preflight_hint("a local httpx call to the capture server failed: ConnectError: boom")
    assert "proxy" in h.lower() and "NO_PROXY" in h


def test_run_all_preflight_message_uses_the_cause_specific_hint(monkeypatch):
    monkeypatch.setattr(probes, "preflight", lambda: "failed: ModuleNotFoundError: No module named 'httpx'")
    with pytest.raises(probes.PreflightFailed) as e:
        probes.run_all()
    assert "pip install" in str(e.value) and "proxy" not in str(e.value).lower()
