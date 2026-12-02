"""One SDK turn in its own process, so every call is a real cross-process call.

Usage: python -m agentamnesia.worker SESSION MESSAGE [THREAD_ID|-] [MESSAGE2]
Prints one JSON line: {"reply", "thread_id", "reply2", "thread_id2"}.
"""
import json
import sys

from openminion import Agent


def main():
    session, message = sys.argv[1], sys.argv[2]
    thread = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
    message2 = sys.argv[4] if len(sys.argv) > 4 else None
    out = {}
    with Agent(name="agentamnesia", instructions="Answer in one short sentence. Do not call any tools; answer from the conversation context you are given.", session_id=session) as a:
        r = a.run(message, thread_id=thread, timeout_seconds=100)
        out.update(reply=r.text, thread_id=r.thread_id)
        if message2:
            r2 = a.run(message2, timeout_seconds=100)  # same process, no thread_id
            out.update(reply2=r2.text, thread_id2=r2.thread_id)
    print("MKJSON " + json.dumps(out))


if __name__ == "__main__":
    main()
