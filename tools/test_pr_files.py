"""Tests for the contributor pull request file check (tools/check_pr_files.py), on throwaway Git repositories.

    python tools/test_pr_files.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_pr_files as guard  # noqa: E402


def run(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class PathRules(unittest.TestCase):
    def test_mission_files(self):
        for path in ["missions/oregon/blue-pool-hike.yaml", "missions/anywhere/sunset-picnic.yaml",
                     "missions/new-hampshire/a1.yaml"]:
            self.assertTrue(guard.is_mission_file(path), path)

    def test_everything_else(self):
        for path in ["missions/oregon/pack.yaml", "missions/SCHEMA.md", "missions/_template.yaml",
                     "missions/catalog.yaml", "missions/same-spot-ok.yaml", "missions/oregon/notes.md",
                     "missions/oregon/sub/deep.yaml", "missions/Oregon/x.yaml", "missions/oregon/X.yaml",
                     "missions/oregon/x.yml", "missions/../tools/x.yaml", "tools/check_missions.py",
                     ".github/workflows/pages.yml", "site/js/app.js", "README.md", "missions/oregon/.yaml"]:
            self.assertFalse(guard.is_mission_file(path), path)


class Changes(unittest.TestCase):
    """Real commits, compared the way the workflow compares a pull request."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        run(self.repo, "init", "-q", "-b", "main")
        run(self.repo, "config", "user.email", "test@example.invalid")
        run(self.repo, "config", "user.name", "Test")
        self.write("missions/oregon/pack.yaml", "name: Oregon\n")
        self.write("missions/oregon/old-mill.yaml", "number: 1\n")
        self.write("tools/build.py", "print('hi')\n")
        self.commit("start")
        run(self.repo, "checkout", "-q", "-b", "contribution")

    def write(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def commit(self, message):
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-q", "-m", message)
        return run(self.repo, "rev-parse", "HEAD")

    def problems(self):
        return guard.problems(guard.changed_entries("main", run(self.repo, "rev-parse", "HEAD"), cwd=self.repo))

    def test_adding_editing_and_removing_missions_passes(self):
        self.write("missions/oregon/blue-pool.yaml", "number: 2\n")
        self.write("missions/oregon/old-mill.yaml", "number: 1\ndraft: true\n")
        self.commit("missions")
        self.assertEqual(self.problems(), [])
        (self.repo / "missions/oregon/old-mill.yaml").unlink()
        self.commit("remove")
        self.assertEqual(self.problems(), [])

    def test_code_change_fails_even_beside_a_mission(self):
        self.write("missions/oregon/blue-pool.yaml", "number: 2\n")
        self.write("tools/build.py", "print('changed')\n")
        self.commit("sneaky")
        self.assertEqual(self.problems(), ["tools/build.py: not a mission file"])

    def test_pack_settings_fail(self):
        self.write("missions/oregon/pack.yaml", "name: Oregon\nhidden: false\n")
        self.commit("pack")
        self.assertEqual(self.problems(), ["missions/oregon/pack.yaml: not a mission file"])

    def test_moving_code_into_a_pack_folder_fails(self):
        run(self.repo, "mv", "tools/build.py", "missions/oregon/build.yaml")
        self.commit("move")
        self.assertEqual(self.problems(), ["tools/build.py: not a mission file"])

    def test_a_link_named_like_a_mission_fails(self):
        os.symlink("../../tools/build.py", self.repo / "missions/oregon/blue-pool.yaml")
        self.commit("link")
        self.assertEqual(self.problems(), ["missions/oregon/blue-pool.yaml: a link or submodule, not an ordinary file"])

    def test_odd_file_names_are_read_whole(self):
        self.write("missions/oregon/a b\nc.yaml", "x\n")
        self.commit("odd")
        self.assertEqual(self.problems(), ["missions/oregon/a b\nc.yaml: not a mission file"])

    def test_only_the_pull_requests_own_changes_count(self):
        self.write("missions/oregon/blue-pool.yaml", "number: 2\n")
        self.commit("mission")
        run(self.repo, "checkout", "-q", "main")
        self.write("site/app.js", "// a maintainer's later change on main\n")
        self.commit("site")
        run(self.repo, "checkout", "-q", "contribution")
        self.assertEqual(self.problems(), [])


class Workflow(unittest.TestCase):
    """main() end to end, with GitHub's answers faked and a local repository standing in for origin."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        origin, work = self.tmp / "origin", self.tmp / "work"
        run(self.tmp, "init", "-q", "-b", "main", str(work))
        run(work, "config", "user.email", "test@example.invalid")
        run(work, "config", "user.name", "Test")
        (work / "missions/oregon").mkdir(parents=True)
        (work / "missions/oregon/old-mill.yaml").write_text("number: 1\n")
        run(work, "add", "-A")
        run(work, "commit", "-q", "-m", "start")
        run(self.tmp, "clone", "-q", "--bare", str(work), str(origin))
        run(work, "checkout", "-q", "-b", "pr")
        (work / "site.js").write_text("// code\n")
        run(work, "add", "-A")
        run(work, "commit", "-q", "-m", "code")
        self.sha = run(work, "rev-parse", "HEAD")
        run(work, "push", "-q", str(origin), "HEAD:refs/pull/7/head")
        run(self.tmp, "clone", "-q", str(origin), str(self.tmp / "checkout"))

        self.statuses, self.role = [], "read"
        old_api, old_cwd = guard.api, os.getcwd()
        guard.api = self.fake_api
        os.chdir(self.tmp / "checkout")
        self.addCleanup(setattr, guard, "api", old_api)
        self.addCleanup(os.chdir, old_cwd)
        env = {"GITHUB_REPOSITORY": "o/r", "HEAD_SHA": self.sha, "GITHUB_SERVER_URL": "https://github.example",
               "GITHUB_RUN_ID": "1", "GITHUB_STEP_SUMMARY": str(self.tmp / "summary.md")}
        old_env = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        self.addCleanup(lambda: [os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
                                 for k, v in old_env.items()])

    def fake_api(self, method, path, body=None):
        if path.startswith("/repos/o/r/pulls?"):
            return [{"number": 7, "user": {"login": "someone"}, "base": {"ref": "main"}, "head": {"sha": self.sha}}]
        if path == "/repos/o/r/collaborators/someone/permission":
            if self.role is None:
                raise urllib.error.HTTPError(path, 404, "Not Found", {}, None)
            return {"permission": self.role, "role_name": self.role}
        if method == "POST" and path == f"/repos/o/r/statuses/{self.sha}":
            self.statuses.append(body)
            return {}
        raise AssertionError(f"unexpected call {method} {path}")

    def check(self):
        return guard.main(), self.statuses[-1]["state"], self.statuses[-1]["context"]

    def test_contributor_code_change_fails(self):
        self.assertEqual(self.check(), (1, "failure", "Mission PR files"))
        self.assertIn("site.js", (self.tmp / "summary.md").read_text())

    def test_unknown_author_counts_as_contributor(self):
        self.role = None
        self.assertEqual(self.check(), (1, "failure", "Mission PR files"))

    def test_maintainer_passes(self):
        for role in ["write", "maintain", "admin"]:
            self.role = role
            self.assertEqual(self.check(), (0, "success", "Mission PR files"))

    def test_triage_is_not_enough(self):
        self.role = "triage"
        self.assertEqual(self.check(), (1, "failure", "Mission PR files"))


if __name__ == "__main__":
    unittest.main()
