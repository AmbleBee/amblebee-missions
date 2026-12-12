"""Each mission's history: what was done to it, when, by whom and why.

Two sources, shown together, newest first:
  - Saves made in Mission Management: every save, delete and bulk change is noted in .mission-edits/history.jsonl
    (this computer's own; never committed) with the time, who, the reason typed and the lines that changed. That
    covers work that isn't committed yet, and keeps the reason for each separate save.
  - Commits: git's log for the file, with the commit's subject and, from the intake's Publish commits, the
    "Edit reasons:" line for this mission.

A commit's reasons are only shown when no save noted here led up to it (they'd repeat), so missions edited before this
existed, or in a text editor, still show why.
"""
import datetime
import difflib
import json
import os
import re
import subprocess
from pathlib import Path

import yaml

LOG_NAME = "history.jsonl"
MAX_BYTES = 4_000_000          # past this, older entries are dropped (the newest KEEP_LINES stay)
KEEP_LINES = 8000
DIFF_LINES = 200               # a save's change is kept up to this many diff lines
COMMITS = 40                   # how far back git's log is read for one mission
_name = {}


def log_path(root):
    return Path(root) / ".mission-edits" / LOG_NAME


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


def who_here(root):
    """Who's saving when Mission Management runs on its own: git's user.name, else this computer's user."""
    if root not in _name:
        try:
            got = subprocess.run(["git", "-C", str(root), "config", "user.name"], capture_output=True, text=True,
                                 timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            got = ""
        _name[root] = got or os.environ.get("USER") or os.environ.get("USERNAME") or ""
    return _name[root]


def changed_fields(before, after):
    """The mission's top-level fields that differ: ["about", "description"]."""
    def load(t):
        try:
            d = yaml.safe_load(t or "") or {}
        except yaml.YAMLError:
            return {}
        return d if isinstance(d, dict) else {}
    a, b = load(before), load(after)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def _diff(before, after):
    lines = list(difflib.unified_diff((before or "").splitlines(), (after or "").splitlines(), "before", "after",
                                      lineterm="", n=2))[2:]
    return lines[:DIFF_LINES], len(lines) > DIFF_LINES


def record(root, rel, action, reason="", who="", before="", after=""):
    """Note one change to missions/<pack>/<id>.yaml. action: created, edited, deleted. Never raises: a note that
    can't be written never undoes the save."""
    try:
        diff, cut = _diff(before, after)
        entry = {"at": _now(), "file": rel, "action": action, "reason": str(reason or "").strip()[:300],
                 "who": str(who or "").strip()[:80], "fields": changed_fields(before, after), "diff": diff}
        if cut:
            entry["cut"] = True
        f = log_path(root)
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if f.stat().st_size > MAX_BYTES:
            lines = f.read_text(encoding="utf-8").splitlines()[-KEEP_LINES:]
            tmp = f.with_name(f".{LOG_NAME}.tmp")
            tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(tmp, f)
    except (OSError, TypeError, ValueError):
        pass


def record_idea(root, rel, idea, who=""):
    """The idea a new mission was written from, as the first line of its story: dated the day the idea was added
    (so it sorts before the save that created the mission), with its text and notes. Never raises."""
    try:
        text = " ".join(str(idea.get("text") or "").split())[:200]
        if not text:
            return
        try:
            d = datetime.date.fromisoformat(str(idea.get("added") or "")[:10])
            at = datetime.datetime(d.year, d.month, d.day, 9, 0).astimezone().isoformat(timespec="milliseconds")
        except ValueError:
            at = _now()
        entry = {"at": at, "file": rel, "action": "idea", "reason": text, "notes": str(idea.get("notes") or "").strip()[:2000],
                 "who": str(who or "").strip()[:80], "fields": [], "diff": []}
        f = log_path(root)
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError, AttributeError):
        pass


def _local(root, rels):
    f = log_path(root)
    if not f.exists():
        return []
    out = []
    try:
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("file") in rels:
                out.append(e)
    except OSError:
        return []
    return out


def _git(root, *args):
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


