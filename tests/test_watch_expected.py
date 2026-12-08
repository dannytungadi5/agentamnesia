import json

from agentamnesia import expected, watch


def _res(**over):
    base = dict(expected.EXPECTED)
    base.update(over)
    return [{"id": k, "status": v} for k, v in base.items()]


def test_expected_table_matches_committed_audit():
    committed = json.load(open("out/audit.json"))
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
