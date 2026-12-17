"""AmbleBee Mission Management: start a pack repo from nothing, see how balanced each pack is, and write,
check and publish missions in the browser.

    python tools/mission_management                     # the repo this folder is in, or the folder you're in
    python tools/mission_management --repo ~/my-packs   # any folder: an existing pack repo, or an empty one

Then open the link it prints. Ctrl+C stops it.

Zero to hero
  - Point it at an empty folder (or a pack repo with pieces missing) and it walks you through setup: it adds
    only what's missing (catalog.yaml, the field reference, a template, the checker and a GitHub check that
    runs on every push) and never overwrites a file.
  - "New pack" makes a pack folder and its pack.yaml: a state, a city, or a theme like Oregon Waterfalls.
  - Settings: what counts as balanced lives in scoring.yaml next to the manager (made from
    scoring.default.yaml on first run). It's yours, git ignores it, and each pack can have its own exceptions.
  - "Scan for problems" runs every check the build would, over the whole repo.

What it does
  - Dashboard: indoor/outdoor, cheap/pricier, date/adventure and theme coverage for every pack,
    a gap finder for the packs furthest out of balance, and every mission with its dates.
  - Editing: every field of a mission in a form, or the file itself in YAML mode (for comments and anything
    the form doesn't cover). Every save shows you exactly which lines will change first, and a change that
    would fail tools/check_missions.py isn't saved; you see why instead.
  - Needs attention: drafts, pins still to verify, missions not checked in six months, expired cautions, reminders that have come due,
    missing themes or "About this place", fields written twice, and anything failing a check.
  - Publishing: untick Draft, set Last checked to today and save; the save adds `released` for you.
  - Saving writes the YAML file in missions/ directly. Fields you didn't touch keep their exact lines
    (comments included), so `git diff` shows only what you changed. Commit and push as usual.

Safety (docs/systems/mission-manager.md)
  - It listens on this computer only (127.0.0.1). To use it from another device, start it with
    AMBLE_BIND=0.0.0.0 on purpose; the Same Wi-Fi and Tailscale links are printed then.
  - Every run makes a random key, and every request must carry it. The start-up link has it (?key=...); the page
    keeps it for that tab and takes it out of the address bar. Without it the page shows nothing and nothing
    can be saved. Lock can swap in a key that's easier to type on another device; removing it goes back to the
    start-up key, never to "no key".
  - Unless AMBLE_BIND was set on purpose, requests that name any other host than this computer are refused, so a
    web page can't reach it through a DNS trick (add names you really use to AMBLE_HOST).
  - Changes need a JSON body (as the page sends), so another site can't post a plain form to it.
  - On a server (AmbleBee Intake runs it inside its admin panel), these settings come from the environment:
    AMBLE_BIND (address to listen on), AMBLE_PORT (one fixed port), AMBLE_LOCK (a key every request must carry;
    the page can't change or remove it, Lock and Stop are hidden, and the key is never printed).
  - If a file changed on disk after you opened it (say you edited it in VSCodium), the save is refused
    so neither change gets lost. Reload the mission and redo the edit.
"""
import datetime
import difflib
import hashlib
import http.server
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))            # everything the manager needs sits next to this file

import yaml  # noqa: E402

import amble_checks as lib  # noqa: E402
import coverage  # noqa: E402
import extras  # noqa: E402
import history  # noqa: E402
import linkcheck  # noqa: E402
import scoring  # noqa: E402
import search  # noqa: E402
import theme_hints  # noqa: E402
import setup_repo  # noqa: E402
from writer import chunks, comments_in, dump_mission, same_data  # noqa: E402

ROOT = MISSIONS = None    # set by use_repo() at startup


def use_repo(path):
    global ROOT, MISSIONS
    ROOT = Path(path).expanduser().resolve()
    MISSIONS = ROOT / "missions"
    linkcheck.OK_FILE = MISSIONS / "links-ok.yaml"


# Files the manager writes that only mean something on this computer, so they stay out of git.
PRIVATE = ("missions/links-ok.yaml", ".mission-edits/")


def default_repo():
    """The repo to open when none is named: the one the manager sits in (tools/mission_management/ in a pack
    repo), else the folder you started it from."""
    inside = HERE.parent.parent
    if (inside / "missions" / "catalog.yaml").exists():
        return inside
    return Path.cwd()


def ready():
    return (MISSIONS / "catalog.yaml").exists()

PORTS = range(int(os.environ["AMBLE_PORT"]), int(os.environ["AMBLE_PORT"]) + 1) if os.environ.get("AMBLE_PORT") \
    else range(8812, 8822)
BIND_SET = "AMBLE_BIND" in os.environ        # chosen on purpose (a server, or AMBLE_BIND=0.0.0.0 for other devices)
BIND = os.environ.get("AMBLE_BIND", "127.0.0.1")
FIXED_KEY = os.environ.get("AMBLE_LOCK", "")   # set by the server it runs on (see Safety above); the page can't change it
# Behind a server (AmbleBee Intake), every save needs a reason: it's shown on Publish and goes in the commit. Run on
# your own computer, the reason is optional: it's kept in the mission's History either way.
NEED_WHY = bool(FIXED_KEY)
START_KEY = FIXED_KEY or secrets.token_urlsafe(16)   # never empty: every request needs a key
LOCK = {"key": START_KEY}  # Lock can swap in an easier key for other devices; it goes back to START_KEY, never to none
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SERVER = None
FOLDED = ("description", "about")

# The theme chips, grouped the way _template.yaml groups them.
THEME_GROUPS = {
    "Outdoors": ["views", "hiking", "walks", "waterfalls", "beach", "lakes-rivers", "mountains", "deserts",
                 "swimming", "boating", "caves", "rocks-fossils", "forests", "parks", "wildlife", "gardens",
                 "stars", "biking", "picnic", "sunsets"],
    "Culture": ["history", "museums", "science", "art", "architecture", "vehicles", "spooky"],
    "Fun": ["food", "drinks", "markets", "movies", "shows", "games", "thrills", "quirky", "holidays", "road-trips"],
    "Feel": ["playful", "romantic", "relaxing", "small-towns", "make-something"],
}


# ---------- reading ----------

def mission_path(pack, mid):
    return MISSIONS / pack / f"{mid}.yaml"


def version_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def for_form(data):
    """The file's data as the editor shows it: dates as text, paragraphs separated by a blank line."""
    out = {}
    for k, v in data.items():
        if hasattr(v, "isoformat"):
            v = v.isoformat()[:10]
        elif k == "skip_check" and isinstance(v, list):    # a skip's until date, as text like the other dates
            v = [{**e, "until": e["until"].isoformat()[:10]} if isinstance(e, dict) and hasattr(e.get("until"), "isoformat") else e
                 for e in v]
        elif k in FOLDED and isinstance(v, str):
            v = "\n\n".join(p.strip() for p in v.strip().split("\n"))
        out[k] = v
    return out


def git_changes():
    """Files changed since the last commit (everything git would show you), or None outside a git checkout."""
    try:
        top = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    if top.returncode or out.returncode:
        return None
    try:
        under = ROOT.relative_to(Path(top.stdout.strip()).resolve()).as_posix()
    except ValueError:
        under = "."
    under = "" if under == "." else under      # "" when the manager's repo is the git repo itself
    files = []
    for line in out.stdout.splitlines():
        st, path = line[:2], line[3:].split(" -> ")[-1].strip('"')
        kind = "new" if "?" in st or "A" in st else "deleted" if "D" in st else "changed"
        rel = path[len(under) + 1:] if under and path.startswith(under + "/") else path
        m = re.fullmatch(r"missions/([a-z0-9][a-z0-9-]*)/([a-z0-9][a-z0-9-]*)\.yaml", rel)
        files.append({"path": path, "kind": kind, **({"pack": m.group(1), "id": m.group(2)} if m and kind != "deleted" else {})})
    return {"files": files}


_remote_live = {}    # (commit, path): GitHub's copy at that commit is live (not a draft)


def _cat_files(sha, paths):
    """The text of each path at commit `sha` (None where it doesn't exist), in one `git cat-file --batch` call."""
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input="".join(f"{sha}:{p}\n" for p in paths).encode(),
                       capture_output=True, timeout=30)
    data, at, out = r.stdout, 0, []
    for _ in paths:
        end = data.index(b"\n", at)
        head = data[at:end].split()
        at = end + 1
        if len(head) == 3 and head[1] == b"blob":
            size = int(head[2])
            out.append(data[at:at + size].decode("utf-8", "replace"))
            at += size + 1
        else:                       # "<name> missing" (not on GitHub yet)
            out.append(None)
    return out


