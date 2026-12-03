# YouTube title (pick one)

1. Your agent forgot what you told it. Here's proof. (AgentAmnesia)
2. session_id does NOT give your agent memory - 0/10 facts recalled (AgentAmnesia demo)
3. I measured my agent's memory. It forgot everything. (AgentAmnesia)

# Description

Tell an OpenMinion agent a fact, start a new process with the same session_id, and ask for it back. It says it has no record.

AgentAmnesia is a free, open-source harness that measures exactly this - no model guessing, just a capture server counting how many model requests actually carry your fact.

What the audit found on OpenMinion 0.1.24:
- session_id alone across processes: FAIL (0/10 facts recalled)
- Same Agent object, second run() without thread_id: FAIL
- thread_id passed explicitly: PASS (9/10 facts recalled)
- CLI needs --resume to continue a session
- Auto-memory writes decisions, not the user's stated fact
- Correct a fact and deepseek-v4-flash still answers the old value 6/10 times (model-specific: glm-5.3-flash and kimi-k3 did not show this in our runs)

All six confirmed issues were reported upstream, each with a fix PR:
#941/#942 resume option for Agent.run()
#943/#945 timeout errors carrying thread_id
#944/#946 foreign thread_id validation
#950/#951 stale re-supersede crash (SQLite)
#952/#953 cancel errors carrying thread_id
#954/#955 same crash on the Postgres store

Run it on your own agent in about a minute:
  pip install -e .
  python -m agentamnesia.cli audit --out out

Repo: https://github.com/dannytungadi5/agentamnesia
Upstream: https://github.com/openminion/openminion
Free, MIT licensed. Built for the Cortensor hackathon.

Chapters:
0:00 Your agent forgot
0:07 The audit (real output)
0:30 Recall test: 0/10 vs 9/10
0:48 Reported upstream: 6 issues + 6 fix PRs
1:01 Run it yourself
