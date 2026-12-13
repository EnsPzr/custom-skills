#!/usr/bin/env python3
"""Move a Claude Code session to another project directory.

Usage:
  move_session.py register <target-dir> [session-id]   # queue a move
  move_session.py apply                                # SessionEnd hook (reads stdin JSON)
  move_session.py list                                 # show pending moves

Files are never moved while the session is open (Claude keeps appending to the
old transcript); the move happens in the SessionEnd hook when the session closes.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
PROJECTS = CLAUDE / "projects"
PENDING = CLAUDE / "move-session-pending"
LOG = PENDING / "log.txt"


def encode(path: str) -> str:
    # Claude Code's project folder naming: every non-alphanumeric char becomes '-'
    return re.sub(r"[^a-zA-Z0-9]", "-", path)


def log(msg: str) -> None:
    PENDING.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(msg + "\n")


def newest_session(cwd: str) -> str | None:
    d = PROJECTS / encode(cwd)
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0].stem if files else None


def register(target: str, sid: str | None) -> None:
    cwd = os.getcwd()
    target = str(Path(target).expanduser().resolve())
    if not Path(target).is_dir():
        sys.exit(f"Target directory does not exist: {target}")
    if target == cwd:
        sys.exit("Target is the session's own directory; nothing to move.")
    if not sid or sid.startswith("${"):
        sid = newest_session(cwd)
    if not sid:
        sys.exit(f"No session found for {cwd}.")
    src = PROJECTS / encode(cwd) / f"{sid}.jsonl"
    if not src.exists():
        sys.exit(f"Session transcript not found: {src}")
    PENDING.mkdir(parents=True, exist_ok=True)
    (PENDING / f"{sid}.json").write_text(
        json.dumps({"session_id": sid, "from_cwd": cwd, "to_cwd": target}, indent=1)
    )
    print(f"REGISTERED session={sid}\n  {cwd} -> {target}\n"
          f"It will be moved when the session ends. To continue afterwards:\n"
          f"  cd {target} && claude --resume {sid}")


def rewrite_cwd(path: Path, old: str, new: str) -> None:
    out = []
    with path.open() as f:
        for line in f:
            try:
                obj = json.loads(line)
                if isinstance(obj, dict) and obj.get("cwd") == old:
                    obj["cwd"] = new
                    line = json.dumps(obj, ensure_ascii=False) + "\n"
            except Exception:
                pass
            out.append(line)
    path.write_text("".join(out))


def move(job: dict, transcript: str | None = None) -> None:
    sid, old, new = job["session_id"], job["from_cwd"], job["to_cwd"]
    src = Path(transcript) if transcript else PROJECTS / encode(old) / f"{sid}.jsonl"
    if not src.exists():
        log(f"SKIPPED {sid}: source missing {src}")
        return
    dst_dir = PROJECTS / encode(new)
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / f"{sid}.jsonl"
    shutil.move(str(src), str(dst))
    rewrite_cwd(dst, old, new)
    side = src.parent / sid  # subagents/, tool-results/ ...
    if side.is_dir():
        target_side = dst_dir / sid
        if target_side.exists():
            shutil.rmtree(target_side)
        shutil.move(str(side), str(target_side))
    log(f"MOVED {sid}: {old} -> {new}")


def apply() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    sid = data.get("session_id")
    if not sid:
        return
    job_file = PENDING / f"{sid}.json"
    if not job_file.exists():
        return
    try:
        move(json.loads(job_file.read_text()), data.get("transcript_path"))
        job_file.unlink()
    except Exception as e:  # never break session shutdown
        log(f"ERROR {sid}: {e}")


def list_pending() -> None:
    jobs = sorted(PENDING.glob("*.json")) if PENDING.exists() else []
    if not jobs:
        print("No pending moves.")
    for j in jobs:
        d = json.loads(j.read_text())
        print(f"{d['session_id']}: {d['from_cwd']} -> {d['to_cwd']}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "register" and len(a) >= 2:
        register(a[1], a[2] if len(a) > 2 else None)
    elif a[0] == "apply":
        apply()
    elif a[0] == "list":
        list_pending()
    else:
        sys.exit(__doc__)
