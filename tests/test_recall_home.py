"""recall resume: the saved home pointer can go stale between runs (temp dirs are
cleaned by the OS and by reboots); resume must fall back to a fresh home."""
import json

import pytest

from agentamnesia import recall


def test_resume_with_stale_home_pointer_falls_back_to_fresh_home(monkeypatch, tmp_path):
    stale = tmp_path / "gone"  # never created: the OS cleaned it
    (tmp_path / "recall-home.json").write_text(json.dumps(
        {"HOME": str(stale), "OPENMINION_HOME": str(stale / "om"), "PATH": "/usr/bin"}))
    fresh = {"HOME": str(tmp_path / "fresh"), "OPENMINION_HOME": str(tmp_path / "fresh" / "om"),
             "PATH": "/usr/bin", "OPENAI_COMPATIBLE_API_KEY": "k"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]
    saved = json.loads((tmp_path / "recall-home.json").read_text())
    assert saved["HOME"] == fresh["HOME"]  # pointer replaced with the fresh home


def test_resume_reuses_and_repoints_an_existing_home(monkeypatch, tmp_path):
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    home = tmp_path / "mk-home-h"
    cfg = home / "om" / ".openminion" / "agents.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{"base_url": "http://127.0.0.1:9999/v1"}')
    (tmp_path / "recall-home.json").write_text(json.dumps(
        {"HOME": str(home), "OPENMINION_HOME": str(home / "om"), "PATH": "/usr/bin"}))

    def no_new_home(*a):
        raise AssertionError("a valid saved home must be reused, not replaced")

    monkeypatch.setattr(recall, "make_home", no_new_home)
    env = recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["OPENMINION_HOME"] == str(home / "om")
    assert "http://127.0.0.1:1234/v1" in cfg.read_text()  # repointed at this run's server


def test_resume_with_corrupt_home_file_falls_back(monkeypatch, tmp_path):
    (tmp_path / "recall-home.json").write_text("{not json")
    fresh = {"HOME": str(tmp_path / "fresh"), "OPENMINION_HOME": str(tmp_path / "fresh" / "om"),
             "PATH": "/usr/bin", "OPENAI_COMPATIBLE_API_KEY": "k"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]


@pytest.mark.parametrize("payload", ['[1, 2]', '"text"', '42'])
def test_resume_with_non_object_home_file_falls_back(monkeypatch, tmp_path, payload):
    # valid JSON that is not an object used to crash resume with AttributeError
    # on env.update; it is treated like a corrupt pointer instead
    (tmp_path / "recall-home.json").write_text(payload)
    fresh = {"HOME": str(tmp_path / "fresh"), "OPENMINION_HOME": str(tmp_path / "fresh" / "om"),
             "PATH": "/usr/bin", "OPENAI_COMPATIBLE_API_KEY": "k"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]


def test_thread_setup_without_thread_id_is_not_persisted_as_success(monkeypatch, tmp_path):
    # a failed setup used to be persisted as if it succeeded: thread mode would
    # run without a thread id and silently measure session behavior labelled
    # "thread". The bad state is deleted and the run exits instead.
    import argparse

    class _Srv:
        base_url = "http://127.0.0.1:1/v1"

        def start(self):
            return self

        def stop(self):
            pass

    monkeypatch.setattr(recall, "CaptureServer", lambda **kw: _Srv())
    monkeypatch.setattr(recall, "_load_or_make_home", lambda *a: {"HOME": str(tmp_path)})
    monkeypatch.setattr(recall, "run_worker", lambda *a, **kw: {})  # setup fails: no reply, no thread_id
    monkeypatch.setenv("AGENTAMNESIA_API_KEY", "k")
    args = argparse.Namespace(out=str(tmp_path), mode="thread",
                              base_url="http://127.0.0.1:1/v1", model="m", budget=999)
    with pytest.raises(SystemExit, match="no thread id"):
        recall.run(args)
    assert not (tmp_path / "recall-thread.setup.json").exists()


