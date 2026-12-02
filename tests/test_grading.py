from memorykeeper.recall import grade, questions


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