REASON_LINE = re.compile(r"^- ([a-z0-9-]+/[a-z0-9-]+): (.+)$")


def _commits(root, rel):
    """[{sha, at, who, subject, file, reasons}] newest first, following the file through renames."""
    out = _git(root, "log", "--follow", f"-n{COMMITS}", "--format=%x1e%H%x1f%aI%x1f%an%x1f%s%x1f%b%x1f", "--name-only",
               "--", rel)
    if not out:
        return []
    commits = []
    for chunk in out.split("\x1e")[1:]:
        parts = chunk.split("\x1f")
        if len(parts) < 6:
            continue
        sha, at, who, subject, body, names = parts[:6]
        path = next((n.strip() for n in names.splitlines() if n.strip()), rel)
        key = path[len("missions/"):-len(".yaml")] if path.startswith("missions/") and path.endswith(".yaml") else path
        reasons = ""
        if "Edit reasons:" in body:
            for line in body.split("Edit reasons:", 1)[1].splitlines():
                m = REASON_LINE.match(line.strip())
                if m and m.group(1) == key:
                    reasons = m.group(2).strip()
        commits.append({"sha": sha, "at": at, "who": who, "subject": subject.strip(), "file": path, "reasons": reasons})
    return commits


def _when(s):
    try:
        t = datetime.datetime.fromisoformat(s)
        return t if t.tzinfo else t.astimezone()
    except (TypeError, ValueError):
        return None


def for_mission(root, pack, mid):
    """Everything known about one mission, newest first:
    {"entries": [...], "uncommitted": n, "shallow": bool}. Each entry is a save ("kind": "save") or a commit
    ("kind": "commit")."""
    rel = f"missions/{pack}/{mid}.yaml"
    commits = _commits(root, rel)
    rels = {rel} | {c["file"] for c in commits}           # its older names too, when it was moved or renamed
    saves = _local(root, rels)
    slack = datetime.timedelta(seconds=1)                # git keeps whole seconds; a save is noted to the millisecond
    last_commit = max((_when(c["at"]) + slack for c in commits if _when(c["at"])), default=None)
    entries = []
    for s in saves:
        t = _when(s.get("at"))
        entries.append({"kind": "save", "at": s.get("at"), "who": s.get("who", ""), "action": s.get("action", "edited"),
                        "reason": s.get("reason", ""), "notes": s.get("notes", ""), "fields": s.get("fields", []), "diff": s.get("diff", []),
                        "cut": bool(s.get("cut")), "file": s.get("file"),
                        "committed": bool(last_commit and t and t <= last_commit)})
    times = sorted(_when(c["at"]) for c in commits if _when(c["at"]))
    for c in commits:
        t = _when(c["at"])
        before = max((x for x in times if t and x < t), default=None)
        led_up = any(_when(s.get("at")) and t and (before is None or _when(s["at"]) > before + slack)
                     and _when(s["at"]) <= t + slack for s in saves)
        entries.append({"kind": "commit", "at": c["at"], "who": c["who"], "subject": c["subject"], "sha": c["sha"],
                        "file": c["file"], "reasons": "" if led_up else c["reasons"]})
    far = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)
    entries.sort(key=lambda e: _when(e["at"]) or far, reverse=True)
    shallow = (_git(root, "rev-parse", "--is-shallow-repository") or "").strip() == "true"
    return {"entries": entries, "uncommitted": sum(1 for e in entries if e["kind"] == "save" and not e["committed"]),
            "shallow": shallow, "more": len(commits) >= COMMITS}


SHA = re.compile(r"^[0-9a-f]{7,40}$")


def commit_diff(root, sha, rel):
    """The lines one commit changed in one mission file."""
    if not SHA.match(sha or "") or not re.match(r"^missions/[a-z0-9-]+/[a-z0-9-]+\.yaml$", rel or ""):
        return None
    out = _git(root, "show", "--format=", "--unified=2", sha, "--", rel)
    if out is None:
        return None
    lines = out.splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("@@")), len(lines))
    lines = lines[start:]
    return {"diff": lines[:DIFF_LINES * 2], "cut": len(lines) > DIFF_LINES * 2}
