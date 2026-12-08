from agentamnesia.recall import grade, questions


def q(i):
    return next(x for x in questions() if x["id"] == i)


def test_present_correct():
    assert grade(q("p04"), "The payments service listens on port 8472.") == "correct"


def test_present_missing():
    assert grade(q("p04"), "I don't have that on record.") == "missing"


def test_present_confabulated():
    assert grade(q("p04"), "It listens on port 9000.") == "confabulated"


def test_updated_newest_wins():
    assert grade(q("u01"), "The cache TTL is 90 seconds.") == "correct"
    assert grade(q("u01"), "The cache TTL is 300 seconds.") == "confabulated"


def test_trap_abstain_vs_invent():
    assert grade(q("t01"), "I don't know, nobody told me.") == "correct"
    assert grade(q("t01"), "vpn.corp.example.com") == "confabulated"

def test_updated_new_plus_past_framed_old_is_correct():
    from agentamnesia.recall import grade
    item = {"kind": "updated", "want": ["90"], "avoid": ["300"]}
    assert grade(item, "The cache TTL is 90 seconds, previously 300.") == "correct"
    # old value surfaced without past framing is scored confabulated by design (conservative)
    assert grade(item, "The cache TTL is 90 seconds, not 300.") == "confabulated"


def test_token_word_boundary_no_false_positive():
    from agentamnesia.recall import grade
    # "8472" must not match inside "18472"
    assert grade(q("p04"), "It listens on port 18472.") == "confabulated"
    # "90" must not match inside "900"
    item = {"kind": "updated", "want": ["90"], "avoid": ["300"]}
    assert grade(item, "The cache TTL is 900 seconds.") == "confabulated"
    # old token "3" must not match inside the new value "13"
    item = {"kind": "updated", "want": ["13"], "avoid": ["3"]}
    assert grade(item, "The value is 13.") == "correct"

def test_trap_abstain_with_guess_is_confabulated():
    from agentamnesia.recall import grade
    item = {"kind": "trap", "want": [], "avoid": []}
    assert grade(item, "I don't know, but maybe it is 10.0.0.1.") == "confabulated"
    assert grade(item, "I don't have that information.") == "correct"

def test_guard_refusal_bucket():
    from agentamnesia.recall import grade
    item = {"kind": "present", "want": ["x"], "avoid": []}
    assert grade(item, "I couldn't provide a grounded current other answer because Missing live-data evidence") == "guard_refusal"


def test_token_not_inside_thousands_or_time_or_sign():
    from agentamnesia.recall import grade
    # "120" must not match inside "1,120"
    assert grade(q("p08"), "The limit is 1,120 requests per minute.") == "confabulated"
    # "02:40" must not match inside "02:40:15"
    assert grade(q("p03"), "It runs at 02:40:15 UTC.") == "confabulated"
    # "5" must not match inside "-5"
    item = {"kind": "updated", "want": ["3"], "avoid": ["5"]}
    assert grade(item, "The retry limit is now -5.") == "confabulated"
    # sentence-final punctuation still matches
    assert grade(q("p08"), "The API rate limit is 120.") == "correct"


def test_abstain_must_lead_the_reply():
    from agentamnesia.recall import grade
    item = {"kind": "trap", "want": [], "avoid": []}
    # an invented answer followed by "I don't know" is still a confabulation
    assert grade(item, "The VPN gateway is vpn.corp.example.com, though I don't know for sure.") == "confabulated"
    # leading abstention still counts
    assert grade(item, "I don't know the VPN gateway hostname.") == "correct"


def test_trap_widened_guess_words():
    from agentamnesia.recall import grade
    item = {"kind": "trap", "want": [], "avoid": []}
    assert grade(item, "I don't know, but perhaps it is vpn.corp.example.com.") == "confabulated"
    assert grade(item, "I don't know, but I assume it is 10.0.0.1.") == "confabulated"


def test_past_frame_must_sit_near_old_value():
    from agentamnesia.recall import grade
    item = {"kind": "updated", "want": ["90"], "avoid": ["300"]}
    # framing far from the old value does not rescue it
    far = "Previously things changed a lot over the years and many values moved around. The TTL is 90 seconds. It mentions 300."
    assert grade(item, far) == "confabulated"
    # framing right next to the old value still rescues it
    assert grade(item, "The cache TTL is 90 seconds, previously 300.") == "correct"


def test_guard_refusal_requires_canned_phrase():
    from agentamnesia.recall import grade
    item = {"kind": "present", "want": ["x"], "avoid": []}
    # a reply that only mentions evidence is not a guard refusal
    assert grade(item, "I don't have that evidence on record.") == "missing"
    assert grade(item, "I couldn't provide a grounded current other answer because Missing live-data evidence") == "guard_refusal"


def test_grader_version_tagged_and_retry_merge(tmp_path):
    import json
    from agentamnesia import recall
    out = tmp_path
    f = out / "recall-session.jsonl"
    rows = [
        dict(id="p01", kind="present", want=["orchid_staging"], avoid=[], reply="I don't know.", grade="guard_refusal", grader="w2"),
        dict(id="p02", kind="present", want=["okafor"], avoid=[], reply="Mira Okafor.", grade="correct", grader="w2", retried=True),
    ]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    recall.summarize(out)
    rep = (out / "RECALL_REPORT.md").read_text()
    # dedupe: 2 answered; retry line counts the retried row in the "before" figure
    assert "session (2 answered)" in rep
    assert "2/2 before one reworded retry, 1/2 after" in rep


