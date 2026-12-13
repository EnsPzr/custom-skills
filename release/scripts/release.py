#!/usr/bin/env python3
"""Tag-based release helper: find what to release, tag it, watch CI.

Usage:
  release.py plan                       # read-only: targets, last tags, what changed
  release.py tag <prefix> [patch|minor|major] [--dry-run]
  release.py watch <tag> [<tag> ...]    # wait for the CI runs of these tags (gh)

A "target" is a GitHub Actions workflow triggered by tags like `web-*` or `v*`; its tag
prefix is the part before `*`. New tags are <prefix>X.Y.Z, bumped from the highest
existing one, and only pushed when HEAD is already on the remote.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

IGNORE = re.compile(r"(\.md$|^docs/|^\.github/|release[^/]*\.sh$|^all\.sh$|\.DotSettings\.user$|^\.claude/)")
SEMVER = r"(\d+)\.(\d+)\.(\d+)"


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.rstrip()


def root() -> Path:
    return Path(git("rev-parse", "--show-toplevel"))


def workflow_targets(repo: Path) -> list[dict]:
    targets = []
    for wf in sorted((repo / ".github" / "workflows").glob("*.y*ml")):
        text = wf.read_text(errors="replace")
        m = re.search(r"^\s*tags:\s*(\[[^\]]*\]|(?:\n\s*-\s*.+)+)", text, re.M)
        if not m:
            continue
        pats = re.findall(r"['\"]?([^'\"\[\],\s-][^'\"\[\],\s]*|[^'\"\[\],\s]+)['\"]?", m.group(1).replace("- ", " "))
        dirs = set()
        for d in re.findall(r"(?:--file|-f)\s+\.?/?([^\s/]+)/[^\s]*Dockerfile", text):
            dirs.add(d)
        for d in re.findall(r"(?:context|working-directory):\s*['\"]?\.?/?([^\s'\"/]+)", text):
            if d not in (".", "${{"):
                dirs.add(d)
        for p in pats:
            if "*" not in p:
                continue
            prefix = p.split("*")[0]
            if prefix:
                targets.append({"prefix": prefix, "workflow": wf.name, "dirs": sorted(dirs)})
    return targets


def script_prefixes(repo: Path) -> list[dict]:
    out = []
    for s in sorted(repo.glob("*release*.sh")):
        m = re.search(r"^TAG_PREFIX=['\"]?([^'\"\s$]+)", s.read_text(errors="replace"), re.M)
        if m:
            out.append({"prefix": m.group(1), "workflow": None, "dirs": [], "script": s.name})
    return out


def tags_for(prefix: str) -> list[tuple[int, int, int]]:
    rx = re.compile("^" + re.escape(prefix) + SEMVER + "$")
    vs = []
    for t in git("tag", "--list").splitlines():
        m = rx.match(t)
        if m:
            vs.append(tuple(int(x) for x in m.groups()))
    return sorted(vs)


def last_tag(prefix: str) -> str | None:
    vs = tags_for(prefix)
    return f"{prefix}{'.'.join(map(str, vs[-1]))}" if vs else None


def changed_since(tag: str | None) -> list[str]:
    files = set()
    if tag:
        files |= set(git("diff", "--name-only", f"{tag}..HEAD").splitlines())
    files |= {l[3:].split(" -> ")[-1] for l in git("status", "--porcelain").splitlines() if l}
    return sorted(f for f in files if f)


def plan() -> None:
    repo = root()
    subprocess.run(["git", "fetch", "--tags", "--quiet"], capture_output=True)
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    upstream = git("rev-parse", "--abbrev-ref", "@{u}", check=False)
    dirty = [l for l in git("status", "--porcelain").splitlines() if l]
    ahead = git("rev-list", "--count", f"{upstream}..HEAD", check=False) if upstream else "?"
    print(f"repo: {repo}\nbranch: {branch} (upstream: {upstream or 'none'}, unpushed commits: {ahead})")
    print(f"uncommitted files: {len(dirty)}")
    for l in dirty[:30]:
        print(f"  {l}")

    targets = workflow_targets(repo)
    source = "workflows"
    if not targets:
        targets = script_prefixes(repo)
        source = "release scripts"
    if not targets:
        print("\nNo tag-triggered release found: committing and pushing is the whole release.")
        return

    all_dirs = {d for t in targets for d in t["dirs"]}
    print(f"\ntargets (from {source}):")
    for t in targets:
        lt = last_tag(t["prefix"])
        files = [f for f in changed_since(lt) if not IGNORE.search(f)]
        own = [f for f in files if any(f.startswith(d + "/") for d in t["dirs"])] if t["dirs"] else files
        shared = [f for f in files if t["dirs"] and not any(f.startswith(d + "/") for d in all_dirs)]
        status = "CHANGED" if own else ("SHARED-ONLY" if shared else "unchanged")
        print(f"- prefix={t['prefix']!r} last={lt or 'none'} {status}"
              f" workflow={t['workflow'] or t.get('script')} dirs={','.join(t['dirs']) or '(whole repo)'}")
        for f in own[:8]:
            print(f"    own: {f}")
        if len(own) > 8:
            print(f"    own: … +{len(own) - 8}")
        for f in shared[:5]:
            print(f"    shared: {f}")
        if len(shared) > 5:
            print(f"    shared: … +{len(shared) - 5}")


def bump(v: tuple[int, int, int], kind: str) -> tuple[int, int, int]:
    a, b, c = v
    return {"major": (a + 1, 0, 0), "minor": (a, b + 1, 0), "patch": (a, b, c + 1)}[kind]


def tag(prefix: str, kind: str, dry: bool) -> None:
    if kind not in ("patch", "minor", "major"):
        sys.exit("kind must be patch, minor or major")
    subprocess.run(["git", "fetch", "--tags", "--quiet"], capture_output=True)
    upstream = git("rev-parse", "--abbrev-ref", "@{u}", check=False)
    if not upstream:
        sys.exit("Branch has no upstream; push it first.")
    if git("rev-list", "--count", f"{upstream}..HEAD") != "0":
        sys.exit("HEAD has unpushed commits; push before tagging.")
    vs = tags_for(prefix)
    new = f"{prefix}{'.'.join(map(str, bump(vs[-1] if vs else (0, 0, 0), kind)))}"
    old = last_tag(prefix) or "none"
    if dry:
        print(f"DRY-RUN {old} -> {new}")
        return
    git("tag", new)
    remote = upstream.split("/")[0]
    git("push", remote, new)
    print(f"TAGGED {old} -> {new} (pushed to {remote})")


def watch(tags: list[str]) -> None:
    runs = {}
    deadline = time.time() + 120
    while len(runs) < len(tags) and time.time() < deadline:
        out = subprocess.run(
            ["gh", "run", "list", "--limit", "40", "--json", "databaseId,headBranch,workflowName,url"],
            capture_output=True, text=True)
        if out.returncode != 0:
            sys.exit(f"gh run list failed: {out.stderr.strip()}")
        for r in json.loads(out.stdout or "[]"):
            if r["headBranch"] in tags and r["headBranch"] not in runs:
                runs[r["headBranch"]] = r
        if len(runs) < len(tags):
            time.sleep(10)
    failed = False
    for t in tags:
        r = runs.get(t)
        if not r:
            print(f"✗ {t}: no CI run appeared within 2 minutes")
            failed = True
            continue
        res = subprocess.run(["gh", "run", "watch", str(r["databaseId"]), "--exit-status", "--interval", "20"],
                             capture_output=True, text=True)
        ok = res.returncode == 0
        failed |= not ok
        print(f"{'✓' if ok else '✗'} {t}: {r['workflowName']} {'succeeded' if ok else 'FAILED'} {r['url']}")
        if not ok:
            log = subprocess.run(["gh", "run", "view", str(r["databaseId"]), "--log-failed"],
                                 capture_output=True, text=True).stdout
            print("\n".join(log.splitlines()[-40:]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "plan":
        plan()
    elif a[0] == "tag" and len(a) >= 2:
        rest = [x for x in a[2:] if x != "--dry-run"]
        tag(a[1], rest[0] if rest else "patch", "--dry-run" in a)
    elif a[0] == "watch" and len(a) >= 2:
        watch(a[1:])
    else:
        sys.exit(__doc__)
