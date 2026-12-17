"""Keeps outside contributors' pull requests to mission files (SEC-3).

A pull request opened by someone without write access to this repository may only add, change or remove mission files:
missions/<pack>/<name>.yaml, but not a pack's pack.yaml. Everything else (site code, tools, workflows, the schema, the
template, pack settings, docs) is for maintainers. Maintainers' own pull requests pass without a file check.

The answer is a commit status called "Mission PR files" on the pull request's head commit. The repository's ruleset makes
that status required on main, so a contributor's pull request that touches anything else can't be merged by mistake.

Run by .github/workflows/mission-pr-files.yml, which GitHub always takes from main (workflow_run), never from the pull
request. So a pull request can't change this file or that workflow to let itself through, and nothing from the pull
request is ever run: its commits are fetched and compared as data only.

    python tools/check_pr_files.py          # in that workflow (needs the GITHUB_* and HEAD_* variables it sets)
    python tools/test_pr_files.py           # the tests
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

CONTEXT = "Mission PR files"
MISSION_FILE = re.compile(r"missions/[a-z0-9-]+/[a-z0-9-]+\.yaml")
MAINTAINER_ROLES = {"admin", "maintain", "write"}
LINK_OR_SUBMODULE = {"120000", "160000"}   # git modes: a symlink, a submodule


def is_mission_file(path):
    """True for a mission's YAML file inside a pack folder. A pack's own pack.yaml is pack settings, not a mission."""
    return bool(MISSION_FILE.fullmatch(path)) and not path.endswith("/pack.yaml")


def parse_raw(output):
    """Entries of `git diff --raw -z --no-renames`: [(old mode, new mode, status, path)]."""
    fields = output.split("\0")
    entries = []
    i = 0
    while i + 1 < len(fields) and fields[i]:
        meta = fields[i].lstrip(":").split()
        entries.append((meta[0], meta[1], meta[4], fields[i + 1]))
        i += 2
    return entries


def problems(entries):
    """Why these changes aren't allowed in a contributor's pull request (empty when they are)."""
    found = []
    for old_mode, new_mode, _status, path in entries:
        if not is_mission_file(path):
            found.append(f"{path}: not a mission file")
        elif new_mode in LINK_OR_SUBMODULE:
            found.append(f"{path}: a link or submodule, not an ordinary file")
    return found


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def changed_entries(base_ref, head_sha, cwd=None):
    """What the pull request changes, as GitHub shows it: from where it left the base branch to its head commit.
    Renames count as a removal and an addition, so both the old and the new path are checked."""
    start = git("merge-base", base_ref, head_sha, cwd=cwd).strip()
    return parse_raw(git("diff", "--raw", "-z", "--no-renames", "--no-abbrev", start, head_sha, cwd=cwd))


# ---- GitHub (only in the workflow) ----

def api(method, path, body=None):
    request = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", "https://api.github.com") + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def open_pulls_for(repo, sha):
    """Open pull requests whose head is this commit. (A fork's run doesn't name its pull request, so look it up.)"""
    found, page = [], 1
    while True:
        pulls = api("GET", f"/repos/{repo}/pulls?state=open&per_page=100&page={page}")
        found += [p for p in pulls if p["head"]["sha"] == sha]
        if len(pulls) < 100:
            return found
        page += 1


def is_maintainer(repo, login):
    """Write access or more. Anyone GitHub can't answer for (no such collaborator, a bot) counts as a contributor."""
    try:
        answer = api("GET", f"/repos/{repo}/collaborators/{login}/permission")
    except urllib.error.HTTPError:
        return False
    return (answer.get("role_name") or answer.get("permission")) in MAINTAINER_ROLES


def summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    repo, sha = os.environ["GITHUB_REPOSITORY"], os.environ["HEAD_SHA"]
    pulls = open_pulls_for(repo, sha)
    if not pulls:
        print(f"No open pull request has {sha} as its head (closed, or moved on to a newer commit). Nothing to check.")
        return 0

    bad, notes = [], []
    for pull in pulls:
        number, login = pull["number"], pull["user"]["login"]
        if is_maintainer(repo, login):
            notes.append(f"#{number}: opened by {login}, a maintainer, so any file may change.")
            continue
        git("fetch", "--no-tags", "--quiet", "origin",
            f"+refs/heads/{pull['base']['ref']}:refs/remotes/origin/{pull['base']['ref']}",
            f"+refs/pull/{number}/head:refs/remotes/pull/{number}")
        if git("rev-parse", f"refs/remotes/pull/{number}").strip() != sha:
            notes.append(f"#{number}: has moved on to a newer commit, which gets its own check.")
            continue
        found = problems(changed_entries(f"refs/remotes/origin/{pull['base']['ref']}", sha))
        notes.append(f"#{number}: opened by {login}, a contributor: " +
                     (f"{len(found)} file(s) outside the mission files." if found else "only mission files change."))
        bad += found

    if bad:
        state = "failure"
        description = f"Changes {len(bad)} file(s) that aren't missions; only a maintainer can change those"
    else:
        state = "success"
        description = "Only mission files change, or a maintainer opened it"
    run = f"{os.environ['GITHUB_SERVER_URL']}/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    api("POST", f"/repos/{repo}/statuses/{sha}",
        {"state": state, "context": CONTEXT, "description": description[:140], "target_url": run})

    summary([f"## {CONTEXT}: {state}", "", *notes, "",
             *(["Contributors' pull requests may only change `missions/<pack>/<name>.yaml` (not `pack.yaml`):", "",
                *[f"- `{p}`" for p in bad]] if bad else [])])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