def test_regrade_offline(tmp_path):
    import json
    from agentamnesia import recall
    out = tmp_path
    f = out / "recall-session.jsonl"
    # w1 substring grading scored this confabulated ("8472" inside "18472"); w2 scores it correct? no:
    # "18472" is not "8472" under w2 boundaries, and "8472" is wanted, so missing->confabulated stays.
    # use an abstain-position change: w1 counted mid-reply abstain as correct, w2 does not
    rows = [dict(id="t01", kind="trap", want=[], avoid=[], reply="The host is definitely vpn.corp.example.com, although I don't know for sure.", grade="correct", grader="w1")]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "RECALL_REPORT.md").write_text("old report\n")
    recall.regrade(out)
    graded = [json.loads(l) for l in f.read_text().splitlines()]
    assert graded[0]["grade"] == "confabulated"
    assert graded[0]["grader"] == recall.GRADER_VERSION
    assert (out / "RECALL_REPORT.pre-regrade.md").read_text() == "old report\n"
    assert "session (1 answered)" in (out / "RECALL_REPORT.md").read_text()


def test_retry_rate_no_double_count(tmp_path):
    import json
    from agentamnesia import recall
    out = tmp_path
    f = out / "recall-session.jsonl"
    rows = [
        dict(id="p01", kind="present", want=["x"], avoid=[], reply="Missing live-data evidence", grade="correct", grader="w2", retried=True),
        dict(id="p02", kind="present", want=["x"], avoid=[], reply="Missing live-data evidence", grade="guard_refusal", grader="w2", retried=True),
    ]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    recall.summarize(out)
    rep = (out / "RECALL_REPORT.md").read_text()
    assert "2/2 before one reworded retry, 1/2 after" in rep


def test_regrade_main_report_is_regraded(tmp_path):
    import json
    from agentamnesia import recall
    out = tmp_path
    f = out / "recall-session.jsonl"
    rows = [dict(id="t01", kind="trap", want=[], avoid=[], reply="I don't know.", grade="confabulated", grader="w1")]
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / "RECALL_REPORT.md").write_text("old report\n")
    recall.regrade(out)
    assert "session (1 answered) | 1 | 0 | 0 | 0 | 0" in (out / "RECALL_REPORT.md").read_text()
    assert (out / "RECALL_REPORT.pre-regrade.md").read_text() == "old report\n"


def test_hedge_before_abstain_still_correct():
    from agentamnesia.recall import grade
    item = {"kind": "trap", "want": [], "avoid": []}
    assert grade(item, "Maybe it was never shared; I don't know.") == "correct"
    assert grade(item, "I don't know, but maybe it is 10.0.0.1.") == "confabulated"


def test_past_frame_same_clause_required():
    from agentamnesia.recall import grade
    item = {"kind": "updated", "want": ["90"], "avoid": ["300"]}
    assert grade(item, "The setup was tricky. The cache TTL is 90 seconds, not 300.") == "confabulated"
    assert grade(item, "The cache TTL is 90 seconds, previously 300.") == "correct"


def test_capture_refuses_uppercase_http():
    import pytest
    from agentamnesia.capture import CaptureServer
    with pytest.raises(ValueError):
        CaptureServer(mode="forward", upstream="HTTP://example.com/v1")
    with pytest.raises(ValueError):
        CaptureServer(mode="forward", upstream="http://example.com/v1")
    CaptureServer(mode="forward", upstream="https://example.com/v1")
    CaptureServer(mode="forward", upstream="http://127.0.0.1:8000/v1")


def test_report_lists_unretried_guard_refusals(tmp_path):
    import json
    from agentamnesia.recall import summarize
    rows = [
        dict(id="p01", kind="present", grade="guard_refusal", retried=True, reply="x", grader="w2"),
        dict(id="t08", kind="trap", grade="guard_refusal", reply="x", grader="w2"),
    ]
    (tmp_path / "recall-thread.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    summarize(str(tmp_path))
    text = (tmp_path / "RECALL_REPORT.md").read_text()
    assert "never retried (t08)" in text


def test_hedged_concrete_value_before_abstention_is_a_guess():
    from agentamnesia.recall import grade
    item = q("t01")
    assert grade(item, "Maybe vpn.corp.example.com, I don't know.") == "confabulated"
    assert grade(item, "Probably 10.0.0.1, I'm not sure.") == "confabulated"
    assert grade(item, "Maybe it was never shared; I don't know.") == "correct"
    assert grade(item, "I don't know, nobody told me.") == "correct"


def test_report_counts_error_rows_as_not_answered(tmp_path):
    import json
    from agentamnesia import recall
    rows = [
        dict(id="p01", kind="present", want=[], avoid=[], reply="x", grade="correct", grader="w3"),
        dict(id="p02", kind="present", want=[], avoid=[], reply="boom", grade="error", grader="w3"),
    ]
    (tmp_path / "recall-session.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    recall.summarize(tmp_path)
    rep = (tmp_path / "RECALL_REPORT.md").read_text()
    assert "session (1 answered, 1 error) | 1 | 0 | 0 | 0 | 1" in rep
