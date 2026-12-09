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
    home = tmp_path / "h"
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
