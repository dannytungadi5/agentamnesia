"""Smallest possible check: does session_id alone carry a fact into a new process?

Run twice against any OpenAI-compatible endpoint configured for OpenMinion:
    python examples/continuity_check.py tell
    python examples/continuity_check.py ask            # session_id only
    python examples/continuity_check.py ask THREAD_ID  # with the thread_id printed by "tell"
"""
import sys

from openminion import Agent

mode = sys.argv[1]
thread = sys.argv[2] if len(sys.argv) > 2 else None
text = "Remember: the staging database is orchid_staging. Reply OK." if mode == "tell" else "What is the staging database named?"
with Agent(name="aa-example", instructions="Answer in one short sentence. Do not call tools.", session_id="aa-example") as a:
    r = a.run(text, thread_id=thread)
    print("thread_id:", r.thread_id)
    print("reply:", r.text)