def _run_thread_with_failing_setup(monkeypatch, tmp_path):
    import argparse

    class _Srv:
        base_url = "http://127.0.0.1:1/v1"

        def start(self):
            return self

        def stop(self):
            pass

    monkeypatch.setattr(recall, "CaptureServer", lambda **kw: _Srv())
    monkeypatch.setattr(recall, "_load_or_make_home", lambda *a: {"HOME": str(tmp_path)})
    monkeypatch.setattr(recall, "run_worker", lambda *a, **kw: {})
    monkeypatch.setenv("AGENTAMNESIA_API_KEY", "k")
    args = argparse.Namespace(out=str(tmp_path), mode="thread",
                              base_url="http://127.0.0.1:1/v1", model="m", budget=999)
    with pytest.raises(SystemExit, match="no thread id"):
        recall.run(args)


@pytest.mark.parametrize("payload", ['["thread"]', '{not json', '"text"', '42'])
def test_resume_with_corrupt_setup_state_redoes_setup(monkeypatch, tmp_path, capsys, payload):
    # a corrupt or non-object recall-<mode>.setup.json used to crash resume
    # (JSONDecodeError, or AttributeError on st.get); it is now dropped and setup redone
    (tmp_path / "recall-thread.setup.json").write_text(payload)
    _run_thread_with_failing_setup(monkeypatch, tmp_path)  # reaching the setup-failure exit proves no crash
    assert "was unreadable" in capsys.readouterr().err
    assert not (tmp_path / "recall-thread.setup.json").exists()


def test_resume_skips_unreadable_result_lines(monkeypatch, tmp_path, capsys):
    # a line cut short by a crash, or one without grade/id, used to kill the resume
    good = json.dumps({"id": "q1", "grade": "pass"})
    (tmp_path / "recall-thread.jsonl").write_text(
        good + "\n" + '{"id": "q2", "gra' + "\n" + json.dumps({"id": "q3"}) + "\n\n" + "[1]\n")
    _run_thread_with_failing_setup(monkeypatch, tmp_path)
    assert "skipped 3 unreadable line(s)" in capsys.readouterr().err


# --- v1.4.19: ask pass, tolerant reader, run completion, home pointer validation ---

class _Srv:
    base_url = "http://127.0.0.1:1/v1"

    def start(self):
        return self

    def stop(self):
        pass


def _stub_run(monkeypatch, tmp_path, mode="session", reply="I do not know", home=None):
    import argparse

    home = home or (tmp_path / "mk-home-run")
    home.mkdir(exist_ok=True)
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(home.parent))
    monkeypatch.setattr(recall, "CaptureServer", lambda **kw: _Srv())
    monkeypatch.setattr(recall, "_load_or_make_home", lambda *a: {"HOME": str(home)})
    calls = []

    def worker(env, session, prompt, thread=None):
        calls.append(prompt)
        return {"reply": reply, "thread_id": "t1"}

    monkeypatch.setattr(recall, "run_worker", worker)
    monkeypatch.setenv("AGENTAMNESIA_API_KEY", "k")
    args = argparse.Namespace(out=str(tmp_path), mode=mode,
                              base_url="http://127.0.0.1:1/v1", model="m", budget=999)
    return args, home, calls


def test_fresh_run_asks_every_question_and_cleans_up(monkeypatch, tmp_path):
    # v1.4.18 crashed on the first question (a local `grade` shadowed the grader); and
    # the final cleanup raised NameError on home_file even in a perfect run
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    (tmp_path / "recall-home.json").write_text("{}")
    recall.run(args)
    rows = recall._load_rows(tmp_path / "recall-session.jsonl")
    assert len(rows) == 30 and all(r["grade"] for r in rows)
    assert not home.exists()                                  # home removed
    assert not (tmp_path / "recall-home.json").exists()        # pointer removed
    assert (tmp_path / "RECALL_REPORT.md").exists()


