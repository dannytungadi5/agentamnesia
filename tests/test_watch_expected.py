import json
from pathlib import Path

from agentamnesia import expected, watch

REPO = Path(__file__).resolve().parent.parent


def _res(**over):
    base = dict(expected.EXPECTED)
    base.update(over)
    return [{"id": k, "status": v} for k, v in base.items()]


def test_expected_table_matches_committed_audit():
    committed = json.loads((REPO / "out" / "audit.json").read_text())
    rows = committed["results"] if isinstance(committed, dict) else committed
    assert {r["id"]: r["status"] for r in rows} == expected.EXPECTED


def test_no_deviation_when_expected():
    assert expected.deviations(_res()) == []


def test_new_fail_and_fixed_finding_both_deviate():
    assert expected.deviations(_res(P3="FAIL")) == [("P3", "PASS", "FAIL")]
    assert expected.deviations(_res(P1="PASS")) == [("P1", "FAIL", "PASS")]


def test_unknown_probe_deviates():
    assert expected.deviations([{"id": "P99", "status": "PASS"}])[0][0] == "P99"


def test_watch_exit_codes():
    ch = [{"id": "P3"}]
    assert watch.exit_code({}, [], "0.1.25", "0.1.25") == 3
    assert watch.exit_code({"P1": "FAIL"}, ch, "0.1.25", "0.1.25") == 1
    assert watch.exit_code({"P1": "FAIL"}, [], "0.1.25", "0.1.26") == 2
    assert watch.exit_code({"P1": "FAIL"}, [], "0.1.25", "0.1.25") == 0


def test_load_baseline_missing(tmp_path):
    assert watch.load_baseline(str(tmp_path)) == {}


def test_load_baseline_corrupt_or_malformed(tmp_path):
    (tmp_path / "audit.json").write_text("{not json")
    assert watch.load_baseline(str(tmp_path)) == {}
    (tmp_path / "audit.json").write_text('{"results": [{"status": "PASS"}]}')
    assert watch.load_baseline(str(tmp_path)) == {}
    (tmp_path / "audit.json").write_text('"nope"')
    assert watch.load_baseline(str(tmp_path)) == {}


def test_pypi_failure_is_none(monkeypatch):
    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(watch.urllib.request, "urlopen", boom)
    assert watch.latest_version() is None


def test_sdk_not_installed_exits_4_with_the_phrase_the_workflow_greps(monkeypatch, capsys):
    monkeypatch.setattr(watch, "installed_version", lambda: None)
    monkeypatch.setattr(watch, "latest_version", lambda: "9.9.9")
    assert watch.run() == 4
    # watch.yml picks its own issue title by grepping this exact phrase in the combined output
    assert "openminion is not installed" in capsys.readouterr().err


def test_semver_key_pre_release_sorts_below_release():
    from agentamnesia.watch import _semver_key
    assert _semver_key("0.1.26rc1") < _semver_key("0.1.26")
    assert _semver_key("0.1.26rc2") > _semver_key("0.1.26rc1")
    assert _semver_key("0.1.26b1") < _semver_key("0.1.26rc1")
    assert _semver_key("0.2.0") > _semver_key("0.1.99")
    assert _semver_key("0.1.26") > _semver_key("0.1.25")
    assert _semver_key("garbage") < _semver_key("0.0.1")


def test_not_installed_check_runs_before_the_pypi_lookup(monkeypatch):
    def boom():
        raise AssertionError("PyPI must not be queried when openminion is not installed")
    monkeypatch.setattr(watch, "installed_version", lambda: None)
    monkeypatch.setattr(watch, "latest_version", boom)
    assert watch.run() == 4