def publish_states():
    """Missions whose file here differs from GitHub's copy: {"pack/id": "waiting" | "edits"}.

    "edits": GitHub already has it live (not a draft), so the site shows the old version until a push.
    "waiting": GitHub doesn't have it, or only as a draft, so it isn't on the site yet.
    Compared with what's been pushed (the upstream branch, as of the last fetch), so a commit that isn't pushed
    still counts as waiting. Changes that are only on GitHub (fetched but not pulled) don't count.
    Drafts here are left to the editor: a draft is a draft, whatever GitHub has."""
    def git(*args):
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=5)
        return r.stdout if r.returncode == 0 else None
    try:
        if git("rev-parse", "--is-inside-work-tree") is None:
            return {}
        up = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        ref = up.strip() if up else "HEAD"
        base = (git("merge-base", "HEAD", ref) or "").strip() or ref
        changed = set((git("diff", "--relative", "--name-only", base, "--", "missions/") or "").split())
        changed |= set((git("ls-files", "--others", "--exclude-standard", "--", "missions/") or "").split())
        out, todo = {}, []
        for rel in sorted(changed):
            m = re.fullmatch(r"missions/([a-z0-9][a-z0-9-]*)/([a-z0-9][a-z0-9-]*)\.yaml", rel)
            if m and m.group(2) != "pack" and (ROOT / rel).exists():
                todo.append((rel, f"{m.group(1)}/{m.group(2)}"))
        # whether GitHub's copy is live: one git call for all of them (not one per file: with hundreds waiting, that
        # alone took seconds on every list reload), and remembered per commit, since a commit's files never change
        sha = (git("rev-parse", ref) or "").strip()
        prefix = (git("rev-parse", "--show-prefix") or "").strip()
        ask = [rel for rel, _ in todo if (sha, rel) not in _remote_live]
        if ask and sha:
            for rel, text in zip(ask, _cat_files(sha, [prefix + rel for rel in ask])):
                try:
                    _remote_live[(sha, rel)] = text is not None and not (yaml.safe_load(text) or {}).get("draft")
                except yaml.YAMLError:
                    _remote_live[(sha, rel)] = False
        for rel, key in todo:
            out[key] = "edits" if _remote_live.get((sha, rel)) else "waiting"
        return out
    except (OSError, subprocess.SubprocessError):
        return {}


