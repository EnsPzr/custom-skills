# custom-skills

Custom [Claude Code](https://claude.com/claude-code) skills.

| Skill | What it does |
|---|---|
| [move-session](move-session/) | Moves a session's history from the directory it was started in to the project directory it actually worked on |

## Install

```bash
git clone https://github.com/<user>/custom-skills.git ~/development/custom-skills
ln -s ~/development/custom-skills/move-session ~/.claude/skills/move-session
```

### move-session: SessionEnd hook

`move-session` needs a `SessionEnd` hook, because it moves the files only after the session
closes. Add this to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/.claude/skills/move-session/scripts/move_session.py apply",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

How it works:

1. The session is started in `~`, and a project is created in `~/development/my-app`.
2. Claude runs the skill, which queues the move (`register`).
3. When the session closes, the hook moves `~/.claude/projects/-Users-you/<id>.jsonl` and its
   folder to `~/.claude/projects/-Users-you-development-my-app/`, and rewrites the `cwd` fields.
4. To continue: `cd ~/development/my-app && claude --resume <id>`

Requires Python 3.10+.
