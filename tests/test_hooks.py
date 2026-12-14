"""Git hooks and their scripts, end to end: templates/githooks/pre-push and pre-commit, scripts/is-code.sh and
scripts/reviewed.sh, in temporary repos (a bare "origin" plus a clone laid out like a project that applied the
workflow), with `git push` / `git commit` going through the real hooks (core.hooksPath).

Git runs isolated from this machine's configuration (GIT_CONFIG_GLOBAL to a temp file, GIT_CONFIG_NOSYSTEM=1), so
the suite behaves the same on a machine that signs commits and on a CI runner without an identity.
"""
import copy
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
import unittest.mock
from pathlib import Path

import waits

ROOT = Path(__file__).resolve().parent.parent
ZERO = "0" * 40
VERSION = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]  # one fact, one place
BASE_CONFIG = {"version": VERSION, "schemaVersion": 1, "language": "en", "log": "docs/log.md", "protectedBranch": "main",
               "pushToProtected": "direct", "check": ["bash check.sh"], "reviewMark": "docs/revisado.txt",
               "content": ["^docs/", "\\.md$"]}
# Built by concatenation so this file itself never looks like a secret or a conflict to the hooks.
FAKE_TOKEN = "gh" + "p_" + "A1b2C3d4" * 5
# Built by concatenation so this file passes private-check.py (privateCheck.patterns: session links).
SESSION_URL = "https://claude.ai/code/" + "session_"
MARK_OPEN, MARK_CLOSE = "<" * 7 + " HEAD", ">" * 7 + " other"


