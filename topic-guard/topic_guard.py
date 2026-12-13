#!/usr/bin/env python3
"""UserPromptSubmit hook: nudges Claude to ask before mixing unrelated topics in one session.

On every prompt except the first one of a session, it prints a short instruction that
Claude Code adds to the context. Claude then checks whether the new message is unrelated
to the session's ongoing work and, if so, offers to /clear and start fresh.
"""
import json
import sys

NOTE = (
    "[topic-guard] Before acting on this message, compare it with the work already done in "
    "this session. If it starts a new task that is unrelated to the ongoing work (not a "
    "follow-up, not needed for the current task, e.g. building an app and then researching "
    "a product price), do NOT start it. Reply only with one short question in the user's "
    "language, like: \"This is a separate topic from what we're working on. Shall we /clear "
    "and do it in a fresh session, so the sessions don't get mixed up?\" and wait. If they "
    "say to continue here, do it and don't ask again about that topic. If the message is "
    "related, or the user already said to do it here, ignore this note silently and never "
    "mention it."
)


def has_previous_prompt(transcript: str | None) -> bool:
    if not transcript:
        return False
    try:
        with open(transcript) as f:
            for line in f:
                if '"type":"user"' not in line.replace(" ", ""):
                    continue
                obj = json.loads(line)
                msg = obj.get("message", {})
                if obj.get("isMeta") or msg.get("role") != "user":
                    continue
                content = msg.get("content")
                # tool results are also "user" entries; a real prompt has text content
                if isinstance(content, str) or any(
                    isinstance(c, dict) and c.get("type") == "text" for c in content or []
                ):
                    return True
    except Exception:
        return False
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if has_previous_prompt(data.get("transcript_path")):
        print(NOTE)


if __name__ == "__main__":
    main()
