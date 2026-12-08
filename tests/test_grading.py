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