class Project:
    """A bare origin and a clone (`work`) with .claude/gw.json, the workflow's scripts and the git hooks."""

    def __init__(self, tmp, config=None, check="exit 0", hooks=("pre-push", "pre-commit")):
        self.tmp = tmp
        self.bare = tmp / "origin.git"
        self.work = tmp / "work"
        gitconfig = tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Test\n\temail = test@example.com\n[commit]\n\tgpgsign = false\n"
                             "[tag]\n\tgpgsign = false\n[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n"
                             # E179: no auto maintenance or gc in the background, which removes files while a test
                             # deletes or copies the folder (maintenance.lock on macOS)
                             "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") and k not in ("CLAUDECODE", "CLAUDE_PROJECT_DIR", "GW_LOCAL_JSON")}
        self.env.update(GIT_CONFIG_GLOBAL=str(gitconfig), GIT_CONFIG_NOSYSTEM="1", TMPDIR=str(tmp),
                        GW_CHECK_CACHE="0",  # the cache is off except in the classes that test it
                        GW_FLATPAK_INFO=str(tmp / "no-flatpak-info"))  # doctor.py: the host may run in Flatpak
        self.git("init", "-q", "--bare", str(self.bare), cwd=tmp)
        self.git("init", "-q", str(self.work), cwd=tmp)
        self.git("remote", "add", "origin", str(self.bare))
        gw = self.work / ".claude" / "gw"
        (gw / "scripts").mkdir(parents=True)
        (gw / "schema").mkdir()
        for name in ("config.py", "is-code.sh", "reviewed.sh", "handoff.py", "check-green.sh", "check.sh", "commit-message.py",
                     "change-size.py", "metrics.py", "session_log.py", "push.sh",
                     "scope-guard.py", "questions-guard.py", "questions.py", "task.py", "review-scope.py", "stamp.py"):
            shutil.copy2(ROOT / "scripts" / name, gw / "scripts" / name)
        shutil.copy2(ROOT / "schema" / "gw.schema.json", gw / "schema" / "gw.schema.json")
        (self.work / ".githooks").mkdir()
        for name in hooks:  # commit-msg only where a test asks: other suites commit broken configs and old logs
            shutil.copy2(ROOT / "templates" / "githooks" / name, self.work / ".githooks" / name)
        (self.work / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, **(config or {})), indent=2))
        (self.work / "check.sh").write_text(check + "\n")
        (self.work / "docs").mkdir()
        (self.work / "docs" / "notes.md").write_text("notes\n")
        self.git("config", "core.hooksPath", ".githooks")
        self.commit("base")  # goes through pre-commit: the workflow's own files must not look like secrets
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.base = self.sha()

    def git(self, *args, cwd=None, ok=True, env=None, stdin=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.work, env=dict(self.env, **(env or {})),
                           capture_output=True, text=True, input=stdin, stdin=None if stdin else subprocess.DEVNULL)
        if ok and r.returncode != 0:
            raise AssertionError(f"git {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
        return r

    def write(self, rel, text):
        path = self.work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message, env=None, ok=True):
        self.git("add", "-A")
        return self.git("commit", "-q", "-m", message, env=env, ok=ok)

    def sha(self, rev="HEAD"):
        return self.git("rev-parse", rev + "^{commit}").stdout.strip()

    def push(self, *args, env=None, cwd=None):
        r = self.git("push", *args, env=env, cwd=cwd, ok=False)
        return r.returncode, r.stdout + r.stderr

    def run(self, *cmd, env=None, cwd=None, stdin=None):
        r = subprocess.run(list(cmd), cwd=cwd or self.work, env=dict(self.env, **(env or {})), capture_output=True,
                           text=True, input=stdin, stdin=None if stdin else subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    def set_remote_main(self, sha):
        if sha is None:
            self.git("update-ref", "-d", "refs/heads/main", cwd=self.bare)
        else:
            self.git("update-ref", "refs/heads/main", sha, cwd=self.bare)


_RMTREE_HANDLER = "onexc" if sys.version_info >= (3, 12) else "onerror"


def _vanished_ok(func, path, exc):
    """rmtree handler (E179): a file that a leftover background git process removed first is not an error; anything
    else is raised again. `exc` is the exception (onexc) or the sys.exc_info() triple (onerror)."""
    error = exc[1] if isinstance(exc, tuple) else exc
    if not isinstance(error, FileNotFoundError):
        raise error


class Snapshot(unittest.TestCase):
    """E46: `build()` sets up the class's repos once, in `self.tmp`; each test gets a fresh copy of that folder at the
    same path (so remotes, worktrees and any other absolute path stay valid) and its own deep copy of the attributes
    `build()` set. A subclass extends `build()` for set-up every test shares and keeps `setUp()` for the rest."""
    prefix = "gw-"

    def build(self):
        pass

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(tempfile.mkdtemp(prefix=cls.prefix)).resolve()
        cls.addClassCleanup(cls._remove, root)
        holder = cls("build")
        holder.tmp = root / "t"
        holder.tmp.mkdir()
        holder.build()
        cls._template = root / "template"
        shutil.copytree(holder.tmp, cls._template, symlinks=True)
        cls._state = {k: v for k, v in vars(holder).items() if not k.startswith("_")}

    @staticmethod
    def _remove(path):
        if path.exists():
            for d, _, _ in os.walk(path):  # a test may have left a folder read-only
                try:
                    os.chmod(d, 0o755)
                except FileNotFoundError:  # a background process removed it first
                    pass
            shutil.rmtree(path, **{_RMTREE_HANDLER: _vanished_ok})

    def setUp(self):
        state = copy.deepcopy(self._state)
        tmp = state["tmp"]
        self._remove(tmp)
        shutil.copytree(self._template, tmp, symlinks=True)
        self.__dict__.update(state)


class SnapshotCopies(Snapshot):
    """Snapshot (E46): each test sees what build() left, whatever an earlier test of the class changed."""

    def build(self):
        (self.tmp / "file").write_text("built\n")
        self.seen = []

    def check_fresh_and_dirty(self):
        self.assertEqual((self.tmp / "file").read_text(), "built\n")
        self.assertEqual(self.seen, [])
        (self.tmp / "file").write_text("changed\n")
        (self.tmp / "extra").mkdir()
        (self.tmp / "extra").chmod(0o500)  # read-only: the next copy must still replace it
        self.seen.append(1)

    def test_first(self):
        self.check_fresh_and_dirty()

    def test_second(self):
        self.check_fresh_and_dirty()


class NoBackgroundGit(unittest.TestCase):
    """E179: the test repos run no auto maintenance, and removing a folder tolerates a file that vanished first."""

    def test_project_turns_off_auto_maintenance_and_gc(self):
        with tempfile.TemporaryDirectory(prefix="gw-e179-") as d:
            project = Project(Path(d).resolve())
            self.assertEqual(project.git("config", "--get", "maintenance.auto").stdout.strip(), "false")
            self.assertEqual(project.git("config", "--get", "gc.auto").stdout.strip(), "0")

    def test_vanished_file_is_ignored_in_both_handler_forms(self):
        gone = FileNotFoundError(2, "No such file or directory", "maintenance.lock")
        _vanished_ok(os.unlink, "maintenance.lock", gone)
        _vanished_ok(os.unlink, "maintenance.lock", (FileNotFoundError, gone, None))

    def test_other_errors_are_raised_again(self):
        denied = PermissionError(13, "Permission denied", "x")
        for exc in (denied, (PermissionError, denied, None)):
            with self.assertRaises(PermissionError) as raised:
                _vanished_ok(os.unlink, "x", exc)
            self.assertIs(raised.exception, denied)

    def test_remove_survives_a_file_removed_while_it_walks(self):
        # Python 3.13 already ignores the vanished file; 3.11 and 3.12 (macOS CI, oldest available) need the handler
        root = Path(tempfile.mkdtemp(prefix="gw-e179-")).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        (root / "objects").mkdir()
        lock = root / "objects" / "maintenance.lock"
        lock.write_text("")
        real_unlink = os.unlink

        def racing_unlink(name, *args, **kwargs):  # another process removes the lock just before rmtree does
            if str(name).endswith("maintenance.lock") and lock.exists():
                real_unlink(lock)
            return real_unlink(name, *args, **kwargs)

        with unittest.mock.patch("os.unlink", racing_unlink):
            Snapshot._remove(root)
        self.assertFalse(root.exists())

    def test_remove_passes_the_handler_to_rmtree(self):
        root = Path(tempfile.mkdtemp(prefix="gw-e179-"))
        self.addCleanup(shutil.rmtree, root, True)
        with unittest.mock.patch("shutil.rmtree") as rmtree:
            Snapshot._remove(root)
        rmtree.assert_called_once_with(root, **{_RMTREE_HANDLER: _vanished_ok})

    def test_remove_tolerates_a_folder_that_vanished_before_chmod(self):
        root = Path(tempfile.mkdtemp(prefix="gw-e179-")).resolve()
        self.addCleanup(shutil.rmtree, root, True)
        (root / "sub").mkdir()
        real_chmod = os.chmod
        calls = []

        def vanishing_chmod(path, mode, *args, **kwargs):
            calls.append(path)
            if len(calls) == 1:
                raise FileNotFoundError(2, "No such file or directory", str(path))
            return real_chmod(path, mode, *args, **kwargs)

        with unittest.mock.patch("os.chmod", vanishing_chmod):
            Snapshot._remove(root)
        self.assertGreaterEqual(len(calls), 2)
        self.assertFalse(root.exists())


class Base(Snapshot):
    config = None
    hooks = ("pre-push", "pre-commit")
    prefix = "gw-ganchos-"

    def build(self):
        self.p = Project(self.tmp, self.config, hooks=self.hooks)


class ProtectedBranchMark(Base):
    """The portal's eight cases for a push to the protected branch, plus the real reviewed.sh flow."""

    def build(self):
        super().build()
        p = self.p
        p.git("checkout", "-q", "-b", "feature")
        p.write("src/code.py", "x = 1\n"); p.commit("code"); self.code = p.sha()
        p.write("docs/revisado.txt", self.code + "\n"); p.commit("mark")
        p.write("docs/notes.md", "more notes\n"); p.commit("content"); self.marked = p.sha()
        p.write("src/code.py", "x = 2\n"); p.commit("more code"); self.after_mark = p.sha()
        p.git("checkout", "-q", "-b", "other", p.base)
        p.write("docs/notes.md", "only content\n"); p.commit("only content"); self.only_content = p.sha()
        p.write("src/other.py", "y = 1\n"); p.commit("code on other")
        p.write("docs/revisado.txt", self.code + "\n"); p.commit("foreign mark"); self.foreign = p.sha()
        p.write("docs/revisado.txt", "garbage\n"); p.commit("garbage mark"); self.garbage = p.sha()

    def push_main(self, sha, remote_main="base"):
        self.p.set_remote_main(self.p.base if remote_main == "base" else remote_main)
        return self.p.push("-f", "origin", f"{sha}:refs/heads/main")

    def test_code_without_mark_refused(self):
        code, out = self.push_main(self.code)
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)
        self.assertIn("reviewed.sh", out)

    def test_mark_then_content_accepted(self):
        code, out = self.push_main(self.marked)
        self.assertEqual(code, 0, out)

    def test_dry_run_to_the_protected_branch_runs_the_hook(self):
        # aplicar.md step 6 proves the protection with --dry-run: the hook must refuse it, and nothing moves.
        code, out = self.p.push("--dry-run", "origin", f"{self.code}:refs/heads/main")
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)
        self.assertEqual(self.p.git("rev-parse", "main", cwd=self.p.bare).stdout.strip(), self.p.base)

    def test_code_after_mark_refused(self):
        code, out = self.push_main(self.after_mark)
        self.assertNotEqual(code, 0, out)
        self.assertIn("code changed after the review mark", out)

    def test_only_content_accepted(self):
        code, out = self.push_main(self.only_content)
        self.assertEqual(code, 0, out)

    def test_mark_from_another_branch_refused(self):
        code, out = self.push_main(self.foreign)
        self.assertNotEqual(code, 0, out)
        self.assertIn("not an ancestor", out)

    def test_garbage_mark_refused(self):
        code, out = self.push_main(self.garbage)
        self.assertNotEqual(code, 0, out)
        self.assertIn("not a commit", out)

    def test_new_protected_branch_compares_against_empty_tree(self):
        code, out = self.push_main(self.code, remote_main=None)
        self.assertNotEqual(code, 0, out)
        self.assertIn("WARNING: main has no .claude/gw.json on the remote yet", out)
        code, out = self.push_main(self.marked, remote_main=None)
        self.assertEqual(code, 0, out)

    def relax(self, start, **changes):
        """A commit on `start` that adds code and edits its own config to let that code through."""
        p = self.p
        p.git("checkout", "-q", "-B", "relax", start)
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg.update(changes)
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("src/sneaky.py", "z = 1\n"); p.commit("relax the rule")
        return p.sha()

    def test_a_commit_cannot_widen_content_to_pass_its_own_code(self):
        code, out = self.push_main(self.relax(self.p.base, content=[".*"]))
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)
        self.assertIn(".claude/gw.json", out)

    def test_a_commit_cannot_unprotect_the_branch_it_is_pushed_to(self):
        code, out = self.push_main(self.relax(self.p.base, protectedBranch="release"))
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)

    def test_a_commit_cannot_move_the_mark_to_a_file_it_writes(self):
        p = self.p
        relaxed = self.relax(p.base, reviewMark="src/mark.txt")
        p.write("src/mark.txt", relaxed + "\n"); p.commit("own mark")
        code, out = self.push_main(p.sha())
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark (docs/revisado.txt)", out)

    def legacy_tip(self):
        """A protected tip whose config names the old Spanish mark path explicitly, as a 0.4 project's does."""
        p = self.p
        p.git("checkout", "-q", "-B", "tip", p.base)
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["reviewMark"] = "docs/registros/revisado.txt"
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("docs/registros/revisado.txt", p.base + "\n"); p.commit("0.4 layout")
        p.git("push", "-q", "--no-verify", "-f", "origin", "HEAD:refs/heads/tip")  # the bare repo must have it
        return p.sha(), cfg

    def test_the_a8_move_of_the_mark_is_followed_from_an_old_explicit_path(self):
        # apply.py moves docs/registros/revisado.txt to docs/records/reviewed.txt and drops the key; the protected
        # branch still names the old path, so the push that brings the move reads the mark where the move put it.
        p = self.p
        tip, cfg = self.legacy_tip()
        del cfg["reviewMark"]
        p.write(".claude/gw.json", json.dumps(cfg))
        (p.work / "docs" / "registros" / "revisado.txt").unlink()
        p.write("src/code.py", "x = 1\n"); p.commit("move and code"); code_sha = p.sha()
        p.write("docs/records/reviewed.txt", code_sha + "\n"); p.commit("mark")
        code, out = self.push_main(p.sha(), remote_main=tip)
        self.assertEqual(code, 0, out)
        p.write("src/code.py", "x = 2\n"); p.commit("code after the mark")
        code, out = self.push_main(p.sha(), remote_main=tip)
        self.assertNotEqual(code, 0, out)
        self.assertIn("code changed after the review mark", out)

    def test_an_old_explicit_path_still_present_is_not_followed(self):
        # the move happened only when the old file is gone: a commit that keeps it and writes the new one is judged
        # by the old one, and keepLegacyPaths keeps the old path even when it is gone
        p = self.p
        tip, cfg = self.legacy_tip()
        p.write("src/code.py", "x = 1\n"); p.commit("code"); code_sha = p.sha()
        p.write("docs/records/reviewed.txt", code_sha + "\n"); p.commit("mark in the new place only")
        code, out = self.push_main(p.sha(), remote_main=tip)
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"code changed after the review mark ({p.base[:7]})", out)  # the old file's mark
        cfg["keepLegacyPaths"] = True
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("keep old paths")
        p.git("push", "-q", "--no-verify", "-f", "origin", "HEAD:refs/heads/tip")
        tip = p.sha()
        (p.work / "docs" / "registros" / "revisado.txt").unlink()
        p.write("docs/records/reviewed.txt", tip + "\n"); p.write("src/code.py", "x = 3\n"); p.commit("gone")
        p.write("docs/records/reviewed.txt", p.sha() + "\n"); p.commit("mark")
        code, out = self.push_main(p.sha(), remote_main=tip)
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark (docs/registros/revisado.txt)", out)

    def test_a_reviewed_config_change_is_accepted(self):
        p = self.p
        relaxed = self.relax(p.base, content=[".*"])
        p.write("docs/revisado.txt", relaxed + "\n"); p.commit("mark")
        code, out = self.push_main(p.sha())
        self.assertEqual(code, 0, out)

    def test_invalid_config_on_the_remote_tip_fails_closed(self):
        p = self.p
        p.git("checkout", "-q", "-b", "broken", p.base)
        p.write(".claude/gw.json", "{not json"); p.git("commit", "-q", "-a", "--no-verify", "-m", "broken config")
        broken = p.sha()
        p.git("push", "-q", "--no-verify", "origin", f"{broken}:refs/heads/broken")
        code, out = self.push_main(self.marked, remote_main=broken)
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"in commit {broken[:7]}", out)

    def test_invalid_config_on_an_open_branch_tip_does_not_block_its_fix(self):
        p = self.p
        p.git("checkout", "-q", "-b", "wip", p.base)
        p.write(".claude/gw.json", "{not json"); p.git("commit", "-q", "-a", "--no-verify", "-m", "WIP: broken config")
        p.git("push", "-q", "--no-verify", "origin", "HEAD:refs/heads/wip")
        p.git("checkout", "-q", p.base, "--", ".claude/gw.json"); p.commit("fix the config")
        code, out = p.push("origin", "HEAD:refs/heads/wip")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: the .claude/gw.json of refs/heads/wip's tip", out)

    def test_unknown_remote_protected_sha_fails_closed(self):
        line = f"refs/heads/feature {self.marked} refs/heads/main {'1' * 40}\n"
        code, out = self.p.run(str(self.p.work / ".githooks" / "pre-push"), "origin", str(self.p.bare), stdin=line)
        self.assertNotEqual(code, 0, out)
        self.assertIn("git fetch origin main", out)

    def test_pr_mode_still_requires_the_mark_on_a_direct_push(self):
        p = self.p
        p.git("checkout", "-q", "-b", "pr-mode", self.code)
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["pushToProtected"] = "pr"
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("pr mode")
        code, out = self.push_main(p.sha())
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)

    def test_config_is_read_from_the_pushed_commit_not_the_working_tree(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["content"] = cfg["content"] + ["^src/"]       # uncommitted: would turn the pushed code into content
        cfg["pushToProtected"] = "pr"
        p.write(".claude/gw.json", json.dumps(cfg))
        code, out = self.push_main(self.code)
        self.assertNotEqual(code, 0, out)
        self.assertIn("no review mark", out)

    def test_pushed_commit_without_a_config_refused(self):
        p = self.p
        p.git("checkout", "-q", "-b", "no-config", p.base)
        p.git("rm", "-q", ".claude/gw.json"); p.git("commit", "-q", "--no-verify", "-m", "drop config")
        code, out = p.push("origin", "HEAD:refs/heads/no-config")
        self.assertNotEqual(code, 0, out)
        self.assertIn("from .claude/gw.json in commit", out)

    def test_shallow_clone_fails_closed_with_deepen_command(self):
        p = self.p
        p.set_remote_main(p.base)
        p.git("push", "-q", "--no-verify", "-f", "origin", f"{self.marked}:refs/heads/feature")
        shallow = self.tmp / "shallow"
        p.git("clone", "-q", "--depth", "1", "--branch", "feature", "file://" + str(p.bare), str(shallow), cwd=self.tmp)
        p.git("config", "core.hooksPath", ".githooks", cwd=shallow)
        code, out = p.push("origin", "HEAD:refs/heads/main", cwd=shallow)
        self.assertNotEqual(code, 0, out)
        self.assertIn("git fetch --deepen=200 origin main", out)


class PrePush(Base):
    def build(self):
        super().build()
        self.p.git("checkout", "-q", "-b", "feature")

    def test_lists_pushed_commits(self):
        p = self.p
        p.write("src/a.py", "a = 1\n"); p.commit("first change")
        p.write("src/a.py", "a = 2\n"); p.commit("second change")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("pushing 2 commit(s) to refs/heads/feature", out)
        self.assertIn("first change", out)
        self.assertIn("all green", out)

    def test_nothing_new_is_said_plainly(self):
        p = self.p  # git skips up-to-date refs, so the hook is fed the line directly
        code, out = p.run("bash", ".githooks/pre-push", "origin", str(p.bare),
                          stdin=f"refs/heads/main {p.base} refs/heads/main {p.base}\n")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing new to push to refs/heads/main", out)
        self.assertIn("did you commit?", out)

    def test_new_ref_on_known_commits_is_a_creation(self):
        code, out = self.p.push("origin", "HEAD:refs/heads/copy")
        self.assertEqual(code, 0, out)
        self.assertIn(f"creating refs/heads/copy at {self.p.base[:7]}: all its commits are already on the remote", out)
        self.assertNotIn("commit(s)", out)
        self.assertNotIn("did you commit?", out)

    def test_rewind_warns_with_the_commits_that_leave(self):
        p = self.p
        p.write("src/a.py", "a = 1\n"); p.commit("one")
        p.write("src/a.py", "a = 2\n"); p.commit("two")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        code, out = p.push("-f", "origin", f"{p.base}:refs/heads/feature")
        self.assertEqual(code, 0, out)
        self.assertIn(f"WARNING: rewinding refs/heads/feature from {p.sha()[:7]} to {p.base[:7]}: "
                      "2 commit(s) leave this branch", out)
        self.assertNotIn("did you commit?", out)

    def test_sideways_force_push_warns_with_the_commits_that_leave(self):
        p = self.p
        p.write("src/a.py", "a = 1\n"); p.commit("one")
        p.write("src/a.py", "a = 2\n"); p.commit("two")
        self.assertEqual(p.push("origin", "feature")[0], 0)
        old = p.sha()
        p.git("checkout", "-q", "-b", "other", p.base)
        p.write("src/b.py", "b = 1\n"); p.commit("elsewhere")
        self.assertEqual(p.push("origin", "other")[0], 0)
        code, out = p.push("-f", "origin", "other:refs/heads/feature")
        self.assertEqual(code, 0, out)
        self.assertIn(f"moving refs/heads/feature to {p.sha()[:7]}: 1 commit(s) it gains", out)
        self.assertIn(f"WARNING: moving refs/heads/feature sideways from {old[:7]} to {p.sha()[:7]}: "
                      "2 commit(s) leave this branch", out)

    def test_fast_forward_to_commits_of_other_branches_counts_what_it_gains(self):
        p = self.p
        p.write("src/a.py", "a = 1\n"); p.commit("one")
        p.write("src/a.py", "a = 2\n"); p.commit("two")
        p.write("src/a.py", "a = 3\n"); p.commit("three")
        self.assertEqual(p.push("origin", "feature")[0], 0)
        self.assertEqual(p.push("origin", f"{p.base}:refs/heads/other")[0], 0)
        code, out = p.push("origin", "feature:refs/heads/other")
        self.assertEqual(code, 0, out)
        self.assertIn(f"moving refs/heads/other to {p.sha()[:7]}: 3 commit(s) it gains, "
                      "already on the remote in other branches", out)

    def markers(self, gitdir=None):
        return sorted((gitdir or self.p.work / ".git").glob("gw-push-in-progress.*"))

    def marker_check(self, body="exit 0"):
        """A check that copies the push marker (while the hook still runs) to snap.txt, then runs `body`."""
        p = self.p
        self.snap = self.tmp / "snap.txt"
        self.marker = p.work / ".git" / "gw-push-in-progress"  # the prefix: the files are gw-push-in-progress.<pid>
        p.write("check.sh", f'cp "$(git rev-parse --git-dir)"/gw-push-in-progress.* "{self.snap}"; {body}\n')
        p.commit("check records the push marker")

    def test_push_marker_exists_while_checking_and_is_removed_after_success(self):
        p = self.p
        self.marker_check()
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        lines = self.snap.read_text().splitlines()
        self.assertTrue(lines[0].isdigit(), lines)  # the hook's pid
        self.assertEqual(lines[1:], [f"{p.sha()} feature"], "the local sha being pushed, then the branch")
        self.assertEqual(self.markers(), [], "the marker must go when the push ends")
        self.assertEqual([f.name for f in (p.work / ".git").glob("gw-push-in-progress*")], [])

    def test_push_marker_is_removed_after_a_failing_check(self):
        p = self.p
        self.marker_check("exit 1")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertTrue(self.snap.exists(), "the marker was there while the check ran")
        self.assertEqual(self.markers(), [], "the marker must go when the push fails")

    def test_push_marker_is_removed_when_the_hook_is_interrupted(self):
        p = self.p
        started = self.tmp / "started"
        p.write("check.sh", f'touch "{started}"; sleep 30\n'); p.commit("slow check")
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            started.unlink() if started.exists() else None
            proc = subprocess.Popen(["bash", ".githooks/pre-push", "origin", str(p.bare)], cwd=p.work, env=p.env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    start_new_session=True)
            proc.stdin.write(f"refs/heads/feature {p.sha()} refs/heads/feature {ZERO}\n"); proc.stdin.close()
            waits.wait_for(lambda: started.exists(), 10)
            self.assertTrue(started.exists(), "the check never started")
            marker = p.work / ".git" / f"gw-push-in-progress.{proc.pid}"
            self.assertEqual(marker.read_text().splitlines()[0], str(proc.pid), "the marker holds the hook's pid")
            os.killpg(proc.pid, sig)
            proc.stdin = None  # already closed: communicate() in Python 3.12 would flush it and raise
            proc.communicate(timeout=waits.timeout(30))
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(marker.exists(), f"the marker must go when the hook gets {sig.name}")

    def test_push_marker_lists_the_local_sha_of_each_ref_and_skips_deletions(self):
        p = self.p
        first = p.sha()
        p.write("src/a.py", "a = 1\n"); p.commit("second commit")
        second = p.sha()
        self.marker_check("exit 0")
        third = p.sha()
        self.snap = self.tmp / "snap.txt"
        stdin = (f"refs/heads/feature {third} refs/heads/feature {ZERO}\n"
                 f"refs/heads/old {ZERO} refs/heads/gone {first}\n"
                 f"HEAD~1 {second} refs/heads/other {ZERO}\n")
        code, out = p.run("bash", ".githooks/pre-push", "origin", str(p.bare), stdin=stdin)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snap.read_text().splitlines()[1:], [f"{third} feature", f"{second} HEAD~1"])  # the local ref name, not the remote one
        self.assertFalse(self.marker.exists())

    def linked(self):
        """A linked worktree `second` on a commit with the hooks: (path, absolute git dir)."""
        p = self.p
        other = self.tmp / "other-wt"
        p.git("worktree", "add", "-q", "-b", "second", str(other))
        return other, Path(p.git("rev-parse", "--absolute-git-dir", cwd=other).stdout.strip())

    def lists(self, *dirs):
        """Shell text that, in a check, writes the marker file names of each git dir to <tmp>/ls-<n>.txt."""
        return "; ".join(f'ls "{d}" > "{self.tmp}/ls-{i}.txt"' for i, d in enumerate(dirs))

    def test_push_marker_is_per_worktree(self):
        p = self.p
        other, other_dir = self.linked()
        self.assertNotEqual(other_dir, p.work / ".git")
        p.write("check.sh", self.lists(p.work / ".git", other_dir) + "\n")
        p.commit("check lists both git dirs")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("gw-push-in-progress.", (self.tmp / "ls-0.txt").read_text())
        self.assertNotIn("gw-push-in-progress", (self.tmp / "ls-1.txt").read_text(), "the other worktree must not see it")
        self.assertEqual(self.markers(), [])

    def test_push_from_a_linked_worktree_marks_its_own_git_dir_with_an_absolute_hooks_path(self):
        p = self.p
        other, other_dir = self.linked()
        p.git("config", "core.hooksPath", str(p.work / ".githooks"))  # absolute: the hook file is the main checkout's
        stale = p.work / ".git" / "gw-push-in-progress.999999"
        stale.write_text("999999\nmain\n")
        (other / "check.sh").write_text(self.lists(p.work / ".git", other_dir) + "\n")
        p.git("add", "-A", cwd=other); p.git("commit", "-q", "-m", "check in linked", cwd=other)
        code, out = p.run("git", "push", "-q", "origin", "second", cwd=other)
        self.assertEqual(code, 0, out)
        self.assertRegex((self.tmp / "ls-1.txt").read_text(), r"gw-push-in-progress\.\d+")
        self.assertNotRegex((self.tmp / "ls-0.txt").read_text().replace("999999", ""), r"gw-push-in-progress\.\d+",
                            "the main checkout's git dir must not get the linked push's marker")
        self.assertEqual(stale.read_text(), "999999\nmain\n", "the main checkout's marker is untouched")
        self.assertEqual(self.markers(other_dir), [], "removed at the end of its own push")

    def test_push_marker_keeps_the_local_branch_of_a_refspec_with_another_remote_name(self):
        p = self.p
        self.marker_check()
        stdin = f"refs/heads/feature {p.sha()} refs/heads/remote-name {ZERO}\n"
        code, out = p.run("bash", ".githooks/pre-push", "origin", str(p.bare), stdin=stdin)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snap.read_text().splitlines()[1:], [f"{p.sha()} feature"])

    def test_push_marker_of_another_push_is_not_removed_by_this_one(self):
        p = self.p
        marker = p.work / ".git" / "gw-push-in-progress.999999"
        self.marker_check("printf '999999\\nother\\n' > \"$(git rev-parse --git-dir)/gw-push-in-progress.999999\"")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(marker.read_text(), "999999\nother\n")

    def test_failing_check_blocks_the_push(self):
        p = self.p
        p.write("check.sh", "echo broken-check-output; exit 1\n"); p.commit("break the check")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertIn("broken-check-output", out)
        self.assertIn("--no-verify", out)

    def test_check_runs_on_the_pushed_commit_not_the_working_tree(self):
        p = self.p
        p.write("check.sh", "test ! -e broken\n"); p.commit("check refuses a broken file")
        p.write("broken", "uncommitted\n")       # dirty working tree that would fail the check in place
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        (p.work / "broken").unlink()
        p.write("broken", "committed\n"); p.commit("commit the broken file")
        (p.work / "broken").unlink()             # clean-looking working tree, broken commit
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertEqual(p.git("worktree", "list").stdout.count("\n"), 1, "temporary worktree left behind")

    def test_a_push_waits_for_no_one_but_refuses_while_another_check_holds_the_lock(self):
        p = self.p
        holder = subprocess.Popen(["sleep", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # B42: not the runner's output
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        start = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(holder.pid)], capture_output=True, text=True,
                                        env=dict(os.environ, LC_ALL="C")).stdout.split())
        lock = p.work / ".git" / "gw" / "check.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(f"{holder.pid}|{start}|abc123abc123|/some/log", lock)
        ran = p.work / "ran-marker"
        p.write("check.sh", f"touch {ran}\n")
        p.commit("a check that leaves a marker")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"another check is running (pid {holder.pid}, sha abc123abc123)", out)
        self.assertIn("another check holds the lock", out)
        self.assertNotIn("cannot take the check lock", out)
        self.assertFalse(ran.exists(), "the check must not run while the lock is held")
        self.assertEqual(os.readlink(lock).split("|")[0], str(holder.pid), "the holder's lock is untouched")

    def test_a_lock_that_cannot_be_created_says_so_instead_of_busy(self):
        p = self.p
        (p.work / ".git" / "gw").write_text("a file where the lock folder should be\n")
        p.write("check.sh", "true\n")
        p.commit("a check")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("cannot create <git common dir>/gw for the lock", out)
        self.assertIn("cannot take the check lock (above, exit 1)", out)
        self.assertNotIn("another check holds the lock", out)

    def test_a_push_takes_the_lock_while_it_checks_and_releases_it(self):
        p = self.p
        seen = p.work / "lock-seen"
        p.write("check.sh", f'readlink "$(git rev-parse --git-common-dir)/gw/check.lock" > {seen}\n')
        p.commit("a check that reads the lock")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertRegex(seen.read_text(), r"^\d+\|.*\|" + p.sha() + r"\|.*(?:gw-)?pre-push-check\.[^|]+\n$")
        self.assertFalse(os.path.lexists(p.work / ".git" / "gw" / "check.lock"), "released when the hook ends")

    def test_checks_know_whether_the_push_goes_to_the_protected_branch(self):
        p = self.p
        p.write("check.sh", 'echo "protected=$GW_PUSH_PROTECTED"; [ "$GW_PUSH_PROTECTED" = false ]\n')
        p.commit("check only passes off the protected branch")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        code, out = p.push("origin", "HEAD:refs/heads/feature", "HEAD:refs/heads/main")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertIn("protected=true", out)

    def test_checks_run_in_order_and_all_must_pass(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["check"] = ["bash check.sh", "test -e second-ok"]
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("two checks")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("test -e second-ok", out)

    def test_conflict_markers_refused(self):
        p = self.p
        p.write("src/merged.py", "\n".join([MARK_OPEN, "a = 1", "=======", "a = 2", MARK_CLOSE, ""]))
        p.commit("bad merge")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("conflict markers", out)

    def test_rej_and_orig_files_refused(self):
        p = self.p
        p.write("src/a.py.rej", "leftover\n"); p.commit("leftover")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn(".rej", out)

    def test_conflict_markers_already_on_another_branch_refused_on_the_protected_branch(self):
        p = self.p  # a task that publishes alone: git push origin <branch>:main, its commits already on the remote
        p.write("src/merged.py", "\n".join([MARK_OPEN, "a = 1", "=======", "a = 2", MARK_CLOSE, ""]))
        p.commit("bad merge")
        self.assertEqual(p.push("--no-verify", "origin", "feature")[0], 0)
        code, out = p.push("origin", "feature:main")
        self.assertNotEqual(code, 0, out)
        self.assertIn("this push to main has conflict markers", out)
        self.assertIn("src/merged.py", out)

    def test_rej_already_on_another_branch_refused_on_the_protected_branch(self):
        p = self.p
        p.write("src/a.py.orig", "leftover\n"); p.commit("leftover")
        self.assertEqual(p.push("--no-verify", "origin", "feature")[0], 0)
        code, out = p.push("origin", "feature:main")
        self.assertNotEqual(code, 0, out)
        self.assertIn("this push to main adds *.rej / *.orig leftovers", out)

    def test_leftovers_only_on_the_protected_branch_already_are_not_blamed_on_the_push(self):
        p = self.p  # main already carries a marker: a push that does not touch that file is not refused for it
        p.git("checkout", "-q", "main")
        p.write("docs/old.md", "\n".join([MARK_OPEN, "x", MARK_CLOSE, ""])); p.commit("old marker")
        self.assertEqual(p.push("--no-verify", "origin", "main")[0], 0)
        p.write("docs/notes.md", "content only\n"); p.commit("content")
        code, out = p.push("origin", "main")
        self.assertEqual(code, 0, out)

    def test_deleting_a_branch_is_not_checked(self):
        p = self.p
        self.assertEqual(p.push("origin", "feature")[0], 0)
        p.write("check.sh", "exit 1\n"); p.commit("break the check")
        code, out = p.push("origin", ":feature")
        self.assertEqual(code, 0, out)

    def test_optional_scripts_are_called_with_the_ref_lines(self):
        p = self.p
        hook = p.work / ".claude" / "gw" / "scripts" / "related-tests.sh"
        hook.write_text("#!/usr/bin/env bash\nread -r ref _ ; echo \"related saw $ref\"; grep -q check.sh \"$1\" || "
                        "{ echo related-missing-file; exit 1; }\n")
        hook.chmod(0o755)
        p.write("check.sh", "exit 0 # touched\n"); p.commit("touch check")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("related saw refs/heads/feature", out)


    def test_optional_script_without_exec_bit_still_runs(self):
        p = self.p
        hook = p.work / ".claude" / "gw" / "scripts" / "related-tests.sh"
        hook.write_text("#!/usr/bin/env bash\necho related-ran-and-failed; exit 1\n")
        hook.chmod(0o644)  # lost its exec bit: present still means it runs
        p.write("src/a.py", "a = 1\n"); p.commit("code")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("related-ran-and-failed", out)


class PrePushWip(Snapshot):
    """E84: `push.sh --wip` and the hook's GW_PUSH_WIP: a WIP: head goes to a working branch with no check, never to the
    protected one. The project's check is red (`exit 1`), so a push that ran it would fail."""
    prefix = "gw-wip-"

    def build(self):
        self.p = Project(self.tmp, check="exit 1")
        shutil.copy2(ROOT / "scripts" / "private-check.py", self.p.work / ".claude" / "gw" / "scripts" / "private-check.py")
        self.p.git("checkout", "-q", "-b", "feature")
        self.push_sh = str(self.p.work / ".claude" / "gw" / "scripts" / "push.sh")

    def wip(self, *args, env=None):
        return self.p.run("bash", self.push_sh, *args, env=env)

    def remote(self, branch):
        r = self.p.git("rev-parse", "--verify", "-q", f"refs/heads/{branch}", cwd=self.p.bare, ok=False)
        return r.stdout.strip()

    def commit_wip(self, subject="WIP: half done"):
        self.p.write("src/a.py", f"a = {subject!r}\n")
        self.p.commit(subject)

    def test_wip_head_is_pushed_without_the_check_to_a_new_branch(self):
        p = self.p
        self.commit_wip()
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote("feature"), p.sha(), "ls-remote must have the WIP commit")
        self.assertIn("no check or related tests run (E84)", out)
        record = Path(p.git("rev-parse", "--absolute-git-dir").stdout.strip(), "gw-wip-pushes").read_text()
        self.assertIn(f" {p.sha()} feature", record)

    def test_without_wip_the_same_push_runs_the_red_check_and_is_refused(self):
        self.commit_wip()
        code, out = self.wip("feature", env={"GW_PUSH_WIP": "1"})  # a stray variable must not skip the check
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("no check or related tests run", out)
        self.assertIn("pre-push:", out)
        self.assertIn("check failed on", out)  # the project's red check really ran, and its failure is the reason
        self.assertIn("'bash check.sh'", out)
        self.assertEqual(self.remote("feature"), "")

    def commit_as(self, subject, name, text="b = 2\n"):
        self.p.write("src/b.py", text)
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", subject, env={"GIT_AUTHOR_NAME": name, "GIT_COMMITTER_NAME": name})

    def test_wip_keeps_the_author_guard(self):
        p = self.p
        p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, authorDeny=["Claude"]), indent=2))
        p.commit("config")
        self.commit_as("WIP: by an agent", "Claude")
        code, out = self.wip("--wip", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("the push carries commits by an identity in authorDeny", out)
        self.assertEqual(self.remote("feature"), "")

    def test_wip_keeps_the_private_data_guard(self):
        self.commit_as("WIP: with a key", "t", "key = '" + "AKIA" + "ABCDEFGH12345678" + "'\n")
        code, out = self.wip("--wip", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("the push carries private data or a key", out)
        self.assertEqual(self.remote("feature"), "")

    def test_wip_with_an_invalid_config_is_still_pushed(self):
        p = self.p
        p.write(".claude/gw.json", "{ not json")
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "WIP: broke the config")
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("is invalid; this WIP push is judged by the config of", out)
        self.assertEqual(self.remote("feature"), p.sha())

    def test_wip_does_not_send_tags_even_with_follow_tags(self):
        p = self.p
        self.commit_wip()
        p.git("config", "push.followTags", "true")
        p.git("tag", "-a", "-m", "t", "v-wip")
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote("feature"), p.sha())
        self.assertEqual(p.git("tag", "-l", cwd=p.bare).stdout.strip(), "", "the tag must stay local")

    def test_a_head_without_wip_is_refused_with_the_reason_and_not_pushed(self):
        for subject in ("fix: done", "WIP half done", "wip: lower", " WIP: leading space", "fix: WIP: inside"):
            with self.subTest(subject=subject):
                self.commit_wip(subject)
                code, out = self.wip("--wip", "feature")
                self.assertEqual(code, 1, out)
                self.assertIn("--wip needs the head commit of 'feature' to start with 'WIP:'", out)
                self.assertEqual(self.remote("feature"), "")

    def test_empty_subject_is_refused(self):
        self.p.write("src/a.py", "a = 1\n")
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--allow-empty-message", "-m", "")
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 1, out)
        self.assertIn("to start with 'WIP:' (it is '')", out)

    def test_the_protected_branch_is_refused_even_with_a_wip_head(self):
        p = self.p
        p.git("checkout", "-q", "main")
        self.commit_wip()
        before = self.remote("main")
        code, out = self.wip("--wip")
        self.assertEqual(code, 1, out)
        self.assertIn("--wip never pushes to the protected branch (main)", out)
        self.assertEqual(self.remote("main"), before)

    def test_the_hook_alone_refuses_the_protected_branch_a_non_wip_head_and_a_deletion(self):
        p = self.p
        env = {"GW_PUSH_WIP": "1"}
        self.commit_wip()
        code, out = p.push("origin", "HEAD:refs/heads/main", env=env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("a WIP push never goes to the protected branch (main)", out)
        self.commit_wip("fix: done")
        code, out = p.push("origin", "feature", env=env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("does not start with 'WIP:'", out)
        self.assertEqual(self.remote("feature"), "")
        code, out = p.push("origin", "--delete", "main", env=env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("covers pushing a WIP: commit, not deleting refs/heads/main", out)
        self.assertNotEqual(self.remote("main"), "")

    def test_the_hook_alone_refuses_a_tag(self):
        self.commit_wip()
        self.p.git("tag", "t1")
        code, out = self.p.push("origin", "t1", env={"GW_PUSH_WIP": "1"})
        self.assertNotEqual(code, 0, out)
        self.assertIn("covers branches only, not refs/tags/t1", out)

    def test_detached_head_needs_the_branch_argument(self):
        p = self.p
        self.commit_wip()
        p.git("checkout", "-q", "--detach")
        code, out = self.wip("--wip")
        self.assertEqual(code, 2, out)
        self.assertIn("detached HEAD and no branch given", out)
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote("feature"), p.sha("feature"))

    def test_no_origin_fails_before_pushing(self):
        self.commit_wip()
        self.p.git("remote", "remove", "origin")
        code, out = self.wip("--wip", "feature")
        self.assertEqual(code, 2, out)
        self.assertIn("has no remote 'origin'", out)


class PrePushWorktree(Base):
    """The temporary worktree the pre-push runs `check` in (anything but the clean working copy), its linked paths,
    the wrapper and the logs. `dirty` is an untracked file: it makes the working copy not clean."""

    def build(self):
        super().build()
        self.p.git("checkout", "-q", "-b", "feature")
        self.gwdir = self.gw_folder(self.tmp)

    def gw_folder(self, base, project=None):
        """<base>/gw-pre-push-wt-<uid>-<cksum of the common git dir>: the hook's per-user, per-repo folder."""
        project = project or self.p
        r = subprocess.run(["bash", "-c", 'cd "$(git rev-parse --git-common-dir)" && pwd | tr -d "\\n" | cksum'],
                           cwd=project.work, env=project.env, capture_output=True, text=True, check=True)
        return Path(base) / f"gw-pre-push-wt-{os.getuid()}-{r.stdout.split()[0]}"

    def age(self, path, hours=25):
        old = time.time() - hours * 3600
        os.utime(path, (old, old))

    def configure(self, **keys):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg.update(keys)
        p.write(".claude/gw.json", json.dumps(cfg))

    def leftovers(self):
        return sorted(x.name for x in self.gwdir.glob("wt.*")) if self.gwdir.is_dir() else []

    def assertNoWorktreeLeft(self, repo=None):
        repo = repo or self.p.work
        self.assertEqual(self.p.git("worktree", "list", cwd=repo).stdout.count("\n"),
                         self.worktrees_before, "temporary worktree left in git's list")
        self.assertEqual(self.leftovers(), [], "temporary worktree left on disk")

    worktrees_before = 1

    def where_check_ran(self, pwd_file):
        self.p.write("check.sh", f'pwd -P >> "{pwd_file}"\n')
        self.p.commit("check records where it runs")
        self.p.write("dirty", "untracked\n")

    def test_worktree_lives_in_a_per_repo_tmpdir_folder_never_in_the_git_dir(self):
        pwd_file = self.tmp / "pwd.txt"
        self.where_check_ran(pwd_file)
        code, out = self.p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        ran = Path(pwd_file.read_text().strip())
        self.assertEqual(ran.parent, self.gwdir.resolve())
        self.assertRegex(ran.name, r"^wt\.[A-Za-z0-9]{6}\.d$")
        self.assertNotIn("/.git/", str(ran) + "/", "jest-haste-map and others ignore paths under .git/")
        self.assertFalse((self.p.work / ".git" / "gw-pre-push").exists())
        self.assertNoWorktreeLeft()

    def test_two_repos_get_separate_worktree_folders(self):
        other = Project(Path(tempfile.mkdtemp(prefix="gw-ganchos-b-", dir=self.tmp)).resolve())
        self.assertNotEqual(self.gwdir, self.gw_folder(self.tmp, other))
        other.git("checkout", "-q", "-b", "feature")
        other.write("dirty", "untracked\n")
        self.p.write("dirty", "untracked\n")
        for project in (self.p, other):
            code, out = project.push("origin", "feature")
            self.assertEqual(code, 0, out)
        self.assertNoWorktreeLeft()

    def test_worktree_dir_relative_to_the_repo_root(self):
        p = self.p
        pwd_file = self.tmp / "pwd.txt"
        self.configure(worktreeDir=".cache/wt")
        p.write(".gitignore", ".cache/\ndirty\n")
        self.where_check_ran(pwd_file)
        p.write("dirty2", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        ran = Path(pwd_file.read_text().strip())
        self.gwdir = self.gw_folder(p.work / ".cache" / "wt")
        self.assertEqual(ran.parent, self.gwdir.resolve())
        self.assertNoWorktreeLeft()

    def test_worktree_dir_absolute(self):
        p = self.p
        pwd_file = self.tmp / "pwd.txt"
        shared = self.tmp / "sandbox visible"
        self.configure(worktreeDir=str(shared) + "/")
        self.where_check_ran(pwd_file)
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.gwdir = self.gw_folder(shared)
        self.assertEqual(Path(pwd_file.read_text().strip()).parent, self.gwdir.resolve())
        self.assertNoWorktreeLeft()

    def test_unwritable_worktree_dir_fails_closed_naming_the_key(self):
        p = self.p
        blocker = self.tmp / "a-file"
        blocker.write_text("not a folder\n")
        self.configure(worktreeDir=str(blocker / "sub"))
        self.where_check_ran(self.tmp / "pwd.txt")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("cannot create", out)
        self.assertIn("worktreeDir", out)

    def test_worktree_folder_is_private_to_the_user(self):
        self.where_check_ran(self.tmp / "pwd.txt")
        code, out = self.p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gwdir.stat().st_mode & 0o777, 0o700)

    def test_a_symlinked_worktree_folder_is_refused(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        self.gwdir.symlink_to(elsewhere)
        self.where_check_ran(self.tmp / "pwd.txt")
        code, out = self.p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("is a symlink", out)
        self.assertEqual(list(elsewhere.iterdir()), [], "nothing may be written through the symlink")

    def test_clean_working_copy_runs_in_place(self):
        pwd_file = self.tmp / "pwd.txt"
        self.p.write("check.sh", f'pwd -P >> "{pwd_file}"\n')
        self.p.commit("check records where it runs")
        code, out = self.p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(Path(pwd_file.read_text().strip()), self.p.work.resolve())
        self.assertFalse(self.gwdir.exists())

    def test_linked_worktree_uses_the_common_git_dir(self):
        p = self.p
        pwd_file = self.tmp / "pwd.txt"
        self.where_check_ran(pwd_file)
        (p.work / "dirty").unlink()
        linked = self.tmp / "linked"
        p.git("worktree", "add", "-q", "-b", "side", str(linked))
        (linked / "node_modules").mkdir()
        (linked / "node_modules" / "m").write_text("m\n")
        p.write("check.sh", f'pwd -P >> "{pwd_file}"; test -e node_modules/m\n')
        (linked / "check.sh").write_text(f'pwd -P >> "{pwd_file}"; test -e node_modules/m\n')
        p.git("add", "-A", cwd=linked)
        p.git("commit", "-q", "-m", "side change", cwd=linked)
        (linked / "dirty").write_text("untracked\n")
        r = p.git("push", "origin", "side", cwd=linked, ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        ran = Path(pwd_file.read_text().strip())
        self.assertEqual(ran.parent, self.gwdir.resolve(), "must be the common git dir, not .git/worktrees/<name>")
        self.worktrees_before = 2
        self.assertNoWorktreeLeft(linked)

    def test_default_links_and_listed_paths_incl_spaces_files_and_missing_sources(self):
        p = self.p
        self.configure(worktreeLinks=["my dir/deps", "backend/node_modules", ".env", "absent", "docs/", "trailing/"])
        ran_check = self.tmp / "ran-check"
        p.write("check.sh", 'test -e "my dir/deps/d" && test -e backend/node_modules/b && test -e .env '
                            '&& test ! -e absent && test ! -L docs && test -L .env && test ! -e node_modules '
                            f'&& test -e trailing/t && echo ok >> "{ran_check}"\n')
        p.commit("check sees the links")
        for rel in ("my dir/deps/d", "backend/node_modules/b", "node_modules/default", "trailing/t"):
            p.write(rel, "x\n")
        p.write(".env", "SECRET=1\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertNoWorktreeLeft()
        self.assertEqual((p.work / "docs" / "notes.md").read_text(), "notes\n", "a tracked path is never replaced")

    def test_default_worktree_links_are_node_modules_and_venv(self):
        p = self.p
        p.write("check.sh", 'test -e node_modules/m && test -e .venv/v && test ! -e other/o\n')
        p.commit("check sees the default links")
        p.write("node_modules/m", "m\n"); p.write(".venv/v", "v\n"); p.write("other/o", "o\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)

    def test_empty_worktree_links_link_nothing(self):
        p = self.p
        self.configure(worktreeLinks=[])
        p.write("check.sh", 'test ! -e node_modules\n')
        p.commit("check sees no link")
        p.write("node_modules/m", "m\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)

    def test_worktree_links_outside_the_repo_are_refused_with_the_command(self):
        p = self.p
        self.configure(worktreeLinks=["../outside"])
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "bad link")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("cannot read 'check' from .claude/gw.json", out)
        self.assertIn("config.py", out)
        self.assertIn("validate", out)

    def test_path_with_spaces_everywhere(self):
        shutil.rmtree(self.tmp)
        self.tmp = Path(tempfile.mkdtemp(prefix="gw ganchos ")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.p = p = Project(self.tmp)
        self.gwdir = self.gw_folder(self.tmp)
        p.git("checkout", "-q", "-b", "feature")
        self.configure(worktreeLinks=["my deps"])
        p.write("check.sh", 'test -e "my deps/d"\n')
        p.commit("check sees the link")
        p.write("my deps/d", "d\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertNoWorktreeLeft()

    def test_check_wrapper_prefixes_each_check(self):
        p = self.p
        p.write("wrap.sh", 'echo "wrapped: $*" >> "$WRAP_LOG"; "$@"\n')
        self.configure(checkWrapper="bash wrap.sh", check=["bash check.sh", "test -e check.sh"])
        p.commit("wrapper")
        p.write("dirty", "untracked\n")
        log = self.tmp / "wrap.log"
        code, out = p.push("origin", "feature", env={"WRAP_LOG": str(log)})
        self.assertEqual(code, 0, out)
        self.assertEqual(log.read_text().splitlines(), ["wrapped: bash -c bash check.sh", "wrapped: bash -c test -e check.sh"])
        self.assertIn("check 'bash wrap.sh bash -c 'bash check.sh''", out)

    def test_check_wrapper_wraps_a_compound_check_as_a_whole(self):
        p = self.p
        p.write("wrap.sh", 'echo "args:$#" >> "$WRAP_LOG"; "$@"\n')
        out_file = self.tmp / "both.txt"
        self.configure(checkWrapper="bash wrap.sh", check=[f'echo a >> "{out_file}" && echo b >> "{out_file}"'])
        p.commit("compound check")
        log = self.tmp / "wrap.log"
        code, out = p.push("origin", "feature", env={"WRAP_LOG": str(log)})
        self.assertEqual(code, 0, out)
        self.assertEqual(log.read_text().splitlines(), ["args:3"], "the wrapper gets `bash -c <whole a && b>`")
        self.assertEqual(out_file.read_text(), "a\nb\n")

    def test_worktree_links_through_a_committed_symlink_never_write_outside(self):
        p = self.p
        outside = self.tmp / "outside"
        outside.mkdir()
        self.configure(worktreeLinks=["cache/x"])
        os.symlink(str(outside), p.work / "cache")
        p.commit("evil symlink")
        (p.work / "cache").unlink()  # the working copy has a real folder; the pushed tree has the symlink
        p.write("cache/x", "x\n")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("resolves outside the temporary worktree", out)
        self.assertIn("worktreeLinks", out)
        self.assertEqual(list(outside.iterdir()), [], "nothing may be created outside the worktree")
        self.assertNoWorktreeLeft()

    def test_orphan_cleanup_prunes_nothing_else(self):
        p = self.p
        gone = self.tmp / "gone-worktree"
        p.git("worktree", "add", "-q", "--detach", str(gone), "HEAD")
        shutil.rmtree(gone)  # git still lists it (prunable): not ours to prune
        self.worktrees_before = 2
        self.gwdir.mkdir()
        (self.gwdir / "wt.nogit0.d").mkdir()
        (self.gwdir / "wt.nogit0").write_text("999999999\n")
        self.age(self.gwdir / "wt.nogit0")
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("gone-worktree", p.git("worktree", "list").stdout)
        self.assertEqual(self.leftovers(), [], "an orphan git does not know is removed with a plain rm")

    def test_a_marker_still_empty_belongs_to_a_push_starting_up(self):
        p = self.p
        self.gwdir.mkdir()
        (self.gwdir / "wt.empty0").write_text("")
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.leftovers(), ["wt.empty0"])

    def test_a_process_of_another_user_counts_as_alive(self):
        p = self.p
        self.gwdir.mkdir()
        p.git("worktree", "add", "-q", "--detach", str(self.gwdir / "wt.other0.d"), "HEAD")
        (self.gwdir / "wt.other0").write_text("4242\n")
        fake = self.tmp / "fake-kill.sh"
        fake.write_text('kill() { echo "bash: kill: ($2) - Operation not permitted" >&2; return 1; }\n')
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature", env={"BASH_ENV": str(fake)})
        self.assertEqual(code, 0, out)
        self.assertEqual(self.leftovers(), ["wt.other0", "wt.other0.d"])
        self.worktrees_before = 2

    def test_failing_wrapper_blocks_and_names_the_full_command(self):
        p = self.p
        p.write("wrap.sh", 'echo wrapper-refused; exit 3\n')
        self.configure(checkWrapper="bash wrap.sh")
        p.commit("wrapper that refuses")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertIn("'bash wrap.sh bash -c 'bash check.sh''", out)
        self.assertIn("wrapper-refused", out)
        self.assertIn("reproduce with: bash wrap.sh bash -c 'bash check.sh'", out)

    def test_each_failing_check_keeps_its_own_log(self):
        p = self.p
        p.write("check.sh", 'echo "boom-$RANDOM-$$"; exit 1\n')
        p.commit("failing check")
        logs = []
        for _ in range(2):
            code, out = p.push("origin", "feature")
            self.assertNotEqual(code, 0, out)
            found = re.search(r"full log: (\S+)\)", out)
            self.assertIsNotNone(found, out)
            logs.append(Path(found.group(1)))
        self.assertNotEqual(logs[0], logs[1], "a second push must not overwrite the first one's log")
        for log in logs:
            self.assertRegex(log.name, r"^pre-push-check\.[A-Za-z0-9]{6}$")  # E175: in <git dir>/gw/test-logs
            self.assertEqual(log.parent, p.work / ".git" / "gw" / "test-logs")
            self.assertIn("boom-", log.read_text())

    def test_a_failing_check_ends_its_tail_with_the_failing_test_names(self):  # E175
        p = self.p
        p.write("check.sh", 'echo "FAIL: test_alpha (m.C)"; for i in $(seq 1 60); do echo "noise$i"; done; exit 1\n')
        p.commit("failing check with a named test")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("noise20\n", out)
        self.assertIn("noise60", out)
        self.assertIn("pre-push: failing tests (checkFailNames):\nFAIL: test_alpha (m.C)", out)
        self.configure(checkFailNames="")
        p.commit("names off")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("failing tests (checkFailNames)", out)

    def test_a_failing_check_keeps_its_log_when_checkFailNames_cannot_be_read(self):  # E175 review
        p = self.p
        p.write("check.sh", 'echo "FAIL: test_alpha (m.C)"; exit 1\n')
        p.commit("failing check")
        cfg = p.work / ".claude" / "gw" / "scripts" / "config.py"  # only that one read fails, as a crash of config.py would
        cfg.write_text("import sys\nif sys.argv[-2:] == ['get', 'checkFailNames']:\n    sys.exit(1)\n" + cfg.read_text())
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        found = re.search(r"check failed on \w+: .*\(full log: (\S+)\)", out)
        self.assertIsNotNone(found, out)
        self.assertIn("FAIL: test_alpha", Path(found.group(1)).read_text())  # the log is still there

    def test_passing_checks_leave_no_log(self):
        code, out = self.p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(list(self.tmp.glob("gw-pre-push-check.*")), [])
        self.assertEqual(list((self.p.work / ".git" / "gw" / "test-logs").glob("*")), [])

    def test_two_pushes_at_once_do_not_touch_each_others_worktree(self):
        p = self.p
        pwds = self.tmp / "pwds.txt"
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["checkLockWait"] = 60  # the second push waits for the lock instead of being refused
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("check.sh", f'pwd -P >> "{pwds}"; sleep 3; test -f check.sh\n')
        p.commit("slow check")
        p.git("branch", "other")
        p.write("more.txt", "more\n"); p.commit("one more")
        p.write("dirty", "untracked\n")

        def start(*args):
            return subprocess.Popen(["git", "push", *args], cwd=p.work, env=p.env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
        first = start("origin", "feature")
        waits.wait_for(lambda: pwds.exists(), 10)
        second = start("origin", "other:refs/heads/other")
        out1, out2 = first.communicate(timeout=waits.timeout(60))[0], second.communicate(timeout=waits.timeout(60))[0]
        self.assertEqual((first.returncode, second.returncode), (0, 0), out1 + out2)
        self.assertEqual(len(set(pwds.read_text().split("\n")) - {""}), 2, "each push needs a worktree of its own")
        self.assertNoWorktreeLeft()

    def test_a_worktree_left_by_a_dead_push_is_removed_but_a_live_one_stays(self):
        p = self.p
        self.gwdir.mkdir()
        proc = subprocess.Popen(["true"]); proc.wait(); dead_pid = proc.pid
        live = subprocess.Popen(["sleep", "60"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # B42: not the runner's output
        self.addCleanup(live.wait)
        self.addCleanup(live.kill)
        for name, pid in (("wt.dead00", dead_pid), ("wt.live00", live.pid)):
            p.git("worktree", "add", "-q", "--detach", str(self.gwdir / (name + ".d")), "HEAD")
            (self.gwdir / name).write_text(f"{pid}\n")
            self.age(self.gwdir / name)
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.leftovers(), ["wt.live00", "wt.live00.d"])
        self.assertTrue((self.gwdir / "wt.live00.d").is_dir())
        self.assertFalse((self.gwdir / "wt.dead00.d").exists())
        self.assertNotIn("wt.dead00", p.git("worktree", "list").stdout)

    def test_a_recent_marker_with_an_unknown_pid_stays(self):
        """A push from another pid namespace (container, sandbox) gives "No such process" here: under 24 h it stays."""
        p = self.p
        self.gwdir.mkdir()
        proc = subprocess.Popen(["true"]); proc.wait()
        p.git("worktree", "add", "-q", "--detach", str(self.gwdir / "wt.other1.d"), "HEAD")
        (self.gwdir / "wt.other1").write_text(f"{proc.pid}\n")
        self.age(self.gwdir / "wt.other1", hours=23)
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.leftovers(), ["wt.other1", "wt.other1.d"])
        self.worktrees_before = 2

    def test_a_marker_older_than_pushMarkerOrphanMinutes_is_removed(self):
        p = self.p
        self.gwdir.mkdir()
        proc = subprocess.Popen(["true"]); proc.wait()
        p.git("worktree", "add", "-q", "--detach", str(self.gwdir / "wt.other2.d"), "HEAD")
        (self.gwdir / "wt.other2").write_text(f"{proc.pid}\n")
        self.age(self.gwdir / "wt.other2", hours=2)  # under the default 24 h
        self.configure(pushMarkerOrphanMinutes=60)
        p.commit("short orphan time")
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.leftovers(), [], "two hours old is an orphan once the limit is 60 minutes")

    def test_a_bad_pushMarkerOrphanMinutes_is_refused_with_the_command(self):
        p = self.p
        self.configure(pushMarkerOrphanMinutes=0)
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "bad limit")
        p.write("dirty", "untracked\n")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("pushMarkerOrphanMinutes", out)
        self.assertIn("validate", out)

    def test_a_failing_check_shows_the_last_checkTailLines_lines(self):
        p = self.p
        p.write("check.sh", 'for i in $(seq 1 60); do echo "LINE$i"; done; exit 1\n')
        p.commit("noisy red check")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertIn("LINE21", out)  # the default 40 lines: 21..60
        self.assertNotIn("LINE20\n", out)
        self.configure(checkTailLines=5)
        p.commit("short tail")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("LINE56", out)
        self.assertNotIn("LINE55\n", out)

    def test_interrupting_the_hook_removes_its_worktree(self):
        p = self.p
        started = self.tmp / "started"
        p.write("check.sh", f'touch "{started}"; sleep 30\n')
        p.commit("hanging check")
        p.write("dirty", "untracked\n")
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            started.unlink() if started.exists() else None
            proc = subprocess.Popen(["bash", ".githooks/pre-push", "origin", str(p.bare)], cwd=p.work, env=p.env,
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    start_new_session=True)
            proc.stdin.write(f"refs/heads/feature {p.sha()} refs/heads/feature {ZERO}\n"); proc.stdin.close()
            waits.wait_for(lambda: started.exists(), 10)
            self.assertTrue(started.exists(), "the check never started")
            self.assertEqual(len(self.leftovers()), 2, "a worktree and its marker exist while it runs")
            os.killpg(proc.pid, sig)
            proc.stdin = None  # already closed: communicate() in Python 3.12 would flush it and raise
            proc.communicate(timeout=waits.timeout(30))
            self.assertNotEqual(proc.returncode, 0)
            self.assertNoWorktreeLeft()


class PrePushBranchCheck(Base):
    """D49: a branch push runs only relatedTests unless it changes the environment; the protected branch, the full check."""

    def setUp(self):
        super().setUp()
        p = self.p
        self.checks = self.tmp / "checks.txt"
        self.related = self.tmp / "related.txt"
        shutil.copy2(ROOT / "scripts" / "related-tests.sh", p.work / ".claude" / "gw" / "scripts" / "related-tests.sh")
        p.write("check.sh", f'echo check >> "{self.checks}"\n')
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": [f'echo {{files}} >> "{self.related}"'], "slow": []}
        cfg["fullCheckPaths"] = ["^tools/"]
        p.write(".claude/gw.json", json.dumps(cfg))
        p.commit("related tests and a check that leave a trace")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.git("checkout", "-q", "-b", "feature")

    def runs(self, path):
        return path.read_text().splitlines() if path.exists() else []

    def test_a_branch_push_runs_only_the_related_tests(self):
        p = self.p
        p.write("src/a.py", "a = 1\n"); p.commit("code")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.checks), [], out)
        self.assertEqual(self.runs(self.related), ["src/a.py"], out)
        self.assertIn("only its related tests run (branchCheck); the full check runs on the push to main", out)
        self.assertIn("all green", out)

    def test_branch_and_main_in_one_push_with_the_same_tree_still_run_the_branchs_related_tests(self):  # D78 finding 7
        p = self.p
        p.write("docs/n.md", "n\n"); p.commit("code")
        code, out = p.push("origin", "HEAD:refs/heads/feature", "HEAD:refs/heads/main")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.checks), ["check"], out)  # the full check, once, for main
        self.assertIn("docs/n.md", self.runs(self.related), out)  # the branch is checked with its own scope
        self.assertIn("only its related tests run (branchCheck)", out)

    def test_a_failing_related_test_still_blocks_the_branch_push(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        p.write("src/a.py", "a = 1\n"); p.commit("code")
        cfg["relatedTests"] = {"fast": ["exit 1"], "slow": []}
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("red related test")
        p.write("src/a.py", "a = 2\n"); p.commit("more code")
        self.assertEqual(p.push("--no-verify", "origin", "feature~1:refs/heads/feature")[0], 0)  # config change: full
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 1, out)
        self.assertIn("the related tests failed", out)

    def test_an_environment_change_runs_the_full_check(self):
        p = self.p
        for path, reason in (("tools/env.sh", "tools/env.sh"), (".claude/gw.json", ".claude/gw.json (testJobs)")):
            if path.endswith(".json"):
                cfg = json.loads((p.work / path).read_text()); cfg["testJobs"] = 3
                p.write(path, json.dumps(cfg))
            else:
                p.write(path, "true\n")
            p.write("src/a.py", f"a = '{path}'\n"); p.commit(f"touches {path}")
            before = len(self.runs(self.checks))
            code, out = p.push("origin", "feature")
            self.assertEqual(code, 0, out)
            self.assertEqual(len(self.runs(self.checks)), before + 1, out)
            self.assertIn(f"full check on {p.sha()[:7]}: environment change: {reason}", out)
            self.assertNotIn("only its related tests run", out)

    def test_a_config_change_only_in_skip_keys_runs_the_related_tests(self):  # E47
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text()); cfg["checkLockWait"] = 1
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("lock wait only")
        before = len(self.runs(self.checks))
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.runs(self.checks)), before, out)
        self.assertIn("only its related tests run", out)

    def test_branch_check_full_runs_the_check_on_every_branch_push(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text()); cfg["branchCheck"] = "full"
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("full check on branches")
        self.assertEqual(p.push("origin", "feature")[0], 0)
        p.write("src/a.py", "a = 1\n"); p.commit("code")
        before = len(self.runs(self.checks))
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.runs(self.checks)), before + 1, out)
        self.assertIn("full check on", out)
        self.assertIn("branchCheck is full", out)

    def test_a_new_branch_on_commits_the_remote_has_runs_the_full_check(self):
        p = self.p
        code, out = p.push("origin", "feature")  # feature = main's tip: no new commits, but the ref is created
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.checks), ["check"], out)
        self.assertIn("no new commits to scope the related tests", out)
        self.assertNotIn("only its related tests run", out)
        code, out = p.push("origin", "feature")  # now already at its sha: unchanged, nothing runs again
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.checks), ["check"], out)
        self.assertNotIn("no new commits to scope", out)

    def test_each_ref_of_a_multi_ref_push_gets_its_related_tests_on_its_own_files(self):
        p = self.p
        for name in ("a", "b"):
            p.git("checkout", "-q", "-b", name, "main")
            p.write(f"src/{name}.py", f"{name} = 1\n"); p.commit(f"code {name}")
        code, out = p.push("origin", "a", "b")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.related), ["src/a.py", "src/b.py"], out)
        self.assertEqual(self.runs(self.checks), [], out)

    def test_a_failing_first_ref_of_a_multi_ref_push_blocks_it(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": ['case "{files}" in *a.py*) exit 1 ;; esac'], "slow": []}
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("related tests that fail on a.py")
        p.git("push", "-q", "--no-verify", "origin", "feature")
        for name in ("a", "b"):
            p.git("checkout", "-q", "-b", name, "feature")
            p.write(f"src/{name}.py", f"{name} = 1\n"); p.commit(f"code {name}")
        code, out = p.push("origin", "a", "b")
        self.assertEqual(code, 1, out)
        self.assertIn("the related tests failed", out)

    def test_the_push_to_the_protected_branch_runs_the_full_check(self):
        p = self.p
        p.git("checkout", "-q", "main")
        p.write("docs/notes.md", "more notes\n"); p.commit("docs only: no review mark needed")
        code, out = p.push("origin", "main")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.runs(self.checks), ["check"], out)
        self.assertNotIn("only its related tests run", out)

    SKIPPED = "related tests skipped: the full check is already green on this tree in cache"
    ON = {"GW_CHECK_CACHE": ""}  # B33 tests: the cache on

    def full_change(self, text="true\n"):
        self.p.write("tools/env.sh", text); self.p.write("src/a.py", "a = 1\n"); self.p.commit("environment change")

    def record(self):  # the local check records the tree of HEAD as green, as the push of it would
        code, out = self.p.run("bash", ".claude/gw/scripts/check.sh", env=self.ON)
        self.assertEqual(code, 0, out)

    def push(self, *refs, cache=True):
        return self.p.push("origin", *refs, env=self.ON if cache else {"GW_CHECK_CACHE": "0"})

    def counts(self):
        return len(self.runs(self.checks)), len(self.runs(self.related))

    def test_no_cache_file_runs_check_and_related_tests(self):
        self.full_change()
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (1, 1)), out)
        self.assertNotIn(self.SKIPPED, out)

    def test_cache_green_on_the_same_tree_skips_check_and_related_tests_and_says_so(self):
        self.full_change()
        self.record()
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (1, 0)), out)  # the one check run is the recording
        self.assertIn("check already green on this tree", out)
        self.assertRegex(out, r"pre-push: related tests skipped: the full check is already green on this tree in cache and covers "
                              r"them; only relatedTests.slow run \(to run all: GW_CHECK_CACHE=0 git push\)")

    def test_cache_green_still_runs_the_slow_related_tests_the_check_does_not_cover(self):  # B33 review
        slow = self.tmp / "slow.txt"
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"]["slow"] = [f'echo slow >> "{slow}"']
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("a slow related test")
        self.full_change()
        self.record()
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (1, 0)), out)  # fast skipped
        self.assertEqual(self.runs(slow), ["slow"], out)
        self.assertIn("related tests (slow)", out)
        self.assertIn("only relatedTests.slow run", out)

    def test_cache_off_runs_the_check_and_the_related_tests(self):
        self.full_change()
        self.record()
        code, out = self.push("feature", cache=False)
        self.assertEqual((code, self.counts()), (0, (2, 1)), out)
        self.assertNotIn(self.SKIPPED, out)

    def test_a_stale_cache_for_another_tree_runs_both(self):
        self.full_change()
        self.record()
        self.p.write("tools/env.sh", "changed\n"); self.p.commit("another environment change")
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (2, 1)), out)
        self.assertNotIn(self.SKIPPED, out)

    def test_an_empty_commit_on_a_green_tree_also_skips_them(self):
        self.full_change()
        self.record()
        self.p.git("commit", "-q", "--allow-empty", "-m", "an empty commit adds no tree change")
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (1, 0)), out)
        self.assertIn(self.SKIPPED, out)

    def test_the_review_mark_only_commit_also_skips_them(self):  # the derived hit: a real mark commit, as reviewed.sh makes
        self.full_change()
        self.record()
        head = self.p.sha()
        self.p.write("docs/revisado.txt", head + "\n"); self.p.commit(f"Revisado: {head}")
        code, out = self.push("feature")
        self.assertEqual((code, self.counts()), (0, (1, 0)), out)
        self.assertIn("only adds the review mark on", out)
        self.assertIn(self.SKIPPED, out)

    def test_a_protected_push_keeps_running_check_and_related_tests(self):
        self.p.write("docs/n.md", "content only, so no review mark is needed\n"); self.p.commit("content")
        self.record()
        code, out = self.push("HEAD:refs/heads/main")
        self.assertEqual((code, self.counts()), (0, (2, 1)), out)
        self.assertNotIn(self.SKIPPED, out)

    def test_several_refs_one_cached_one_not_still_run_the_related_tests(self):
        p = self.p
        self.full_change()
        self.record()                                           # the tree of `feature` is green
        p.git("checkout", "-q", "-b", "second", "main")
        p.write("tools/env.sh", "other\n"); p.commit("another environment change")
        code, out = self.push("feature", "second")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.counts(), (2, 1), out)            # the recording plus only the new tree's check; related ran
        self.assertNotIn(self.SKIPPED, out)

    def test_several_refs_all_cached_skip_the_related_tests_once(self):
        p = self.p
        self.full_change()
        self.record()
        p.git("branch", "second")
        code, out = self.push("feature", "second")
        self.assertEqual((code, self.counts()), (0, (1, 0)), out)
        self.assertEqual(out.count(self.SKIPPED), 1, out)

