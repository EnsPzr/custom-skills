#!/usr/bin/env python3
"""Search all Claude Code sessions for keywords and print how to resume them.

Usage:
  find_session.py <term> [<term> ...] [--project <path-part>] [--limit N] [--all]

Every term must appear in the session (AND). Matching ignores case and Turkish
characters (s/ş, i/ı/İ, g/ğ, u/ü, o/ö, c/ç). By default only what the user typed and
Claude's text replies are searched; --all also searches tool input/output.
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
PROJECTS = CLAUDE / "projects"

FOLD = str.maketrans("şŞıİğĞüÜöÖçÇâÂîÎûÛ", "ssiigguuoocc" + "aaiiuu")
VARIANTS = {"s": "sşSŞ", "i": "iıIİ", "g": "gğGĞ", "u": "uüUÜ", "o": "oöOÖ", "c": "cçCÇ"}


def fold(s: str) -> str:
    return s.translate(FOLD).lower()


def raw_regex(term: str) -> re.Pattern:
    """Byte regex matching the term in raw UTF-8 JSONL, case/Turkish-insensitive."""
    parts = []
    for ch in fold(term):
        alts = VARIANTS.get(ch, ch + ch.upper())
        opts = sorted({re.escape(a.encode()) for a in alts}, key=len, reverse=True)
        parts.append(b"(?:" + b"|".join(opts) + b")")
    return re.compile(b"".join(parts))


def texts(obj: dict, include_tools: bool):
    t = obj.get("type")
    if t == "ai-title":
        yield "title", obj.get("aiTitle", "")
        return
    if t == "custom-title":
        yield "title", obj.get("customTitle", "")
        return
    if t not in ("user", "assistant") or obj.get("isMeta"):
        return
    content = (obj.get("message") or {}).get("content")
    if isinstance(content, str):
        yield t, content
        return
    for c in content or []:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "text":
            yield t, c.get("text", "")
        elif include_tools and c.get("type") in ("tool_use", "tool_result"):
            yield "tool", json.dumps(c.get("input") or c.get("content"), ensure_ascii=False)


def is_prompt(kind: str, text: str) -> bool:
    return kind == "user" and not text.lstrip().startswith("<")


def scan(path: Path, terms: list[str], include_tools: bool):
    hits = {t: 0 for t in terms}
    cwd = title = first_prompt = snippet = None
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except Exception:
                continue
            cwd = cwd or obj.get("cwd")
            for kind, text in texts(obj, include_tools):
                if not text:
                    continue
                if kind == "title":
                    title = text
                if first_prompt is None and is_prompt(kind, text):
                    first_prompt = text
                ft = fold(text)
                found = [t for t in terms if t in ft]
                for t in found:
                    hits[t] += ft.count(t)
                if found and snippet is None and kind != "tool":
                    i = ft.find(found[0])
                    snippet = text[max(0, i - 60): i + 100]
    if not all(hits.values()):
        return None
    return {
        "score": sum(hits.values()),
        "cwd": cwd,
        "title": title,
        "first": first_prompt,
        "snippet": snippet,
    }


def short(s: str | None, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("terms", nargs="+")
    ap.add_argument("--project", help="only projects whose path contains this")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--all", action="store_true", help="also search tool calls/results")
    a = ap.parse_args()

    terms = [fold(t) for t in a.terms]
    regexes = [raw_regex(t) for t in a.terms]
    proj_filter = fold(a.project) if a.project else None

    results = []
    for path in PROJECTS.glob("*/*.jsonl"):
        name = path.parent.name
        if proj_filter and proj_filter not in fold(name.replace("-", "/")):
            continue
        if not proj_filter and "observer-sessions" in name:  # claude-mem's internal sessions
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if not all(r.search(raw) for r in regexes):  # fast prefilter
            continue
        r = scan(path, terms, a.all)
        if r:
            r["id"] = path.stem
            r["mtime"] = path.stat().st_mtime
            r["cwd"] = r["cwd"] or path.parent.name
            results.append(r)

    if not results:
        print("No matching session found." + ("" if a.all else " Try --all to search tool output too."))
        return
    results.sort(key=lambda r: (r["score"], r["mtime"]), reverse=True)
    home = str(Path.home())
    for r in results[: a.limit]:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["mtime"]))
        cwd = r["cwd"].replace(home, "~", 1) if r["cwd"].startswith(home) else r["cwd"]
        print(f"■ {short(r['title'] or r['first'], 90)}")
        print(f"  {when} · {cwd} · {r['score']} hits")
        if r["snippet"]:
            print(f"  “{short(r['snippet'], 150)}”")
        print(f"  cd {cwd} && claude --resume {r['id']}\n")
    if len(results) > a.limit:
        print(f"(+{len(results) - a.limit} more; use --limit)")


if __name__ == "__main__":
    main()