def regions_info():
    """Countries and which pack is in which (INT-28), from .mission-edits/regions.json, which AmbleBee Intake writes into
    its copy of the repo. Run on your own computer there's no such file: no Country select, and nothing else changes."""
    try:
        got = json.loads((ROOT / ".mission-edits" / "regions.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) and isinstance(got.get("packs"), dict) else None
    except (OSError, ValueError):
        return None


def programs_info():
    """Programs (docs/systems/programs.md), from .mission-edits/programs.json, which AmbleBee Intake writes into its copy of the
    repo: {"programs": [{id, name, live}], "members": {program id: [mission ids]}} for the ones not live yet. Run on
    your own computer there's no such file, so the editor has no Programs chips and `programs` lines are left as they are."""
    try:
        got = json.loads((ROOT / ".mission-edits" / "programs.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) and isinstance(got.get("programs"), list) else None
    except (OSError, ValueError):
        return None


STOP = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}


def similar(q, pack=""):
    """"Is this already a mission?" for the Ideas page: missions (drafts too) and ideas in `pack` (every pack when it's
    blank) ranked by how much of the idea they share, rare words counting most (search.dupe_rank)."""
    words = search.dupe_words(q)
    if not words:
        return {"missions": [], "ideas": []}
    preps, info = {}, {}
    for rel, f in _mission_files().items():
        try:
            data = file_facts(f)[0]
            st = f.stat()
        except (OSError, yaml.YAMLError):
            continue
        if isinstance(data, dict):
            key = f"{f.parent.name}/{f.stem}"
            preps[key] = search.prepared(key, (st.st_mtime_ns, st.st_size), data)
            info[key] = (str(data.get("name") or f.stem), bool(data.get("draft")))
    keep = [k for k in preps if not pack or k.split("/")[0] == pack]
    missions = [{"key": k, "name": info[k][0], "draft": info[k][1], "score": sc, "found": 1, "rank": 0, **where}
                for k, sc, where in search.dupe_rank(words, preps, keep)]
    try:
        its = extras.load_ideas(ROOT)
    except ValueError:
        its = []
    ideas = []
    iprep = {("idea", i): [(lb, top, t, search.fold(t)) for lb, top, t in search.fields({"text": x.get("text"), "notes": x.get("notes")})]
             for i, x in enumerate(its) if not pack or (x.get("pack") or "") in (pack, "")}
    for (_, i), sc, where in search.dupe_rank(words, {**preps, **iprep}, list(iprep)):
        x = its[i]
        ideas.append({"i": i, "name": x.get("text"), "pack": x.get("pack") or "", "done": bool(x.get("done")), "score": sc, **where})
    return {"missions": missions, "ideas": ideas}


def search_all(q, loose=False):
    """Every mission (drafts and Hidden packs too) and idea that matches `q`, with where it matched (search.py).
    loose: "is this already a mission?" while typing an idea: small words are dropped and two of the rest are enough."""
    if loose:
        q = " ".join(w for w in q.split() if len(w) > 2 and w.lower() not in STOP)
    pats = search.parse(q)
    need = min(len(pats), 2) if loose else None
    if not pats:
        return {"missions": [], "ideas": []}
    found = []
    for rel, f in _mission_files().items():
        try:
            data = file_facts(f)[0]
            st = f.stat()
        except (OSError, yaml.YAMLError):
            continue
        if isinstance(data, dict):
            key = f"{f.parent.name}/{f.stem}"
            hit = search.match(pats, search.prepared(key, (st.st_mtime_ns, st.st_size), data), need, q)
            if hit:
                found.append({"key": key, "name": str(data.get("name") or f.stem), "draft": bool(data.get("draft")), **hit})
    found.sort(key=search.order)          # names first: see search.name_tier
    names = {}
    for h in found:                       # the pack's name, for AmbleBee Intake's Search page
        pack = h["key"].split("/")[0]
        if pack not in names:
            try:
                names[pack] = str((yaml.safe_load((MISSIONS / pack / "pack.yaml").read_text(encoding="utf-8")) or {}).get("name") or pack)
            except (OSError, yaml.YAMLError, AttributeError):
                names[pack] = pack
        h["packName"] = names[pack]
    ideas = []
    try:
        its = extras.load_ideas(ROOT)
    except ValueError:
        its = []
    for i, x in enumerate(its):
        prep = [(lb, top, t, search.fold(t)) for lb, top, t in search.fields({"text": x.get("text"), "notes": x.get("notes")})]
        hit = search.match(pats, prep, need, q)
        if hit:
            ideas.append({"i": i, "name": x.get("text"), "pack": x.get("pack") or "", "done": bool(x.get("done")), **hit})
    ideas.sort(key=search.order)
    return {"missions": found, "ideas": ideas}


def dashboard_data(full=False):
    """Everything the page shows. full: check every mission (the page opening); otherwise only what changed since."""
    if not ready():
        return {"setup": setup_repo.status(ROOT)}
    settings, scoring_note = scoring.load()
    info, rows, note = coverage.load(MISSIONS)
    packs = {pid: p["name"] for pid, p in info.items()}
    return {
        "repo": str(ROOT), "packs": packs, "packInfo": info, "missions": attention(rows, info, settings, full), "note": note,
        "repair": setup_repo.status(ROOT), "icons": setup_repo.icons(ROOT), "places": list(lib.PLACES),
        "settings": settings, "scoringNote": scoring_note, "dims": scoring.DIMS,
        "rules": {pid: scoring.for_pack(settings, pid) for pid in packs},
        "themeHints": theme_hints.hints(), "bulkActions": extras.ACTIONS,
        "card": card_ready(), "packIcons": pack_icons() if card_ready() else {},
        "source": {k: (lib.load_catalog(MISSIONS, fresh=False)[0] or {}).get(k) for k in ("name", "source_id", "author")},
        "attention": {k: {"label": v[0], "help": v[1]} for k, v in ATTENTION.items()},
        "themes": lib.THEMES, "themeGroups": THEME_GROUPS, "themesMax": lib.THEMES_MAX,
        "drinkingAge": lib.DRINKING_AGE, "siteMinAge": lib.SITE_MIN_AGE, "skipCodes": lib.SKIP_CODES, "needWhy": NEED_WHY, "regions": regions_info(), "programs": programs_info(), "managed": bool(FIXED_KEY),
        "minMissions": settings["min_missions"], "git": git_changes(), "publish": publish_states(),
        "schema": {
            "allowed": {k: sorted(v) for k, v in lib.ALLOWED.items()},
            "lists": {k: sorted(v) for k, v in lib.LIST_ALLOWED.items()},
            "gear": sorted(lib.GEAR), "rent": ["on-site", "nearby", "no"],
            "limits": {"short": lib.SHORT_MAX, "description": lib.DESCRIPTION_MAX, "about": lib.ABOUT_MAX,
                       "caution": lib.CAUTION_MAX, "reminder": lib.REMINDER_MAX, "credit": lib.CREDIT_MAX, "links": lib.LINKS_MAX,
                       "linkLabel": lib.LINK_LABEL_MAX},
            # unit tokens, so the live character counts count what readers see ({2.4 mi} = "2.4 miles"); app.html's
            # renderUnits() mirrors amble_checks.render_units, and test_checker.py checks they agree
            "units": {"token": lib.UNIT_TOKEN.pattern, "system": lib.UNIT_SYSTEM,
                      "spelling": lib._SPELLING, "units": {k: [v[1], v[2], v[3]] for k, v in lib.UNITS.items()},
                      "factor": [[a, b, f] for (a, b), f in lib._FACTOR.items()],
                      "promote": {k: list(v) for k, v in lib.PROMOTE.items()},
                 "loose": [rx.pattern for _kind, rx in lib.LOOSE_UNITS],   # Highlight units marks these too
                 "words": [rx.pattern for _kind, rx in lib.UNIT_WORDS]},   # ...and these (case matters: no i flag)
        },
    }


# ---------- draft baselines: what a draft looked like before its first edit ----------
# Saving a draft keeps a copy of the file as it was before that draft's first save, so the editor can show every
# field changed since then in green, across sessions, until the mission goes live (then the copy is deleted).

def baseline_path(pack, mid):
    return ROOT / ".mission-edits" / pack / f"{mid}.yaml"


def keep_baseline(pack, mid, before, after):
    """Called after every save. before: the file's text before the save ("" for a new mission)."""
    f = baseline_path(pack, mid)
    if (yaml.safe_load(after) or {}).get("draft"):
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(before, encoding="utf-8")
            extras.ensure_ignored(ROOT, ".mission-edits/")
    elif f.exists():
        f.unlink()


def prune_baselines():
    """Drops baselines for missions that went live some other way (a bulk publish, an edit in a text editor)."""
    top = ROOT / ".mission-edits"
    if not top.is_dir():
        return
    for f in top.glob("*/*.yaml"):
        m = mission_path(f.parent.name, f.stem)
        try:
            draft = m.exists() and (yaml.load(m.read_text(encoding="utf-8"), Loader=lib._Loader) or {}).get("draft")
        except yaml.YAMLError:
            continue
        if not draft:
            f.unlink()


def read_mission(pack, mid):
    path = mission_path(pack, mid)
    text = path.read_text(encoding="utf-8")
    *_, dups = chunks(text)
    data = yaml.safe_load(text) or {}
    out = {"data": for_form(data), "version": version_of(text), "text": text,
           "comments": comments_in(text.splitlines()), "duplicates": dups,
           "path": str(path.relative_to(ROOT))}
    b = baseline_path(pack, mid)
    if b.exists():
        if not data.get("draft"):
            b.unlink()
        else:
            try:
                before = b.read_text(encoding="utf-8")
                out["baseline"] = {"data": for_form(yaml.safe_load(before) or {}) if before.strip() else None,
                                   "since": datetime.date.fromtimestamp(b.stat().st_mtime).isoformat()}
            except yaml.YAMLError:
                pass
    return out


# ---------- needs attention ----------

ATTENTION = {        # code: (label shown on the dashboard, what it means: one short line)
    "fails-check": ("Fails a check", "The site won't build until it's fixed"),
    "doubled": ("Field written twice", "YAML keeps only the last copy; delete the other"),
    "approx-pin": ("Pin to verify", "Check it, then remove the # note (Notes in this file → Remove) and save"),
    "no-address": ("Draft with no address", "Add one if the place has one"),
    "no-pin": ("No pin yet", "Its pack needs coords for every mission"),
    "caution-expired": ("Expired caution", "Delete both caution lines"),
    "reminder-due": ("Reminder due", "Your note to yourself: update the mission, then clear the reminder"),
    "needs-21": ("Alcohol, no age", "Tick the drinking-age box if it's about drinking"),
    "stale": ("Checked 6+ months ago", "Hours, prices and places change"),
    "no-themes": ("No themes", "Won't show under any theme chip"),
    "no-about": ("No 'About this place'", "The page is thinner without it"),
    "no-released": ("No released date", "The bulk action can copy its checked date"),
    "no-link": ("No link", "No website or extra link"),
    "link-broken": ("Broken link", "A link didn't work last time it was checked"),
    "link-moved": ("Link moved", "Check it still points to the right page"),
    "twin": ("Possible duplicate", "Very close to another mission"),
    "units": ("Units outside tokens", "Put them in tokens: {5 mi}, {30 F}, {12 sq mi}; an article goes inside: {an 8 ft adj}"),
    "metric-long": ("Long in metric", "Over its limit in metric; fine on the US site"),
    "skip-ending": ("Skip ending", "Check that spot again, then update or remove the skip"),
    "draft": ("Draft", "Waiting to be checked and published"),
}


# Needs reminders a mission can skip (skip_check codes); the checker's own skips (units, links, 21+) are handled where found
NEEDS_SKIP = {"no-link": "no_link", "no-about": "no_about", "no-released": "no_released", "no-themes": "no_themes",
              "no-address": "no_address", "stale": "stale", "metric-long": "metric_long"}


_checked = {"sig": None, "files": {}, "general": []}   # sig None = run the full check next time


def _mission_files():
    return {f"{f.parent.name}/{f.name}": f for f in sorted(MISSIONS.glob("*/*.yaml"))
            if f.name != "pack.yaml" and not f.name.startswith(("_", ".")) and not f.parent.name.startswith(("_", "."))}


def catalog_problems(full=False):
    """check_catalog()'s problems. The full check (every mission) runs when the Missions page opens, on Scan, or after a
    change to a pack or the catalog; in between, only mission files that changed since (a save, or an edit made outside)
    are checked again, each one against all the others, so a save doesn't wait for hundreds of missions to be checked."""
    files = _mission_files()
    stamp = {rel: (f.stat().st_mtime_ns, f.stat().st_size) for rel, f in files.items()}
    changed = [rel for rel in files if rel not in _checked["files"] or _checked["files"][rel][0] != stamp[rel]]
    if full or _checked["sig"] is None or len(changed) > 25:    # lots changed at once (Get latest): one full run is quicker
        found = lib.check_catalog(MISSIONS)
        by_file = {rel: [] for rel in files}
        general = []
        for p in found:
            where, _msg = _split(p)
            (by_file[where].append(p) if where in by_file else general.append(p))
        _checked.update(sig=True, general=general, files={rel: (stamp[rel], by_file[rel]) for rel in files})
    else:
        for rel in set(_checked["files"]) - set(files):          # gone
            del _checked["files"][rel]
        for rel, f in files.items():
            if rel not in _checked["files"] or _checked["files"][rel][0] != stamp[rel]:
                try:
                    probs = [f"{rel}: {p}" for p in lib.check_one(MISSIONS, f.parent.name, f.stem, f.read_text(encoding="utf-8"))]
                except (OSError, ValueError) as e:
                    probs = [f"{rel}: {e}"]
                _checked["files"][rel] = (stamp[rel], probs)
    return _checked["general"] + [p for rel in sorted(_checked["files"]) for p in _checked["files"][rel][1]]


_dups = {"sig": None, "pairs": []}


def duplicate_pairs(full=False):
    """extras.duplicates(): compares every mission with every other, so it runs with the full check (the Missions page
    opening, Scan) and the first time, not after every save."""
    if full or _dups["sig"] is None:
        _dups.update(sig=True, pairs=extras.duplicates(MISSIONS))
    return _dups["pairs"]


_files = {}   # path: ((mtime, size), (data, has doubled fields, has a "pin to verify" note))


def file_facts(path):
    """Reading 600 YAML files takes a few seconds, so each is reread only when it changes."""
    st = path.stat()
    key = (st.st_mtime_ns, st.st_size)
    if path not in _files or _files[path][0] != key:
        text = path.read_text(encoding="utf-8")
        # the same "check the pin" notes the checker blocks on a live mission (the draft line's own note is the Draft badge)
        approx = [line for _, line in lib.pin_notes(text) if not line.startswith("draft:")]   # [] = none (falsy)
        data = yaml.load(text, Loader=lib._Loader) or {}
        ok = isinstance(data, dict)
        notes = ((lib.unit_issues(data) + lib.unit_word_issues(data)) if ok else [], lib.metric_long(data) if ok else [])
        _files[path] = (key, (data, bool(lib.duplicate_fields(text)), approx), notes)
    return _files[path][1]


def refresh_mission(pack, mid):
    """The editor's refresh button: forget what's cached for this mission and the missions tied to it (the ones its
    about links to with [[...]], the ones whose about links to it, and its possible duplicates), so the next
    /api/data reads their saved files and checks them again. Returns the ids rechecked, this mission first."""
    files = _mission_files()
    by_id = {f.stem: rel for rel, f in files.items()}
    own = f"{pack}/{mid}.yaml"
    if own not in files:
        raise ValueError("No such mission.")
    _files.pop(files[own], None)                     # reread this one even if the file looks unchanged
    data = file_facts(files[own])[0]
    linked = set(lib.MISSION_LINK.findall(str(data.get("about") or ""))) if isinstance(data, dict) else set()
    for rel, f in files.items():                      # missions whose about links here (each read once per change)
        if rel != own:
            other = file_facts(f)[0]
            if isinstance(other, dict) and mid in lib.MISSION_LINK.findall(str(other.get("about") or "")):
                linked.add(f.stem)
    _dups.update(sig=True, pairs=extras.duplicates(MISSIONS))      # duplicates against every mission as they are now
    linked |= {d["b"] if d["a"] == mid else d["a"] for d in _dups["pairs"] if mid in (d["a"], d["b"])}
    linked.discard(mid)
    for i in [mid, *sorted(linked)]:
        rel = by_id.get(i)
        if rel:
            _files.pop(files[rel], None)
            _checked["files"].pop(rel, None)          # checked again on the next /api/data
    return [mid] + sorted(i for i in linked if i in by_id)


def unit_notes(path):
    """(units outside tokens + in words, long in metric) for a mission file, worked out once per change (file_facts)."""
    file_facts(path)
    return _files[path][2]


def attention(rows, packs, settings, full=False):
    """Adds `issues` (codes from ATTENTION) and, when it fails a check, `problems` to each mission row."""
    by_file = {}
    for p in catalog_problems(full):
        where, _, msg = p.partition(": ")
        by_file.setdefault(where, []).append(msg or p)
    today = datetime.date.today()
    link_marks = linkcheck.marks()
    age_ok, ages = lib.age_ok(MISSIONS), lib.drinking_ages(MISSIONS)
    twins = {}
    for d in duplicate_pairs(full):
        twins.setdefault(d["a"], []).append({"id": d["b"], "why": d["why"]})
        twins.setdefault(d["b"], []).append({"id": d["a"], "why": d["why"]})
    for r in rows:
        rel = f"{r['pack']}/{r['id']}.yaml"
        data, doubled, approx = file_facts(MISSIONS / rel)
        rule = (packs.get(r["pack"]) or {}).get("places", "optional")
        issues = []
        if rel in by_file:
            issues.append("fails-check")
            r["problems"] = by_file[rel]
        if doubled:
            issues.append("doubled")
        if approx:
            issues.append("approx-pin")
            r["pinNotes"] = approx                     # the lines with the note, shown under Pin to verify
        if data.get("draft") and data.get("place") and not (data.get("place") or {}).get("address"):
            issues.append("no-address")
        if rule == "required" and not ((data.get("place") or {}).get("coords")):
            issues.append("no-pin")
        until = lib.caution_until_date(data.get("caution_until"))
        if data.get("caution") and until and until < today:
            issues.append("caution-expired")
        if lib.reminders_due([data], today):
            issues.append("reminder-due")
            r["reminderNote"] = {"text": str(data.get("reminder")).strip(), "date": lib.caution_until_date(data.get("remind_date")).isoformat()}
        if lib.needs_min_age([{**data, "id": r["id"], "pack": r["pack"]}], MISSIONS, ok=age_ok, ages=ages):
            issues.append("needs-21")
        checked = lib.caution_until_date(data.get("checked"))
        if not data.get("draft") and checked and (today - checked).days > settings["stale_days"]:
            issues.append("stale")
        if not data.get("themes"):
            issues.append("no-themes")
        if (rule == "required" or data.get("place")) and not data.get("about"):
            issues.append("no-about")
        if not data.get("draft") and not data.get("released"):
            issues.append("no-released")
        if data.get("place") and not linkcheck.mission_links(data):
            issues.append("no-link")
        bad_links = [x for x in linkcheck.results_for(data, link_marks)
                     if not x.get("manual") and not lib.skipped(data, "links", x.get("url")) and x["status"] in ("broken", "moved")]
        found = {x["status"] for x in bad_links}
        if bad_links:
            r["linkNotes"] = [{"url": x.get("url"), "status": x["status"]} for x in bad_links]
        if "broken" in found:
            issues.append("link-broken")
        if "moved" in found:
            issues.append("link-moved")
        if r["id"] in twins:
            issues.append("twin")
            r["twins"] = twins[r["id"]]
        loose, longm = unit_notes(MISSIONS / rel)
        if loose:
            issues.append("units")
            r["unitNotes"] = [f"{f}: {w}" for f, w in loose]
        if longm:
            issues.append("metric-long")
            r["metricNotes"] = [f"{f}: {w}" for f, w in longm]
        ending = lib.skips_ending([data]) if isinstance(data, dict) else []
        if ending:
            issues.append("skip-ending")
            r["skipNotes"] = [f"{c}: {'ended' if gone else 'ends'} {d.isoformat()}" for _, c, d, gone in ending]
        if data.get("draft"):
            issues.append("draft")
        # reminders a mission has skipped (its skip_check; the heading in the editor's Needs box is the Skip link)
        issues = [i for i in issues if not (i in NEEDS_SKIP and lib.skipped(data, NEEDS_SKIP[i]))]
        r["issues"] = issues
        r["hasPin"] = bool((data.get("place") or {}).get("coords"))
        r["suggestion"] = data.get("suggestion")      # the AmbleBee Intake submission it came from, if any
    return rows


# ---------- saving: work out exactly what would be written, then (only for a save) write it ----------

def _empty(v):
    return v is None or v == "" or v == [] or v == {}


ODD_SPACE = re.compile("[\u00a0\u2007\u202f\t]")         # non-breaking spaces and tabs from copied text
INVISIBLE = re.compile("[\u200b-\u200d\ufeff]")             # zero-width characters


def clean(data, old):
    """Tidy what the form sent: folded paragraphs, no blank fields (unless the file already had one)."""
    out = {}
    for k, v in data.items():
        if isinstance(v, str):
            v = INVISIBLE.sub("", ODD_SPACE.sub(" ", v.replace("\r\n", "\n").replace("\r", "\n")))
        if k in FOLDED and isinstance(v, str):
            paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", v.strip()) if p.strip()]
            v = "\n".join(paras)
        elif isinstance(v, str):
            v = " ".join(v.split())          # one-line fields stay on one line, however the text got in
        elif isinstance(v, list):
            v = [x.strip() if isinstance(x, str) else x for x in v]
            v = [x for x in v if not _empty(x)]
        elif isinstance(v, dict):
            v = clean(v, old.get(k) if isinstance(old.get(k), dict) else {})
        if k == "links" and isinstance(v, list):
            v = [l for l in v if isinstance(l, dict) and (l.get("label") or l.get("url"))]
        if k == "gear" and isinstance(v, list):
            v = [g for g in v if isinstance(g, dict) and g.get("item")]
        if k == "skip_check" and isinstance(v, list):   # until travels as "YYYY-MM-DD" text; the file keeps a plain date
            v = [{**e, "until": lib.caution_until_date(e["until"]) or e["until"]} if isinstance(e, dict) and e.get("until") else e
                 for e in v]
        if _empty(v):
            if k in old and _empty(old[k]):
                out[k] = old[k]      # an empty line already in the file (like `credit:`) stays as it was
            continue
        out[k] = v
    return out


def validate(pack, mid, text):
    """Problems check_missions.py would report for this mission: its own rules, and the rules between missions (ids,
    numbers, [[links]]) against every other mission as it is now. Only this one is checked, so saving stays quick however
    many missions there are; the full check runs when the Missions page opens, on Scan, on Publish and on GitHub."""
    return lib.check_one(MISSIONS, pack, mid, text)


def yaml_error(e):
    """(line, message) for a YAML mistake, in plain words."""
    mark = getattr(e, "problem_mark", None)
    line = mark.line + 1 if mark else None
    what = (getattr(e, "problem", None) or str(e)).strip()
    hints = {"mapping values are not allowed here": "a ':' where YAML doesn't expect one (wrap the text in quotes)",
             "found character '\\t' that cannot start any token": "a tab; YAML needs spaces for indenting"}
    return line, hints.get(what, what)


def parse_yaml(text):
    """(data, error): the YAML editor's text read as a mission, or why it can't be."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        line, what = yaml_error(e)
        return None, {"error": "That isn't valid YAML yet.", "line": line,
                      "problems": [f"Line {line}: {what}" if line else what]}
    if not isinstance(data, dict):
        return None, {"error": "A mission file is a list of fields, like `name: ...` and `mode: date`.", "line": 1,
                      "problems": ["The text doesn't start with fields."]}
    return data, None


def prepare(body):
    """(status, result, path, text). result has the diff, any problems, and comments a form save would drop.
    text is what a save would write (None when there's nothing to write)."""
    pack, mid, is_new = body.get("pack"), body.get("id"), bool(body.get("isNew"))
    _, packs, _ = lib.load_catalog(MISSIONS, fresh=False)
    if pack not in packs or pack == "general":
        return 400, {"error": f"No pack folder named '{pack}'."}, None, None
    if not isinstance(mid, str) or not lib.ID_RE.match(mid):
        return 400, {"error": "The file name (id) can only use lowercase letters, numbers and dashes."}, None, None
    path = mission_path(pack, mid)
    if is_new:
        clash = list(MISSIONS.glob(f"*/{mid}.yaml"))
        if clash:
            return 409, {"error": f"There's already a mission called {mid} (in {clash[0].parent.name}/). "
                                  f"Ids are unique across all packs; pick another file name."}, None, None
        original, old = "", {}
    else:
        if not path.exists():
            return 404, {"error": f"{path.relative_to(ROOT)} doesn't exist any more."}, None, None
        original = path.read_text(encoding="utf-8")
        if version_of(original) != body.get("version"):
            return 409, {"error": "This file changed on disk since you opened it (maybe in your editor). "
                                  "Nothing was saved. Reopen the mission to get the latest version, then redo your edit.",
                         "stale": True}, None, None
        old = yaml.safe_load(original) or {}

    lost = []
    if "yaml" in body:                       # YAML mode: saved exactly as typed, comments and all
        text = str(body["yaml"]).replace("\r\n", "\n").rstrip("\n") + "\n"
        parsed, err = parse_yaml(text)
        if err:
            return 200, {**err, "diff": [], "lost": [], "text": text}, path, None
        if isinstance(parsed, dict) and not parsed.get("draft") and (is_new or old.get("draft")) and not parsed.get("released"):
            text = add_released(text)
    else:                                    # form mode: only the changed lines are rewritten
        base = body.get("base") or original  # the YAML editor's text, when the form was switched back from it
        if base != original and parse_yaml(base)[1]:
            base = original
        data = clean(body.get("data") or {}, old)
        if not data.get("draft") and (is_new or old.get("draft")) and not data.get("released"):
            data["released"] = datetime.date.today().isoformat()   # a draft (or a new mission) going live today
        remove = [str(c) for c in (body.get("removeComments") or []) if isinstance(c, str)]
        if base and "draft" in (yaml.safe_load(base) or {}) and "draft" not in data:
            # publishing: the note on the draft line ("delete this line once it's checked") is meant to go
            remove += [c for c in comments_in(chunks(base)[1].get("draft", [])) if c not in remove]
        try:
            text, removing = dump_mission(data, base or None, remove)   # every other note is kept
        except ValueError as e:
            return 500, {"error": str(e)}, None, None
    if not is_new and text.rstrip("\n") == original.rstrip("\n"):   # only a missing line break at the end
        return 200, {"unchanged": True, "diff": [], "lost": [], "problems": [], "text": text}, path, None
    diff = list(difflib.unified_diff(original.splitlines(), text.splitlines(),
                                     "before" if original else "new file", "after", lineterm="", n=2))[2:]
    problems = validate(pack, mid, text) if body.get("check", True) else []   # switching to YAML just needs the text
    return 200, {"diff": diff, "lost": lost, "removing": removing if "yaml" not in body else [],
                 "problems": problems, "text": text}, path, text


def add_released(text):
    """YAML mode: a draft going live gets `released: <today>` under its checked line (or at the top)."""
    line = f"released: {datetime.date.today().isoformat()}"
    if re.search(r"(?m)^checked:.*$", text):
        return re.sub(r"(?m)^(checked:.*)$", lambda m: m.group(1) + "\n" + line, text, count=1)
    return line + "\n" + text


def save(body):
    code, out, path, text = prepare(body)
    if code != 200 or text is None:
        if out.get("unchanged"):
            return 200, {"ok": True, "unchanged": True, "version": version_of(out["text"])}
        if out.get("problems"):
            return 422, {**out, "error": out.get("error") or "Not saved: this would fail the mission checks."}
        return code, out
    if out["problems"]:
        return 422, {**out, "error": "Not saved: this would fail the mission checks."}
    if out["lost"] and not body.get("dropComments"):
        return 409, {**out, "error": "Saving would remove comments from lines you changed."}
    before = path.read_text(encoding="utf-8") if path.exists() else ""
    tmp = path.with_name(f".{path.stem}.yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    try:
        keep_baseline(body.get("pack"), body.get("id"), before, text)
    except OSError:
        pass     # only the green marks depend on it
    rel = str(path.relative_to(ROOT))
    idea = body.get("idea") if not before and isinstance(body.get("idea"), dict) else None
    if idea:                                    # written from an idea: its words start the mission's history
        history.record_idea(ROOT, rel, idea, body.get("_who"))
    history.record(ROOT, rel, "edited" if before else "created", body.get("reason"), body.get("_who"), before, text)
    out = {"ok": True, "version": version_of(text), "path": rel}
    if idea:
        out["ideaRemoved"] = drop_idea(idea)
    return 200, out


def drop_idea(idea):
    """Take the idea a new mission was written from off the Ideas list (its words are in the mission's history now).
    Matched on its text, pack and added date, so an edit to another idea in the meantime doesn't matter."""
    try:
        ideas = extras.load_ideas(ROOT)
    except ValueError:
        return False
    key = lambda x: (" ".join(str(x.get("text") or "").split()), str(x.get("pack") or ""), str(x.get("added") or "")[:10])
    want = key(idea)
    for k, x in enumerate(ideas):
        if key(x) == want:
            del ideas[k]
            extras.save_ideas(ROOT, ideas)
            return True
    return False


def delete_mission(body):
    """Delete one mission file (a draft or a live one). With "dry" it only reports what would go, for the
    confirm box. Nothing else is touched: on a live mission the site's page for it stops existing once this
    is committed and pushed."""
    pack, mid = body.get("pack"), body.get("id")
    _, packs, _ = lib.load_catalog(MISSIONS, fresh=False)
    if pack not in packs or pack == "general":
        return 400, {"error": f"No pack folder named '{pack}'."}
    if not isinstance(mid, str) or not lib.ID_RE.match(mid):
        return 400, {"error": "The file name (id) can only use lowercase letters, numbers and dashes."}
    path = mission_path(pack, mid)
    if not path.is_file():
        return 404, {"error": f"{path.relative_to(ROOT)} doesn't exist any more."}
    text = path.read_text(encoding="utf-8")
    if body.get("version") and body["version"] != version_of(text):
        return 409, {"error": "This mission changed on disk since you opened it. Reopen it, then delete.", "stale": True}
    try:
        data = yaml.load(text, Loader=lib._Loader) or {}
    except yaml.YAMLError:
        data = {}
    rel = str(path.relative_to(ROOT))
    # other missions that mention this one as [[its-id]] in their text: the checks fail on a link to nothing,
    # so those have to change first
    linked = []
    for f in sorted(MISSIONS.glob("*/*.yaml")):
        if f == path or f.name == "pack.yaml":
            continue
        try:
            other = f.read_text(encoding="utf-8")
        except OSError:
            continue
        if f"[[{mid}]]" in other:
            found = re.search(r"^name:\s*(.+)$", other, re.M)
            linked.append({"pack": f.parent.name, "id": f.stem, "name": (found.group(1).strip().strip("\"'") if found else f.stem)})
    facts = {"path": rel, "name": str(data.get("name") or mid), "draft": bool(data.get("draft")), "linked": linked}
    if body.get("dry"):
        return 200, {"ok": True, "dry": True, **facts}
    if linked:
        return 409, {"error": f"Not deleted: {len(linked)} other mission{'s' if len(linked) != 1 else ''} link to it "
                              f"({', '.join(x['id'] for x in linked[:5])}). Take [[{mid}]] out of those first.", **facts}
    path.unlink()
    history.record(ROOT, rel, "deleted", body.get("reason") or "Deleted the mission", body.get("_who"), text, "")
    try:
        b = baseline_path(pack, mid)
        if b.exists():
            b.unlink()
    except OSError:
        pass     # only the green marks used it
    return 200, {"ok": True, "deleted": True, **facts}


# ---------- scan for problems: everything the build checks, over the whole repo ----------

def _split(problem):
    where, sep, msg = problem.partition(": ")
    return (where, msg) if sep and where.endswith(".yaml") else ("", problem)


def number_gaps(missions):
    """Skipped numbers per pack (a gap can be on purpose, so these are notes, never errors)."""
    out = []
    by_pack = {}
    for m in missions:
        if isinstance(m.get("number"), int):
            by_pack.setdefault(m["pack"], set()).add(m["number"])
    for pack, nums in sorted(by_pack.items()):
        missing = sorted(set(range(1, max(nums) + 1)) - nums)
        if missing:
            shown = ", ".join(map(str, missing[:12])) + (" …" if len(missing) > 12 else "")
            what = f"number {shown} is" if len(missing) == 1 else f"numbers {shown} are"
            out.append(f"{pack}: {what} unused (fine if those missions were removed; numbers are never reused)")
    return out


def scan():
    """{errors: [{file, msg}], notes: [...], extra: [{label, ok, lines}], ok}. Errors are what would stop the build."""
    _checked["sig"] = None                                   # always a fresh run
    errors = [dict(zip(("file", "msg"), _split(p))) for p in catalog_problems()]
    notes = []
    try:
        _, packs, missions = lib.load_catalog(MISSIONS)
    except ValueError as e:
        return {"errors": errors or [{"file": "", "msg": str(e)}], "notes": [], "extra": [], "ok": False}
    for m, d in lib.expired_cautions(missions):
        notes.append({"file": f"{m['pack']}/{m['id']}.yaml", "msg": f"caution ended {d.isoformat()}; delete the caution lines"})
    ages = lib.drinking_ages(MISSIONS)
    for m, words in lib.needs_min_age(missions, MISSIONS, ages=ages):
        notes.append({"file": f"{m['pack']}/{m['id']}.yaml",
                      "msg": f"mentions {', '.join(words)} but has no min_age: {lib.drinking_age(m, ages)}; add it, or list it in {lib.AGE_OK_FILE}"})
    notes += [{"file": "", "msg": n} for n in number_gaps(missions)]
    for pid, pk in packs.items():
        if pid == "general":
            continue
        gaps = [k for k in ("name", "region", "description") if not str(pk.get(k) or "").strip()]
        if gaps:
            errors.append({"file": f"{pid}/pack.yaml", "msg": f"missing {', '.join(gaps)}"})
    ids = {m["id"]: m for m in missions}
    for d in duplicate_pairs(full=True):
        a, b = ids.get(d["a"]), ids.get(d["b"])
        if a and b:
            notes.append({"file": f"{a['pack']}/{a['id']}.yaml", "twin": f"{b['pack']}/{b['id']}",
                          "msg": f"possible duplicate of {b['pack']}/{b['id']}.yaml ({d['why']})"})
    ck = setup_repo.checker_info(ROOT)
    if ck["outdated"]:
        notes.append({"file": "", "msg": f"This repo's checker (tools/amble_checks.py) is version {ck['repo']}; the manager's is "
                                         f"{ck['manager']}. Update it from the setup notice so GitHub checks the same rules."})
    extra = []
    # a repo's own extra checks, when it has them (AmbleBee's map pins). The copy next to this manager runs when there is
    # one: run by AmbleBee Intake that's its approved copy of tools/, so code nobody approved never runs there
    pins = HERE.parent / "check_pins.py"
    if not pins.exists():
        pins = ROOT / "tools" / "check_pins.py"
    if pins.exists() and (ROOT / "data" / "cities.json").exists():
        try:
            out = subprocess.run([sys.executable, str(pins), str(ROOT / "missions"), "--cities", str(ROOT / "data" / "cities.json"),
                                  "--checked", str(ROOT / "tools" / "border_spots.txt")],
                                 cwd=ROOT, capture_output=True, text=True, timeout=180)
            lines = [l for l in (out.stdout + out.stderr).splitlines() if l.strip()]
            extra.append({"label": "Map pins (tools/check_pins.py)", "ok": out.returncode == 0, "lines": lines[-60:]})
        except (OSError, subprocess.SubprocessError) as e:
            extra.append({"label": "Map pins (tools/check_pins.py)", "ok": False, "lines": [f"Couldn't run it: {e}"]})
    return {"errors": errors, "notes": notes, "extra": extra, "missions": len(missions),
            "ok": not errors and all(x["ok"] for x in extra)}


# ---------- the website's own mission card, for previews ----------

CARD_FILES = ("style.css", "js/core.js", "js/ticket.js")


def card_ready():
    return all((ROOT / "site" / f).is_file() for f in CARD_FILES)


def pack_icons():
    """{icon name: inner SVG markup}, the same shapes the website's icons.json carries."""
    out = {}
    d = ROOT / "icons" / "packs"
    for f in sorted(d.glob("*.svg")) if d.is_dir() else []:
        m = re.search(r"<svg[^>]*>(.*)</svg>", f.read_text(encoding="utf-8"), re.S)
        if m:
            inner = re.sub(r"<(metadata|title|desc)\b.*?</\1>", "", m.group(1), flags=re.S)
            out[f.stem] = " ".join(inner.split())
    return out


def card_frame():
    """A tiny page that loads the website's stylesheet, core.js and ticket.js, then draws whatever mission the
    editor sends it with the website's own ticket(). The Hive shows this same card, so the preview can't drift."""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="site/fonts/fonts.css"><link rel="stylesheet" href="site/style.css">
<style>html,body{{margin:0}} body{{padding:12px 10px 14px;border-radius:14px}} .ticket{{margin:0 !important}}
a{{pointer-events:none}} .full-page,.report{{opacity:.6}}</style>
<script src="site/js/core.js"></script><script src="site/js/ticket.js"></script></head>
<body><div id="card"></div><script>
addEventListener("message", (e) => {{
  if (e.origin !== location.origin || !e.data || e.data.type !== "card") return;
  const {{ mission, packs, icons }} = e.data;
  S.packs = packs; S.packById = Object.fromEntries(packs.map((p) => [p.id, p])); S.icons = icons;
  let out;
  try {{ out = ticket(mission, {{ heading: "h2" }}); }}
  catch (err) {{ out = document.createElement("p"); out.textContent = "The website's card couldn't draw this mission: " + err.message; }}
  document.getElementById("card").replaceChildren(out);
  requestAnimationFrame(() => parent.postMessage({{ type: "card-height", h: document.documentElement.scrollHeight }}, location.origin));
}});
parent.postMessage({{ type: "card-ready" }}, location.origin);
</script></body></html>"""


# ---------- the mission's whole web page, for the editor's Preview ----------

def page_preview(m, pack_id):
    """The mission's page as the website build draws it: tools/build_pages.py's own mission_html() and about_html(),
    with the website's stylesheet. Links are relative (site/...), so it works behind the intake's /missions/ too."""
    sys.path.insert(0, str(HERE.parent))           # tools/, the same (approved) copy this manager runs from
    import build_pages as bp
    packs = {}
    for f in sorted(MISSIONS.glob("*/pack.yaml")):
        data, _, _ = file_facts(f)
        packs[f.parent.name] = data if isinstance(data, dict) else {}
    pack = {"id": pack_id, **packs.get(pack_id, {})}
    names, live = {}, set()
    for f in MISSIONS.glob("*/*.yaml"):
        if f.name == "pack.yaml":
            continue
        data, _, _ = file_facts(f)
        if isinstance(data, dict):
            names[f.stem] = data.get("name") or f.stem
            if not data.get("draft"):
                live.add(f.stem)
    today = datetime.date.today().isoformat()
    m = lib.render_mission_units(m)                 # the page shows {30 F} as the site does: 30°F
    try:
        ticket = bp.mission_html(m, pack, {"packs": pack_icons()}, today)
    except (KeyError, TypeError, ValueError) as e:
        ticket = f"<p class='note'>The website can't draw this mission yet: {html_escape(str(e))} is missing or odd.</p>"
    about = bp.about_html(m, m.get("about"), names, live)
    acts = (f'<div class="ticket-actions"><a class="btn primary" href="#">{bp.icon(bp.UI_ICON["share"], 20)}Share this mission</a>'
            f'<a class="btn" href="#">{bp.icon(bp.UI_ICON["download"], 20)}Save as image</a><a class="btn" href="#">Open a different mission</a></div>')
    crumbs = f'<p class="crumbs"><a href="#">Every mission</a> › <a href="#">{html_escape(pack.get("name") or pack_id)}</a></p>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="site/fonts/fonts.css"><link rel="stylesheet" href="site/style.css">
<style>a{{pointer-events:none}}</style></head>
<body><main id="main"><div class="page">{crumbs}{ticket}{acts}{about}</div></main></body></html>"""


def html_escape(v):
    return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------- serving ----------

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        try:
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass     # the browser stopped waiting (a reload or a closed tab); nothing to do

    def _route(self):
        """The path without any prefix a proxy added (code-server serves this at /proxy/<port>/ or
        /absproxy/<port>/), so the manager works both directly and through an editor's port proxy."""
        path = urllib.parse.urlparse(self.path).path
        found = [at for at in (path.find(m) for m in ("/api/", "/fonts/", "/site/", "/card-frame")) if at >= 0]
        if found:                       # the earliest marker wins: /site/fonts/... is a site file, not /fonts/
            return path[min(found):]
        return "/" if path.endswith("/") else path

    def _authed(self, q=None):
        """Every request carries the key: X-Amble-Key from the page, or ?key= on a download link."""
        got = self.headers.get("X-Amble-Key", "") or ((q or {}).get("key") or [""])[0]
        return bool(LOCK["key"]) and secrets.compare_digest(got.encode("utf-8"), LOCK["key"].encode("utf-8"))

    def _host_ok(self):
        """Only this computer's own names, unless AMBLE_BIND was set on purpose (blocks DNS rebinding)."""
        if BIND_SET:
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        name = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        extra = {h.strip().lower() for h in os.environ.get("AMBLE_HOST", "").split(",") if h.strip()}
        return name in LOCAL_HOSTS or name in extra

    def _wrong_host(self):
        return self._send(403, {"error": "This manager only answers on this computer. Open it at http://localhost."})

    def _locked_out(self):
        return self._send(403, {"error": "This manager is locked. Enter the key that was set on it.", "locked": True})

    def do_GET(self):
        if not self._host_ok():
            return self._wrong_host()
        url = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(url.query)
        path = self._route()
        if path == "/":
            return self._send(200, (HERE / "app.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/card-frame":          # the website's own mission card, for the editor's preview
            if not card_ready():
                return self._send(404, {"error": "This repo has no site/js/ticket.js."})
            return self._send(200, card_frame().encode("utf-8"), "text/html; charset=utf-8")
        if path.startswith("/site/"):         # the few public website files that page needs
            rel = path[len("/site/"):]
            if rel in CARD_FILES or (rel.startswith("fonts/") and rel.endswith((".woff2", ".css")) and "/" not in rel[6:]):
                f = ROOT / "site" / rel
                if f.is_file():
                    ctype = {".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2"}[f.suffix]
                    return self._send(200, f.read_bytes(), f"{ctype}; charset=utf-8" if f.suffix != ".woff2" else ctype)
            return self._send(404, {"error": "Not found"})
        if path.startswith("/fonts/"):
            name = Path(path).name
            f = next((d / name for d in (HERE / "fonts", ROOT / "site" / "fonts") if (d / name).exists()), HERE / name)
            if f.suffix == ".woff2" and f.exists():
                return self._send(200, f.read_bytes(), "font/woff2")
            return self._send(404, {"error": "no such font"})
        if path == "/api/lock":   # "ok": this tab's key works. "custom": Lock swapped in an easier key
            return self._send(200, {"locked": True, "ok": self._authed(), "managed": bool(FIXED_KEY),
                                    "custom": LOCK["key"] != START_KEY})
        if not self._authed(q if path == "/api/release-file" else None):    # a download link carries the key itself
            return self._locked_out()
        try:
            if path == "/api/history":         # one mission's saves and commits, newest first
                pack, mid = (q.get("pack") or [""])[0], (q.get("id") or [""])[0]
                if not ready() or not lib.ID_RE.match(pack) or not lib.ID_RE.match(mid):
                    return self._send(404, {"error": "No such mission."})
                return self._send(200, history.for_mission(ROOT, pack, mid))
            if path == "/api/history/diff":    # what one commit changed in one mission
                got = history.commit_diff(ROOT, (q.get("sha") or [""])[0], (q.get("file") or [""])[0])
                return self._send(200, got) if got is not None else self._send(404, {"error": "Not found in git."})
            if path == "/api/data":            # ?full=1 when the page opens: check every mission; after a save, only what changed
                return self._send(200, dashboard_data(full=q.get("full") == ["1"]))
            if path == "/api/scoring":
                settings, note = scoring.load()
                return self._send(200, {"settings": settings, "defaults": scoring.defaults(), "note": note,
                                        "file": str(scoring.FILE)})
            if path == "/api/ideas":
                if not ready():
                    return self._send(409, {"error": "Set up the repo first."})
                return self._send(200, {"ideas": extras.load_ideas(ROOT), "file": extras.IDEAS_FILE})
            if path == "/api/search":          # ?q=: every text field of every mission, and the ideas (search.py)
                if not ready():
                    return self._send(409, {"error": "Set up the repo first."})
                text = (q.get("q") or [""])[0][:200]
                if q.get("like") == ["1"]:          # the Ideas page: "Is this already a mission?", ranked
                    pack = (q.get("pack") or [""])[0]
                    return self._send(200, similar(text, pack if lib.ID_RE.match(pack or "") else ""))
                return self._send(200, search_all(text, loose=q.get("loose") == ["1"]))
            if path == "/api/release-file":
                name = Path((q.get("name") or [""])[0]).name
                f = ROOT / extras.RELEASES / name
                if not name.endswith(".zip") or not f.is_file():
                    return self._send(404, {"error": "No such release."})
                raw = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path == "/api/links/status":
                return self._send(200, linkcheck.RUN.status())
            if path == "/api/scan":
                if not ready():
                    return self._send(409, {"error": "Set up the repo first."})
                return self._send(200, scan())
            if path == "/api/mission":
                pack, mid = (q.get("pack") or [""])[0], (q.get("id") or [""])[0]
                if not ready() or not lib.ID_RE.match(mid) or not lib.ID_RE.match(pack) or not mission_path(pack, mid).exists():
                    return self._send(404, {"error": "No such mission."})
                return self._send(200, read_mission(pack, mid))
        except ValueError as e:      # a mission file that won't load
            return self._send(500, {"error": str(e)})
        self._send(404, {"error": "Not found"})

    def _who(self):
        """The intake passes who's signed in; run on your own, it's git's user.name."""
        if FIXED_KEY:
            return urllib.parse.unquote(self.headers.get("X-Amble-User", ""))[:80]
        return history.who_here(ROOT)

    def do_POST(self):
        if not self._host_ok():
            return self._wrong_host()
        if not self._authed():
            return self._locked_out()
        path = self._route()
        # every change needs a JSON body, as the page sends: another site can't post a plain form here
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self._send(404, {"error": "Not found"})
        if FIXED_KEY and path in ("/api/stop", "/api/unlock", "/api/lock"):
            return self._send(403, {"error": "This manager is run by a server, which sets its key and keeps it running."})
        if path == "/api/stop":                 # the page's Stop button: answer, then shut down
            self._send(200, {"ok": True})
            threading.Thread(target=SERVER.shutdown, daemon=True).start()
            return
        if path == "/api/unlock":               # back to the start-up key, never to no key at all
            LOCK["key"] = START_KEY
            return self._send(200, {"ok": True, "locked": True, "start": True})
        if path not in ("/api/mission", "/api/delete", "/api/preview", "/api/page-preview", "/api/parse", "/api/setup", "/api/checker", "/api/pack",
                        "/api/scoring", "/api/scoring/reset", "/api/pack/edit", "/api/bulk", "/api/ideas",
                        "/api/release", "/api/reveal", "/api/same-spot", "/api/links",
                        "/api/links/start", "/api/link", "/api/link/mark", "/api/lock", "/api/refresh"):
            return self._send(404, {"error": "Not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if isinstance(body, dict) and path in ("/api/mission", "/api/delete", "/api/bulk"):   # who, for History
                body["_who"] = self._who()
            if path == "/api/lock":             # set (or change) the temporary key
                key = str(body.get("key") or "").strip()
                if len(key) < 4:
                    return self._send(422, {"error": "Use at least 4 characters."})
                LOCK["key"] = key
                return self._send(200, {"ok": True, "locked": True})
            if path == "/api/setup":            # create whatever the repo is missing (never overwrites)
                try:
                    created = setup_repo.apply(ROOT, body)
                    _checked["sig"] = None
                    code, out = 200, {"ok": True, "created": created}
                except ValueError as e:
                    code, out = 422, {"error": str(e)}
                return self._send(code, out)
            if path == "/api/checker":
                try:
                    code, out = 200, {"ok": True, "checker": setup_repo.update_checker(ROOT)}
                except ValueError as e:
                    code, out = 409, {"error": str(e)}
                return self._send(code, out)
            if path == "/api/pack":
                try:
                    code, out = 200, {"ok": True, "id": setup_repo.create_pack(ROOT, body)}
                except ValueError as e:
                    code, out = 422, {"error": str(e)}
                return self._send(code, out)
            if path == "/api/scoring":
                settings, notes = scoring.save(body.get("settings"))
                return self._send(200, {"ok": True, "settings": settings, "notes": notes})
            if path == "/api/scoring/reset":
                settings, note = scoring.reset()
                return self._send(200, {"ok": True, "settings": settings, "note": note})
            if not ready():
                return self._send(409, {"error": "Set up the repo first."})
            if path == "/api/refresh":          # the editor's refresh button: this mission and the ones tied to it
                pack, mid = str(body.get("pack") or ""), str(body.get("id") or "")
                if not lib.ID_RE.match(mid) or not lib.ID_RE.match(pack):
                    return self._send(404, {"error": "No such mission."})
                try:
                    return self._send(200, {"ok": True, "missions": refresh_mission(pack, mid)})
                except ValueError as e:
                    return self._send(404, {"error": str(e)})
            if path == "/api/pack/edit":        # dry run shows the change; a real one writes pack.yaml
                code, out = extras.edit_pack(ROOT, MISSIONS, body, dry=body.get("dry", True))
                if out.get("ok"):
                    _checked["sig"] = None
                return self._send(code, out)
            if path == "/api/bulk":
                before = {}
                for ref in body.get("missions") or [] if not body.get("dry", True) else []:
                    f = MISSIONS / f"{ref}.yaml" if re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", str(ref)) else None
                    if f and f.is_file():
                        before[f"{ref}.yaml"] = f.read_text(encoding="utf-8")
                code, out = extras.bulk(ROOT, MISSIONS, body)
                if out.get("ok"):
                    _checked["sig"] = None
                if code == 200 and before:
                    why = body.get("reason") or f"Bulk change: {str(body.get('action') or 'missions').replace('-', ' ')}"
                    for item in out.get("items") or []:
                        rel = str(item.get("file") or "")
                        f = MISSIONS / rel
                        if rel in before and not item.get("unchanged") and f.is_file():
                            after = f.read_text(encoding="utf-8")
                            if after != before[rel]:
                                history.record(ROOT, f"missions/{rel}", "edited", why, body.get("_who"), before[rel], after)
                return self._send(code, out)
            if path == "/api/ideas":
                try:
                    ideas, added = extras.save_ideas(ROOT, body.get("ideas"))
                    return self._send(200, {"ok": True, "ideas": ideas, "gitignoreAdded": added})
                except ValueError as e:
                    return self._send(422, {"error": str(e)})
            if path == "/api/links":           # one mission's links, checked now (the editor asks when it opens)
                pack, mid = str(body.get("pack") or ""), str(body.get("id") or "")
                f = mission_path(pack, mid) if lib.ID_RE.match(pack) and lib.ID_RE.match(mid) else None
                if not f or not f.exists():
                    return self._send(404, {"error": "No such mission."})
                data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
                return self._send(200, {"links": linkcheck.check_mission(data, force=bool(body.get("force")))})
            if path == "/api/link":            # one address, checked now (the Check link button beside a field)
                url = str(body.get("url") or "").strip()
                if not url:
                    return self._send(400, {"error": "No link to check."})
                return self._send(200, linkcheck.with_mark(linkcheck.check_url(url, force=True)))
            if path == "/api/link/mark":       # "Mark as good" / "Unmark" for a link the checker can't confirm
                url = str(body.get("url") or "").strip()
                if not url.startswith(("http://", "https://")):
                    return self._send(400, {"error": "That isn't a web address."})
                mark = linkcheck.set_mark(url, bool(body.get("good")))
                extras.ensure_ignored(ROOT, "missions/links-ok.yaml")     # your own marks; not for GitHub
                return self._send(200, {"ok": True, "manual": mark})
            if path == "/api/links/start":     # every mission's links, in the background
                _, _, ms = lib.load_catalog(MISSIONS)
                started = linkcheck.RUN.start(ms)
                return self._send(200, {"started": started, **linkcheck.RUN.status()})
            if path == "/api/same-spot":       # "different on purpose": stop flagging this pair
                try:
                    n = extras.mark_same_spot_ok(MISSIONS, str(body.get("a") or ""), str(body.get("b") or ""))
                    return self._send(200, {"ok": True, "pairs": n})
                except ValueError as e:
                    return self._send(422, {"error": str(e)})
            if path == "/api/release":
                code, out = extras.release(ROOT, MISSIONS, str(body.get("pack") or ""))
                return self._send(code, out)
            if path == "/api/reveal":           # the file (or releases folder) in this computer's file browser
                rel = str(body.get("file") or "")
                target = (ROOT / extras.RELEASES / Path(rel).name) if body.get("release") else (MISSIONS / rel)
                try:
                    target.resolve().relative_to(ROOT)
                except ValueError:
                    return self._send(400, {"error": "That's outside the repo."})
                if not target.exists():
                    return self._send(404, {"error": f"{rel} doesn't exist."})
                ok, note = extras.reveal(target)
                return self._send(200 if ok else 500, {"ok": ok, "note": note, "path": str(target)} if ok
                                  else {"error": note, "path": str(target)})
            if path == "/api/delete":           # remove a mission file ("dry" only says what would go)
                code, out = delete_mission(body)
            elif path == "/api/page-preview":   # the mission's web page, drawn from the editor's unsaved form
                if not card_ready():
                    code, out = 404, {"error": "This repo has no website files to draw the page with."}
                else:
                    code, out = 200, {"html": page_preview(body.get("mission") or {}, str(body.get("pack") or ""))}
            elif path == "/api/preview":        # what a save would change, without writing anything
                code, out, _, _ = prepare(body)
            elif path == "/api/parse":          # the YAML editor's text, read back for the form
                data, err = parse_yaml(str(body.get("yaml") or ""))
                code, out = 200, ({"data": for_form(data), "duplicates": [d[0] for d in lib.duplicate_fields(str(body.get("yaml")))],
                                   "comments": comments_in(str(body.get("yaml") or "").splitlines())}
                                  if data is not None else err)   # a typo isn't an HTTP error; the editor shows it
            else:
                code, out = save(body)
        except (ValueError, json.JSONDecodeError) as e:
            code, out = 400, {"error": f"Couldn't read that request ({e})."}
        self._send(code, out)


def route_ip(target):
    """This computer's address on the network that would carry traffic to `target` (nothing is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((target, 1))
            return s.getsockname()[0]
    except OSError:
        return None


def lan_ip():
    return route_ip("10.255.255.255")


def tailscale_links():
    """(Tailscale IP, MagicDNS name) when Tailscale is running here, else (None, None)."""
    ip = route_ip("100.100.100.100")        # Tailscale's own resolver; only routes via Tailscale when it's up
    if not ip or not ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10"):
        return None, None
    name = None
    try:
        out = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=3)
        name = (json.loads(out.stdout).get("Self") or {}).get("DNSName", "").rstrip(".") or None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return ip, name


def main():
    import argparse
    # one line at a time even into a pipe or a log (Python holds back a pipe's output otherwise), so whatever started the
    # manager sees the start-up link as soon as it's printed, not when the manager stops
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(description="AmbleBee Mission Management")
    ap.add_argument("--repo", help="the pack repo to work on (an empty folder starts a new one)")
    args = ap.parse_args()
    repo = Path(args.repo).expanduser() if args.repo else default_repo()
    if not repo.is_dir():
        sys.exit(f"There's no folder at {repo}. Make an empty one (or clone your pack repo) and try again.")
    use_repo(repo)
    if ready():
        try:
            lib.load_catalog(MISSIONS)
        except ValueError as e:
            sys.exit(f"A mission file won't load, so the manager can't start:\n  {e}")
    for port in PORTS:
        try:
            server = http.server.ThreadingHTTPServer((BIND, port), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit(f"Ports {PORTS.start}-{PORTS.stop - 1} are all busy. Close an old copy of the manager and try again.")
    global SERVER
    SERVER = server
    if ready():
        added = [p for p in PRIVATE if extras.ensure_ignored(ROOT, p)]
        prune_baselines()
    print("AmbleBee Mission Management")
    print(f"  Repo: {ROOT}" + ("" if ready() else "  (not set up yet: the page walks you through it)"))
    if ready() and added:
        print(f"  Added {', '.join(added)} to .gitignore (they only mean something on this computer).")
    # AMBLE_HOST: the address(es) you reach this machine by, e.g. a Tailscale IP or name, comma separated. Set it in
    # a container's compose file, since a container can't see the server's own addresses.
    hosts = [h.strip() for h in os.environ.get("AMBLE_HOST", "").split(",") if h.strip()]
    ts_ip, _ = tailscale_links()
    in_docker = Path("/.dockerenv").exists()
    ip = None if in_docker else lan_ip()      # a container only sees its own Docker network address
    # the start-up link carries the key (never printed when a server set it: it would land in that server's logs)
    k = "" if FIXED_KEY else "?key=" + urllib.parse.quote(START_KEY)
    wide = BIND not in ("127.0.0.1", "localhost", "::1")
    for h in hosts:
        print(f"  Your address:   http://{h}:{port}/{k}")
    print(f"  This computer:  http://localhost:{port}/{k}")
    if wide:
        print(f"  Same Wi-Fi:     http://{ip if ip and not ip.startswith('127.') and ip != ts_ip else 'LANIP'}:{port}/{k}")
        print(f"  Tailscale:      http://{ts_ip or 'TAILSCALEIP'}:{port}/{k}")
    else:
        print("  Only this computer can open it. To use it from another device: AMBLE_BIND=0.0.0.0 python tools/mission_management")
    if not FIXED_KEY:
        print("  The link has this run's key in it, so keep it to yourself. It changes every time you start the manager.")
    if in_docker:
        print(f"  (In a container: needs  - {port}:{port}  under ports: in the compose file, then docker compose up -d.)")
    print(f"Saving writes straight into {MISSIONS}. Commit and push when you're happy.")
    print("Stop it with the Stop button on the page, or Ctrl+C here.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
    print("\nStopped.")


if __name__ == "__main__":
    main()