class PrePushPrivate(Base):
    """E2: the pre-push runs private-check.py on what each ref brings (names from the local, uncommitted list)."""

    def setUp(self):
        super().setUp()
        p = self.p
        shutil.copy2(ROOT / "scripts" / "private-check.py", p.work / ".claude" / "gw" / "scripts" / "private-check.py")
        p.write(".gitignore", ".claude/gw.local.json\n")
        p.commit("ignore the local list")
        p.git("checkout", "-q", "-b", "feature")
        self.mail = "jane" + "@" + "corp.io"

    def test_private_name_refused_with_the_reason(self):
        p = self.p
        p.write(".claude/gw.local.json", json.dumps({"privateNames": ["Secret Client"]}))
        p.write("docs/a.md", "work for secret-client\n")
        p.commit("notes")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"docs/a.md:1 (commit {p.sha()[:7]}): private name secret-client", out)
        self.assertIn("the push carries private data or a key", out)
        self.assertIn("are NOT pushed yet", out)
        self.assertIn("it is only the last commit", out)
        self.assertIn("git commit --amend", out)
        self.assertIn("fix only them with the command above", out)

    def test_a_check_that_cannot_run_does_not_promise_a_command(self):
        p = self.p
        p.write(".claude/gw.local.json", "{not json")
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("private-check could not run, exit 2 (above)", out)
        self.assertNotIn("fix only them with the command above", out)

    def test_a_crash_of_the_check_is_not_taken_for_a_finding(self):
        p = self.p
        (p.work / ".claude" / "gw" / "scripts" / "private-check.py").write_text(
            (ROOT / "scripts" / "private-check.py").read_text().replace(
                "def scan_commit(", "def scan_commit(*a):\n    raise RuntimeError('boom')\n\n\ndef _old_scan_commit(", 1))
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("RuntimeError: boom", out)
        self.assertIn("private-check could not run, exit 2", out)
        self.assertIn("reproduce with: python3", out)
        self.assertNotIn("the push carries private data", out)
        self.assertNotIn("git commit --amend", out)

    def test_two_branches_at_once_name_the_one_with_the_private_data(self):
        p = self.p
        p.write(".claude/gw.local.json", json.dumps({"privateNames": ["Secret Client"]}))
        p.write("docs/ok.md", "fine\n")
        p.commit("fine")
        p.git("checkout", "-q", "-b", "leaky")
        p.write("docs/a.md", "work for secret-client\n")
        p.commit("notes")
        p.write("docs/b.md", "more\n")
        p.commit("more")
        code, out = p.push("origin", "feature", "leaky")
        self.assertNotEqual(code, 0, out)
        self.assertIn("refs/heads/leaky", out)
        self.assertIn("are NOT pushed yet", out)
        self.assertIn(f"git rebase -i {p.sha('leaky~2')[:12]}", out)
        self.assertNotIn("git commit --amend", out)
        self.assertIn("git rebase -i", out)
        self.assertIn("fix only them with the command above", out)

    def test_without_the_local_file_names_are_skipped_with_a_notice(self):
        p = self.p
        p.write("docs/a.md", "work for secret-client\n")
        p.commit("notes")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("no .claude/gw.local.json, so private names are not checked", out)

    def test_push_to_main_without_a_list_is_refused_and_the_variable_or_the_file_lets_it_through(self):
        p = self.p
        p.git("checkout", "-q", "main")
        self.assertEqual(p.push("--no-verify", "origin", "main")[0], 0)  # the setUp commits (code) are there already
        p.write("docs/a.md", "plain notes\n")
        p.commit("notes")
        code, out = p.push("origin", "main")
        self.assertNotEqual(code, 0, out)
        self.assertIn("no local list of private names", out)
        self.assertIn("create the file or set the environment variable", out)
        self.assertIn("the push to refs/heads/main needs the list of private names", out)
        self.assertNotIn("could not run", out)
        code, out = p.push("origin", "main", env={"GW_LOCAL_JSON": '{"privateNames": ["Secret Client"]}'})
        self.assertEqual(code, 0, out)

    def names_on_main(self, private_check=None):
        """main pushed with the setUp commits (and `private_check` as its privateCheck), and `feature` one unpushed
        commit ahead of it."""
        p = self.p
        p.git("checkout", "-q", "main")
        if private_check is not None:
            p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, privateCheck=private_check), indent=2))
            p.commit("privateCheck")
        self.assertEqual(p.push("--no-verify", "origin", "main")[0], 0)
        p.git("checkout", "-q", "-B", "feature", "main")
        p.write("docs/a.md", "plain notes\n")
        p.commit("notes")

    def assert_names_required(self, code, out):
        self.assertNotEqual(code, 0, out)
        self.assertIn("no local list of private names", out)
        self.assertIn('requireNames is "protected"', out)
        self.assertIn("create the file or set the environment variable", out)
        self.assertIn("the push to refs/heads/main needs the list of private names", out)
        self.assertNotIn("could not run", out)

    def test_a_branch_pushed_onto_main_under_another_name_needs_the_list(self):
        self.names_on_main()
        for spec in ("feature:main", "HEAD:main", "refs/heads/feature:refs/heads/main"):
            with self.subTest(spec=spec):
                self.assert_names_required(*self.p.push("origin", spec))
        code, out = self.p.push("origin", "feature:main", env={"GW_LOCAL_JSON": '{"privateNames": ["Secret Client"]}'})
        self.assertEqual(code, 0, out)

    def test_main_moved_to_an_already_pushed_tip_still_needs_the_list(self):
        self.names_on_main()
        p = self.p
        code, out = p.push("origin", "feature")  # not protected: only the notice
        self.assertEqual(code, 0, out)
        self.assertIn("no .claude/gw.local.json, so private names are not checked", out)
        code, out = p.push("origin", "feature:main")  # nothing new: main only fast-forwards to feature's tip
        self.assert_names_required(code, out)
        code, out = p.push("origin", "feature:main", env={"GW_LOCAL_JSON": '{"privateNames": ["Secret Client"]}'})
        self.assertEqual(code, 0, out)

    def test_deleting_main_or_pushing_a_tag_without_a_list_is_not_refused_for_names(self):
        self.names_on_main()
        p = self.p
        p.git("tag", "v9")
        code, out = p.push("origin", "v9")
        self.assertNotIn("no local list of private names", out)
        self.assertEqual(code, 0, out)
        code, out = p.push("origin", "--delete", "main")
        self.assertNotIn("no local list of private names", out)
        self.assertIn("pre-push: all green.", out)  # the hook lets a deletion through: it publishes nothing
        self.assertNotEqual(code, 0, out)  # the remote refuses to delete its current branch
        self.assertIn("refusing to delete the current branch", out)

    def test_main_pushed_to_another_branch_is_judged_by_where_it_goes(self):
        self.names_on_main()
        p = self.p
        p.git("checkout", "-q", "main")
        p.write("docs/b.md", "more notes\n")
        p.commit("more")  # new commits, so the commit scan runs, with --ref main (the local branch)
        code, out = p.push("origin", "main:backup")
        self.assertEqual(code, 0, out)
        self.assertIn("no .claude/gw.local.json, so private names are not checked", out)
        self.assertNotIn("no local list of private names", out)

    def test_require_names_never_lets_main_through_without_a_list(self):
        self.names_on_main({"requireNames": "never"})
        code, out = self.p.push("origin", "feature:main")
        self.assertEqual(code, 0, out)
        self.assertIn("no .claude/gw.local.json, so private names are not checked", out)

    def test_require_names_always_refuses_any_branch_without_a_list(self):
        self.names_on_main({"requireNames": "always"})
        p = self.p
        p.push("--no-verify", "origin", "feature")
        code, out = p.push("origin", "feature:other")  # nothing new: only the list can refuse it
        self.assertNotEqual(code, 0, out)
        self.assertIn('requireNames is "always"', out)
        self.assertIn("the push to refs/heads/other needs the list of private names", out)

    def test_e_mail_refused_unless_allowed(self):
        p = self.p
        p.write("docs/a.md", f"ask {self.mail}\n")
        p.commit("contact")
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"docs/a.md:1 (commit {p.sha()[:7]}): e-mail {self.mail}", out)
        p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, privateCheck={"allowEmails": [self.mail]}), indent=2))
        p.commit("allow it")  # read from the pushed commit, like the rest of the config
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)

    def test_marked_line_passes(self):
        p = self.p
        p.write("docs/a.md", f"ask {self.mail}  <!-- gw-allow-private -->\n")
        p.commit("contact")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)

    def leak(self):
        """An unpushed commit on `feature` with a private name in it (the list is local, never committed)."""
        p = self.p
        p.write(".claude/gw.local.json", json.dumps({"privateNames": ["Secret Client"]}))
        p.write("docs/a.md", "work for secret-client\n")
        p.commit("notes")
        return p.sha()

    def remote_tags(self):
        return self.p.git("tag", "-l", cwd=self.p.bare).stdout.split()

    def test_e29_a_tag_on_an_unpushed_commit_is_checked_lightweight_or_annotated(self):
        p = self.p
        sha = self.leak()
        for args in ((), ("-a", "-m", "release")):
            with self.subTest(args=args):
                p.git("tag", *args, "v1")
                code, out = p.push("origin", "v1")
                self.assertNotEqual(code, 0, out)
                self.assertIn(f"docs/a.md:1 (commit {sha[:7]}): private name secret-client", out)
                self.assertIn("the push carries private data or a key in the commits of tag refs/tags/v1", out)
                self.assertEqual(self.remote_tags(), [])
                p.git("tag", "-d", "v1")

    def test_e29_a_tag_on_an_already_pushed_commit_brings_nothing_to_check(self):
        p = self.p
        self.leak()
        p.git("push", "-q", "--no-verify", "origin", "feature")  # already public: not this push's doing
        p.git("tag", "-a", "-m", "release", "v1")
        code, out = p.push("origin", "v1")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_tags(), ["v1"])

    def test_e29_a_clean_tag_passes_and_a_deletion_is_not_checked(self):
        p = self.p
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        p.git("tag", "-a", "-m", "release 1", "v1")
        code, out = p.push("origin", "v1")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_tags(), ["v1"])
        p.write(".claude/gw.local.json", json.dumps({"privateNames": ["v1"]}))  # even a name that now matches
        code, out = p.push("origin", ":refs/tags/v1")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_tags(), [])

    def test_e29_the_message_of_an_annotated_tag_is_checked(self):
        p = self.p
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        p.git("tag", "-a", "-m", f"first line\n\nwrite to {self.mail}", "v1")
        code, out = p.push("origin", "v1")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"tag message:3: e-mail {self.mail}", out)
        self.assertIn("in the message of tag refs/tags/v1", out)
        self.assertEqual(self.remote_tags(), [])
        p.git("tag", "-d", "v1")
        p.git("tag", "-a", "-m", f"write to {self.mail}  gw-allow-private", "v1")  # E29 C4: no allowance in a message
        code, out = p.push("origin", "v1")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"tag message:1: e-mail {self.mail}", out)

    def test_e29_an_empty_tag_message_passes(self):
        p = self.p
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        p.git("tag", "-a", "--cleanup=verbatim", "-F", "/dev/null", "v1")
        code, out = p.push("origin", "v1")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.remote_tags(), ["v1"])

    def test_e29_a_tag_pushed_with_its_branch_is_refused_for_the_branch_too(self):
        p = self.p
        sha = self.leak()
        p.git("tag", "v1")
        code, out = p.push("origin", "feature", "v1")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"docs/a.md:1 (commit {sha[:7]}): private name secret-client", out)
        self.assertEqual(self.remote_tags(), [])
        self.assertEqual(p.git("rev-parse", "-q", "--verify", "refs/heads/feature", cwd=p.bare, ok=False).stdout.strip(), "")

    def test_e29_the_name_of_a_pushed_branch_or_tag_is_checked(self):
        p = self.p
        p.write(".claude/gw.local.json", json.dumps({"privateNames": ["Secret Client"]}))
        p.write("docs/a.md", "fine\n")
        p.commit("notes")
        p.git("tag", "release-secret-client")
        for ref in ("refs/tags/release-secret-client", "feature:refs/heads/secret-client-fix"):
            with self.subTest(ref=ref):
                code, out = p.push("origin", ref)
                self.assertNotEqual(code, 0, out)
                self.assertIn("ref name:1: private name secret-client", out)
                self.assertIn("in the name of refs/", out)
        self.assertEqual(self.remote_tags(), [])


class PortableShell(unittest.TestCase):
    """macOS ships bash 3.2 and a BSD mktemp: no mapfile / associative arrays, and mktemp templates end in XXXXXX."""

    FILES = ("templates/githooks/pre-push", "templates/githooks/pre-commit", "scripts/related-tests.sh",
             "scripts/merge-branch.sh")

    def test_no_bash_4_features_and_bsd_safe_mktemp_templates(self):
        for rel in self.FILES:
            for n, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
                code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
                self.assertNotRegex(code, r"\bmapfile\b|\breadarray\b|declare -A|typeset -A|\$\{[A-Za-z_]+,,\}|\$\{[A-Za-z_]+\^\^\}",
                                    f"{rel}:{n} uses a bash 4 feature")
                for template in re.findall(r'mktemp\b[^\n]*?"([^"]*X[^"]*)"', code):
                    self.assertRegex(template, r"XXXXXX$", f"{rel}:{n}: BSD mktemp needs the template to end in XXXXXX")


FAKE_FRONT = """import os, pathlib, sys
args = sys.argv[1:]
root = pathlib.Path(args[args.index("--root") + 1])
tokens = root / "design" / "tokens.json"
with open(os.environ["FRONT_LOG"], "a") as log:
    log.write(" ".join(args[2:]) + "|" + str(root) + "|" + (tokens.read_text().strip() if tokens.exists() else "-") + "\\n")
print("front: fake ran")
sys.exit(int(os.environ.get("FRONT_EXIT", "0")))
"""


