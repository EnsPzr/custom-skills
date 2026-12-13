---
name: move-session
description: Moves Claude Code session data (the .jsonl transcript plus subagents/tool-results) from the directory the session was started in to the actual project directory. Use it PROACTIVELY when the session was started somewhere else (e.g. ~ / home) and a new project was created in a subdirectory, or the work settled into one project directory. Also use it when the user asks to "move the session" or "put the history in the project folder".
---

# Move Session

Claude Code stores each session under `~/.claude/projects/<cwd-with-dashes>/<session-id>.jsonl`,
keyed by the directory the session was **started** in. If you start in home and build a
project in `~/development/x`, the history stays under home. This skill moves it to the
project's folder.

## When to run it on your own

- The session's cwd (e.g. `/Users/you`) differs from the project directory you actually
  worked in, and in this session you created a new project there or did the main work there.
- Run it once, after the project's first files are written; don't repeat it for the same session.
- Don't run it if the session was already started in the project directory. If the work was
  spread across several unrelated directories, ask the user first.

## How

The target directory must exist. Run:

```bash
python3 ~/.claude/skills/move-session/scripts/move_session.py register "<absolute-project-path>" "${CLAUDE_SESSION_ID}"
```

Run it from the session's start directory (the session cwd). If the Bash cwd has changed,
prefix it with `cd <session-cwd> &&`. If `${CLAUDE_SESSION_ID}` is not substituted, the script
picks the most recently updated session in that directory.

This command only **queues** the move. The files are moved when the session ends, by the
`SessionEnd` hook (`move_session.py apply`), because the open session keeps writing to the
old file. While moving, the `cwd` fields in the transcript are rewritten to the new directory.

Then tell the user briefly:
- when the session closes, its history moves to `<project>`,
- to continue: `cd <project> && claude --resume <session-id>` (or `claude -c`).

## Other commands

- `move_session.py list`: show pending moves
- Pending jobs and log: `~/.claude/move-session-pending/` (`log.txt`)
- Cancel a move: delete `~/.claude/move-session-pending/<session-id>.json`.
