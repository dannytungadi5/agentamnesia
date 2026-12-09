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
    home.chmod(0o700)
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
    home.chmod(0o700)  # real homes are mkdtemp 0700; keep the suite umask-independent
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
    home.chmod(0o700)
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


def test_only_filter_with_nothing_recorded_yet_asks_only_matching_kind(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "trap")
    recall.run(args)  # no jsonl yet: only the trap questions are asked, no FileNotFoundError
    assert 0 < len(calls) - 2 < 30


def test_load_rows_of_a_missing_file_is_empty(tmp_path):
    assert recall._load_rows(tmp_path / "nope.jsonl") == []


# --- v1.4.21 ---

@pytest.mark.parametrize("om_value", [5, None, ["x"]])
def test_pointer_with_non_string_openminion_home_falls_back(monkeypatch, tmp_path, om_value):
    # a number, null or list as OPENMINION_HOME crashed Path() with a TypeError
    # outside the stale-pointer except; the pointer survived and crashed every
    # later run the same way until someone removed the file by hand
    _home, out = _pointer(tmp_path, monkeypatch)
    saved = json.loads((out / "recall-home.json").read_text())
    saved["OPENMINION_HOME"] = om_value
    (out / "recall-home.json").write_text(json.dumps(saved))
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(out, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]
    assert json.loads((out / "recall-home.json").read_text())["HOME"] == fresh["HOME"]


@pytest.mark.parametrize("kind", ["symlink-loop", "nul-byte"])
def test_pointer_with_unresolvable_openminion_home_falls_back(monkeypatch, tmp_path, kind):
    # resolving a symlink loop raises RuntimeError (Python < 3.13) outside the
    # old except; a NUL byte raises ValueError, which was already caught
    home, out = _pointer(tmp_path, monkeypatch)
    if kind == "symlink-loop":
        loop = tmp_path / "loop"
        loop.symlink_to(loop)
        bad = str(loop)
    else:
        bad = str(home / "om") + "\x00x"
    saved = json.loads((out / "recall-home.json").read_text())
    saved["OPENMINION_HOME"] = bad
    (out / "recall-home.json").write_text(json.dumps(saved))
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    env = recall._load_or_make_home(out, "http://127.0.0.1:1234/v1", "m", "k")
    assert env["HOME"] == fresh["HOME"]


def test_home_owned_by_another_user_is_not_a_harness_home(monkeypatch, tmp_path):
    # on a shared temp dir a mk-home-* owned by someone else must not be
    # reused, have its config rewritten, or be deleted on completion
    import os

    if not hasattr(os, "getuid"):
        pytest.skip("no uid concept on this platform")
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    foreign = tmp_path / "mk-home-foreign"
    foreign.mkdir()
    foreign.chmod(0o700)
    real_getuid = os.getuid
    monkeypatch.setattr(os, "getuid", lambda: real_getuid() + 1)
    assert not recall._is_harness_home(foreign)
    monkeypatch.setattr(os, "getuid", real_getuid)
    assert recall._is_harness_home(foreign)


def test_home_reached_through_a_symlink_is_not_a_harness_home(monkeypatch, tmp_path):
    # a mk-home-* symlink to another mk-home-* used to resolve to a valid home
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    target = tmp_path / "mk-home-target"
    target.mkdir()
    target.chmod(0o700)
    link = tmp_path / "mk-home-link"
    link.symlink_to(target, target_is_directory=True)
    assert not recall._is_harness_home(link)
    assert recall._is_harness_home(target)