class PrePushFront(Base):
    """E5 (trozo 3): with front.tokens in the pushed commit's config the pre-push runs `front.py run fast` on that
    commit (its checkout, not the working tree); without it, nothing. Fails closed."""

    def setUp(self):
        super().setUp()
        p = self.p
        self.log = self.tmp / "front.log"
        self.log.write_text("")
        self.env = {"FRONT_LOG": str(self.log)}
        (p.work / ".claude" / "gw" / "scripts" / "front.py").write_text(FAKE_FRONT)
        p.commit("front.py")
        p.git("checkout", "-q", "-b", "feature")

    def set_tokens(self, value):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["front"] = {"tokens": value}
        p.write(".claude/gw.json", json.dumps(cfg, indent=2))

    def calls(self):
        return [line.split("|") for line in self.log.read_text().splitlines()]

    def remote_has(self, sha):
        return sha in self.p.git("ls-remote", "origin", "refs/heads/feature").stdout

    def test_without_tokens_front_does_not_run(self):
        p = self.p
        for value in ("absent", None):
            if value is None:
                self.set_tokens(None)
            p.write("docs/a.md", f"{value}\n")
            p.commit(f"notes {value}")
            code, out = p.push("origin", "feature", env=self.env)
            self.assertEqual(code, 0, out)
            self.assertNotIn("front checks", out)
        self.assertEqual(self.calls(), [])

    def test_with_tokens_it_runs_fast_on_the_pushed_commit(self):
        p = self.p
        self.set_tokens("design/tokens.json")
        p.write("design/tokens.json", "pushed\n")
        p.commit("tokens")
        p.write("design/tokens.json", "working tree only\n")  # the commit pushed differs from the working tree
        code, out = p.push("origin", "feature", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertIn("front checks (front.py run fast)", out)
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0][0], "run fast")
        self.assertEqual(calls[0][2], "pushed")
        self.assertNotEqual(Path(calls[0][1]).resolve(), p.work.resolve())
        self.assertTrue(self.remote_has(p.sha()))

    def test_tokens_only_in_the_working_tree_do_not_count(self):
        p = self.p
        p.write("docs/a.md", "notes\n")
        p.commit("notes")
        self.set_tokens("design/tokens.json")  # not committed
        code, out = p.push("origin", "feature", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls(), [])

    def test_a_red_front_refuses_the_push_with_the_reason(self):
        p = self.p
        self.set_tokens("design/tokens.json")
        p.write("design/tokens.json", "x\n")
        p.commit("tokens")
        code, out = p.push("origin", "feature", env=dict(self.env, FRONT_EXIT="1"))
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"the front checks failed on {p.sha()[:7]}", out)
        self.assertIn("run fast", out)
        self.assertFalse(self.remote_has(p.sha()))

    def test_tokens_without_front_py_fail_closed(self):
        p = self.p
        (p.work / ".claude" / "gw" / "scripts" / "front.py").unlink()
        self.set_tokens("design/tokens.json")
        p.write("design/tokens.json", "x\n")
        p.commit("tokens, no front.py")
        code, out = p.push("origin", "feature", env=self.env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("sets front.tokens but the workflow has no front.py", out)
        self.assertIn("/gw-update", out)
        self.assertFalse(self.remote_has(p.sha()))


class PrePushCiWarn(Base):
    """D62: once the push passed, the pre-push warns (never blocks) when the last CI of a pushed branch is red."""

    STUB = textwrap.dedent("""\
        import json, os, subprocess, sys
        args = sys.argv[1:]
        sha = args[args.index("--sha") + 1]
        with open(os.environ["GW_CI_LOG"], "a") as log:
            log.write(" ".join(args) + "\\n")
        mode = json.loads(os.environ.get("GW_CI", "{}")).get(sha, "green")
        if mode in ("sleep", "orphan"):  # a slow gh holding the pipe: the hook must kill the whole group
            child = subprocess.Popen(["sleep", "30"])
            if os.environ.get("GW_CI_PIDS"):  # this stub, its gh, and the hook's python that waits for it
                with open(os.environ["GW_CI_PIDS"] + ".tmp", "w") as fh:
                    fh.write(f"{os.getpid()} {child.pid} {os.getppid()}\\n")
                os.rename(os.environ["GW_CI_PIDS"] + ".tmp", os.environ["GW_CI_PIDS"])
            if mode == "orphan":  # ci-status.py ends and leaves its gh holding the pipe
                sys.exit(0)
            child.wait()
        if mode == "garbage":
            print("not json"); sys.exit(2)
        out = {"repo": "o/r", "sha": sha, "state": mode, "problems": [], "ignored": [], "unstarted": False,
               "unstarted_cancelled": [], "error": None}
        if mode == "red":
            out["problems"] = ["check (ubuntu-latest): failure"]
        if mode == "unstarted":
            out.update(state="red", problems=["check: cancelled"], unstarted=True)
        if mode == "error":
            out["error"] = "could not read the CI status: no token"
        print(json.dumps(out))
        sys.exit(0 if mode == "green" else 2 if mode == "error" else 1)
        """)

    def build(self):
        super().build()
        p = self.p
        p.write(".claude/gw/scripts/ci-status.py", self.STUB)
        p.commit("ci-status stub")
        # origin looks like GitHub (the repo the hook names) and still pushes to the local bare repo
        p.git("remote", "set-url", "origin", "https://github.com/o/r.git")
        p.git("config", f"url.{p.bare}.insteadOf", "https://github.com/o/r.git")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.git("checkout", "-q", "-b", "feature")
        p.write("docs/a.md", "a\n"); p.commit("a")
        p.git("push", "-q", "--no-verify", "origin", "feature")
        self.remote_tip = p.sha()
        p.write("docs/a.md", "b\n"); p.commit("b")
        self.log = self.tmp / "ci.log"
        self.cmd = "python3 " + shlex.quote(os.path.realpath(p.work / ".claude" / "gw" / "scripts" / "ci-status.py"))

    def push(self, *args, ci=None, env=None):
        return self.push_to("origin", *args, ci=ci, env=env)

    def push_to(self, remote, *args, ci=None, env=None):
        env = dict(env or {}, GW_CI_LOG=str(self.log), GW_CI=json.dumps(ci or {}))
        return self.p.push(*args[:1], remote, *args[1:], env=env) if args and args[0] == "-f" else \
            self.p.push(remote, *args, env=env)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_red_warns_with_the_commit_and_the_command_and_pushes(self):
        code, out = self.push("feature", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertIn(f"pre-push: WARNING: the last CI of feature (commit {self.remote_tip[:7]}) is red: "
                      "check (ubuntu-latest): failure", out)
        self.assertIn(f"the push goes on; read the failure: {self.cmd} "
                      f"--repo o/r --sha {self.remote_tip[:12]} --failed", out)
        self.assertEqual(self.p.git("rev-parse", "feature", cwd=self.p.bare).stdout.strip(), self.p.sha())
        self.assertIn(f"--repo o/r --sha {self.remote_tip} --json", self.calls()[0])

    def test_unstarted_ci_counts_as_red(self):
        code, out = self.push("feature", ci={self.remote_tip: "unstarted"})
        self.assertEqual(code, 0, out)
        self.assertIn("is red: GitHub never started its jobs (Actions quota or payments)", out)

    def test_green_pending_none_error_and_garbage_are_silent(self):
        for state in ("green", "pending", "none", "error", "garbage"):
            with self.subTest(state=state):
                self.p.git("update-ref", "refs/heads/feature", self.remote_tip, cwd=self.p.bare)
                code, out = self.push("feature", ci={self.remote_tip: state})
                self.assertEqual(code, 0, out)
                self.assertNotIn("CI of", out)
                self.assertIn("pre-push: all green.", out)

    def test_timeout_says_so_in_one_line_and_does_not_wait(self):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, prepushCiWarnTimeout=1)))
        start = time.monotonic()
        code, out = self.push("feature", ci={self.remote_tip: "sleep"})
        self.assertEqual(code, 0, out)
        self.assertLess(time.monotonic() - start, 20, out)
        self.assertIn("pre-push: CI of feature not read within 1 s (prepushCiWarnTimeout); see it with: "
                      f"{self.cmd} --repo o/r --sha {self.remote_tip[:12]}", out)

    def workflows(self):
        self.p.write(".github/workflows/check.yml", "on: push\n")

    def test_no_ci_when_workflows_run_on_push_counts_as_red(self):
        self.workflows()
        code, out = self.push("feature", ci={self.remote_tip: "none"})
        self.assertEqual(code, 0, out)
        self.assertIn(f"pre-push: WARNING: no CI has reported on the last commit of feature ({self.remote_tip[:7]}), "
                      "though .github/workflows runs on push: GitHub may not have started it (Actions quota or payments)",
                      out)
        self.assertIn(f"read the failure: {self.cmd} --repo o/r --sha {self.remote_tip[:12]}", out)

    def test_no_ci_is_silent_without_workflows_or_with_ci_on_push_false(self):
        code, out = self.push("feature", ci={self.remote_tip: "none"})
        self.assertNotIn("WARNING", out)
        self.p.git("update-ref", "refs/heads/feature", self.remote_tip, cwd=self.p.bare)
        self.workflows()
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, ciOnPush=False)))
        code, out = self.push("feature", ci={self.remote_tip: "none"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(len(self.calls()), 2, self.calls())

    def test_the_repo_is_the_remote_pushed_to_not_origin(self):
        p = self.p
        p.git("remote", "add", "upstream", "https://github.com/u/up.git")
        p.git("config", f"url.{p.bare}.insteadOf", "https://github.com/u/up.git")  # same bare repo, other name
        p.git("fetch", "-q", "upstream")
        code, out = self.push_to("upstream", "feature", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertIn("--repo u/up --sha", self.calls()[0])
        self.assertIn(f"read the failure: {self.cmd} --repo u/up --sha {self.remote_tip[:12]}", out)

    def test_a_remote_not_on_github_is_not_checked(self):
        p = self.p
        p.git("remote", "add", "local", str(p.bare))
        code, out = self.push_to("local", "feature", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.calls(), [])

    def test_a_force_push_does_not_warn_about_the_dropped_commit(self):
        p = self.p
        p.git("reset", "-q", "--hard", "main")
        p.write("docs/c.md", "c\n"); p.commit("rewritten")
        code, out = self.push("-f", "feature", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.calls(), [])

    def test_key_false_turns_it_off(self):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, prepushCiWarn=False)))
        code, out = self.push("feature", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.calls(), [])

    def test_the_pushed_branch_is_checked_not_the_current_one(self):
        p = self.p
        p.git("checkout", "-q", "main")
        p.write("docs/m.md", "m\n"); p.commit("on main")
        code, out = self.push("feature", ci={self.remote_tip: "red", p.sha("origin/main"): "red"})
        self.assertEqual(code, 0, out)
        self.assertIn("the last CI of feature", out)
        self.assertNotIn("CI of main", out)
        self.assertEqual(len(self.calls()), 1, self.calls())

    def test_deletion_new_branch_and_tag_are_not_checked(self):
        for args in ((":feature",), ("feature:refs/heads/brand-new",), ("feature:refs/tags/v9",)):
            with self.subTest(args=args):
                code, out = self.push(*args, ci={self.remote_tip: "red"})
                self.assertEqual(code, 0, out)
                self.assertNotIn("WARNING", out)
        self.assertEqual(self.calls(), [])

    def test_branches_at_the_same_remote_commit_are_read_once_and_all_named(self):
        p = self.p
        p.git("update-ref", "refs/heads/other", self.remote_tip, cwd=p.bare)
        code, out = self.push("feature", "feature:other", ci={self.remote_tip: "red"})
        self.assertEqual(code, 0, out)
        self.assertIn(f"pre-push: WARNING: the last CI of feature, other (commit {self.remote_tip[:7]}) is red", out)
        self.assertEqual(out.count("WARNING"), 1, out)
        self.assertEqual(len(self.calls()), 1, self.calls())

    def test_the_suggested_command_works_from_a_subfolder(self):
        p = self.p
        code, out = p.push("origin", "feature", cwd=p.work / "docs",
                           env={"GW_CI_LOG": str(self.log), "GW_CI": json.dumps({self.remote_tip: "red"})})
        self.assertEqual(code, 0, out)
        line = next(x for x in out.splitlines() if "read the failure:" in x)
        command = line.split("read the failure: ", 1)[1]
        self.assertTrue(command.startswith(self.cmd + " --repo o/r"), line)
        r = subprocess.run(shlex.split(command), cwd=p.work / "docs", capture_output=True, text=True,
                           env=dict(p.env, GW_CI_LOG=str(self.log), GW_CI="{}"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_an_unreadable_key_says_so_with_validate_and_pushes(self):
        validate = f"python3 {shlex.quote(os.path.realpath(self.p.work / '.claude' / 'gw' / 'scripts' / 'config.py'))} validate"
        for key, value, read, why in (("prepushCiWarn", "yes", "prepushCiWarn", "expected boolean, got str"),
                                      ("prepushCiWarnTimeout", "soon", "prepushCiWarn", "expected integer, got str")):
            with self.subTest(key=key):
                self.p.git("update-ref", "refs/heads/feature", self.remote_tip, cwd=self.p.bare)
                self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, **{key: value})))
                code, out = self.push("feature", ci={self.remote_tip: "red"})
                self.assertEqual(code, 0, out)
                self.assertIn(f"pre-push: CI warning skipped: {read} could not be read: $.{key}: {why}; "
                              f"see why: {validate}", out)
                self.assertNotIn("WARNING", out)
                self.assertIn("pre-push: all green.", out)
        self.assertEqual(self.calls(), [])

    @staticmethod
    def alive(pid):  # a zombie counts as gone: in a container nobody may reap it
        r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
        return r.returncode == 0 and r.stdout.strip() != "" and not r.stdout.strip().startswith("Z")

    def run_ci_push(self, mode, name, act):
        """Pushes with ci-status.py in `mode`; once it started, act(push, [stub pid, its gh pid, hook's python pid]).
        Returns the push output and the pids of ci-status.py and its gh still alive a little later."""
        pids_file = self.tmp / f"ci-pids-{name}"
        self.p.git("update-ref", "refs/heads/feature", self.remote_tip, cwd=self.p.bare)
        env = dict(self.p.env, GW_CI_LOG=str(self.log), GW_CI=json.dumps({self.remote_tip: mode}),
                   GW_CI_PIDS=str(pids_file))
        push = subprocess.Popen(["git", "push", "origin", "feature"], cwd=self.p.work, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        pids = []
        try:
            self.assertTrue(waits.wait_for(pids_file.exists, 60), "ci-status.py never started")
            pids = [int(x) for x in pids_file.read_text().split()]
            act(push, pids)
            out = push.communicate(timeout=waits.timeout(60))[0]
            waits.wait_for(lambda: not any(self.alive(pid) for pid in pids[:2]), 10)
            return out, [pid for pid in pids[:2] if self.alive(pid)]
        finally:
            for pid in pids[:2]:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            if push.poll() is None:
                os.killpg(push.pid, signal.SIGKILL)
                push.communicate()

    def test_an_interrupted_push_kills_ci_status_and_its_children(self):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, prepushCiWarnTimeout=120)))

        def hook_pid(pids):  # the bash running the hook: the parent of its python
            return int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pids[2])], capture_output=True,
                                      text=True).stdout.strip())
        cases = (("SIGINT to the group", "sleep", lambda push, pids: os.killpg(push.pid, signal.SIGINT)),
                 ("SIGTERM to the group", "sleep", lambda push, pids: os.killpg(push.pid, signal.SIGTERM)),
                 ("SIGTERM to the hook only", "sleep", lambda push, pids: os.kill(hook_pid(pids), signal.SIGTERM)),
                 ("SIGHUP to the hook only", "sleep", lambda push, pids: os.kill(hook_pid(pids), signal.SIGHUP)),
                 ("SIGINT, ci-status already ended", "orphan",
                  lambda push, pids: (waits.wait_for(lambda: not self.alive(pids[0]), 10),
                                      os.killpg(push.pid, signal.SIGINT))))
        for n, (name, mode, act) in enumerate(cases):
            with self.subTest(case=name):
                start = time.monotonic()
                out, left = self.run_ci_push(mode, str(n), act)
                self.assertEqual(left, [], f"left running after {name}: {out}")
                self.assertLess(time.monotonic() - start, 60, out)

    def test_a_timeout_kills_the_gh_ci_status_left_holding_the_pipe(self):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, prepushCiWarnTimeout=2)))
        out, left = self.run_ci_push("orphan", "timeout", lambda push, pids: None)
        self.assertEqual(left, [], out)
        self.assertIn("pre-push: CI of feature not read within 2 s (prepushCiWarnTimeout)", out)
        self.assertIn("pre-push: all green.", out)

    def test_real_ci_status_without_gh_or_token_is_silent(self):
        p = self.p
        shutil.copy2(ROOT / "scripts" / "ci-status.py", p.work / ".claude" / "gw" / "scripts" / "ci-status.py")
        bindir = self.tmp / "bin"; bindir.mkdir()
        (bindir / "gh").write_text("#!/bin/sh\nexit 1\n"); (bindir / "gh").chmod(0o755)
        (bindir / "curl").write_text("#!/bin/sh\nexit 7\n"); (bindir / "curl").chmod(0o755)
        env = {"PATH": f"{bindir}{os.pathsep}{p.env['PATH']}", "GITHUB_TOKEN": "", "GH_TOKEN": ""}
        code, out = self.push("feature", env=env)
        self.assertEqual(code, 0, out)
        self.assertNotIn("CI of", out)
        self.assertIn("pre-push: all green.", out)


class CheckCache(Base):
    """The pre-push skips a `check` that already passed on the same tree with the same commands (check-green.sh)."""
    SKIP = "check already green on this tree"
    ON = {"GW_CHECK_CACHE": ""}  # anything but 0 turns the cache on

    def build(self):
        super().build()
        p = self.p
        self.runs = self.tmp / "runs.txt"      # outside the work tree: the check counts its own runs here
        self.flag = self.tmp / "fail-flag"     # while it exists the check fails
        self.script(f'echo run >> "{self.runs}"; [ ! -e "{self.flag}" ]')
        p.commit("check counts its runs")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.base = p.sha()
        p.git("checkout", "-q", "-b", "feature")
        self.cache = p.work / ".git" / "gw-check-green"

    def script(self, body):
        self.p.write("check.sh", body + "\n")

    def count(self):
        return len(self.runs.read_text().split()) if self.runs.exists() else 0

    def lines(self):
        return self.cache.read_text().splitlines() if self.cache.is_file() else []

    def push(self, *args, env=None):
        return self.p.push(*args, env=dict(self.ON, **(env or {})))

    def doc_change(self, text="x\n"):
        self.p.write("docs/notes.md", text)
        self.p.commit("doc " + text.strip())

    def test_green_push_is_recorded_and_the_same_tree_to_another_branch_skips_the_check(self):
        self.doc_change()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count(), len(self.lines())), (0, 1, 1), out)
        self.assertNotIn(self.SKIP, out)
        code, out = self.push("origin", "HEAD:refs/heads/other")
        self.assertEqual((code, self.count()), (0, 1), out)
        tree = self.p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        self.assertRegex(out, re.escape(f"pre-push: {self.SKIP} ({tree[:7]}) with the same commands ") + r"\d+ min ago; "
                         r"skipping it \(to run it anyway: GW_CHECK_CACHE=0 git push\)")
        self.assertIn("all green", out)
        self.assertNotIn("check 'bash check.sh'", out)

    def test_a_different_tree_runs_the_check(self):
        self.doc_change("one\n")
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.doc_change("two\n")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count(), len(self.lines())), (0, 2, 2), out)
        self.assertNotIn(self.SKIP, out)
        self.assertIn("check 'bash check.sh'", out)

    def test_running_check_says_its_log_and_the_lock(self):  # B55
        self.doc_change("lock\n")
        code, out = self.push("origin", "feature")
        self.assertEqual(code, 0, out)
        self.assertIn("check lock held (a long check is running", out)
        self.assertRegex(out, r"its output goes to \S*(?:gw-)?pre-push-check\.\w+ \(follow it: tail -f ")

    def test_different_check_commands_run_the_check(self):
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["check"] = ["bash check.sh", "true"]
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("one more command")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)
        self.assertIn("check 'true'", out)

    def test_a_cached_key_of_other_commands_is_not_a_hit_for_the_same_tree(self):
        # The config is part of the tree, so the key's own sensitivity to the commands is tested on its own here.
        self.doc_change()
        tree = self.p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        helper = ".claude/gw/scripts/check-green.sh"
        other = self.p.run("bash", helper, "key", tree, "", stdin="bash check.sh\ntrue\n")[1].strip()
        self.assertRegex(other, r"^[0-9a-f]{40}$")
        self.cache.write_text(f"{int(time.time())} {other}\n")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertNotIn(self.SKIP, out)

    def test_a_failing_check_is_not_recorded_and_the_next_push_runs_it(self):
        self.doc_change()
        self.flag.write_text("")
        code, out = self.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed", out)
        self.assertEqual((self.count(), self.lines()), (1, []), out)
        self.flag.unlink()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count(), len(self.lines())), (0, 2, 1), out)
        self.assertNotIn(self.SKIP, out)

    # -- D44: a commit that only adds the review mark on a green tree, and one push of the same tree to two refs --
    MARK_SKIP = "only adds the review mark on"

    def green_parent(self):
        self.doc_change()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        return self.p.sha()

    def mark_commit(self, extra=None):
        for rel, text in (extra or {}).items():
            self.p.write(rel, text)
        self.p.write("docs/revisado.txt", self.p.sha() + "\n")
        self.p.commit("mark")

    # --- E23: ignored files the check reads (checkCacheInputs) are part of the key
    LOCAL = ".claude/gw.local.json"

    def local(self, text):
        (self.p.work / ".claude" / "gw.local.json").write_text(text)

    def configure(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(keys)
        self.p.write(".claude/gw.json", json.dumps(cfg))

    def ignore_local(self):
        self.p.write(".gitignore", ".claude/gw.local.json\n")
        self.p.commit("ignore the local list")

    def test_a_changed_ignored_input_is_a_miss_and_an_unchanged_one_a_hit(self):
        self.ignore_local()
        self.local('{"a": 1}')
        self.doc_change()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.p.git("push", "-q", "--no-verify", "origin", "feature:other")
        code, out = self.push("origin", "feature:other2")  # same tree, same local file
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(self.SKIP, out)
        self.local('{"a": 2}')  # same tree, another ignored input: the old green is not reused
        code, out = self.push("origin", "feature:other3")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)

    def test_an_absent_input_and_an_empty_one_are_different_keys(self):
        self.ignore_local()
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)  # file absent
        self.local("")
        code, out = self.push("origin", "feature:other")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)

    def test_an_empty_list_keeps_the_tree_alone_as_the_key(self):
        self.ignore_local()
        self.configure(checkCacheInputs=[])
        self.p.commit("no inputs")
        self.local("one")
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.local("two")
        code, out = self.push("origin", "feature:other")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(self.SKIP, out)

    def test_an_old_record_without_inputs_is_not_green_for_a_tree_with_inputs_and_does_not_crash(self):
        self.ignore_local()
        self.doc_change()
        tree = self.p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        checks = self.p.run("python3", ".claude/gw/scripts/config.py", "--root", ".", "get", "check")[1]
        code, old_key = self.p.run("bash", ".claude/gw/scripts/check-green.sh", "key", tree, "", stdin=checks, env=self.ON)
        self.assertEqual(code, 0, old_key)
        # a record as written before E23 (the key has no inputs line), plus a line that is not a record at all
        self.cache.write_text(f"{int(time.time())} {old_key.strip()}\nnot a record\n")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertNotIn(self.SKIP, out)

    def test_a_mark_only_commit_is_derived_from_a_parent_green_with_the_same_inputs(self):
        self.ignore_local()
        self.local("x")
        parent = self.green_parent()
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(f"{self.p.sha()[:7]} {self.MARK_SKIP} {parent[:7]}", out)

    def test_a_mark_only_commit_after_the_input_changed_runs_the_check(self):
        self.ignore_local()
        self.local("x")
        self.green_parent()
        self.local("y")
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_green_recorded_in_the_temporary_worktree_is_not_reused_by_the_checkout_that_has_the_local_file(self):
        self.ignore_local()
        self.doc_change()
        self.doc_change("y\n")
        self.local('{"privateNames": ["x"]}')
        code, out = self.push("origin", "HEAD~1:refs/heads/older")  # not HEAD: the check runs in a temporary worktree
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertNotIn(self.SKIP, out)
        self.p.git("checkout", "-q", "--detach", "HEAD~1")  # the same tree, now in the checkout that has the local file
        code, out = self.p.run("bash", ".claude/gw/scripts/check.sh", env=self.ON)
        self.assertEqual(code, 0, out)
        # two different keys for the same tree: the one the temporary worktree recorded is not the checkout's
        self.assertEqual(len(set(l.split()[1] for l in self.lines())), 2, self.lines())
        self.assertEqual(self.push("origin", "HEAD:refs/heads/again")[0], 0)
        self.assertIn(self.SKIP, self.push("origin", "HEAD:refs/heads/again2")[1])

    def test_an_input_that_is_not_a_file_leaves_no_key_and_the_check_runs_unrecorded(self):
        self.ignore_local()
        (self.p.work / ".claude" / "gw.local.json").mkdir()
        self.doc_change()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count(), len(self.lines())), (0, 1, 0), out)
        code, out = self.push("origin", "feature:other")
        self.assertEqual((code, self.count()), (0, 2), out)
        code, out = self.p.run("bash", ".claude/gw/scripts/check.sh", env=self.ON)
        self.assertIn("is not a readable file", out)
        self.assertIn("not recorded", out)
        self.assertEqual(len(self.lines()), 0)

    def test_each_worktree_has_its_own_local_file(self):
        self.ignore_local()
        self.local("main copy")
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        wt = self.tmp / "wt"
        self.p.git("worktree", "add", "-q", "--detach", str(wt), "feature")
        (wt / ".claude").mkdir(exist_ok=True)
        (wt / ".claude" / "gw.local.json").write_text("other copy")
        code, out = self.p.run("bash", ".claude/gw/scripts/check-green.sh", "inputs", stdin=self.LOCAL + "\n", cwd=wt, env=self.ON)
        code2, out2 = self.p.run("bash", ".claude/gw/scripts/check-green.sh", "inputs", stdin=self.LOCAL + "\n", env=self.ON)
        self.assertEqual((code, code2), (0, 0), out + out2)
        self.assertNotEqual(out.strip(), out2.strip())

    def test_a_mark_only_commit_on_a_green_parent_skips_the_check_and_says_why(self):
        parent = self.green_parent()
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(f"{self.p.sha()[:7]} {self.MARK_SKIP} {parent[:7]}", out)
        self.assertIn("GW_CHECK_CACHE=0 git push", out)
        self.assertNotIn("check 'bash check.sh'", out)

    def test_editing_an_existing_mark_also_skips_the_check(self):
        self.green_parent()
        self.mark_commit()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.mark_commit()  # the mark now names the previous mark commit: a plain edit of the file
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(self.MARK_SKIP, out)

    def test_a_mark_commit_that_also_touches_another_file_runs_the_check(self):
        self.green_parent()
        self.mark_commit({"docs/other.md": "sneaked in\n"})
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)
        self.assertIn("check 'bash check.sh'", out)

    def test_a_mark_commit_on_a_parent_that_is_not_green_runs_the_check(self):
        self.doc_change()  # never pushed, so never recorded
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_record_of_another_tree_is_not_the_parents_green(self):
        # What a dirty work tree records: a key for a tree no commit has.
        self.green_parent()
        self.cache.write_text("")
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_missing_record_fails_closed_and_runs_the_check(self):
        self.green_parent()
        self.cache.unlink()
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_commit_that_deletes_the_mark_runs_the_check(self):
        self.p.write("docs/revisado.txt", self.p.sha() + "\n")  # the green parent already carries a mark
        self.green_parent()
        self.p.git("rm", "-q", "docs/revisado.txt")
        self.p.commit("drop the mark")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_commit_that_renames_the_mark_runs_the_check(self):
        self.p.write("docs/revisado.txt", self.p.sha() + "\n")
        self.green_parent()
        self.p.git("mv", "docs/revisado.txt", "docs/renamed.txt")
        self.p.commit("rename the mark")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_mode_change_of_the_mark_runs_the_check(self):
        self.p.write("docs/revisado.txt", self.p.sha() + "\n")
        self.green_parent()
        self.p.git("update-index", "--chmod=+x", "docs/revisado.txt")
        self.p.git("commit", "-q", "-m", "mark gets +x")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_the_cache_is_read_again_after_waiting_for_the_lock(self):  # D78 finding 6
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["checkLockWait"] = 60
        p.write(".claude/gw.json", json.dumps(cfg))
        self.script(f'echo run >> "{self.runs}"; sleep 3')
        p.commit("slow check that waits for the lock")
        env = dict(p.env, **self.ON)

        def start(ref):
            return subprocess.Popen(["git", "push", "origin", f"HEAD:refs/heads/{ref}"], cwd=p.work, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        first = start("feature")
        waits.wait_for(lambda: self.runs.exists(), 10)
        second = start("other")
        out1, out2 = first.communicate(timeout=waits.timeout(60))[0], second.communicate(timeout=waits.timeout(60))[0]
        self.assertEqual((first.returncode, second.returncode), (0, 0), out1 + out2)
        self.assertEqual(self.count(), 1, out1 + out2)
        self.assertIn(self.SKIP, out2)
        # D179: a hit after the lock deletes the log and runs nothing, so it must not advertise `tail -f` of it.
        self.assertNotIn("tail -f", out2)
        self.assertIn("tail -f", out1)
        self.assertEqual(list(self.tmp.glob("gw-pre-push-check.*")), [])
        self.assertFalse((p.work / ".git" / "gw" / "check.lock").exists(), "the lock must be released")

    def test_lock_wait_is_local_to_run_checks(self):  # D78 finding 8
        src = (ROOT / "templates" / "githooks" / "pre-push").read_text()
        self.assertRegex(src, r"(?m)^\s*local [^\n]*\block_wait\b")

    def test_a_merge_commit_runs_the_check(self):
        self.green_parent()
        p = self.p
        p.git("checkout", "-q", "-b", "side", p.base)
        p.write("docs/side.md", "side\n"); p.commit("side")
        p.git("checkout", "-q", "feature")
        self.mark_commit()
        p.git("merge", "-q", "--no-ff", "-m", "merge side", "side")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_the_switch_off_runs_the_check_on_a_mark_only_commit(self):
        self.green_parent()
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["checkReuseMark"] = False
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("switch off")
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 3), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_branch_and_main_in_one_push_with_the_same_tree_run_the_check_once(self):
        self.doc_change()
        code, out = self.push("origin", "HEAD:refs/heads/feature", "HEAD:refs/heads/main")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("this push also sends to main; its full check runs once, there", out)

    def test_main_first_in_the_push_still_runs_the_check_once(self):
        self.doc_change()
        code, out = self.push("origin", "HEAD:refs/heads/main", "HEAD:refs/heads/feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("its full check runs once, there", out)

    def test_branch_and_main_in_one_push_with_different_trees_are_each_checked(self):
        self.doc_change("one\n")
        first = self.p.sha()
        self.doc_change("two\n")
        code, out = self.push("origin", f"{first}:refs/heads/feature", "HEAD:refs/heads/main")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn("its full check runs once, there", out)

    def set_config(self, **changes):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(changes)
        self.p.write(".claude/gw.json", json.dumps(cfg))

    def test_a_commit_that_makes_gw_json_the_mark_and_relaxes_the_check_runs_it(self):  # review S1
        self.green_parent()
        self.set_config(reviewMark=".claude/gw.json", check=["exit 1"])
        self.p.commit("gw.json as the mark")
        code, out = self.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("check failed on", out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_script_as_the_mark_never_qualifies_and_says_why(self):  # review S2
        self.green_parent()
        self.set_config(reviewMark="check.sh")
        self.p.commit("check.sh as the mark")
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.p.write("check.sh", "exit 1\n")
        self.p.commit("edit the 'mark'")
        code, out = self.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn("reviewMark 'check.sh' is a config, hook or script path", out)
        self.assertIn("check failed on", out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_mark_file_that_is_not_the_parents_sha_runs_the_check(self):
        self.green_parent()
        self.p.write("docs/revisado.txt", "garbage\n")
        self.p.commit("mark with other content")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.MARK_SKIP, out)

    def test_a_derived_green_keeps_the_age_of_its_parents(self):
        parent = self.green_parent()
        key = self.lines()[0].split()[1]
        old = int(time.time()) - 20 * 3600
        self.cache.write_text(f"{old} {key}\n")
        self.mark_commit()
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertRegex(out, rf"on {parent[:7]}, whose tree \(\w+\) passed this check with the same commands 1200 min ago")
        recorded = [ln.split() for ln in self.lines()]
        self.assertEqual(sorted(int(e) for e, _ in recorded), [old, old], recorded)

    def test_a_non_ascii_mark_path_is_still_exempt(self):
        self.set_config(reviewMark="docs/revisi\u00f3n.txt")
        self.p.commit("non-ascii mark path")
        self.green_parent()
        self.p.write("docs/revisi\u00f3n.txt", self.p.sha() + "\n")
        self.p.commit("mark")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(self.MARK_SKIP, out)

    def test_a_tag_pushed_to_a_branch_is_checked_like_its_commit(self):  # review S3
        for annotated in (False, True):
            with self.subTest(annotated=annotated):
                self.runs.unlink(missing_ok=True)
                self.p.git("checkout", "-q", "-B", "feature", self.p.base)
                self.p.write("src/code.py", f"x = {annotated}\n")
                self.p.commit("unreviewed code")
                tag = "v9a" if annotated else "v9"
                self.p.git("tag", *(["-a", "-m", "release"] if annotated else []), tag)
                self.p.set_remote_main(self.p.base)
                code, out = self.push("-f", "origin", f"refs/tags/{tag}:refs/heads/main")
                self.assertNotEqual(code, 0, out)
                self.assertEqual(self.count(), 1, out)
                self.assertIn("review mark", out)

    def test_the_only_run_of_branch_and_main_in_one_push_is_the_protected_one_in_both_orders(self):
        self.script(f'echo "prot=$GW_PUSH_PROTECTED" >> "{self.runs}"')
        self.p.commit("check records its mode")  # check.sh is code: it has to be on main before the pushes below
        self.p.git("push", "-q", "--no-verify", "origin", "HEAD:refs/heads/main")
        for order in (("main", "feature"), ("feature", "main")):
            with self.subTest(order=order):
                self.runs.unlink(missing_ok=True)
                self.doc_change(f"{order}\n")
                code, out = self.push("origin", *[f"HEAD:refs/heads/{b}" for b in order])
                self.assertEqual(code, 0, out)
                self.assertEqual(self.runs.read_text().split(), ["prot=true"], out)

    def test_a_push_to_the_protected_branch_neither_reads_nor_records_the_cache(self):
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        before = self.lines()
        self.assertEqual(len(before), 1)
        code, out = self.push("origin", "HEAD:refs/heads/main")  # content only: no review mark needed
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)
        self.assertIn("check 'bash check.sh'", out)
        self.assertEqual(self.lines(), before)

    def test_a_protected_push_that_runs_green_does_not_record_either(self):
        self.doc_change()
        code, out = self.push("origin", "HEAD:refs/heads/main")
        self.assertEqual((code, self.count(), self.lines()), (0, 1, []), out)

    def test_gw_check_cache_0_runs_the_check_even_with_a_cached_key(self):
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        code, out = self.push("origin", "HEAD:refs/heads/other", env={"GW_CHECK_CACHE": "0"})
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)
        code, out = self.push("origin", "HEAD:refs/heads/third")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertIn(self.SKIP, out)

    def test_an_entry_older_than_24_hours_runs_the_check(self):
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        key = self.lines()[0].split()[1]
        self.cache.write_text(f"{int(time.time()) - 24 * 3600 - 60} {key}\n")
        code, out = self.push("origin", "HEAD:refs/heads/other")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)
        self.cache.write_text(f"{int(time.time()) - 24 * 3600 + 600} {key}\n")  # 10 minutes inside the window
        code, out = self.push("origin", "HEAD:refs/heads/third")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertRegex(out, r"the same commands 14(3[0-9]|40) min ago")

    def test_a_missing_helper_runs_the_check_as_before(self):
        self.doc_change()
        (self.p.work / ".claude" / "gw" / "scripts" / "check-green.sh").unlink()
        for ref in ("feature", "HEAD:refs/heads/other"):
            code, out = self.push("origin", ref)
            self.assertEqual(code, 0, out)
            self.assertNotIn(self.SKIP, out)
            self.assertIn("check 'bash check.sh'", out)
        self.assertEqual((self.count(), self.lines()), (2, []))

    def test_a_cache_path_that_is_a_directory_never_blocks_the_push(self):
        self.doc_change()
        self.cache.mkdir()
        for ref in ("feature", "HEAD:refs/heads/other"):
            code, out = self.push("origin", ref)
            self.assertEqual(code, 0, out)
            self.assertNotIn(self.SKIP, out)
        self.assertEqual(self.count(), 2)
        self.assertIn("is a directory, check not recorded", out)

    def test_the_hook_sets_up_the_worktree_for_the_related_tests_and_skips_them_when_the_check_is_cached(self):
        # related-tests.sh gets the folder the pushed commit is checked out in; with the check skipped by the cache, B33 skips them too.
        p = self.p
        where = self.tmp / "related-pwd.txt"
        shutil.copy2(ROOT / "scripts" / "related-tests.sh", p.work / ".claude" / "gw" / "scripts" / "related-tests.sh")
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": [f'pwd > "{where}"'], "slow": []}
        cfg["branchCheck"] = "full"  # this case is about the cache of the full check (D49 covers related)
        p.write(".claude/gw.json", json.dumps(cfg))
        p.commit("related tests runner that says where it runs")
        self.assertEqual(self.push("origin", "feature")[0], 0)
        self.assertEqual(where.read_text().strip(), str(p.work))  # clean HEAD: the project itself
        where.unlink()
        p.write("dirty.txt", "makes the work tree dirty: the hook uses a temporary worktree\n")
        code, out = self.push("origin", "HEAD:refs/heads/other")
        self.assertEqual(code, 0, out)
        self.assertIn(self.SKIP, out)
        self.assertIn("related tests skipped: the full check is already green on this tree in cache", out)
        self.assertFalse(where.exists())
        code, out = self.push("origin", "HEAD:refs/heads/third", env={"GW_CHECK_CACHE": "0"})  # forced: they run, in the worktree
        self.assertEqual(code, 0, out)
        self.assertIn("related tests (fast)", out)
        ran_in = where.read_text().strip()
        self.assertRegex(ran_in, re.escape(str(self.tmp)) + r"/gw-pre-push-wt-\d+-\d+/wt\.\w+\.d$")

    def test_a_check_that_dirties_the_project_it_runs_in_is_not_recorded(self):
        # With HEAD clean the check runs in the project itself; a file it writes there is not in the pushed tree.
        p = self.p
        self.script(f'echo run >> "{self.runs}"; echo report > report.txt')
        p.commit("check leaves a report behind")
        code, out = self.push("origin", "feature")
        self.assertEqual((code, self.count(), self.lines()), (0, 1, []), out)
        self.assertIn("pre-push: the check left changes in the work tree, so it is not recorded and the next push "
                      "runs it again; see them with: git status", out)
        (p.work / "report.txt").unlink()
        code, out = self.push("origin", "HEAD:refs/heads/other")
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn(self.SKIP, out)

    def test_a_push_protected_only_by_the_remote_tips_config_does_not_read_the_cache(self):
        p = self.p
        self.doc_change()
        pushed = p.sha()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        before = self.lines()
        self.assertEqual(len(before), 1)
        # The remote's release branch says it is the protected one; the pushed commit and the work tree say main.
        p.git("checkout", "-q", "-b", "release", p.base)
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["protectedBranch"] = "release"
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("release protects itself")
        p.git("push", "-q", "--no-verify", "origin", "release")
        p.git("checkout", "-q", "feature")
        code, out = self.push("-f", "origin", f"{pushed}:refs/heads/release")
        self.assertEqual(self.count(), 2, out)
        self.assertNotIn(self.SKIP, out)
        self.assertIn("check 'bash check.sh'", out)
        self.assertIn("no review mark", out)  # judged as the protected branch
        self.assertEqual(self.lines(), before)

    def test_a_push_protected_only_by_the_work_trees_config_does_not_read_the_cache(self):
        p = self.p
        self.doc_change()
        self.assertEqual(self.push("origin", "feature")[0], 0)
        before = self.lines()
        self.assertEqual(len(before), 1)
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["protectedBranch"] = "release"
        p.write(".claude/gw.json", json.dumps(cfg))  # not committed: only the work tree says it
        code, out = self.push("origin", "HEAD:refs/heads/release")
        self.assertEqual(self.count(), 2, out)
        self.assertNotIn(self.SKIP, out)
        self.assertIn("check 'bash check.sh'", out)
        self.assertIn("no review mark", out)  # judged as the protected branch
        self.assertEqual(self.lines(), before)