def test_resume_over_partial_results_asks_only_the_rest(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    qs = recall.questions()
    first = qs[0]
    (tmp_path / "recall-session.jsonl").write_text(
        json.dumps(dict(first, reply="x", grade="missing")) + "\n")
    recall.run(args)
    assert len(calls) - 2 == 29  # minus the two setup turns
    assert len(recall._load_rows(tmp_path / "recall-session.jsonl")) == 30


def test_resume_over_damaged_file_survives_the_whole_run(monkeypatch, tmp_path, capsys):
    # the damaged-line fix must hold past the resume pass: retry pass, count and summary read the file too
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    good = dict(recall.questions()[0], reply="x", grade="missing")
    (tmp_path / "recall-session.jsonl").write_text(
        json.dumps(good) + "\n" + '{"id": "q2", "gra' + "\n" + json.dumps({"id": "nograde"}) + "\n")
    recall.run(args)
    assert len(recall._load_rows(tmp_path / "recall-session.jsonl")) == 30
    assert "skipped 2 unreadable line(s)" in capsys.readouterr().err


def test_resume_reasks_an_unretried_guard_refusal(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    refused = dict(recall.questions()[0], reply="refused", grade="guard_refusal")
    (tmp_path / "recall-session.jsonl").write_text(json.dumps(refused) + "\n")
    recall.run(args)
    row = [r for r in recall._load_rows(tmp_path / "recall-session.jsonl") if r["id"] == refused["id"]][0]
    assert row["grade"] != "guard_refusal"
    assert len(calls) - 2 == 30  # the refused question is asked again on resume


def test_load_rows_skips_unreadable_lines_last_write_wins(tmp_path):
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join([
        json.dumps({"id": "a", "grade": "missing"}),
        '{"id": "b", "gra',
        json.dumps({"id": "c"}),
        "[1]",
        "",
        json.dumps({"id": "a", "grade": "correct"}),
    ]) + "\n")
    rows = recall._load_rows(p)
    assert [(r["id"], r["grade"]) for r in rows] == [("a", "correct")]


def test_summarize_and_regrade_tolerate_a_damaged_file(tmp_path):
    q = recall.questions()[0]
    (tmp_path / "recall-session.jsonl").write_text(
        json.dumps(dict(q, reply="I do not know", grade="missing")) + "\n" + '{"id": "z", "gr' + "\n")
    recall.summarize(tmp_path)
    recall.regrade(tmp_path)
    assert (tmp_path / "RECALL_REPORT.md").exists()


def test_home_pointer_outside_tempdir_is_ignored_and_its_dir_untouched(monkeypatch, tmp_path):
    # a pointer naming a directory the harness did not make must never be reused or deleted
    victim = tmp_path / "precious"
    (victim / "om" / ".openminion").mkdir(parents=True)
    (victim / "om" / ".openminion" / "agents.json").write_text('{"base_url": "http://127.0.0.1:9/v1"}')
    (victim / "keep.txt").write_text("data")
    out = tmp_path / "out"
    out.mkdir()
    (out / "recall-home.json").write_text(json.dumps(
        {"HOME": str(victim), "OPENMINION_HOME": str(victim / "om"), "PATH": "/usr/bin"}))
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path / "sys-tmp"))
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(out, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]
    assert (victim / "keep.txt").read_text() == "data"
    assert "9/v1" in (victim / "om" / ".openminion" / "agents.json").read_text()  # config not rewritten


def test_completed_run_never_deletes_a_non_harness_home(monkeypatch, tmp_path):
    keep = tmp_path / "not-a-harness-home"
    keep.mkdir()
    (keep / "keep.txt").write_text("data")
    args, _home, _calls = _stub_run(monkeypatch, tmp_path)
    monkeypatch.setattr(recall, "_load_or_make_home", lambda *a: {"HOME": str(keep)})
    recall.run(args)
    assert (keep / "keep.txt").exists()