def test_regrade_rewrite_keeps_the_original_when_the_write_fails(monkeypatch, tmp_path):
    # the rewrite used to truncate the results file first: a kill or full disk
    # mid-write lost every recorded answer
    p = tmp_path / "recall-session.jsonl"
    p.write_text(json.dumps({"id": "p01", "kind": "present", "grade": "confabulated", "reply": "x",
                             "want": [], "avoid": []}) + "\n")
    original = p.read_text()
    monkeypatch.setattr(recall.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        recall.regrade(tmp_path)
    assert p.read_text() == original


def test_retry_merge_rewrite_keeps_the_original_when_the_write_fails(monkeypatch, tmp_path):
    args, _home, _calls = _stub_run(monkeypatch, tmp_path)
    f = tmp_path / "recall-session.jsonl"
    answered = [dict(q, reply="ok", grade="correct", grader="w1") for q in recall.questions()]
    extra = {"id": "zz-extra", "kind": "present", "q": "extra", "reply": "refused",
             "grade": "guard_refusal", "want": [], "avoid": []}
    f.write_text("".join(json.dumps(r) + "\n" for r in answered + [extra]))
    original = f.read_text()
    monkeypatch.setattr(recall.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        recall.run(args)
    assert f.read_text() == original


def test_kind_tally_excludes_error_rows_from_the_denominator(tmp_path):
    rows = [
        {"id": "p01", "kind": "present", "grade": "correct"},
        {"id": "p02", "kind": "present", "grade": "error"},
    ]
    (tmp_path / "recall-session.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    recall.summarize(tmp_path)
    report = (tmp_path / "RECALL_REPORT.md").read_text()
    assert "| session | 1/1 (+1 error) | 0/0 | 0/0 |" in report


def test_completing_one_mode_drops_both_setup_states(monkeypatch, tmp_path):
    # both modes share one SDK home; when a run completes and the home is
    # deleted, a saved setup for the other mode would point at a thread id from
    # that deleted home, and its questions would grade as errors
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    (tmp_path / "recall-thread.setup.json").write_text(json.dumps({"thread": "t-old"}))
    recall.run(args)  # session mode; the stub worker answers everything
    assert not home.exists()
    assert not (tmp_path / "recall-thread.setup.json").exists()
    assert not (tmp_path / "recall-session.setup.json").exists()


def test_failed_atomic_write_leaves_no_temp_file(monkeypatch, tmp_path):
    # a failed write used to leave a fixed-name "<file>.tmp" behind
    p = tmp_path / "recall-session.jsonl"
    p.write_text(json.dumps({"id": "p01", "kind": "present", "grade": "confabulated",
                             "reply": "x", "want": [], "avoid": []}) + "\n")

    def boom(*a):
        raise OSError("disk full")

    monkeypatch.setattr(recall.os, "replace", boom)
    with pytest.raises(OSError):
        recall.regrade(tmp_path)
    assert [x.name for x in tmp_path.glob("*.tmp")] == []


def test_atomic_write_does_not_follow_a_planted_symlink(monkeypatch, tmp_path):
    # the old fixed "<file>.tmp" name could be pre-planted as a symlink; mkstemp
    # always creates its own unique file
    p = tmp_path / "recall-session.jsonl"
    p.write_text(json.dumps({"id": "p01", "kind": "present", "grade": "confabulated",
                             "reply": "x", "want": [], "avoid": []}) + "\n")
    outside = tmp_path / "outside.txt"
    outside.write_text("keep me")
    (tmp_path / "recall-session.jsonl.tmp").symlink_to(outside)
    recall.regrade(tmp_path)
    assert outside.read_text() == "keep me"


def test_home_pointer_save_fails_clean_without_a_partial_file(monkeypatch, tmp_path):
    # the home pointer rewrite now goes through the atomic writer too: a failed
    # save raises instead of leaving a truncated pointer
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))

    def boom(*a):
        raise OSError("disk full")

    monkeypatch.setattr(recall.os, "replace", boom)
    with pytest.raises(OSError):
        recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert not (tmp_path / "recall-home.json").exists()
    assert [x.name for x in tmp_path.glob("*.tmp")] == []


def test_home_writable_by_group_or_others_is_not_a_harness_home(monkeypatch, tmp_path):
    import os
    if not hasattr(os, "getuid"):
        pytest.skip("no uid concept on this platform")
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    home = tmp_path / "mk-home-w"
    home.mkdir()
    home.chmod(0o777)
    assert not recall._is_harness_home(home)
    home.chmod(0o755)
    assert recall._is_harness_home(home)
    home.chmod(0o700)
    assert recall._is_harness_home(home)


def test_fresh_home_drops_a_leftover_setup_state(monkeypatch, tmp_path):
    # a home can vanish while its setup file survives (OS temp cleanup, a
    # reboot); the fresh home has never seen the setup facts, so setup must be
    # redone instead of grading 30 questions without it
    import argparse

    (tmp_path / "recall-session.setup.json").write_text(json.dumps({"thread": "t-old"}))
    home = tmp_path / "mk-home-new"
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(recall, "CaptureServer", lambda **kw: _Srv())

    def fresh_home(*a):
        home.mkdir(exist_ok=True)
        home.chmod(0o700)
        return {"HOME": str(home), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}

    monkeypatch.setattr(recall, "make_home", fresh_home)
    prompts = []

    def worker(env, session, prompt, thread=None):
        prompts.append(prompt)
        return {"reply": "I do not know", "thread_id": "t1"}

    monkeypatch.setattr(recall, "run_worker", worker)
    monkeypatch.setenv("AGENTAMNESIA_API_KEY", "k")
    args = argparse.Namespace(out=str(tmp_path), mode="session",
                              base_url="http://127.0.0.1:1/v1", model="m", budget=999)
    recall.run(args)
    assert prompts[0] == recall.SETUP1  # setup ran again against the fresh home
    assert not (tmp_path / "recall-thread.setup.json").exists()


def test_atomic_write_preserves_the_target_mode(tmp_path):
    import os
    import stat

    p = tmp_path / "recall-session.jsonl"
    p.write_text("old")
    os.chmod(p, 0o640)
    recall._atomic_write_text(p, "new")
    assert stat.S_IMODE(p.stat().st_mode) == 0o640
    assert p.read_text() == "new"


def _fresh_home_run(monkeypatch, tmp_path, states=("session",)):
    """Run session mode with no home pointer; the given modes' setup states are
    left over from a run whose home vanished. Returns the worker prompts."""
    import argparse

    for m in states:
        (tmp_path / f"recall-{m}.setup.json").write_text(json.dumps({"thread": "t-old"}))
    home = tmp_path / "mk-home-new"
    monkeypatch.setattr(recall.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(recall, "CaptureServer", lambda **kw: _Srv())

    def fresh_home(*a):
        home.mkdir(exist_ok=True)
        home.chmod(0o700)
        return {"HOME": str(home), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}

    monkeypatch.setattr(recall, "make_home", fresh_home)
    prompts = []

    def worker(env, session, prompt, thread=None):
        prompts.append(prompt)
        return {"reply": "I do not know", "thread_id": "t1"}

    monkeypatch.setattr(recall, "run_worker", worker)
    monkeypatch.setenv("AGENTAMNESIA_API_KEY", "k")
    args = argparse.Namespace(out=str(tmp_path), mode="session",
                              base_url="http://127.0.0.1:1/v1", model="m", budget=999)
    recall.run(args)
    return prompts


def test_fresh_home_warns_when_dropping_a_leftover_setup_state(monkeypatch, tmp_path, capsys):
    prompts = _fresh_home_run(monkeypatch, tmp_path)
    assert prompts[0] == recall.SETUP1
    err = capsys.readouterr().err
    assert "recall-session.setup.json" in err and "deleted" in err


def test_fresh_home_drops_a_leftover_thread_state(monkeypatch, tmp_path):
    # the thread-mode direction was the harmful one: a thread id from a deleted
    # home produced error rows that never recovered
    (tmp_path / "recall-thread.setup.json").write_text(json.dumps({"thread": "t-old"}))
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert not (tmp_path / "recall-thread.setup.json").exists()


@pytest.mark.parametrize("mode", ["session", "thread"])
def test_nothing_to_ask_skips_setup(monkeypatch, tmp_path, mode):
    # a kill between the state unlink and the pointer unlink leaves a valid
    # home, no setup state and a complete jsonl: the next run must not redo
    # setup just to answer zero questions. In thread mode the skipped setup
    # leaves no thread id at all, which used to crash the run with KeyError.
    args, home, calls = _stub_run(monkeypatch, tmp_path, mode=mode)
    rows = [{"id": q["id"], "kind": q["kind"], "grade": "correct", "reply": "x",
             "want": [], "avoid": []} for q in recall.questions()]
    (tmp_path / f"recall-{mode}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    recall.run(args)
    assert calls == []


def test_only_filter_with_nothing_left_skips_setup(monkeypatch, tmp_path):
    # AGENTAMNESIA_ONLY filters the todo list: when nothing of the filtered kind
    # is left, setup must not run either (the filter used to apply after the
    # setup decision, so two setup turns ran to answer zero questions)
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    traps = [q for q in recall.questions() if q["kind"] == "trap"]
    rows = [{"id": q["id"], "kind": q["kind"], "grade": "correct", "reply": "x",
             "want": [], "avoid": []} for q in traps]
    (tmp_path / "recall-session.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "trap")
    recall.run(args)
    assert calls == []


def test_jsonl_append_creates_a_private_file(monkeypatch, tmp_path):
    # the jsonl grows by appends outside _atomic_write_text; a plain open("a")
    # would create it 0o666 & ~umask instead of 0600 like the other result files
    import stat

    args, home, calls = _stub_run(monkeypatch, tmp_path)
    recall.run(args)
    mode = stat.S_IMODE((tmp_path / "recall-session.jsonl").stat().st_mode)
    assert mode == 0o600


def test_jsonl_append_tightens_a_group_readable_file(monkeypatch, tmp_path):
    # a jsonl written by an older version may be group/other-readable; the next
    # append tightens it
    import os
    import stat

    args, home, calls = _stub_run(monkeypatch, tmp_path)
    row = {"id": recall.questions()[0]["id"], "kind": recall.questions()[0]["kind"],
           "grade": "correct", "reply": "x", "want": [], "avoid": []}
    f = tmp_path / "recall-session.jsonl"
    f.write_text(json.dumps(row) + "\n")
    os.chmod(f, 0o640)
    recall.run(args)
    assert stat.S_IMODE(f.stat().st_mode) == 0o600


def test_fresh_home_drops_a_dangling_symlink_state(monkeypatch, tmp_path):
    # a leftover setup state that is a dangling symlink: exists() is False for
    # it, so it used to survive the fresh-home state drop
    (tmp_path / "recall-session.setup.json").symlink_to(tmp_path / "gone")
    fresh = {"HOME": str(tmp_path / "mk-home-new"), "OPENMINION_HOME": "x", "PATH": "/usr/bin"}
    monkeypatch.setattr(recall, "make_home", lambda *a: dict(fresh))
    recall._load_or_make_home(tmp_path, "http://127.0.0.1:1234/v1", "m", "k")
    assert not (tmp_path / "recall-session.setup.json").is_symlink()


def test_cleanup_drops_states_and_pointer_before_the_home(monkeypatch, tmp_path):
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    (tmp_path / "recall-thread.setup.json").write_text(json.dumps({"thread": "t-old"}))
    (tmp_path / "recall-home.json").write_text("{}")
    seen = {}

    def boom(path, **kw):
        seen["states_gone"] = not (tmp_path / "recall-session.setup.json").exists() \
            and not (tmp_path / "recall-thread.setup.json").exists()
        seen["pointer_gone"] = not (tmp_path / "recall-home.json").exists()
        raise OSError("killed mid-cleanup")

    monkeypatch.setattr(recall.shutil, "rmtree", boom)
    with pytest.raises(OSError):
        recall.run(args)
    assert seen == {"states_gone": True, "pointer_gone": True}


def test_atomic_write_keeps_new_files_private(tmp_path):
    import stat

    p = tmp_path / "recall-home.json"
    recall._atomic_write_text(p, "x")
    assert stat.S_IMODE(p.stat().st_mode) == 0o600


def test_atomic_write_drops_special_mode_bits(tmp_path):
    import os
    import stat

    p = tmp_path / "recall-session.jsonl"
    p.write_text("old")
    os.chmod(p, 0o2640)  # setgid bit must not be carried over
    recall._atomic_write_text(p, "new")
    assert stat.S_IMODE(p.stat().st_mode) == 0o640


def test_atomic_write_replaces_a_symlinked_target(tmp_path):
    # documented behavior: the symlink is replaced, the link target untouched,
    # and the new file inherits the target's mode
    import os
    import stat

    real = tmp_path / "real.txt"
    real.write_text("keep")
    os.chmod(real, 0o640)
    link = tmp_path / "link.jsonl"
    link.symlink_to(real)
    recall._atomic_write_text(link, "new")
    assert not link.is_symlink()
    assert link.read_text() == "new"
    assert real.read_text() == "keep"
    assert stat.S_IMODE(link.stat().st_mode) == 0o640


def test_atomic_write_replaces_a_dangling_symlink(tmp_path):
    import stat

    link = tmp_path / "link.jsonl"
    link.symlink_to(tmp_path / "gone.txt")
    recall._atomic_write_text(link, "new")
    assert not link.is_symlink()
    assert link.read_text() == "new"
    assert stat.S_IMODE(link.stat().st_mode) == 0o600  # dangling: treated as a new file
def test_only_filter_skips_retry_of_excluded_kinds(monkeypatch, tmp_path):
    # the retry pass used to ignore AGENTAMNESIA_ONLY: a filtered run whose own
    # kind was fully answered still re-asked an excluded kind's old guard
    # refusal (one worker call, and setup never ran)
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    traps = [q for q in recall.questions() if q["kind"] == "trap"]
    rows = [{"id": q["id"], "kind": q["kind"], "grade": "correct", "reply": "x",
             "want": [], "avoid": []} for q in traps]
    present0 = [q for q in recall.questions() if q["kind"] == "present"][0]
    rows.append(dict(present0, reply="refused", grade="guard_refusal"))
    (tmp_path / "recall-session.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "trap")
    recall.run(args)
    assert calls == []
    row = [r for r in recall._load_rows(tmp_path / "recall-session.jsonl") if r["id"] == present0["id"]][0]
    assert row["grade"] == "guard_refusal"


def test_only_filter_still_retries_included_kinds(monkeypatch, tmp_path):
    # control for the ONLY-aware retry: refusals of the filtered kind are still
    # re-asked once
    args, home, calls = _stub_run(monkeypatch, tmp_path, reply="missing live-data evidence")
    monkeypatch.setenv("AGENTAMNESIA_ONLY", "trap")
    recall.run(args)
    rows = recall._load_rows(tmp_path / "recall-session.jsonl")
    traps = [r for r in rows if r["kind"] == "trap"]
    assert traps and all(r.get("retried") for r in traps)
    assert all(r["kind"] == "trap" for r in rows)


def test_only_filter_tolerates_spaces_and_empty_entries(monkeypatch, tmp_path):
    # AGENTAMNESIA_ONLY is parsed once into a stripped set: " trap ,," used to
    # fail validation on the unstripped tokens
    args, home, calls = _stub_run(monkeypatch, tmp_path)
    monkeypatch.setenv("AGENTAMNESIA_ONLY", " trap ,,")
    recall.run(args)
    n_traps = len([q for q in recall.questions() if q["kind"] == "trap"])
    assert len(calls) == 2 + n_traps


def test_append_does_not_follow_a_planted_symlink(tmp_path):
    # a planted symlink at the results path must not redirect the private
    # append (O_NOFOLLOW); the atomic writer already refuses this
    target = tmp_path / "elsewhere.jsonl"
    f = tmp_path / "recall-session.jsonl"
    f.symlink_to(target)
    with pytest.raises(OSError):
        with recall._open_append_private(f) as fh:
            fh.write("x\n")
    assert not target.exists()


def test_append_tighten_survives_a_platform_without_fchmod(monkeypatch, tmp_path):
    # os.fchmod is Unix-only before Python 3.13 on Windows: the tighten step
    # must be skipped there, not crash the append
    import os

    monkeypatch.delattr(os, "fchmod")
    f = tmp_path / "r.jsonl"
    f.write_text("{}\n")
    os.chmod(f, 0o640)
    with recall._open_append_private(f) as fh:
        fh.write("{}\n")
    assert f.read_text() == "{}\n{}\n"