class CheckRunner(Base):
    """scripts/check.sh: the whole check through the same cache the pre-push reads."""
    ON = CheckCache.ON

    def setUp(self):
        super().setUp()
        p = self.p
        self.runs = self.tmp / "runs.txt"
        p.write("check.sh", f'echo run >> "{self.runs}"; echo checking-output; [ ! -e "{self.tmp / "fail-flag"}" ]\n')
        p.commit("check counts its runs")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.git("checkout", "-q", "-b", "feature")
        self.cache = p.work / ".git" / "gw-check-green"
        self.runner = ".claude/gw/scripts/check.sh"

    def count(self):
        return len(self.runs.read_text().split()) if self.runs.exists() else 0

    def run_check(self, env=None):
        return self.p.run("bash", self.runner, env=dict(CheckCache.ON, **(env or {})))

    def test_a_dirty_work_tree_records_the_tree_it_would_commit_and_the_push_of_that_commit_skips(self):
        p = self.p
        p.write("docs/notes.md", "edited\n")
        p.write("src/new.py", "untracked = 1\n")
        index_before = (p.work / ".git" / "index").read_bytes()
        code, out = self.run_check()
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("checking-output", out)  # streamed
        self.assertIn("the next push of this same tree will skip the check", out)
        self.assertEqual((p.work / ".git" / "index").read_bytes(), index_before)
        self.assertEqual(len(self.cache.read_text().splitlines()), 1)
        p.commit("exactly those changes")
        tree = p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        code, out = p.push("origin", "feature", env=CheckCache.ON)
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn(f"check already green on this tree ({tree[:7]})", out)

    def test_a_different_change_than_the_one_checked_runs_the_check_on_push(self):
        p = self.p
        p.write("docs/notes.md", "edited\n")
        self.assertEqual(self.run_check()[0], 0)
        p.write("docs/notes.md", "edited differently\n")
        p.commit("another change")
        code, out = p.push("origin", "feature", env=CheckCache.ON)
        self.assertEqual((code, self.count()), (0, 2), out)
        self.assertNotIn("check already green", out)

    def test_a_check_that_modifies_a_tracked_file_is_not_recorded(self):
        p = self.p
        p.write("check.sh", f'echo run >> "{self.runs}"; echo more >> docs/notes.md\n')
        p.commit("check rewrites a tracked file")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("the work tree changed during the run", out)
        self.assertIn("not recorded", out)
        self.assertNotIn("will skip the check", out)
        self.assertFalse(self.cache.exists())

    def test_a_check_that_creates_an_untracked_file_is_not_recorded(self):
        p = self.p
        p.write("check.sh", f'echo run >> "{self.runs}"; echo out > report.txt\n')
        p.commit("check leaves a report behind")
        code, out = self.run_check()
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("the work tree changed during the run", out)
        self.assertNotIn("will skip the check", out)
        self.assertFalse(self.cache.exists())

    def test_assume_unchanged_or_skip_worktree_entries_run_the_check_but_record_nothing(self):
        p = self.p
        for n, flag in enumerate(("--assume-unchanged", "--skip-worktree"), 1):
            p.git("update-index", flag, "docs/notes.md")
            p.write("docs/notes.md", f"edit {n} git add -A would not see\n")
            code, out = self.run_check()
            self.assertEqual((code, self.count()), (0, n), out)
            self.assertIn("'docs/notes.md' is assume-unchanged or skip-worktree", out)
            self.assertIn("git update-index --no-assume-unchanged --no-skip-worktree -- 'docs/notes.md'", out)
            self.assertIn("not recorded for the pre-push: the cache is unavailable", out)
            self.assertFalse(self.cache.exists())
            p.git("update-index", "--no-" + flag[2:], "docs/notes.md")
            p.git("checkout", "--", "docs/notes.md")

    def test_a_failing_check_stops_at_the_failure_names_it_and_records_nothing(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["check"] = ["bash check.sh", "echo second-command; exit 3", "echo never-reached"]
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("three commands")
        code, out = self.run_check()
        self.assertEqual(code, 1, out)
        self.assertIn("failed: 'echo second-command; exit 3'", out)
        self.assertIn("second-command", out)
        self.assertNotIn("never-reached", out)
        self.assertFalse(self.cache.exists())

    def test_the_check_wrapper_and_the_protected_flag_are_applied_like_the_pre_push_does(self):
        p = self.p
        out_file = self.tmp / "wrapped.txt"
        (p.work / "wrap.sh").write_text('"$@"\n')
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["checkWrapper"] = "bash wrap.sh"
        cfg["check"] = ["echo \"it's $GW_PUSH_PROTECTED\" >> \"%s\"" % out_file]
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("wrapped check")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("running 'bash wrap.sh bash -c", out)
        self.assertEqual(out_file.read_text(), "it's false\n")

    def test_it_runs_from_the_repo_root_whatever_the_current_directory(self):
        p = self.p
        (p.work / "sub").mkdir()
        code, out = p.run("bash", str(p.work / self.runner), cwd=p.work / "sub", env=CheckCache.ON)
        self.assertEqual((code, self.count()), (0, 1), out)

    def test_with_the_cache_off_it_runs_and_leaves_the_cache_alone(self):
        code, out = self.run_check(env={"GW_CHECK_CACHE": "0"})
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("not recorded", out)
        self.assertFalse(self.cache.exists())

    # --- B58: files hooks append on their own (checkCacheIgnore) are left out of the key
    LEDGER = "docs/metrics/ledger.jsonl"

    def ledger_check(self):  # a check during which a hook appends to the ledger, as the token hooks do
        p = self.p
        p.write(self.LEDGER, "{}\n")
        p.write("check.sh", f'echo run >> "{self.runs}"; echo "{{}}" >> {self.LEDGER}\n')
        p.commit("check appends to the ledger")

    def test_a_ledger_appended_during_the_run_still_records_and_the_push_of_it_skips(self):
        self.ledger_check()
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("the work tree changed during the run", out)
        self.assertIn("the next push of this same tree will skip the check", out)
        self.p.commit("the ledger grew")  # the pushed tree has a newer ledger than the one checked
        code, out = self.p.push("origin", "feature", env=CheckCache.ON)
        self.assertEqual((code, self.count()), (0, 1), out)
        self.assertIn("check already green on this tree", out)

    def gw_logs(self):
        return " ".join(f.name for f in (self.p.work / ".git" / "gw").glob("check-*.log"))

    def test_e150_a_ledger_only_dirty_tree_is_not_dirty_for_the_log_name(self):
        self.ledger_check()
        self.p.write(self.LEDGER, "{}\n{}\n")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("-dirty", self.gw_logs())

    def test_e150_another_dirty_file_still_marks_the_log_dirty(self):
        self.ledger_check()
        self.p.write(self.LEDGER, "{}\n{}\n")
        self.p.write("docs/notes.md", "edited\n")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("-dirty", self.gw_logs())

    def test_a_moved_ledger_is_ignored_without_the_key(self):  # B63: the default follows metrics.ledger
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg.pop("checkCacheIgnore", None)
        cfg["metrics"] = dict(cfg.get("metrics", {}), ledger="var/tokens.jsonl")
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("var/tokens.jsonl", "{}\n")
        p.write("check.sh", f'echo run >> "{self.runs}"; echo "{{}}" >> var/tokens.jsonl\n')
        p.commit("the ledger moved")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("the work tree changed during the run", out)
        self.assertIn("the next push of this same tree will skip the check", out)

    def test_an_empty_ignore_list_keeps_the_old_behaviour(self):
        self.ledger_check()
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["checkCacheIgnore"] = []
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("nothing ignored")
        code, out = self.run_check()
        self.assertEqual(code, 0, out)
        self.assertIn("the work tree changed during the run", out)
        self.assertFalse(self.cache.exists())


class CheckGreen(Base):
    """scripts/check-green.sh on its own: key, worktree-tree, has and add, with their edge cases."""
    HELPER = ".claude/gw/scripts/check-green.sh"
    TREE = "a" * 40

    def setUp(self):
        super().setUp()
        self.cache = self.p.work / ".git" / "gw-check-green"

    def helper(self, *args, stdin=None, env=None, cwd=None, helper=None):
        return self.p.run("bash", helper or self.HELPER, *args, stdin=stdin, env=dict(CheckCache.ON, **(env or {})), cwd=cwd)

    def key(self, tree=None, wrapper="", commands="bash check.sh\n"):
        code, out = self.helper("key", tree or self.TREE, wrapper, stdin=commands)
        self.assertEqual(code, 0, out)
        return out.strip()

    def test_the_key_changes_with_the_tree_the_wrapper_and_each_command(self):
        base = self.key()
        self.assertRegex(base, r"^[0-9a-f]{40}$")
        self.assertEqual(self.key(), base)
        self.assertEqual(self.key(commands="bash check.sh"), base)  # a trailing newline is not a command
        keys = {self.key(tree="b" * 40), self.key(wrapper="flatpak run x"), self.key(commands="bash check.sh\ntrue\n"),
                self.key(commands="bash  check.sh\n"), self.key(commands="\n")}
        self.assertEqual(len(keys), 5)
        self.assertNotIn(base, keys)

    def strip(self, tree, paths):
        code, out = self.helper("strip", tree, stdin=paths)
        self.assertEqual(code, 0, out)
        return out.strip()

    def test_strip_ignores_only_the_listed_paths(self):  # B58
        p = self.p
        ledger = "docs/metrics/ledger.jsonl\n"
        p.write("docs/metrics/ledger.jsonl", "1\n"); p.commit("ledger 1")
        t1 = p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        p.write("docs/metrics/ledger.jsonl", "1\n2\n"); p.commit("ledger 2")
        t2 = p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        p.write("docs/notes.md", "other\n"); p.commit("other change")
        t3 = p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        index_before = (p.work / ".git" / "index").read_bytes()
        self.assertEqual(self.strip(t1, ledger), self.strip(t2, ledger))
        self.assertNotEqual(self.strip(t2, ledger), self.strip(t3, ledger))
        self.assertEqual(self.strip(t1, "\n"), t1)  # an empty list: the tree as is
        self.assertNotEqual(self.strip(t1, "\n"), self.strip(t2, "\n"))
        self.assertEqual((p.work / ".git" / "index").read_bytes(), index_before)
        code, out = self.helper("strip", t1, stdin="../x\n")
        self.assertNotEqual(code, 0)
        self.assertIn("must be a path inside the repo", out)

    def test_strip_refuses_windows_paths_outside_the_repo(self):  # B63
        self.p.write("a.txt", "1\n"); self.p.commit("a")
        tree = self.p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        for path in ("..\\x", "a\\..\\..\\x", "a\\..", "C:/x", "c:\\x", "\\x"):
            with self.subTest(path=path):
                code, out = self.helper("strip", tree, stdin=path + "\n")
                self.assertNotEqual(code, 0, out)
                self.assertIn("must be a path inside the repo", out)

    def inputs(self, paths, cwd=None):
        code, out = self.helper("inputs", stdin=paths, cwd=cwd)
        self.assertEqual(code, 0, out)
        return out.strip()

    def test_inputs_hash_the_content_and_tell_absent_empty_and_invalid_apart(self):
        p = self.p
        self.assertEqual(self.inputs("\n"), "")  # no paths: nothing, so the key keeps its old text
        absent = self.inputs("no/such.json\n")
        p.write("in.json", "")
        empty = self.inputs("in.json\n")
        p.write("in.json", "x")
        full = self.inputs("in.json\n")
        self.assertEqual(len({absent, empty, full}), 3)
        self.assertEqual(self.inputs("in.json\n"), full)
        for bad in ("../x\n", "/etc/passwd\n", "a/../b\n"):  # outside the repo: never read, but it counts
            self.assertRegex(self.inputs(bad), r"^[0-9a-f]{40}$")
        self.assertNotEqual(self.inputs("/etc/passwd\n"), self.inputs("/etc/hostname\n"))

    def test_inputs_follow_symlinks_and_fail_closed_on_what_is_not_a_file(self):
        p = self.p
        p.write("real1.json", "one")
        (p.work / "link.json").symlink_to("real1.json")
        h1 = self.inputs("link.json\n")
        p.write("real1.json", "two")
        self.assertNotEqual(self.inputs("link.json\n"), h1)  # the target changed: another key
        outside = self.tmp / "outside"
        outside.mkdir()
        (outside / "f.json").write_text("a")
        (p.work / "dirlink").symlink_to(outside)
        d1 = self.inputs("dirlink/f.json\n")
        (outside / "f.json").write_text("b")
        self.assertNotEqual(self.inputs("dirlink/f.json\n"), d1)  # a linked folder along the path is followed too
        (p.work / "broken.json").symlink_to("nowhere")
        (p.work / "adir").mkdir()
        for bad in ("broken.json\n", "adir\n"):
            code, out = self.helper("inputs", stdin=bad)
            self.assertEqual(code, 1, out)
            self.assertIn("is not a readable file", out)
            self.assertEqual(out.count("\n"), 1)

    def test_inputs_are_read_in_the_given_worktree(self):
        p = self.p
        p.write("in.json", "x")
        wt = self.tmp / "wt"
        p.git("worktree", "add", "-q", "--detach", str(wt), "HEAD")
        p.write("local.json", "mine")
        here = self.inputs("in.json\nlocal.json\n")
        (wt / "local.json").write_text("y")
        code, out = self.helper("inputs", str(wt), stdin="in.json\nlocal.json\n")
        self.assertEqual(code, 0, out)
        self.assertNotEqual(out.strip(), here)
        other = self.tmp / "norepo"
        other.mkdir()
        code, out = self.helper("inputs", str(other), stdin="in.json\n")
        self.assertEqual(code, 1, out)
        self.assertIn("is not a work tree of this repository", out)

    def test_the_key_with_inputs_adds_a_labelled_line_and_without_them_is_the_old_text(self):
        code, out = self.helper("key", self.TREE, "w", "i" * 40, stdin="c1\n")
        expected = self.p.git("hash-object", "--stdin",
                              stdin=f"gw-check-cache 1\ntree {self.TREE}\nwrapper w\ninputs {'i' * 40}\ncommands\nc1\n").stdout.strip()
        self.assertEqual(out.strip(), expected)
        self.assertNotEqual(out.strip(), self.key(wrapper="w", commands="c1\n"))

    def test_the_key_is_the_hash_of_the_documented_text(self):
        text = f"gw-check-cache 1\ntree {self.TREE}\nwrapper w\ncommands\nc1\nc2\n"
        expected = self.p.git("hash-object", "--stdin", stdin=text).stdout.strip()
        self.assertEqual(self.key(wrapper="w", commands="c1\nc2\n"), expected)

    def test_worktree_tree_is_the_tree_of_a_commit_with_everything_added_and_leaves_the_index_alone(self):
        p = self.p
        p.write("docs/notes.md", "edited\n")
        p.write("src/new file.py", "untracked = 1\n")
        (p.work / "docs" / "notes.md").chmod(0o644)
        status_before = p.git("status", "--porcelain").stdout  # first: it refreshes the stat data of the copied index
        index_before = (p.work / ".git" / "index").read_bytes()
        code, out = self.helper("worktree-tree")
        self.assertEqual(code, 0, out)
        self.assertEqual((p.work / ".git" / "index").read_bytes(), index_before)
        self.assertEqual(p.git("status", "--porcelain").stdout, status_before)
        self.assertEqual([e for e in os.listdir(self.tmp) if e.startswith("gw-check")], [], "temp left behind")
        p.commit("exactly those changes")
        self.assertEqual(out.strip(), p.git("rev-parse", "HEAD^{tree}").stdout.strip())

    def test_worktree_tree_of_a_clean_tree_is_the_head_tree(self):
        code, out = self.helper("worktree-tree")
        self.assertEqual((code, out.strip()), (0, self.p.git("rev-parse", "HEAD^{tree}").stdout.strip()), out)

    def test_worktree_tree_with_no_index_yet_in_a_folder_with_spaces(self):
        lone_repo = self.tmp / "solo repo"
        (lone_repo / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "scripts" / "check-green.sh", lone_repo / "scripts" / "check-green.sh")
        self.p.git("init", "-q", cwd=lone_repo)
        (lone_repo / "a b.txt").write_text("hello\n")
        self.assertFalse((lone_repo / ".git" / "index").exists())
        code, out = self.helper("worktree-tree", cwd=lone_repo, helper=str(lone_repo / "scripts" / "check-green.sh"))
        self.assertEqual(code, 0, out)
        self.assertFalse((lone_repo / ".git" / "index").exists(), "the real index must stay absent")
        self.p.git("add", "-A", cwd=lone_repo)
        self.assertEqual(out.strip(), self.p.git("write-tree", cwd=lone_repo).stdout.strip())

    def test_worktree_tree_sees_a_file_edited_in_the_same_second_it_was_staged(self):
        # Racy git: an entry as new as the index is re-read from disk. A copy of the index with a newer mtime would
        # trust the entry's size and mtime and stage the old content. checkStat=minimal leaves only size and mtime,
        # as when the edit happens in the same second (same ctime) on a real machine.
        p = self.p
        p.git("config", "core.checkStat", "minimal")
        f = p.work / "docs" / "racy.md"
        f.write_text("bbbb\n")
        p.git("add", "docs/racy.md")
        st = f.stat()
        f.write_text("cccc\n")  # same size
        os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
        index = p.work / ".git" / "index"
        os.utime(index, ns=(st.st_atime_ns, st.st_mtime_ns))  # the index written in that same instant
        time.sleep(1.1)  # the temp copy, if it got a new mtime, would be clearly newer than the entry
        code, out = self.helper("worktree-tree")
        self.assertEqual(code, 0, out)
        blob = p.git("rev-parse", f"{out.strip()}:docs/racy.md").stdout.strip()
        self.assertEqual(p.git("cat-file", "-p", blob).stdout, "cccc\n")

    def test_worktree_tree_refuses_entries_git_does_not_compare_with_the_disk(self):
        p = self.p
        for flag, unflag in (("--assume-unchanged", "--no-assume-unchanged"), ("--skip-worktree", "--no-skip-worktree")):
            p.git("update-index", flag, "docs/notes.md")
            p.write("docs/notes.md", "edited but hidden from git add\n")
            code, out = self.helper("worktree-tree")
            self.assertEqual(code, 1, out)
            self.assertIn("'docs/notes.md' is assume-unchanged or skip-worktree", out)
            self.assertTrue(out.rstrip().endswith("git update-index --no-assume-unchanged --no-skip-worktree -- 'docs/notes.md'"), out)
            self.assertNotRegex(out, r"(?m)^[0-9a-f]{40}$")
            p.git("update-index", unflag, "docs/notes.md")
            p.git("checkout", "--", "docs/notes.md")
        self.assertEqual(self.helper("worktree-tree")[0], 0)

    def test_worktree_tree_refuses_a_submodule_with_changes_inside(self):
        p = self.p
        sub = p.work / "lib"
        p.git("init", "-q", str(sub))
        (sub / "a.txt").write_text("one\n")
        p.git("add", "a.txt", cwd=sub); p.git("commit", "-q", "-m", "sub", cwd=sub)
        p.git("add", "lib"); p.git("commit", "-q", "--no-verify", "-m", "gitlink")
        self.assertEqual(self.helper("worktree-tree")[0], 0)
        (sub / "a.txt").write_text("two\n")
        code, out = self.helper("worktree-tree")
        self.assertEqual(code, 1, out)
        self.assertIn("submodule 'lib' has new commits or changes inside", out)
        self.assertTrue(out.rstrip().endswith("git -C 'lib' status"), out)

    def test_worktree_tree_failure_names_the_command_that_reproduces_it(self):
        self.p.git("config", "core.hooksPath", ".githooks")
        broken = self.tmp / "broken"
        (broken / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "scripts" / "check-green.sh", broken / "scripts" / "check-green.sh")
        self.p.git("init", "-q", cwd=broken)
        (broken / ".git" / "index").write_bytes(b"not an index")
        code, out = self.helper("worktree-tree", cwd=broken, helper=str(broken / "scripts" / "check-green.sh"))
        self.assertNotEqual(code, 0, out)
        self.assertIn("git add -A --dry-run", out)

    def test_has_misses_without_a_cache_file_and_with_garbage(self):
        k = self.key()
        self.assertEqual(self.helper("has", k)[0], 1)
        self.cache.write_bytes(b"\xff\xfe garbage\n\n1 2 3\nabc " + k.encode() + b"\n-5 " + k.encode() + b"\n")
        code, out = self.helper("has", k)
        self.assertEqual((code, out), (1, ""))

    def test_has_misses_for_a_cache_path_that_is_a_directory_or_a_bad_key(self):
        k = self.key()
        self.cache.mkdir()
        self.assertEqual(self.helper("has", k), (1, ""))
        self.cache.rmdir()
        self.cache.write_text(f"{int(time.time())} {k}\n")
        self.assertEqual(self.helper("has", "short")[0], 1)
        self.assertEqual(self.helper("has", k.upper())[0], 1)

    def test_has_prints_the_age_in_minutes_and_the_newest_line_wins(self):
        k = self.key()
        now = int(time.time())
        self.cache.write_text(f"{now - 7200} {k}\n{now - 600 - 5} {k}\n{now - 60} {self.key(wrapper='x')}\n")
        code, out = self.helper("has", k)
        self.assertEqual((code, out.strip()), (0, "10"))

    def test_has_misses_for_an_entry_from_the_future_and_with_the_cache_off(self):
        k = self.key()
        self.cache.write_text(f"{int(time.time()) + 3600} {k}\n")
        self.assertEqual(self.helper("has", k)[0], 1)
        self.cache.write_text(f"{int(time.time())} {k}\n")
        self.assertEqual(self.helper("has", k)[0], 0)
        self.assertEqual(self.helper("has", k, env={"GW_CHECK_CACHE": "0"})[0], 1)

    def test_add_records_the_epoch_and_the_key_and_keeps_the_last_50_lines(self):
        keys = [self.key(tree=f"{i:040x}") for i in range(55)]
        for k in keys:
            self.assertEqual(self.helper("add", k)[0], 0)
        lines = self.cache.read_text().splitlines()
        self.assertEqual([ln.split()[1] for ln in lines], keys[-50:])
        self.assertRegex(lines[-1], r"^\d{10,} [0-9a-f]{40}$")
        self.assertEqual([e for e in os.listdir(self.cache.parent) if e.startswith("gw-check-green.")], [], "temp left behind")

    def set_keys(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(keys)
        self.p.write(".claude/gw.json", json.dumps(cfg))

    def test_check_reuse_ttl_default_is_a_day_and_a_set_value_changes_it(self):  # A13: checkReuseTtl
        k = self.key()
        self.cache.write_text(f"{int(time.time()) - 3600} {k}\n")
        self.assertEqual(self.helper("has", k)[0], 0)  # default 86400: an hour old is a hit
        self.set_keys(checkReuseTtl=60)
        self.assertEqual(self.helper("has", k)[0], 1)  # older than 60 s: a miss
        self.cache.write_text(f"{int(time.time()) - 90000} {k}\n")
        self.assertEqual(self.helper("has", k)[0], 1)
        self.set_keys(checkReuseTtl=100000)
        self.assertEqual(self.helper("has", k)[0], 0)  # 90000 s old, under the longer ttl
        self.set_keys(checkReuseTtl=0)
        self.cache.write_text(f"{int(time.time())} {k}\n")
        self.assertEqual(self.helper("has", k)[0], 1)  # 0 = never reuse

    def test_check_reuse_ttl_with_an_invalid_config_is_a_miss(self):
        k = self.key()
        self.cache.write_text(f"{int(time.time())} {k}\n")
        self.set_keys(checkReuseTtl=-5)
        self.assertEqual(self.helper("has", k), (1, ""))  # fails closed: the check runs

    def test_check_reuse_keep_default_is_50_and_a_set_value_changes_it(self):  # A13: checkReuseKeep
        self.set_keys(checkReuseKeep=3)
        keys = [self.key(tree=f"{i:040x}") for i in range(6)]
        for k in keys:
            self.assertEqual(self.helper("add", k)[0], 0)
        self.assertEqual([ln.split()[1] for ln in self.cache.read_text().splitlines()], keys[-3:])
        # the default (50) is the test above, test_add_records_the_epoch_and_the_key_and_keeps_the_last_50_lines

    def test_check_reuse_keep_with_an_invalid_config_records_nothing_and_says_why(self):
        self.set_keys(checkReuseKeep=0)
        code, out = self.helper("add", self.key())
        self.assertEqual(code, 0, out)
        self.assertIn("cannot read checkReuseKeep, check not recorded", out)
        self.assertFalse(self.cache.exists())

    def test_add_with_an_epoch_records_that_time_and_epoch_reads_it_back(self):
        k = self.key()
        stamp = int(time.time()) - 3600
        self.assertEqual(self.helper("add", k, str(stamp))[0], 0)
        self.assertEqual(self.cache.read_text(), f"{stamp} {k}\n")
        self.assertEqual(self.helper("epoch", k), (0, f"{stamp}\n"))
        self.cache.write_text(f"{int(time.time()) - 90000} {k}\n")
        self.assertEqual(self.helper("epoch", k)[0], 1)  # older than 24 h: a miss
        code, out = self.helper("add", k, "yesterday")
        self.assertEqual(code, 2, out)
        self.assertIn("'yesterday' is not an epoch", out)

    def test_add_again_replaces_the_older_line_of_the_same_key(self):
        k = self.key()
        self.cache.write_text(f"1000000000 {k}\n")
        self.assertEqual(self.helper("add", k)[0], 0)
        self.assertEqual(len(self.cache.read_text().splitlines()), 1)
        self.assertEqual(self.helper("has", k)[0], 0)

    def test_add_never_fails_when_it_cannot_write_it_warns(self):
        k = self.key()
        self.cache.mkdir()
        code, out = self.helper("add", k)
        self.assertEqual(code, 0, out)
        self.assertIn("is a directory, check not recorded", out)
        self.assertIn("rm -r", out)

    def test_add_interrupted_leaves_no_temp_file(self):
        k = self.key()
        self.cache.write_text(f"{int(time.time())} {self.key(wrapper='old')}\n")
        bin_dir = self.tmp / "slow-bin"
        bin_dir.mkdir()
        started = self.tmp / "awk-started"
        real_awk = shutil.which("awk")
        (bin_dir / "awk").write_text(f'#!/bin/sh\ntouch "{started}"\nsleep 2\nexec "{real_awk}" "$@"\n')
        (bin_dir / "awk").chmod(0o755)
        env = dict(self.p.env, GW_CHECK_CACHE="", PATH=f"{bin_dir}:{os.environ['PATH']}")
        proc = subprocess.Popen(["bash", self.HELPER, "add", k], cwd=self.p.work, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        waits.wait_for(lambda: started.exists(), 5, 0.05)
        self.assertTrue(started.exists(), "add never reached awk")
        self.assertEqual(len([e for e in os.listdir(self.cache.parent) if e.startswith("gw-check-green.")]), 1,
                         "the temp file exists while add runs")
        proc.send_signal(signal.SIGTERM)
        proc.communicate(timeout=waits.timeout(30))
        self.assertEqual(proc.returncode, 143)
        self.assertEqual([e for e in os.listdir(self.cache.parent) if e.startswith("gw-check-green.")], [], "temp left behind")

    def test_every_warning_of_add_ends_with_the_command_that_fixes_it(self):
        text = (ROOT / "scripts" / "check-green.sh").read_text()
        warnings = re.findall(r'echo "(check-green: warning: [^"]*)"', text)
        self.assertGreaterEqual(len(warnings), 5)
        for w in warnings:
            self.assertRegex(w, r"; [^;]*: \S.*$", w)

    def test_add_with_a_bad_key_and_unknown_subcommands_say_how_to_call_it(self):
        code, out = self.helper("add", "nope")
        self.assertEqual(code, 2, out)
        self.assertIn("'nope' is not a git object name", out)
        self.assertIn("usage: bash", out)
        code, out = self.helper("frobnicate")
        self.assertEqual(code, 2, out)
        self.assertIn("unknown subcommand 'frobnicate'", out)

    def test_a_linked_worktree_shares_the_cache(self):
        p = self.p
        k = self.key()
        self.assertEqual(self.helper("add", k)[0], 0)
        linked = self.tmp / "linked tree"
        p.git("worktree", "add", "-q", "--detach", str(linked))
        code, out = self.helper("has", k, cwd=linked, helper=str(linked / self.HELPER))
        self.assertEqual((code, out.strip()), (0, "0"), out)
        self.assertEqual(self.helper("add", self.key(wrapper="y"), cwd=linked, helper=str(linked / self.HELPER))[0], 0)
        self.assertEqual(len(self.cache.read_text().splitlines()), 2)

    def test_the_root_comes_from_the_script_path_not_the_current_directory_nor_git_dir(self):
        k = self.key()
        self.assertEqual(self.helper("add", k, cwd=self.tmp, helper=str(self.p.work / self.HELPER),
                                     env={"GIT_DIR": str(self.tmp / "nowhere")})[0], 0)
        self.assertEqual(len(self.cache.read_text().splitlines()), 1)


class Reviewed(Base):
    def setUp(self):
        super().setUp()
        p = self.p
        p.git("checkout", "-q", "-b", "feature")
        p.write("src/a.py", "a = 1\n"); p.commit("code")
        self.assertEqual(p.push("-u", "origin", "feature")[0], 0)
        self.script = str(p.work / ".claude" / "gw" / "scripts" / "reviewed.sh")

    def test_tracked_edit_refused_untracked_draft_ignored(self):
        p = self.p
        p.write("src/a.py", "a = 2\n")  # an edit to a tracked file
        code, out = p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)
        self.assertIn("uncommitted changes to tracked files", out)
        self.assertIn("git add -u && git commit && git push", out)
        p.git("checkout", "--", "src/a.py")
        p.write("draft.txt", "not mine to commit\n")  # a draft that git does not track
        code, out = p.run("bash", self.script)
        self.assertEqual(code, 0, out)
        self.assertEqual(p.git("status", "--porcelain").stdout.strip(), "?? draft.txt")  # left where it was

    LEDGER = "docs/metrics/ledger.jsonl"

    def tracked_ledger(self):  # E150: the token ledger, tracked and pushed, then appended to by a hook
        p = self.p
        p.write(self.LEDGER, "{}\n"); p.commit("ledger")
        self.assertEqual(p.push("origin", "feature")[0], 0)
        p.write(self.LEDGER, "{}\n{}\n")

    def test_e150_a_tree_dirty_only_in_the_ledger_is_marked(self):
        self.tracked_ledger()
        code, out = self.p.run("bash", self.script)
        self.assertEqual(code, 0, out)
        self.assertNotIn("uncommitted changes to tracked files", out)

    def test_e150_the_ledger_plus_another_tracked_edit_still_refuses(self):
        self.tracked_ledger()
        self.p.write("src/a.py", "a = 2\n")
        code, out = self.p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)
        self.assertIn("uncommitted changes to tracked files", out)

    def test_e150_a_staged_ledger_alone_is_marked(self):
        self.tracked_ledger()
        self.p.git("add", self.LEDGER)
        code, out = self.p.run("bash", self.script)
        self.assertEqual(code, 0, out)

    def test_footer_becomes_the_last_line_of_the_mark_commit(self):
        p = self.p
        code, out = p.run("bash", self.script, "--footer", "Siguiente: push and open the PR")
        self.assertEqual(code, 0, out)
        body = p.git("log", "-1", "--format=%B").stdout.rstrip("\n").splitlines()
        self.assertEqual((body[0], body[-1]), (f"Reviewed: {p.git('rev-parse', 'HEAD~1').stdout.strip()}", "Siguiente: push and open the PR"))

    def test_bad_arguments_refused_with_the_usage(self):
        for args, text in ((["--footer"], "--footer needs a line"), ([ "--footer", ""], "--footer needs a line"),
                           (["--nope"], "unknown argument '--nope'")):
            code, out = self.p.run("bash", self.script, *args)
            self.assertEqual(code, 1, out)
            self.assertIn(text, out)

    def test_not_pushed_refused(self):
        p = self.p
        p.write("src/a.py", "a = 2\n"); p.commit("unpushed")
        code, out = p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)
        self.assertRegex(out, r"bash \S*/push\.sh feature")
        self.assertNotIn("git push -u origin", out)  # D94: the retrying script, not the bare push

    def test_writes_and_commits_the_mark_then_main_accepts_it(self):
        p = self.p
        head = p.sha()
        code, out = p.run("bash", self.script, cwd=self.tmp)  # not from the repo: the root comes from its path
        self.assertEqual(code, 0, out)
        self.assertEqual((p.work / "docs" / "revisado.txt").read_text().strip(), head)
        self.assertEqual(p.git("log", "-1", "--format=%s").stdout.strip(), f"Reviewed: {head}")
        p.write("docs/notes.md", "after review\n"); p.commit("content after review")
        code, out = p.push("origin", "HEAD:refs/heads/main")
        self.assertEqual(code, 0, out)


