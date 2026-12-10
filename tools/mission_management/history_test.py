"""A mission's History, checked against a running manager: saves noted with who, why and what changed; commits from
git, with the intake's "Edit reasons:" line; a commit's reasons left out when the saves before it already say why; and
the edit reason optional on your own computer but sent by the intake. Standard library only.

    python tools/mission_management/history_test.py

It runs the manager on a throwaway repo with two missions copied from this one (or small stand-ins)."""
import atexit, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
TMP = tempfile.mkdtemp()
atexit.register(shutil.rmtree, TMP, True)
REPO = Path(TMP) / "repo"
SRC = HERE.parent.parent
fails = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  [{str(extra)[:400]}]"))
    if not ok:
        fails.append(name)


def git(*a, env=None):
    return subprocess.run(["git", "-C", str(REPO), *a], check=True, capture_output=True, text=True,
                          env={**os.environ, **(env or {})}).stdout


# a small repo: the tools as they are now, the schema, one pack and two of its missions
(REPO / "missions" / "oregon").mkdir(parents=True)
shutil.copytree(SRC / "tools", REPO / "tools", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
for f in ("SCHEMA.md", "catalog.yaml"):
    if (SRC / "missions" / f).exists():
        shutil.copy(SRC / "missions" / f, REPO / "missions" / f)
shutil.copy(SRC / "missions" / "oregon" / "pack.yaml", REPO / "missions" / "oregon" / "pack.yaml")
have = sorted(p for p in (SRC / "missions" / "oregon").glob("*.yaml") if p.name != "pack.yaml")[:2]
if len(have) < 2:
    print("SKIP: this copy of the repo has fewer than two Oregon missions to test with")
    sys.exit(0)
for p in have:
    shutil.copy(p, REPO / "missions" / "oregon" / p.name)
MID = have[0].stem
REL = f"missions/oregon/{MID}.yaml"
subprocess.run(["git", "init", "-q", str(REPO)], check=True)
git("config", "user.name", "Pat Tester")
git("config", "user.email", "pat@example.com")
git("add", "-A")
git("commit", "-q", "-m", "First missions", "-m", f"Edit reasons:\n- oregon/{MID}: Verified hours (max)\n- oregon/other: nope")
time.sleep(1.2)     # git keeps whole seconds: keep the saves below clearly after this commit


def start(env, port):
    e = {**{k: v for k, v in os.environ.items() if not k.startswith("AMBLE_")}, "AMBLE_PORT": str(port), **env}
    p = subprocess.Popen([sys.executable, "tools/mission_management", "--repo", str(REPO)], cwd=REPO, env=e,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    out = ""
    for _ in range(100):
        line = p.stdout.readline()
        out += line
        if "Stop it with" in line or "keeps it running" in line or not line:
            break
    return p, out


def call(port, path, key, method="GET", body=None, headers=None):
    h = {"X-Amble-Key": key, **(headers or {})}
    data = None
    if body is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, headers=h, data=data)
    for _ in range(50):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")
        except OSError:
            time.sleep(0.2)
    return 0, {}


def save(port, key, change, reason, headers=None):
    s, m = call(port, f"/api/mission?pack=oregon&id={MID}", key)
    data = m["data"]
    change(data)
    return call(port, "/api/mission", key, "POST", {"pack": "oregon", "id": MID, "version": m["version"], "data": data,
                                                    "reason": reason}, headers)


# ---------- on your own computer ----------
p, out = start({}, 18831)
try:
    key = urllib.parse.unquote(re.search(r"\?key=(\S+)", out).group(1))
    s, d = call(18831, "/api/data?full=1", key)
    check("on your own computer, the edit reason is optional", s == 200 and d.get("needWhy") is False, (s, d.get("needWhy")))
    s, h = call(18831, f"/api/history?pack=oregon&id={MID}", key)
    e = h.get("entries") or []
    check("History starts with the commit, and its edit reason for this mission only", s == 200 and len(e) == 1
          and e[0]["kind"] == "commit" and e[0]["reasons"] == "Verified hours (max)" and e[0]["who"] == "Pat Tester", h)
    s, r = save(18831, key, lambda m: m.update(short="A brand new short line for the test"), "")
    check("a save without a reason goes through here", s == 200 and r.get("ok"), (s, r))
    s, r = save(18831, key, lambda m: m.update(about="Rewritten about text for the history test, long enough to pass."),
                "Rewrote the about")
    s, h = call(18831, f"/api/history?pack=oregon&id={MID}", key)
    e = h["entries"]
    check("both saves are noted, newest first, ahead of the commit", [x["kind"] for x in e] == ["save", "save", "commit"], e)
    check("...with the reason, who (git's user.name) and the fields that changed", e[0]["reason"] == "Rewrote the about"
          and e[0]["who"] == "Pat Tester" and e[0]["fields"] == ["about"] and e[1]["fields"] == ["short"] and e[1]["reason"] == "", e[:2])
    check("...and the lines that changed", any(l.startswith("+") and "Rewritten about" in l for l in e[0]["diff"]), e[0]["diff"])
    check("...and they aren't committed yet", h["uncommitted"] == 2 and not e[0]["committed"])
    time.sleep(1.2)
    git("add", "-A")
    git("commit", "-q", "-m", "Short and about", "-m", f"Edit reasons:\n- oregon/{MID}: Something the saves already say")
    s, h = call(18831, f"/api/history?pack=oregon&id={MID}", key)
    e = h["entries"]
    check("after a commit, the saves are marked committed", h["uncommitted"] == 0 and all(x["committed"] for x in e if x["kind"] == "save"), e)
    top = next(x for x in e if x["kind"] == "commit" and x["subject"] == "Short and about")
    check("...and the commit's reasons aren't repeated (the saves before it say why)", top["reasons"] == "", top)
    first = next(x for x in e if x["kind"] == "commit" and x["subject"] == "First missions")
    check("...but an older commit with no saves before it still says why", first["reasons"] == "Verified hours (max)", first)
    s, dd = call(18831, f"/api/history/diff?sha={top['sha']}&file={REL}", key)
    check("a commit's changes to this mission can be opened", s == 200 and any(l.startswith("+") and "Rewritten about" in l for l in dd["diff"]), dd)
    s, dd = call(18831, f"/api/history/diff?sha=nothex&file={REL}", key)
    check("...a bad commit id is refused", s == 404)
    s, dd = call(18831, f"/api/history/diff?sha={top['sha']}&file=../../etc/passwd", key)
    check("...and so is a path outside the missions", s == 404)
    s, h = call(18831, "/api/history?pack=oregon&id=../x", key)
    check("a bad mission id has no history", s == 404)
    log = (REPO / ".mission-edits" / "history.jsonl")
    check("saves are noted in .mission-edits/ (ignored by git)", log.exists() and ".mission-edits/" in (REPO / ".gitignore").read_text()
          and "history.jsonl" not in git("status", "--porcelain"))
finally:
    p.terminate()
    p.wait(timeout=10)

# ---------- run by the intake (it sets the key, and says who's signed in) ----------
p, out = start({"AMBLE_LOCK": "server-key-123", "AMBLE_BIND": "127.0.0.1"}, 18832)
try:
    s, d = call(18832, "/api/data?full=1", "server-key-123")
    check("behind the intake, the edit reason is needed (the intake checks it too)", s == 200 and d.get("needWhy") is True, d.get("needWhy"))
    s, r = save(18832, "server-key-123", lambda m: m.update(short="Another short line from the intake test"), "Fixed wording",
                {"X-Amble-User": urllib.parse.quote("bea")})
    s, h = call(18832, f"/api/history?pack=oregon&id={MID}", "server-key-123")
    check("...and each save is noted with who the intake says is signed in", h["entries"][0]["who"] == "bea"
          and h["entries"][0]["reason"] == "Fixed wording", h["entries"][0])
finally:
    p.terminate()
    p.wait(timeout=10)

if fails:
    print(f"\n{len(fails)} failed: {fails}")
    sys.exit(1)
print("\nAll checks passed")