# --- v1.4.20 ---

def _pointer(tmp_path, monkeypatch, om_rel="om", extra=None):
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    home = tmp_path / "mk-home-p"
    cfg = home / "om" / ".openminion" / "agents.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{"base_url": "http://127.0.0.1:9999/v1"}')
    out = tmp_path / "out"
    out.mkdir()
    saved = {"HOME": str(home), "OPENMINION_HOME": str(home / om_rel), "PATH": "/evil/bin"}
    saved.update(extra or {})
    (out / "recall-home.json").write_text(json.dumps(saved))
    return home, out


def test_pointer_env_is_rebuilt_not_taken_from_the_file(monkeypatch, tmp_path):
    home, out = _pointer(tmp_path, monkeypatch, extra={"LD_PRELOAD": "/evil.so", "SECRET_X": "1"})
    monkeypatch.setattr(recall, "make_home", lambda *a: (_ for _ in ()).throw(AssertionError("must reuse")))
    env = recall._load_or_make_home(out, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == str(home) and env["OPENMINION_HOME"] == str(home / "om")
    assert "LD_PRELOAD" not in env and "SECRET_X" not in env
    assert "/evil/bin" not in env["PATH"]
    assert env["OPENAI_COMPATIBLE_API_KEY"] == "k"


def test_pointer_with_openminion_home_elsewhere_is_stale_and_that_config_untouched(monkeypatch, tmp_path):
    real = tmp_path / "real-openminion"
    (real / ".openminion").mkdir(parents=True)
    (real / ".openminion" / "agents.json").write_text('{"base_url": "http://127.0.0.1:9/v1"}')
    home, out = _pointer(tmp_path, monkeypatch, om_rel="../real-openminion")
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(out, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]
    assert "9/v1" in (real / ".openminion" / "agents.json").read_text()


def test_all_error_run_is_not_reported_or_cleaned_up_as_complete(monkeypatch, tmp_path, capsys):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    n = {"i": 0}

    def worker(env, session, prompt, thread=None):
        n["i"] += 1
        return {"reply": "ok", "thread_id": "t"} if n["i"] <= 2 else {"error": "endpoint down"}

    monkeypatch.setattr(recall, "run_worker", worker)
    recall.run(args)
    out = capsys.readouterr().out
    assert "0/30 answered" in out and "30 error" in out
    assert home.exists()  # not complete: the home is kept for the resume


def test_resume_reasks_error_rows_and_then_completes(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    errs = "".join(json.dumps(dict(q, reply="down", grade="error")) + "\n" for q in recall.questions())
    (tmp_path / "recall-session.jsonl").write_text(errs)
    recall.run(args)
    assert len(calls) - 2 == 30
    assert all(r["grade"] != "error" for r in recall._load_rows(tmp_path / "recall-session.jsonl"))
    assert not home.exists()


def test_torn_last_line_without_newline_does_not_swallow_the_next_answer(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    q = recall.questions()
    (tmp_path / "recall-session.jsonl").write_text(
        json.dumps(dict(q[0], reply="x", grade="missing")) + "\n" + '{"id": "p02", "grade": "co')
    recall.run(args)
    assert len(recall._load_rows(tmp_path / "recall-session.jsonl")) == 30


def test_only_filter_matching_nothing_exits_with_a_clear_message(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "nonexistentkind")
    with pytest.raises(SystemExit, match="unknown question kind"):
        recall.run(args)
    assert calls == []


def test_only_filter_with_everything_already_done_does_not_crash(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "trap")
    recall.run(args)  # no jsonl yet: only the trap questions are asked, no FileNotFoundError
    assert 0 < len(calls) - 2 < 30


def test_load_rows_of_a_missing_file_is_empty(tmp_path):
    assert recall._load_rows(tmp_path / "nope.jsonl") == []