class ReviewedSpanishWithRetro(Base):
    config = {"language": "es", "requireRetro": True}

    def setUp(self):
        super().setUp()
        self.p.git("checkout", "-q", "-b", "feature")
        self.script = str(self.p.work / ".claude" / "gw" / "scripts" / "reviewed.sh")

    def retro(self, status):
        p = self.p
        p.write("docs/registros/retro-2026-10-21.md", f"# Retro\n\n**Estado:** {status}\n")
        p.commit(f"retro {status}")
        self.assertEqual(p.push("-u", "origin", "feature")[0], 0)
        return p.run("bash", self.script)

    def test_pending_retro_refused(self):
        code, out = self.retro("pendiente")
        self.assertNotEqual(code, 0, out)
        self.assertIn("retro", out)

    def test_done_alone_refused(self):
        code, out = self.retro("hecha")
        self.assertNotEqual(code, 0, out)

    def test_undecided_refused(self):
        code, out = self.retro("undecided")
        self.assertNotEqual(code, 0, out)

    def test_pending_with_a_decision_word_refused(self):
        code, out = self.retro("pendiente; la propuesta 2 aún no aplicada")
        self.assertNotEqual(code, 0, out)

    def test_english_decisions_accepted(self):
        code, out = self.retro("Rejected: x; applied: y")
        self.assertEqual(code, 0, out)

    def test_approved_accepted_in_both_languages(self):
        for status in ("aprobada (P1, P2)", "Aprobadas todas", "approved with changes"):
            code, out = self.retro(status)
            self.assertEqual(code, 0, f"{status}: {out}")
            self.p.git("reset", "-q", "--hard", "HEAD~1")  # undo the mark commit, keep the retro pushed

    def test_whole_status_paragraph_is_read_not_only_its_first_line(self):
        p = self.p
        p.write("docs/registros/retro-2026-10-22.md",
                "# Retro\n\n**Estado:** revisada con la persona el 2026-10-22;\nla propuesta 1 aprobada y la 2 rechazada.\n\nOtro texto pendiente.\n")
        p.commit("multi-line status")
        self.assertEqual(p.push("-u", "origin", "feature")[0], 0)
        code, out = p.run("bash", self.script)
        self.assertEqual(code, 0, out)

    def test_pending_on_a_later_line_of_the_paragraph_refused(self):
        p = self.p
        p.write("docs/registros/retro-2026-10-22.md", "# Retro\n\n**Estado:** aprobada la 1;\nla 2 pendiente de la persona.\n")
        p.commit("pending on line 2")
        self.assertEqual(p.push("-u", "origin", "feature")[0], 0)
        code, out = p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)

    def test_pending_words_veto_only_as_whole_words(self):
        for status in ("aprobada; spending cut by 20 %", "aplicada, dependiente de la CI", "approved; unpending"):
            code, out = self.retro(status)
            self.assertEqual(code, 0, f"{status}: {out}")
            self.p.git("reset", "-q", "--hard", "HEAD~1")  # undo the mark commit, keep the retro pushed
        for status in ("aprobada, pending P2", "aprobada; quedan 2 pendientes", "approved (Pending: P3)",
                       "aplicada la 1, la 2 aún no", "approved, not yet P2"):
            code, out = self.retro(status)
            self.assertNotEqual(code, 0, f"{status}: {out}")
            self.assertIn("paragraph records", out)
            self.assertIn("as whole words", out)

    def test_refusal_lists_the_valid_words(self):
        code, out = self.retro("hecha")
        self.assertNotEqual(code, 0, out)
        for word in ("aplicad*", "rechazad*", "aplazad*", "decidid*", "aprobad*", "pendiente/pending"):
            self.assertIn(word, out)
        self.assertIn("bash ", out)

    def test_no_state_line_at_all_refused(self):
        p = self.p
        p.write("docs/registros/retro-2026-10-22.md", "# Retro\n\nSin línea de estado, aplicada.\n")
        p.commit("no status line")
        self.assertEqual(p.push("-u", "origin", "feature")[0], 0)
        code, out = p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)
        self.assertIn("**Estado:**/**Status:** paragraph", out)

    def set_retro(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["retro"] = keys
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("retro keys")

    def retro_file(self, name, text):
        self.p.write(f"docs/registros/{name}", text)
        self.p.commit(name)
        self.assertEqual(self.p.push("-u", "origin", "feature")[0], 0)
        return self.p.run("bash", self.script)

    def test_retro_decided_and_pending_words_come_from_the_config(self):
        self.set_retro(decidedWords="listo|hecho", pendingWords="falta")
        code, out = self.retro("listo, sin más")
        self.assertEqual(code, 0, out)                  # not a default word, but the configured one
        self.p.git("reset", "-q", "--hard", "HEAD~1")
        code, out = self.retro("aprobada")               # a default word that is no longer one
        self.assertNotEqual(code, 0, out)
        self.assertIn("paragraph records", out)
        self.assertIn("retro.decidedWords", out)
        code, out = self.retro("listo; falta la P2")
        self.assertNotEqual(code, 0, out)
        code, out = self.retro("listo; pendiente la P2")  # `pendiente` no longer cancels it
        self.assertEqual(code, 0, out)

    def test_retro_status_marker_and_file_pattern_come_from_the_config(self):
        self.set_retro(statusMarker="Decision", filePattern="(^|/)notes-[^/]*\\.md$")
        code, out = self.retro_file("retro-2026-10-23.md", "# R\n\n**Decision:** aprobada\n")
        self.assertNotEqual(code, 0, out)                # the file name is not the configured one
        code, out = self.retro_file("notes-2026-10-23.md", "# R\n\n**Estado:** aprobada\n")
        self.assertNotEqual(code, 0, out)                # the marker is not the configured one
        code, out = self.retro_file("notes-2026-10-24.md", "# R\n\n**Decision:** aprobada\n")
        self.assertEqual(code, 0, out)

    def test_an_unusable_retro_regex_is_refused_with_its_reason(self):
        self.set_retro(decidedWords="\\bdone\\b")
        code, out = self.p.run("bash", self.script)
        self.assertNotEqual(code, 0, out)
        self.assertIn("$.retro.decidedWords", out)
        self.assertIn("common subset", out)

    def test_e116_sweep_proposal_without_its_minors_refused(self):
        head = "# Retro\n\n**Estado:** aprobada\n\n"
        code, out = self.retro_file("retro-2026-10-30.md", head + "## Barrido de leves\n\nSe hará más adelante.\n")
        self.assertNotEqual(code, 0, out)
        self.assertIn("without listing the minors it clears", out)
        code, out = self.retro_file("retro-2026-10-31.md", head + "## Barrido de leves\n\n- solo uno\n\n## Otro\n\n- a\n- b\n")
        self.assertNotEqual(code, 0, out)                # the items of the next heading do not count
        self.assertIn("at least 2", out)

    def test_e116_sweep_with_minors_or_none_accepted(self):
        head = "# Retro\n\n**Estado:** aprobada\n\n"
        code, out = self.retro_file("retro-2026-11-01.md", head + "## Sweep of minors\n\n1. B1 (a.py)\n2. B2 (a.py)\n")
        self.assertEqual(code, 0, out)
        self.p.git("reset", "-q", "--hard", "HEAD~1")
        code, out = self.retro_file("retro-2026-11-02.md", head + "## Barrido\n\nNingún script tiene dos leves abiertos.\n")
        self.assertEqual(code, 0, out)
        self.p.git("reset", "-q", "--hard", "HEAD~1")
        code, out = self.retro_file("retro-2026-11-03.md", head + "## Sin propuesta\n\nNada.\n")
        self.assertEqual(code, 0, out)                   # no sweep heading: nothing to check

    def test_applied_retro_accepted_and_spanish_subject(self):
        code, out = self.retro("aplicada (propuestas 1 y 2), la 3 rechazada")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.p.git("log", "-1", "--format=%s").stdout.startswith("Revisado: "))


