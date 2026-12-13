---
name: find-session
description: Finds a past Claude Code session by keywords across all projects and tells the user how to resume it. Use when the user asks which session something was done in, can't find an old session, or refers to earlier work ("the session where we installed X", "we did SEO in some session", "was that in this session?").
---

# Find Session

Searches every transcript under `~/.claude/projects/` and prints the matching sessions with
their directory, date, title, a snippet and the exact resume command.

## How

Pick 1–3 distinctive keywords from what the user remembers (product names, domains, file
names, unusual words). Every term must appear in a session. Case and Turkish characters are
ignored (`sunucu` matches `Sunucu`, `şifre` matches `sifre`).

```bash
python3 ~/.claude/skills/find-session/scripts/find_session.py <term> [<term> ...]
```

Options:
- `--project <part>`: only projects whose path contains it (e.g. `--project StmTur`)
- `--all`: also search tool calls and their output (slower, noisier; use it when the
  default search finds nothing)
- `--limit N`: number of results (default 8)

## Reading the results

- Results are ranked by hit count, then recency. The current session usually shows up too;
  skip it unless the user asked about it.
- If there are too many results, add a more specific term or `--project`. If there are
  none, try synonyms, the other language (Turkish/English) or `--all`.
- Answer with the one or two most likely sessions: their title, date and directory, plus the
  command to run, e.g. `cd ~/development/x && claude --resume <id>`. If the user wants to
  know whether something happened *in this session*, say so directly instead.
