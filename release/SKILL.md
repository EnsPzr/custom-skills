---
name: release
description: Commits, pushes and cuts a version (git tag) so CI deploys it, then watches the CI run. Use when the user says things like "commit push versiyon", "pushla ve sürüm çıkar", "versiyon at", "admini de yayına al", "deploy et", "release", "ship it" in a repo whose deploys are triggered by tags (e.g. `web-*`, `admin-*`, `v*`), or one with no tags where pushing is the release.
---

# Release

Tag-triggered deploys: a GitHub Actions workflow runs on tags like `web-*` or `v*`, and its
tag prefix is the part before `*` (`web-`, `admin-`, `v`). New tags are `<prefix>X.Y.Z`.
The helper finds the targets, computes the next tag and watches CI:

```bash
R=~/.claude/skills/release/scripts/release.py
python3 $R plan                         # read-only overview
python3 $R tag <prefix> [patch|minor|major] [--dry-run]
python3 $R watch <tag> [<tag> ...]      # wait for CI of these tags
```

Use this helper instead of the repo's own `*-release.sh` scripts: they differ per repo and
ask interactively.

## Steps

1. **Plan.** Run `plan` in the repo. It shows uncommitted files, unpushed commits and, for each
   target, the last tag and what changed since then:
   - `CHANGED`: files inside that app's folder changed: release it.
   - `SHARED-ONLY`: only shared code changed (e.g. a `*.Core` library). Release every
     target that uses it. If you can't tell which targets use it, ask.
   - `unchanged`: skip it, unless the user named it.
   If the user named targets ("admini de yayına al", "zemtur ve stm"), release exactly those.
   If they said only "push" or "commit", stop after that step.
2. **Commit** (skip if the user said "commit atma" or already pushed). Review `git status`
   and `git diff`. Don't commit secrets (`.env`, keys), build outputs, binaries, local IDE files
   or unrelated scratch notes; if unsure about a file, leave it out and mention it. Follow the
   repo's commit message style (`git log --oneline -10`) and end the message with the
   attribution line from the system prompt, if there is one. Commit to the current branch.
3. **Push** the branch (`git push`). Never force-push. If the push is rejected, pull/rebase
   first and say what came in.
4. **Tag** each target: `release.py tag <prefix> patch`. Use `minor`/`major` only when the user
   asks or the change is clearly a new feature set they asked to version that way. `tag`
   refuses if HEAD isn't pushed; it pushes only the new tag. Never delete or move a tag.
5. **Watch** with a single background command for all new tags:
   `python3 $R watch <tag1> <tag2> …` (run it in the background; don't poll in a loop). When
   it finishes, report each tag ✓/✗ with the run URL; on failure, show the failing log lines
   it printed and propose a fix. Don't re-tag until the user agrees.
6. **Report** in a few lines: commit (hash + message), tags (`old → new`), CI result.

If `plan` says there is no tag-triggered release, committing and pushing is the release; if
the repo deploys some other way (e.g. a script the user always runs), ask once.