class IsCode(Base):
    def test_lists_only_code_and_never_the_mark(self):
        p = self.p
        p.write("src/a.py", "a\n"); p.write("docs/x.md", "x\n"); p.write("README.md", "r\n")
        p.write("docs/revisado.txt", "abc\n"); p.commit("mixed")
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        code, out = p.run("bash", script, p.base, "HEAD", cwd=self.tmp)
        self.assertEqual((code, out.split()), (0, ["src/a.py"]))
        code, out = p.run("bash", script, "", "HEAD")
        self.assertIn("check.sh", out.split())

    def test_old_explicar_option_warns_with_the_new_name(self):
        p = self.p
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        code, out = p.run("bash", script, "--explicar", "src/a.py")
        self.assertEqual(code, 0, out)
        self.assertIn("is-code: warning: --explicar is deprecated and will stop working in 1.0; use --explain", out)
        self.assertIn("src/a.py: code (matches no content regex)", out)

    def test_explain_says_code_or_content_and_why(self):
        p = self.p
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        code, out = p.run("bash", script, "--explain", "src/a.py", "docs/x.md", ".githooks/pre-push",
                          "docs/revisado.txt")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines(), [
            "src/a.py: code (matches no content regex)",
            'docs/x.md: content (matches content regex "^docs/")',
            ".githooks/pre-push: code (the workflow policy and guards are always code)",
            "docs/revisado.txt: content (it is the review mark file, reviewMark)"])
        code, out = p.run("bash", script, "--explain")
        self.assertEqual(code, 2, out)
        self.assertIn("usage", out)
        # The local CI log is content wherever ciLocalLog puts it, as the commit has it; never a guarded path.
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["ciLocalLog"] = "ci/local.md"
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("local CI log outside docs")
        p.write("ci/local.md", "- green\n"); p.write("src/b.py", "b\n"); p.commit("log and code")
        code, out = p.run("bash", script, "--explain", "ci/local.md", "docs/registros/ci-local.md")
        self.assertEqual(out.splitlines(), [
            "ci/local.md: content (it is the local CI log, ciLocalLog)",
            'docs/registros/ci-local.md: content (matches content regex "^docs/")'], out)
        code, out = p.run("bash", script, "HEAD~1", "HEAD")
        self.assertEqual((code, out.split()), (0, ["src/b.py"]))

    def test_invalid_content_regex_is_named_and_other_failures_are_not_blamed_on_it(self):
        p = self.p
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        p.write("src/a.py", "a\n"); p.commit("code")
        good = (p.work / ".claude" / "gw.json").read_text()
        cfg = json.loads(good)
        cfg["content"] = ["^docs/", "(unclosed"]
        p.write(".claude/gw.json", json.dumps(cfg)); p.git("commit", "-q", "-am", "bad regex", "--no-verify")
        for args in ((p.base, "HEAD"), ("--explain", "src/a.py")):
            code, out = p.run("bash", script, *args)
            self.assertEqual(code, 2, out)
            self.assertIn('content regex "(unclosed" is invalid', out)
            self.assertIn("fix the regex in .claude/gw.json", out)
        # The same classifier failing for another reason (no python3 to run it) is not called a bad regex.
        p.write(".claude/gw.json", good); p.git("commit", "-q", "-am", "good again", "--no-verify")
        tools = self.tmp / "tools"
        tools.mkdir()
        real = shutil.which("python3")
        (tools / "python3").write_text(
            f'#!/bin/sh\ncase "$*" in *config.py*) exec {real} "$@" ;; *) echo "boom" >&2; exit 1 ;; esac\n')
        (tools / "python3").chmod(0o755)
        code, out = p.run("bash", script, p.base, "HEAD", env={"PATH": f"{tools}:{p.env['PATH']}"})
        self.assertEqual(code, 2, out)
        self.assertIn("classification failed (exit 1), not because of a content regex", out)
        self.assertNotIn("invalid", out)

    def test_reader_closing_the_pipe_early_is_not_an_error(self):
        p = self.p
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        for i in range(3000):  # ~300 KB of paths: more than a pipe buffer, so the writer is still writing
            p.write(f"src/{'d' * 90}/f{i}.py", "x\n")
        p.commit("many files")
        code, out = p.run("bash", "-c", f'bash "{script}" {p.base} HEAD | head -1; exit "${{PIPESTATUS[0]}}"')
        self.assertEqual(code, 0, out)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertNotIn("invalid", out)
        self.assertNotIn("Traceback", out)

    def test_workflow_guards_are_code_whatever_content_says(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["content"] = [".*"]
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write(".githooks/pre-push", "exit 0\n"); p.write(".claude/settings.json", "{}\n")
        p.write(".claude/gw/scripts/extra.sh", "true\n"); p.write("src/a.py", "a\n")
        p.commit("guards", env=None)
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        code, out = p.run("bash", script, p.base, "HEAD")
        self.assertEqual((code, sorted(out.split())), (0, [".claude/gw.json", ".claude/gw/scripts/extra.sh",
                                                          ".claude/settings.json", ".githooks/pre-push"]))

    def test_missing_commit_or_config_exits_2(self):
        p = self.p
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        self.assertEqual(p.run("bash", script, "1" * 40, "HEAD")[0], 2)
        p.git("rm", "-q", ".claude/gw.json"); p.git("commit", "-q", "--no-verify", "-m", "drop config")
        code, out = p.run("bash", script, p.base, "HEAD")
        self.assertEqual(code, 2, out)
        self.assertEqual(p.run("bash", script, "--rev", p.base, p.base, "HEAD")[0], 0)

    def test_config_comes_from_the_commit_not_the_working_tree(self):
        p = self.p
        p.write("src/a.py", "a\n"); p.commit("code")
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["content"] = cfg["content"] + ["^src/"]
        p.write(".claude/gw.json", json.dumps(cfg))  # uncommitted
        script = str(p.work / ".claude" / "gw" / "scripts" / "is-code.sh")
        code, out = p.run("bash", script, p.base, "HEAD")
        self.assertEqual((code, out.split()), (0, ["src/a.py"]))


class PreCommit(Base):
    config = {"protectedPaths": ["drafts/"]}

    def test_secret_in_staged_file_refused(self):
        self.p.write("src/settings.py", f'GITHUB = "{FAKE_TOKEN}"\n')
        r = self.p.commit("leak", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("shaped like a key", r.stderr)

    def test_word_ending_in_key_prefix_passes(self):
        p = self.p
        p.write("docs/fuentes.md", "- https://ppc.land/x-drops-link-penalty-musk-tells-zuckerberg-on-platform/\n")
        p.commit("url")
        p.write("infra/ids.txt", "disk-" + "0123456789abcdef01234567 task-" + "3f9a2b1c4d5e6f7a8b9c0d1e\n")
        p.commit("ids")
        p.write("src/llm.py", "KEY=" + "sk-" + "ant-" + "A1b2C3d4" * 3 + "\n")
        r = p.commit("leak", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("shaped like a key", r.stderr)
        self.assertIn("  sk-ant-A", r.stderr)

    def test_key_glued_to_letter_or_digit_refused(self):
        # D37/P2: prefixes that identify a key by themselves match even with a letter or digit before them.
        ant = "sk-" + "ant-" + "A1b2C3d4" * 3
        cases = {
            "escaped newline": "x=\\n" + ant,
            "percent-encoded": "a%3D" + ant,
            "digit before AKIA": "1" + "AKIA" + "ABCDEFGH12345678",
            "letter before ghp": "tok" + FAKE_TOKEN,
            "escaped newline, openrouter": "x=\\n" + "sk-" + "or-v1-" + "0123456789abcdef" * 2,
            "percent-encoded, openrouter": "a%3D" + "sk-" + "or-v1-" + "0123456789abcdef" * 2,
            "escaped newline, stripe": "x=\\n" + "sk_" + "live_" + "ABCDEFGHIJ" * 3,
            "digit before sk-": "1" + "sk-" + "abc_def_ghi_jkl_mno_pqr_stu",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.p.write("src/k.txt", text + "\n")
                r = self.p.commit("leak", ok=False)
                self.assertNotEqual(r.returncode, 0, label)
                self.assertIn("shaped like a key", r.stderr, label)
                self.p.run("git", "reset", "-q")

    def test_path_to_error_code_dict_passes_but_real_secret_in_test_refused(self):
        p = self.p
        # D37/P3: an absolute path as key and an error code as value is not an assignment.
        p.write("tests/test_x.py", 'EXPECTED = {"/srv/app/secrets/token": "E123", "/etc/api_key": "ERR-42"}\n')
        self.assertEqual(p.commit("dict", ok=False).returncode, 0)
        # A weak real password under a vault-like path is not an error code (lowercase value): it stops.
        p.write("tests/test_v.py", 'V = {"/vault/db/pass' + 'word": "pass1234"}\n')
        r = p.commit("vault", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)
        p.run("git", "reset", "-q"); (p.work / "tests/test_v.py").unlink()
        # A real secret in a test still stops, also next to such a pair: only the path -> code pair is exempt.
        p.write("tests/test_y.py", 'D = {"/srv/token": "E123", "pass' + 'word": "hunter2-real"}\n')
        r = p.commit("real", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)
        p.write("tests/test_z.py", "pass" + 'word = "hunter2-real"\n')
        r = p.commit("real2", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)

    def test_literal_assignment_refused_env_reference_allowed(self):
        p = self.p
        p.write("src/db.py", "db_pass" + 'word = "hunter2-real"\n')
        r = p.commit("literal", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)
        p.write("src/db.py", "db_" + 'password = os.environ["DB_PASSWORD"]\n')
        p.write("config/app.yml", "api_" + "key: ${API_KEY}\n")
        self.assertEqual(p.commit("from env", ok=False).returncode, 0)

    def test_env_file_refused_example_allowed(self):
        p = self.p
        p.write(".env.example", "API_" + "KEY=your-key-here\n")
        self.assertEqual(p.commit("example", ok=False).returncode, 0)
        p.write(".env", "API_" + "KEY=" + "x" * 20 + "\n")
        r = p.commit("real env", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(".env", r.stderr)

    def test_private_local_file_refused_by_name(self):
        p = self.p
        p.write("sub/.claude/gw.local.json", '{"privateNames": []}\n')
        r = p.commit("local list", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("credentials or private data (.claude/gw.local.json)", r.stderr)
        self.assertIn("sub/.claude/gw.local.json", r.stderr)

    def test_protected_paths_only_under_claude_code(self):
        p = self.p
        p.write("drafts/idea.md", "draft\n")
        r = p.commit("agent commit", env={"CLAUDECODE": "1"}, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("git restore --staged", r.stderr)
        self.assertEqual(p.commit("person commit", ok=False).returncode, 0)

    def test_actions_permissions_and_short_values_are_not_secrets(self):
        p = self.p
        p.write(".github/workflows/ci.yml", "permissions:\n  id-token: write\n  contents: read\n"
                "jobs:\n  x:\n    with:\n      token: false\n      github-token: none\n      api_key: abc123\n")
        r = p.commit("workflow", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        p.write("config/app.yml", "api_" + "key: abcdefgh12345\n")
        r = p.commit("real", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)

    def test_dotted_and_provider_glued_key_names_refused(self):
        """api.key (dot), openaikey, OPENAI_KEY: names the first rule missed (private-project-1 P3)."""
        p = self.p
        cases = [
            ("src/a.py", 'api.' + 'key = "abcd1234efgh"'),
            ("src/b.py", 'openai.api.' + 'key = "abcd1234efgh"'),
            ("src/c.py", 'openai' + 'key = "abcd1234efgh"'),
            ("src/d.py", 'OPENAI' + '_KEY = "abcd1234efgh"'),
            ("src/e.js", "anthropic" + "-key: 'abcd1234efgh'"),
            ("app/app.properties", "openai.api." + "key=abcd1234efgh"),
            ("config/app.yml", "gemini" + "_key: abcd1234efgh"),
        ]
        for path, line in cases:
            with self.subTest(line=line):
                p.write(path, line + "\n")
                r = p.commit("leak", ok=False)
                self.assertNotEqual(r.returncode, 0, line)
                self.assertIn("these lines assign a literal secret", r.stderr)
                self.assertIn("  " + line, r.stderr)
                p.git("reset", "-q")
                (p.work / path).unlink()

    def test_quoted_label_in_markdown_is_not_a_secret_but_a_token_is(self):
        """P5 (retro 0.4.2): a quoted key with prose as value in a .md is an example; a token-shaped value still stops."""
        p = self.p
        p.write("docs/i18n.md", '| `"openai' + 'Key": "Clave de OpenAI"` | label |\napi_' + "key: 'Your API key here'\n")
        r = p.commit("label", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        for path, line in [("docs/a.md", 'openai' + 'Key = "abcd1234efgh"'),
                           ("docs/b.md", 'db_pass' + 'word: \'hunter2-real\'')]:
            with self.subTest(line=line):
                p.write(path, line + "\n")
                r = p.commit("leak", ok=False)
                self.assertNotEqual(r.returncode, 0, line)
                self.assertIn("these lines assign a literal secret", r.stderr)
                self.assertIn("  " + line, r.stderr)
                p.git("reset", "-q")
                (p.work / path).unlink()
        # Not prose: Bearer token, token plus a comment, passphrase; and the label rule holds for other Markdown names.
        for path, line in [("docs/c.md", 'access_tok' + 'en: "Bearer eyJhbGciOiJIUzI1NiJ9.abc"'),
                           ("docs/d.md", 'api_' + 'key: "zzAbCdEf1234XyZ (rotate)"'),
                           ("docs/e.md", 'pass' + 'word: "correct horse battery staple"'),
                           ("docs/f.md", 'db_pass' + 'word: "Clave de OpenAI", api_' + 'key: "abcd1234efgh"')]:
            with self.subTest(line=line):
                p.write(path, line + "\n")
                r = p.commit("leak", ok=False)
                self.assertNotEqual(r.returncode, 0, line)
                self.assertIn("these lines assign a literal secret", r.stderr)
                self.assertIn("  " + (line if len(line) <= 40 else line[:40] + "…"), r.stderr)
                p.git("reset", "-q")
                (p.work / path).unlink()
        for path in ("docs/G.MD", "docs/h.markdown", "docs/i.mdx"):
            with self.subTest(path=path):
                p.write(path, '"openai' + 'Key": "Clave de OpenAI"\n')
                self.assertEqual(p.commit("label", ok=False).returncode, 0, path)
        # The same prose value outside Markdown is still refused.
        p.write("src/l.py", 'openai' + 'Key = "Clave de OpenAI"\n')
        r = p.commit("py", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("literal secret", r.stderr)

    def test_one_word_capitalised_secret_in_markdown_stops_but_prose_lines_around_it_pass(self):
        """E38: a one-word capitalised quoted value is a password, not prose; each line is judged on its own."""
        p = self.p
        for line in ('db_pass' + 'word: "Hunter"', "api_" + "key = 'Swordfish'", 'pass' + 'word: "Hunter two"'):
            with self.subTest(line=line):
                p.write("docs/m.md", '"openai' + 'Key": "Clave de OpenAI"\n' + line + '\n"api_' + 'key": "Your API key here"\n')
                r = p.commit("leak", ok=False)
                if line.endswith('two"'):  # two words with a digit-free capital start is prose: it passes
                    self.assertEqual(r.returncode, 0, r.stderr)
                    continue
                self.assertNotEqual(r.returncode, 0, line)
                self.assertIn("these lines assign a literal secret", r.stderr)
                self.assertIn("  " + line, r.stderr)
                self.assertNotIn("Clave de OpenAI", r.stderr)
                self.assertNotIn("Your API key", r.stderr)
                p.git("reset", "-q")
                (p.work / "docs" / "m.md").unlink()

    def test_everyday_key_names_are_not_secrets(self):
        """A bare *key suffix must stay unmatched: primary_key, sort_key, monkey and friends are ordinary code."""
        p = self.p
        p.write("src/models.py", "\n".join([
            "primary_key = True",
            'foreign_key = "user_id_fk"',
            'sort_key = "created_at_desc"',
            'monkey = "banana-split"',
            'keyboard = "qwerty-layout"',
            'cache_key = "user:{id}"',
            'public_key = "ssh-rsa-example"',
            'x = {"key": "some-long-value"}',
            "- key: ${{ runner.os }}-pip",
            'api.key = os.environ["API_KEY"]',
            'openai' + '_key = "${OPENAI_API_KEY}"',
        ]) + "\n")
        p.write("config/lists.yml", "items:\n  - key: some-long-value\n  - primary_key: true\n  sort_key: created_at\n")
        r = p.commit("harmless", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_this_test_file_passes_the_scan(self):
        shutil.copy2(Path(__file__), self.p.work / "test_hooks.py")
        r = self.p.commit("tests", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_commit_inside_a_linked_worktree_finds_its_root(self):
        """Git exports GIT_DIR (and GIT_INDEX_FILE) to the hook there: the root must still come from the hook's path,
        or the CLAUDECODE=1 check cannot find .claude/gw/scripts and every commit fails."""
        p = self.p
        linked = self.tmp / "linked"
        p.git("worktree", "add", "-q", "-b", "side", str(linked))
        env = {"CLAUDECODE": "1"}
        (linked / "src").mkdir()
        (linked / "src" / "side.py").write_text("s = 1\n")
        p.git("add", "-A", cwd=linked)
        r = p.git("commit", "-q", "-m", "on side", cwd=linked, env=env, ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("cannot read protectedPaths", r.stdout + r.stderr)
        # The checks still run against the linked worktree's own index.
        (linked / "drafts").mkdir()
        (linked / "drafts" / "wip.md").write_text("wip\n")
        (linked / "src" / "leak.py").write_text(f'GITHUB = "{FAKE_TOKEN}"\n')
        p.git("add", "-A", cwd=linked)
        r = p.git("commit", "-q", "-m", "leak", cwd=linked, env=env, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("shaped like a key", r.stderr)
        p.git("reset", "-q", "src/leak.py", cwd=linked)
        r = p.git("commit", "-q", "-m", "draft", cwd=linked, env=env, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("under protectedPaths", r.stderr)

    def test_old_rango_option_warns_with_the_new_name(self):
        p = self.p
        hook = str(p.work / ".githooks" / "pre-commit")
        p.write("src/ok.py", "ok = 1\n"); p.commit("clean")
        code, out = p.run("bash", hook, "--rango", f"{p.base}..HEAD")
        self.assertEqual(code, 0, out)
        self.assertIn("pre-commit: warning: --rango is deprecated and will stop working in 1.0; use --range", out)

    def test_range_mode_for_ci(self):
        p = self.p
        hook = str(p.work / ".githooks" / "pre-commit")
        p.write("src/ok.py", "ok = 1\n"); p.commit("clean")
        self.assertEqual(p.run("bash", hook, "--range", f"{p.base}..HEAD")[0], 0)
        p.write("src/leak.py", f'T = "{FAKE_TOKEN}"\n')
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "leak")
        code, out = p.run("bash", hook, "--range", f"{p.base}..HEAD")
        self.assertNotEqual(code, 0, out)
        self.assertIn("rotate the credential", out)


class PreCommitConfigurable(Base):
    """E30: privateCheck.maxHits, keyFormats and secretNames in the pre-commit secret check (they only add)."""

    def private(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["privateCheck"] = keys
        self.p.write(".claude/gw.json", json.dumps(cfg))

    def test_extra_key_format_is_refused_and_the_builtin_ones_stay(self):
        p = self.p
        p.write("src/a.txt", "id = ZZ123456\n")
        self.assertEqual(p.commit("no extra format", ok=False).returncode, 0)
        self.private(keyFormats=["ZZ[0-9]{6}"])
        p.write("src/b.txt", "id = ZZ654321\n")
        r = p.commit("extra format", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("shaped like a key", r.stderr)
        p.run("git", "reset", "-q")
        p.write("src/b.txt", f"t = {FAKE_TOKEN}\n")
        r = p.commit("built-in format", ok=False)
        self.assertNotEqual(r.returncode, 0, "keyFormats adds to the built-in detectors, never replaces them")
        self.assertIn("shaped like a key", r.stderr)

    def test_a_python_only_key_format_is_refused_by_validate_naming_the_ere_form(self):
        self.private(keyFormats=[r"ZZ\d{6}"])  # grep -E reads \d as a literal d: the secret would never match
        r = subprocess.run(["python3", str(ROOT / "scripts" / "config.py"), "--root", str(self.p.work), "validate"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        out = r.stdout + r.stderr
        self.assertIn("$.privateCheck.keyFormats[0]", out)
        self.assertIn("[0-9] instead of", out)

    def test_a_key_format_grep_rejects_fails_closed_with_the_command(self):
        p = self.p
        self.private(keyFormats=["[[:foo:]]"])  # valid for Python, not for grep -E
        p.write("src/a.txt", "nothing secret\n")
        r = p.commit("bad regex", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("privateCheck.keyFormats", r.stderr)
        self.assertIn("rejects", r.stderr)
        self.assertIn("config.py", r.stderr)

    def test_an_unreadable_private_check_warns_and_keeps_the_built_in_detectors(self):
        p = self.p
        self.private(keyFormats=["(unclosed"])  # not a regex for Python either: config.py refuses the file
        p.write("src/a.txt", "nothing secret\n")
        r = p.commit("unreadable", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cannot read the privateCheck settings", r.stderr)
        self.assertEqual(r.stderr.count("cannot read the privateCheck settings"), 1, r.stderr)  # once, not per field
        self.assertIn("validate", r.stderr)
        p.run("git", "reset", "-q")
        p.write("src/b.txt", f"t = {FAKE_TOKEN}\n")
        r = p.commit("built-in format", ok=False)
        self.assertNotEqual(r.returncode, 0, "the built-in detectors run even when the config is unreadable")
        self.assertIn("shaped like a key", r.stderr)

    def test_extra_secret_name_counts_as_an_assignment_name(self):
        p = self.p
        p.write("src/a.py", 'HUNTER = "abcdefghijk"\n')
        self.assertEqual(p.commit("no extra name", ok=False).returncode, 0)
        self.private(secretNames=["hunter"])
        p.write("src/b.py", 'Hunter = "abcdefghijk"\n')
        r = p.commit("extra name", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("assign a literal secret", r.stderr)

    def test_max_hits_sets_how_many_findings_are_printed(self):
        p = self.p
        p.write("src/many.txt", "".join(f"k{i} = {FAKE_TOKEN}\n" for i in range(12)))
        r = p.commit("twelve tokens", ok=False)
        shown = [x for x in r.stderr.splitlines() if x.startswith("  ghp_")]
        self.assertEqual(len(shown), 10, r.stderr)  # the default maxHits
        p.run("git", "reset", "-q")
        self.private(maxHits=3)
        r = p.commit("twelve tokens", ok=False)
        shown = [x for x in r.stderr.splitlines() if x.startswith("  ghp_")]
        self.assertEqual(len(shown), 3, r.stderr)


class PreCommitInstalledCopy(Base):
    """D169: a staged scripts/ file that differs from its copy in .claude/gw/scripts/ is warned about, never refused."""
    WARNING = "these staged scripts/ files differ from their installed copy in .claude/gw/scripts/"

    def stage(self, copy, source, workflow=True):
        if workflow:  # the block runs only in the workflow repo itself (review of D169)
            self.p.write("scripts/apply.py", "")
            self.p.write("skills/.keep", "")
            self.p.write(".claude-plugin/plugin.json", '{"name": "galivelop-workflow"}')
        self.p.write(".claude/gw/scripts/demo.py", copy)
        self.p.write("scripts/demo.py", source)
        self.p.git("add", "-A")

    def commit(self):
        return self.p.git("commit", "-q", "-m", "demo", ok=False)

    def test_a_staged_script_that_differs_from_its_copy_warns_but_commits(self):
        self.stage("a = 1\n", "a = 2\n")
        r = self.commit()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.WARNING, r.stderr)
        self.assertIn("  scripts/demo.py", r.stderr)
        self.assertIn("python3 scripts/apply.py .", r.stderr)

    def test_a_script_staged_without_its_copy_warns_even_if_the_copy_on_disk_matches(self):
        # review of 0.9: the copy is compared as staged, not as it sits on disk
        self.stage("a = 1\n", "a = 1\n")
        self.p.git("commit", "-q", "-m", "base")
        self.p.write("scripts/demo.py", "a = 2\n")
        self.p.write(".claude/gw/scripts/demo.py", "a = 2\n")  # on disk equal, but not staged
        self.p.git("add", "scripts/demo.py")
        r = self.commit()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.WARNING, r.stderr)
        self.assertIn("  scripts/demo.py", r.stderr)

    def test_an_identical_copy_does_not_warn(self):
        self.stage("a = 1\n", "a = 1\n")
        r = self.commit()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.WARNING, r.stderr)

    def test_a_project_that_only_uses_the_workflow_is_not_warned(self):
        # its own scripts/ has no copy to refresh and no apply.py to refresh it with
        self.stage("a = 1\n", "a = 2\n", workflow=False)
        r = self.commit()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.WARNING, r.stderr)

    def test_the_key_installedCopyWarn_false_silences_it(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["installedCopyWarn"] = False
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.stage("a = 1\n", "a = 2\n")
        r = self.commit()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.WARNING, r.stderr)


class PreCommitAuthorDeny(Base):
    """E41: the pre-commit refuses an author or committer in authorDeny, read as git reads it (git var)."""
    config = {"authorDeny": ["Claude", "noreply@anthropic.com"]}
    CLAUDE = {"GIT_AUTHOR_NAME": "Claude", "GIT_AUTHOR_EMAIL": "noreply@anthropic.com"}

    def change(self, text="x\n"):
        self.p.write("docs/notes.md", text)

    def refused(self, r, role, pattern):
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"the commit's {role}", r.stderr)
        self.assertIn(f"matches '{pattern}' in authorDeny", r.stderr)
        self.assertIn("git config user.name", r.stderr)

    def test_own_identity_passes(self):
        self.change()
        self.assertEqual(self.p.commit("mine", ok=False).returncode, 0)

    def test_empty_list_checks_nothing(self):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, authorDeny=[])))
        self.change()
        self.assertEqual(self.p.commit("empty", env=self.CLAUDE, ok=False).returncode, 0)

    def test_author_env_vars_override_the_config(self):
        self.change()
        self.refused(self.p.commit("env", env={"GIT_AUTHOR_EMAIL": "noreply@anthropic.com"}, ok=False),
                     "author", "noreply@anthropic.com")

    def test_author_ok_but_committer_denied(self):
        self.change()
        r = self.p.commit("committer", env={"GIT_COMMITTER_NAME": "Claude"}, ok=False)
        self.refused(r, "committer", "Claude")
        self.assertIn("GIT_COMMITTER_NAME", r.stderr)

    def test_configured_user_with_other_case_refused_but_not_a_longer_word(self):
        self.p.git("config", "user.name", "CLAUDE")
        self.change()
        self.refused(self.p.commit("case", ok=False), "author", "Claude")
        self.p.git("config", "user.name", "Test")
        self.p.git("config", "user.email", "NoReply@Anthropic.COM")
        self.refused(self.p.commit("case", ok=False), "author", "noreply@anthropic.com")
        self.p.git("config", "user.name", "Claudette")
        self.p.git("config", "user.email", "claudette@example.com")
        self.assertEqual(self.p.commit("word", ok=False).returncode, 0)

    def test_missing_email_fails_closed_with_the_fix(self):
        empty = self.p.tmp / "empty-gitconfig"
        empty.write_text("[user]\n\tuseConfigOnly = true\n")
        self.p.git("config", "--unset", "user.email", ok=False)
        env = {"GIT_CONFIG_GLOBAL": str(empty), "EMAIL": ""}
        code, out = self.p.run("bash", ".githooks/pre-commit", env=env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("cannot read the commit's author", out)
        self.assertIn("git config user.email", out)

    def test_amend_keeps_the_denied_author_until_reset(self):
        self.change()
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", "by agent", env=self.CLAUDE)
        self.change("y\n")
        self.p.git("add", "-A")
        self.refused(self.p.git("commit", "-q", "--amend", "-m", "fix", ok=False), "author", "Claude")
        self.assertEqual(self.p.git("commit", "-q", "--amend", "--reset-author", "-m", "fix", ok=False).returncode, 0)

    def test_concluding_a_merge_checks_the_author(self):
        p = self.p
        p.git("checkout", "-q", "-b", "side")
        self.change("side\n")
        p.commit("side")
        p.git("checkout", "-q", "main")
        self.change("main\n")
        p.commit("main")
        self.assertNotEqual(p.git("merge", "-q", "side", ok=False).returncode, 0)  # conflict
        self.change("both\n")
        p.git("add", "-A")
        self.refused(p.git("commit", "-q", "--no-edit", env=self.CLAUDE, ok=False), "author", "Claude")
        self.assertEqual(p.git("commit", "-q", "--no-edit", ok=False).returncode, 0)

    def test_clean_merge_by_denied_committer_refused_by_the_pre_push(self):
        # Review of E41: a clean merge skips the pre-commit; the pre-push checks every commit it carries.
        p = self.p
        p.git("checkout", "-q", "-b", "side")
        p.write("docs/side.md", "side\n")
        p.commit("side")
        p.git("checkout", "-q", "-b", "feature", "main")
        self.change()
        p.commit("feature")
        p.git("merge", "-q", "--no-edit", "side", env={"GIT_COMMITTER_NAME": "Claude"})
        code, out = p.push("origin", "feature")
        self.assertNotEqual(code, 0, out)
        self.assertIn(f"{p.sha()[:7]}: committer Claude <test@example.com> matches 'Claude'", out)
        self.assertIn("the push carries commits by an identity in authorDeny", out)
        self.assertIn("--reset-author", out)

    def test_published_commit_by_denied_author_does_not_block_the_push(self):
        p = self.p
        p.git("checkout", "-q", "-b", "feature")
        self.change()
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "old", env=self.CLAUDE)
        p.git("push", "-q", "--no-verify", "origin", "feature")
        self.change("mine\n")
        p.commit("mine")
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)

    def test_empty_list_lets_the_push_and_the_range_through(self):
        p = self.p
        p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, authorDeny=[])))
        p.commit("no deny")
        p.git("push", "-q", "--no-verify", "origin", "main")
        base = p.sha()
        p.git("checkout", "-q", "-b", "feature")
        self.change()
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "agent", env=self.CLAUDE)
        code, out = p.push("origin", "feature")
        self.assertEqual(code, 0, out)
        code, out = p.run("bash", ".githooks/pre-commit", "--range", f"{base}..HEAD")
        self.assertEqual(code, 0, out)

    def test_range_in_ci_refuses_a_denied_author_with_the_base_list(self):
        p = self.p
        p.git("checkout", "-q", "-b", "feature")
        p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, authorDeny=[])))  # the PR cannot empty it for itself
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "agent", env=self.CLAUDE)
        code, out = p.run("bash", ".githooks/pre-commit", "--range", f"{p.base}..HEAD")
        self.assertNotEqual(code, 0, out)
        self.assertIn("author Claude <noreply@anthropic.com> matches 'Claude'", out)

    def test_unreadable_config_with_head_denying_author_is_refused(self):
        self.p.write(".claude/gw.json", "{not json")
        self.change()
        r = self.p.commit("broken", env=self.CLAUDE, ok=False)
        self.refused(r, "author", "Claude")
        self.assertIn("authorDeny from HEAD", r.stderr)

    def test_unreadable_config_with_head_denying_committer_is_refused(self):
        self.p.write(".claude/gw.json", "{not json")
        self.change()
        r = self.p.commit("broken", env={"GIT_COMMITTER_NAME": "Claude", "GIT_COMMITTER_EMAIL": "x@example.com"}, ok=False)
        self.refused(r, "committer", "Claude")
        self.assertIn("authorDeny from HEAD", r.stderr)

    def test_unreadable_config_with_head_allowing_passes_silently(self):
        self.p.write(".claude/gw.json", "{not json")
        self.change()
        r = self.p.commit("broken", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("WARNING: cannot read authorDeny", r.stderr)

    def test_unreadable_config_without_head_warns_and_goes_on(self):
        p = self.p
        p.git("update-ref", "-d", "HEAD")
        p.git("rm", "-q", "--cached", "-r", ".", ok=False)
        p.write(".claude/gw.json", "{not json")
        self.change()
        p.git("add", "docs/notes.md")
        r = p.git("commit", "-q", "-m", "first", env=self.CLAUDE, ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cannot read authorDeny", r.stderr)

    def test_unreadable_config_absent_at_head_warns_and_goes_on(self):
        p = self.p
        p.git("rm", "-q", "--cached", ".claude/gw.json")
        p.git("commit", "-q", "--no-verify", "-m", "WIP: drop the config")
        p.write(".claude/gw.json", "{not json")
        self.change()
        r = p.commit("broken", env=self.CLAUDE, ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cannot read authorDeny", r.stderr)

    def test_unreadable_config_also_at_head_warns_and_goes_on(self):
        p = self.p
        p.write(".claude/gw.json", "{not json")
        p.git("add", ".claude/gw.json")
        p.git("commit", "-q", "--no-verify", "-m", "WIP: break the config")
        self.change()
        r = p.commit("broken", env=self.CLAUDE, ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cannot read authorDeny", r.stderr)


class PreCommitDone(Base):
    """INS P6: a task closed in the plan is in the log's "Done" before the commit exists."""
    config = {"logRows": True, "plan": ["docs/plan.md"]}
    LOG = "# Log\n\n## Done\n\n1. nothing yet\n"

    def setUp(self):
        super().setUp()
        self.p.write("docs/log.md", self.LOG)
        self.p.write("docs/plan.md", "- [ ] **INS-3** the thing\n")
        self.p.commit("plan and log")

    def test_closing_a_task_without_done_entry_refused(self):
        p = self.p
        p.write("docs/plan.md", "- [x] **INS-3** the thing\n")
        r = p.commit("close INS-3", ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("INS-3 is closed in the plan", r.stderr)
        self.assertIn("git add docs/log.md", r.stderr)
        p.write("docs/log.md", self.LOG.replace("1. nothing yet", "1. ~~INS-3~~ the thing"))
        self.assertEqual(p.commit("close INS-3", ok=False).returncode, 0)

    def test_commit_that_does_not_stage_the_plan_passes(self):
        p = self.p
        p.write("docs/plan.md", "- [x] **INS-3** the thing\n")
        p.write("src/a.py", "a = 1\n")
        p.git("add", "src/a.py")
        r = p.git("commit", "-q", "-m", "code only", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_merge_bringing_a_closure_passes(self):
        p = self.p
        p.git("checkout", "-q", "-b", "other")
        p.write("docs/plan.md", "- [x] **INS-3** the thing\n")
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "close INS-3 elsewhere")
        p.git("checkout", "-q", "main")
        p.write("src/a.py", "a = 1\n"); p.commit("diverge")
        p.git("merge", "-q", "--no-ff", "--no-commit", "other")
        r = p.git("commit", "-q", "--no-edit", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_commit_with_an_invalid_config_passes_with_a_warning(self):
        p = self.p
        p.write(".claude/gw.json", "{not json")
        r = p.commit("broken config", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING: skipping the \"Done\" check", r.stderr)
        self.assertIn("invalid JSON", r.stderr)

    def test_missing_handoff_script_fails_closed(self):
        p = self.p
        (p.work / ".claude" / "gw" / "scripts" / "handoff.py").unlink()
        p.write("src/a.py", "a = 1\n")
        r = p.commit("code", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("handoff.py is missing", r.stderr)

    def test_missing_config_py_fails_closed(self):
        p = self.p
        (p.work / ".claude" / "gw" / "scripts" / "config.py").unlink()
        p.write("src/a.py", "a = 1\n")
        r = p.commit("code", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("config.py is missing; reinstall the workflow scripts: /gw-update", r.stderr)


    def test_conflicted_merge_keeping_two_tasks_under_one_id_refused(self):
        p = self.p
        p.git("checkout", "-q", "-b", "other")
        p.write("docs/plan.md", "- [ ] **INS-3** the thing\n- [ ] **INS-4** the export\n")
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "other opens INS-4")
        p.git("checkout", "-q", "main")
        p.write("docs/plan.md", "- [ ] **INS-3** the thing\n- [ ] **INS-4** the form\n")
        p.git("add", "-A"); p.git("commit", "-q", "--no-verify", "-m", "main opens INS-4")
        self.assertNotEqual(p.git("merge", "-q", "other", ok=False).returncode, 0)  # conflicted: pre-commit runs
        p.write("docs/plan.md", "- [ ] **INS-3** the thing\n- [ ] **INS-4** the form\n- [ ] **INS-4** the export\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "--no-edit", ok=False)
        self.assertNotEqual(r.returncode, 0, r.stderr)
        self.assertIn("the merge keeps two different tasks with the id INS-4", r.stderr)
        self.assertIn("give this branch's a free id (INS-5)", r.stderr)
        p.write("docs/plan.md", "- [ ] **INS-3** the thing\n- [ ] **INS-5** the form\n- [ ] **INS-4** the export\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "--no-edit", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)


class PreCommitLedger(Base):
    """B36: the pre-commit hook (metrics.py stage-ledger) adds the changed token ledger to the work commit being made."""
    LEDGER = "docs/metrics/ledger.jsonl"
    ROW = '{"input":1}\n'

    def work_change(self, text="a = 1\n"):
        self.p.write("src/a.py", text)
        self.p.git("add", "src/a.py")

    def commit(self, *args, ok=True):
        r = self.p.git("commit", "-q", "-m", "work", *args, ok=False)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def in_head(self, rel):
        return self.p.git("cat-file", "-e", f"HEAD:{rel}", ok=False).returncode == 0

    def clean(self, rel):
        return self.p.git("status", "--porcelain", "--", rel).stdout == ""

    def set_metrics(self, **metrics):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["metrics"] = metrics
        self.p.write(".claude/gw.json", json.dumps(cfg, indent=2))
        self.p.git("add", ".claude/gw.json")
        self.commit("--no-verify")

    def test_new_ledger_goes_with_the_work_commit(self):
        self.p.write(self.LEDGER, self.ROW)
        self.work_change()
        r = self.commit()
        self.assertIn(f"pre-commit: added the token ledger {self.LEDGER} to this commit", r.stderr)
        self.assertTrue(self.in_head(self.LEDGER))
        self.assertTrue(self.clean(self.LEDGER))

    def test_changed_ledger_goes_with_the_work_commit_and_unchanged_says_nothing(self):
        self.p.write(self.LEDGER, self.ROW)
        self.p.git("add", self.LEDGER)
        self.commit("--no-verify")
        self.work_change()
        r = self.commit()  # unchanged: nothing added, nothing said
        self.assertNotIn("token ledger", r.stderr)
        self.p.write(self.LEDGER, self.ROW * 2)
        self.work_change("a = 2\n")
        self.commit()
        self.assertEqual(self.p.git("show", f"HEAD:{self.LEDGER}").stdout, self.ROW * 2)
        self.assertTrue(self.clean(self.LEDGER))

    def test_ignored_ledger_is_left_out(self):
        self.p.write(".gitignore", "docs/metrics/\n")
        self.p.git("add", ".gitignore")
        self.p.write(self.LEDGER, self.ROW)
        self.work_change()
        r = self.commit()
        self.assertNotIn("token ledger", r.stderr)
        self.assertFalse(self.in_head(self.LEDGER))

    def test_configured_ledger_path(self):
        self.set_metrics(ledger="var/spend.jsonl")
        self.p.write("var/spend.jsonl", self.ROW)
        self.p.write(self.LEDGER, self.ROW)  # not the ledger here: an ordinary untracked file
        self.work_change()
        r = self.commit()
        self.assertIn("added the token ledger var/spend.jsonl", r.stderr)
        self.assertTrue(self.in_head("var/spend.jsonl"))
        self.assertFalse(self.in_head(self.LEDGER))

    def test_ledger_outside_the_repo_is_skipped(self):  # B36 review: git ls-files would exit 128 on every commit
        # Since E28 (B2) such a ledger fails validate: the hook warns with the fix and never stages it.
        for ledger in ("../outside/ledger.jsonl", str(self.tmp / "outside" / "abs.jsonl"),
                       str(self.p.work / "docs" / "abs.jsonl")):
            with self.subTest(ledger=ledger):
                self.set_metrics(ledger=ledger)
                target = Path(ledger) if ledger.startswith("/") else self.p.work / ledger
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(self.ROW)
                self.work_change(f"a = {len(ledger)}\n")
                r = self.commit()
                self.assertIn("token ledger is not added to this commit", r.stderr)
                self.assertIn("must be a repo-relative path", r.stderr)
                self.assertNotIn("added the token ledger", r.stderr)
                self.assertFalse(self.in_head("docs/abs.jsonl"))

    def test_record_false_or_commit_ledger_false_leave_it(self):
        for metrics in ({"record": False}, {"commitLedger": False}):
            with self.subTest(metrics=metrics):
                self.set_metrics(**metrics)
                self.p.write(self.LEDGER, self.ROW)
                self.work_change(f"a = {metrics}\n")
                r = self.commit()
                self.assertNotIn("token ledger", r.stderr)
                self.assertFalse(self.in_head(self.LEDGER))

    def test_merge_in_progress_leaves_it(self):
        p = self.p
        p.git("checkout", "-q", "-b", "other")
        p.write("src/b.py", "b = 1\n"); p.git("add", "-A"); self.commit("--no-verify")
        p.git("checkout", "-q", "main")
        self.work_change(); self.commit()
        p.git("merge", "-q", "--no-ff", "--no-commit", "other")
        p.write(self.LEDGER, self.ROW)
        r = p.git("commit", "-q", "--no-edit", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("the token ledger is not added: a merge is in progress", r.stderr)
        self.assertFalse(self.in_head(self.LEDGER))

    def test_commit_of_named_paths_leaves_it(self):
        self.p.write(self.LEDGER, self.ROW)
        for args in (["src/a.py"], ["--only", "src/a.py"]):
            with self.subTest(args=args):
                self.p.write("src/a.py", f"a = {args}\n")
                self.p.git("add", "src/a.py")
                r = self.commit(*args)
                self.assertIn("the commit names its paths", r.stderr)
                self.assertFalse(self.in_head(self.LEDGER))
                self.assertIn("?? docs/metrics/", self.p.git("status", "--porcelain").stdout)

    def test_commit_all_takes_a_new_ledger_too(self):
        self.p.write("docs/notes.md", "more notes\n")
        self.p.write(self.LEDGER, self.ROW)
        self.commit("-a")
        self.assertTrue(self.in_head(self.LEDGER))
        self.assertTrue(self.clean(self.LEDGER))

    def test_amend_only_with_a_staged_change(self):
        self.work_change(); self.commit()
        self.p.write(self.LEDGER, self.ROW)
        r = self.p.git("commit", "-q", "--amend", "-m", "reworded", ok=False)  # rewording only: not a work commit
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.in_head(self.LEDGER))
        self.work_change("a = 2\n")
        self.commit("--amend")
        self.assertTrue(self.in_head(self.LEDGER))

    def test_never_a_ledger_only_commit(self):
        self.p.write(self.LEDGER, self.ROW)
        head = self.p.sha()
        r = self.commit(ok=False)
        self.assertNotEqual(r.returncode, 0)  # nothing staged: git refuses, the hook does not make it a ledger commit
        self.assertEqual(self.p.sha(), head)

    def test_deleted_ledger_is_not_staged(self):
        self.p.write(self.LEDGER, self.ROW)
        self.p.git("add", self.LEDGER); self.commit("--no-verify")
        (self.p.work / self.LEDGER).unlink()
        self.work_change()
        r = self.commit()
        self.assertIn("a deletion is never staged for you", r.stderr)
        self.assertTrue(self.in_head(self.LEDGER))

    def test_e150_a_ledger_that_loses_lines_goes_with_the_commit(self):
        self.p.write(self.LEDGER, self.ROW * 3)
        self.p.git("add", self.LEDGER); self.commit("--no-verify")
        self.p.write(self.LEDGER, self.ROW)  # a rewrite that drops rows
        self.work_change()
        r = self.commit()
        self.assertEqual(self.p.git("show", f"HEAD:{self.LEDGER}").stdout, self.ROW)
        self.assertTrue(self.clean(self.LEDGER))

    def test_e150_a_staged_ledger_that_loses_lines_alone_commits(self):
        self.p.write(self.LEDGER, self.ROW * 3)
        self.p.git("add", self.LEDGER); self.commit("--no-verify")
        self.p.write(self.LEDGER, self.ROW)
        self.p.git("add", self.LEDGER)
        r = self.commit()
        self.assertEqual(self.p.git("show", f"HEAD:{self.LEDGER}").stdout, self.ROW)

    def test_e150_commit_a_with_a_ledger_that_loses_lines(self):
        self.p.write(self.LEDGER, self.ROW * 3)
        self.p.write("src/a.py", "a = 1\n")
        self.p.git("add", ".", "-f"); self.commit("--no-verify")
        self.p.write(self.LEDGER, self.ROW)
        self.p.write("src/a.py", "a = 2\n")
        self.commit("-a")
        self.assertEqual(self.p.git("show", f"HEAD:{self.LEDGER}").stdout, self.ROW)

    def test_without_python3_it_fails_closed(self):
        bindir = self.tmp / "bin-no-python"
        bindir.mkdir()
        for d in os.environ["PATH"].split(os.pathsep):
            if not os.path.isdir(d):
                continue
            for name in os.listdir(d):
                if not name.startswith("python") and not os.path.lexists(bindir / name):
                    os.symlink(os.path.join(d, name), bindir / name)
        self.work_change()
        r = self.p.git("commit", "-q", "-m", "work", ok=False, env={"PATH": str(bindir)})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pre-commit: python3 is not on PATH and the workflow's hooks need it", r.stderr)

    def test_missing_metrics_script_fails_closed(self):
        (self.p.work / ".claude" / "gw" / "scripts" / "metrics.py").unlink()
        self.work_change()
        r = self.commit(ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("metrics.py is missing; reinstall the workflow scripts: /gw-update", r.stderr)

    def test_unreadable_config_warns_and_skips(self):
        self.p.write(".claude/gw.json", "{not json")
        self.p.write(self.LEDGER, self.ROW)
        self.p.git("add", ".claude/gw.json")
        r = self.commit()
        self.assertIn("WARNING: cannot read metrics from .claude/gw.json", r.stderr)
        self.assertFalse(self.in_head(self.LEDGER))


class CommitMsg(Base):
    """templates/githooks/commit-msg: handoff.py check on the staged log, at commit time."""
    config = {"logRows": True}
    hooks = ("pre-push", "pre-commit", "commit-msg")

    def log_text(self, updated=None):
        today = updated or time.strftime("%Y-%m-%d")
        return (f"# Log\n\n## Current state\n\n| **Updated** | {today} |\n| **Phase · `main`** | working |\n")

    def test_passes_when_the_log_is_not_staged(self):
        self.p.write("docs/notes.md", "other\n")
        self.assertEqual(self.p.commit("notes", ok=False).returncode, 0)

    def test_stale_updated_date_refused_naming_the_fix(self):
        self.p.write("docs/log.md", self.log_text("2000-01-01"))
        r = self.p.commit("log", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Updated", r.stderr)
        self.assertIn("commit-msg:", r.stderr)
        self.assertIn("git add docs/log.md", r.stderr)
        # the commit does not exist yet: --amend would rewrite the previous one
        self.assertIn("handoff: fix: edit docs/log.md, stage it (git add docs/log.md) and repeat the same commit: git commit -m \"...\"",
                      r.stderr)
        self.assertNotIn("--amend", r.stderr)

    def test_size_and_done_warnings_are_shown_but_do_not_stop_the_commit(self):
        text = self.log_text().replace("| **Updated**", "| **Notes** | " + "n" * 801 + " |\n| **Updated**")
        text += "\n## Done (last 5)\n\n" + "".join(f"{i}. 2026-10-2{i} — x\n" for i in range(1, 7))
        self.p.write("docs/log.md", text)
        r = self.p.commit("log", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING: handoff: a cell of the state table (\"Notes\") has 801 characters (limit 800)", r.stderr)
        self.assertIn("WARNING: handoff: the Done section has 6 items (limit 5)", r.stderr)

    def test_valid_log_passes(self):
        self.p.write("docs/log.md", self.log_text())
        self.assertEqual(self.p.commit("log", ok=False).returncode, 0)

    def test_a_log_configured_with_a_dot_slash_prefix_is_still_checked(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = "./docs/log.md"
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json")
        p.write("docs/log.md", self.log_text("2000-01-01"))
        r = p.commit("log", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Updated", r.stderr)
        self.assertIn("git add docs/log.md", r.stderr)

    def test_a_log_configured_with_a_double_slash_is_still_checked(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = "docs//log.md"
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json")
        p.write("docs/log.md", self.log_text("2000-01-01"))
        r = p.commit("log", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Updated", r.stderr)

    def set_log(self, rel):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = rel
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json")

    def test_a_log_with_non_ascii_characters_in_its_path_is_still_checked(self):
        # git quotes such paths in `diff --name-only` ("docs/bit\303\241cora.md") unless core.quotepath is off
        p = self.p
        self.set_log("docs/bitácora.md")
        p.write("docs/bitácora.md", self.log_text("2000-01-01"))
        r = p.commit("log", ok=False)
        self.assertNotEqual(r.returncode, 0, "the hook skipped a log whose path has an accent")
        self.assertIn("Updated", r.stderr)
        self.assertIn("git add docs/bitácora.md", r.stderr)

    def test_a_valid_log_with_non_ascii_characters_in_its_path_passes(self):
        p = self.p
        self.set_log("docs/bitácora.md")
        p.write("docs/bitácora.md", self.log_text())
        self.assertEqual(p.commit("log", ok=False).returncode, 0)

    def test_a_python_that_cannot_normalise_names_the_log_path_in_the_message(self):
        p = self.p
        self.set_log("./docs/log.md")
        fake = self.tmp / "fakebin"
        fake.mkdir()
        (fake / "python3").write_text(f'#!/bin/sh\ncase "$*" in *posixpath*) exit 1;; esac\nexec {sys.executable} "$@"\n')
        os.chmod(fake / "python3", 0o755)
        p.write("docs/log.md", self.log_text())
        r = p.commit("log", env={"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot normalise the log path './docs/log.md'", r.stderr)
        self.assertIn("python3 --version", r.stderr)

    def test_checks_the_staged_version_not_the_working_tree(self):
        p = self.p
        p.write("docs/log.md", self.log_text("2000-01-01"))
        p.git("add", "docs/log.md")
        p.write("docs/log.md", self.log_text())  # fixed in the working tree only
        r = p.git("commit", "-q", "-m", "log", ok=False)
        self.assertNotEqual(r.returncode, 0)

    def test_deleting_the_log_is_not_checked(self):
        p = self.p
        p.write("docs/log.md", self.log_text())
        p.commit("log")
        os.remove(p.work / "docs" / "log.md")
        self.assertEqual(p.commit("drop", ok=False).returncode, 0)

    def test_skipped_while_finishing_a_merge(self):
        p = self.p
        (p.work / ".git" / "MERGE_HEAD").write_text(p.sha() + "\n")
        p.write("docs/log.md", self.log_text("2000-01-01"))
        self.assertEqual(p.commit("merge", ok=False).returncode, 0)

    def test_skipped_during_a_rebase(self):
        p = self.p
        (p.work / ".git" / "rebase-merge").mkdir()
        p.write("docs/log.md", self.log_text("2000-01-01"))
        self.assertEqual(p.commit("pick", ok=False).returncode, 0)

    def test_config_without_a_log_key_uses_the_english_default(self):  # A2/A8: `log` is optional, default docs/handoff.md
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        del cfg["log"]
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("docs/log.md", self.log_text("2000-01-01"))  # no longer the log: not checked
        self.assertEqual(p.commit("no log key, other file", ok=False).returncode, 0)
        p.write("docs/handoff.md", self.log_text("2000-01-01"))  # the default one: checked, stale date refused
        r = p.commit("no log key, default log", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Updated", r.stderr)

    def test_config_with_an_invalid_log_key_fails_closed(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = 5
        p.write(".claude/gw.json", json.dumps(cfg))
        p.write("docs/log.md", self.log_text("2000-01-01"))
        r = p.commit("bad log key", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gw.json", r.stderr)

    def test_fails_closed_without_config_py(self):
        p = self.p
        os.remove(p.work / ".claude" / "gw" / "scripts" / "config.py")
        p.write("docs/notes.md", "x\n")
        r = p.commit("no config.py", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("/gw-update", r.stderr)

    def test_fails_closed_without_handoff_py_when_the_log_is_staged(self):
        p = self.p
        os.remove(p.work / ".claude" / "gw" / "scripts" / "handoff.py")
        p.write("docs/log.md", self.log_text())
        r = p.commit("no bitacora", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("/gw-update", r.stderr)


class PreCommitOwnRow(Base):
    """templates/githooks/pre-commit with logRows: handoff.py own-row --staged, before the commit exists."""
    config = {"logRows": True}
    hooks = ("pre-push", "pre-commit", "commit-msg")

    def log_text(self, a="doing A", b="doing B"):
        today = time.strftime("%Y-%m-%d")
        return (f"# Log\n\n## Current state\n\n| **Updated** | {today} |\n"
                f"| **Task in progress · `feat-a`** | {a} |\n| **Task in progress · `feat-b`** | {b} |\n")

    def test_another_branchs_row_is_refused_at_commit_time_and_the_own_one_passes(self):
        p = self.p
        p.git("checkout", "-q", "-b", "feat-a")
        p.write("docs/log.md", self.log_text())
        self.assertEqual(p.commit("rows", ok=False).returncode, 0)
        before = p.sha()
        p.write("docs/log.md", self.log_text(b="A rewrote B"))
        r = p.commit("foreign row", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Task in progress · feat-b", r.stderr)
        self.assertIn("GW_SHARED_LOG=1 git commit", r.stderr)
        self.assertIn("GW_SHARED_LOG=1 git push", r.stderr)
        self.assertEqual(p.sha(), before)
        p.write("docs/log.md", self.log_text(a="A moved on"))
        self.assertEqual(p.commit("own row", ok=False).returncode, 0)
        p.write("docs/log.md", self.log_text(b="B on purpose"))  # the advice: the variable lets the commit through
        self.assertEqual(p.commit("shared on purpose", ok=False, env={"GW_SHARED_LOG": "1"}).returncode, 0)


class CommitMsgUnreadableConfig(Base):
    """commit-msg and pre-commit: a WIP commit is never blocked by a missing or non-JSON gw.json; elsewhere they fail closed."""
    config = {"agentSignatures": False}
    hooks = ("pre-push", "pre-commit", "commit-msg")
    SIGNATURE = "Claude-Session: " + SESSION_URL + "x"

    def break_config(self, how):
        cfg = self.p.work / ".claude" / "gw.json"
        if how == "missing":
            cfg.unlink()
        elif how == "invalid-value":  # JSON, but not the schema
            cfg.write_text(json.dumps({"commitFormat": 3}))
        elif how == "newer-schema":
            cfg.write_text(json.dumps({"schemaVersion": 99}))
        elif how == "no-schema":  # the installed scripts are broken: config.py cannot validate anything
            (self.p.work / ".claude" / "gw" / "schema" / "gw.schema.json").unlink()
        else:
            cfg.write_text('{"commitFormat": "conventional",}')

    def attempt(self, how, message, env=None):
        self.setUp()
        self.break_config(how)
        self.p.write("docs/notes.md", f"{how}\n")
        before = self.p.sha()
        self.p.git("add", "-A")
        r = self.p.git("commit", "-q", *message, env=env, ok=False)
        return r, before

    def test_wip_passes_with_a_warning_when_gw_json_is_unreadable(self):
        for env in (None, {"CLAUDECODE": "1"}):
            for how in ("garbage", "missing"):
                with self.subTest(how=how, claudecode=bool(env)):
                    r, before = self.attempt(how, ["-m", "WIP: relevo de emergencia"], env)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("cannot read .claude/gw.json, so this WIP commit was not checked", r.stderr)
                    if env:
                        self.assertIn("pre-commit: WARNING: cannot read protectedPaths", r.stderr)
                    self.assertNotEqual(self.p.sha(), before)

    def test_the_reason_of_the_failure_is_shown(self):
        r, _ = self.attempt("garbage", ["-m", "WIP: x"])
        self.assertIn("invalid JSON", r.stderr)
        r, _ = self.attempt("missing", ["-m", "WIP: x"])
        self.assertIn("not found", r.stderr)

    def test_a_non_wip_commit_fails_closed_with_the_reason_when_gw_json_is_unreadable(self):
        for env in (None, {"CLAUDECODE": "1"}):
            for how, reason in (("garbage", "invalid JSON"), ("missing", "not found"), ("invalid-value", "is invalid:")):
                with self.subTest(how=how, claudecode=bool(env)):
                    r, before = self.attempt(how, ["-m", "fix(D1): algo"], env)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("commit-msg: cannot read or validate .claude/gw.json", r.stderr)
                    self.assertIn(reason, r.stderr)
                    self.assertEqual(self.p.sha(), before)

    def test_a_wip_with_a_json_that_breaks_the_schema_still_fails_closed(self):
        r, before = self.attempt("invalid-value", ["-m", "WIP: x"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("is invalid:", r.stderr)
        self.assertIn("cannot read or validate .claude/gw.json", r.stderr)
        self.assertEqual(self.p.sha(), before)

    def test_a_wip_passes_only_for_a_missing_or_non_json_config(self):
        # code review of 0.5.0: any other validate failure used to let a WIP through
        for how, reason in (("newer-schema", "schemaVersion 99"), ("no-schema", "gw.schema.json not found")):
            with self.subTest(how=how):
                r, before = self.attempt(how, ["-m", "WIP: x"])
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(reason, r.stderr)
                self.assertIn("cannot read or validate .claude/gw.json", r.stderr)
                self.assertEqual(self.p.sha(), before)

    def test_a_wip_with_an_agent_signature_is_rejected_even_without_the_config(self):
        for env in (None, {"CLAUDECODE": "1"}):
            for how in ("garbage", "missing"):
                with self.subTest(how=how, claudecode=bool(env)):
                    r, before = self.attempt(how, ["-m", "WIP: x", "-m", self.SIGNATURE], env)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("agent signature", r.stderr)
                    self.assertEqual(self.p.sha(), before)

    def test_a_wip_with_a_staged_log_passes_without_the_log_check(self):
        self.setUp()
        self.break_config("garbage")
        self.p.write("docs/log.md", "# Log\n\n## Current state\n\n| **Updated** | 2000-01-01 |\n")
        self.p.git("add", "-A")
        r = self.p.git("commit", "-q", "-m", "WIP: relevo", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_wip_word_not_at_the_start_is_not_a_wip_commit(self):
        r, _ = self.attempt("garbage", ["-m", "fix(D1): WIP: algo"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read or validate .claude/gw.json", r.stderr)

    def test_blank_lines_before_the_subject_are_ignored(self):
        self.setUp()
        self.break_config("garbage")
        self.p.write("docs/notes.md", "x\n")
        self.p.git("add", "-A")
        msg = self.tmp / "m.txt"
        msg.write_text("\n   \nWIP: relevo\n")
        r = self.p.git("commit", "-q", "-F", str(msg), ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_comment_line_before_wip_is_the_real_subject_and_is_not_a_wip(self):
        r, before = self.attempt("garbage", ["-m", "# x\nWIP: y"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read or validate .claude/gw.json", r.stderr)
        self.assertEqual(self.p.sha(), before)

    def test_an_indented_wip_is_not_a_wip(self):
        r, _ = self.attempt("garbage", ["-m", "  WIP: y"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read or validate .claude/gw.json", r.stderr)

    def test_pre_commit_without_claudecode_does_not_read_the_config(self):
        r, _ = self.attempt("garbage", ["--no-verify", "-m", "x"])
        self.assertEqual(r.returncode, 0, r.stderr)


class CommitMsgOutsideWorkTree(Base):
    """templates/githooks/commit-msg: with no work tree there is nothing staged to check, so it does not fail."""
    hooks = ("pre-push", "pre-commit", "commit-msg")

    def message(self):
        msg = self.tmp / "msg.txt"
        msg.write_text("feat(D1): algo\n")
        return str(msg)

    def test_hook_installed_in_a_bare_repository_skips(self):
        hooks = self.p.bare / "hooks"
        hooks.mkdir(exist_ok=True)
        shutil.copy2(ROOT / "templates" / "githooks" / "commit-msg", hooks / "commit-msg")
        code, out = self.p.run("bash", str(hooks / "commit-msg"), self.message(), cwd=self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("bare repository, which has no work tree to check", out)

    def test_a_bare_repository_with_a_separate_work_tree_is_checked_like_a_normal_one(self):
        (self.p.work / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, agentSignatures=False)))
        msg = self.tmp / "sig.txt"
        msg.write_text("feat(D1): algo\n\nClaude-Session: " + SESSION_URL + "x\n")
        hooks = self.p.bare / "hooks"
        hooks.mkdir(exist_ok=True)
        shutil.copy2(ROOT / "templates" / "githooks" / "commit-msg", hooks / "commit-msg")
        env = {"GIT_DIR": str(self.p.bare), "GIT_WORK_TREE": str(self.p.work)}
        code, out = self.p.run("bash", str(hooks / "commit-msg"), str(msg), cwd=self.p.work, env=env)
        self.assertNotEqual(code, 0, out)
        self.assertIn("agent signature", out)

    def test_git_dir_pointing_at_a_bare_repository_skips(self):
        hook = self.p.work / ".githooks" / "commit-msg"
        code, out = self.p.run("bash", str(hook), self.message(), cwd=self.tmp, env={"GIT_DIR": str(self.p.bare)})
        self.assertEqual(code, 0, out)
        self.assertIn("not inside a git work tree", out)


class CommitMsgSignatures(Base):
    """templates/githooks/commit-msg with agentSignatures: false rejects an agent's signature in the message."""
    config = {"agentSignatures": False}
    hooks = ("pre-push", "pre-commit", "commit-msg")
    CLAUDE_TRAILER = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

    def set_signatures(self, value):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        if value is None:
            cfg.pop("agentSignatures", None)
        else:
            cfg["agentSignatures"] = value
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json")
        p.commit("config")

    def refused(self, message, culprit):
        p = self.p
        before = p.sha()
        p.write("docs/notes.md", f"{message}\n")
        r = p.commit(message, ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("commit-msg:", r.stderr)
        self.assertIn("agent signature", r.stderr)
        self.assertIn(culprit, r.stderr)
        self.assertIn("agentSignatures: false", r.stderr)
        self.assertEqual(p.sha(), before, "the refused commit was created")

    def editor(self, text):
        """An editor that puts `text` above whatever git prepared (so -v keeps its diff below the scissors)."""
        script = self.tmp / "editor.sh"
        script.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$GW_TEST_MESSAGE\" | cat - \"$1\" > \"$1.new\" && mv \"$1.new\" \"$1\"\n")
        os.chmod(script, 0o755)
        return {"GIT_EDITOR": str(script), "GW_TEST_MESSAGE": text}

    def test_a_claude_signature_passes_when_the_key_is_absent(self):
        p = self.p
        self.set_signatures(None)
        p.write("docs/notes.md", "n1\n")
        r = p.commit(f"work\n\n{self.CLAUDE_TRAILER}", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_claude_signature_passes_when_the_key_is_true(self):
        p = self.p
        self.set_signatures(True)
        p.write("docs/notes.md", "n2\n")
        r = p.commit(f"work\n\n{self.CLAUDE_TRAILER}", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_claude_co_author_is_refused(self):
        self.refused(f"work\n\n{self.CLAUDE_TRAILER}", self.CLAUDE_TRAILER)

    def test_an_anthropic_co_author_is_refused_whatever_the_case(self):
        self.refused("work\n\nco-authored-by: CLAUDE OPUS 5.5 <x@y>", "co-authored-by: CLAUDE OPUS 5.5 <x@y>")
        self.refused("work\n\nCo-Authored-By: Bot <NOREPLY@ANTHROPIC.COM>", "Co-Authored-By: Bot <NOREPLY@ANTHROPIC.COM>")

    def test_a_claude_session_trailer_is_refused(self):
        self.refused("work\n\nClaude-Session: abc123", "Claude-Session: abc123")

    def test_a_generated_with_line_is_refused(self):
        line = "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"
        self.refused(f"work\n\n{line}", "Generated with [Claude Code]")

    def test_a_session_link_is_refused(self):
        self.refused("work\n\n" + SESSION_URL + "01ABC", SESSION_URL + "01ABC")

    def test_a_human_co_author_passes(self):
        p = self.p
        p.write("docs/notes.md", "human\n")
        r = p.commit("work\n\nCo-Authored-By: Ana Perez <ana@example.com>", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_comment_line_with_a_signature_passes_with_the_default_cleanup(self):
        p = self.p
        p.write("docs/notes.md", "comment\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "-e", ok=False,
                  env=self.editor("work\n\n# Generated with Claude Code\n# Co-Authored-By: Claude <noreply@anthropic.com>"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Claude", p.git("log", "-1", "--format=%B").stdout)

    def test_a_signature_above_the_comment_lines_is_still_refused(self):
        p = self.p
        before = p.sha()
        p.write("docs/notes.md", "mixed\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "-e", ok=False, env=self.editor("work\n\nClaude-Session: x\n# a comment"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("agent signature", r.stderr)
        self.assertEqual(p.sha(), before)

    def test_a_verbose_diff_below_the_scissors_is_not_scanned(self):
        p = self.p
        p.write("docs/notes.md", "verbose\n")
        # The diff line reads "+Generated with Claude Code": it would match if the hook scanned below the scissors.
        p.write("docs/session.md", "Generated with Claude Code\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "-v", ok=False, env=self.editor("document the session"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(p.git("log", "-1", "--format=%s").stdout.strip(), "document the session")

    def test_the_scissors_follow_core_comment_char(self):
        p = self.p
        p.git("config", "core.commentChar", ";")
        p.write("docs/notes.md", "verbose\n")
        p.write("docs/session.md", "Generated with Claude Code\n")
        p.git("add", "-A")
        r = p.git("commit", "-q", "-v", ok=False, env=self.editor("document the session"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_human_called_claude_passes(self):
        p = self.p
        p.write("docs/notes.md", "claude\n")
        r = p.commit("work\n\nCo-Authored-By: Claude Dupont <claude@example.com>", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_body_that_quotes_the_signatures_passes(self):
        p = self.p
        p.write("docs/notes.md", "quote\n")
        r = p.commit("work\n\nThe hook refuses Generated with Claude Code and " + SESSION_URL + "x lines.",
                     ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_merge_message_with_a_signature_is_refused(self):
        p = self.p
        p.git("checkout", "-q", "-b", "side")
        p.write("docs/side.md", "side\n"); p.commit("side")
        p.git("checkout", "-q", "main")
        p.write("docs/main.md", "main\n"); p.commit("main")
        before = p.sha()
        r = p.git("merge", "--no-ff", "-m", f"Merge side\n\n{self.CLAUDE_TRAILER}", "side", ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("agent signature", r.stderr)
        self.assertIn(self.CLAUDE_TRAILER, r.stderr)
        self.assertEqual(p.sha(), before)

    def test_a_clean_merge_message_passes(self):
        p = self.p
        p.git("checkout", "-q", "-b", "side")
        p.write("docs/side.md", "side\n"); p.commit("side")
        p.git("checkout", "-q", "main")
        p.write("docs/main.md", "main\n"); p.commit("main")
        r = p.git("merge", "--no-ff", "-m", "Merge side", "side", ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_skipped_during_a_rebase(self):
        p = self.p
        (p.work / ".git" / "rebase-merge").mkdir()
        p.write("docs/notes.md", "pick\n")
        r = p.commit(f"pick\n\n{self.CLAUDE_TRAILER}", ok=False)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
