"""scripts/merge-main.py (E65): brings origin/<protectedBranch> in without losing the metrics ledger. Temporary
projects with a bare origin; every failing case checks the reason, not only the exit code."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import importlib.util
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "merge-main.py"
LEDGER = "docs/metrics/ledger.jsonl"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e",
           GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@e",
           LC_ALL="C")  # E131: the cases read git's own messages


class MergeMain(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-merge-main-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.origin, self.work, self.other = self.tmp / "origin.git", self.tmp / "work", self.tmp / "other"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        for d in (self.work, self.other):
            self.git(self.tmp, "clone", "-q", str(self.origin), str(d))
            self.git(d, "checkout", "-q", "-b", "main")
        self.put(self.work, ".claude/gw.json", json.dumps(self.config()))
        self.put(self.work, "a.txt", "a\n")
        self.put(self.work, LEDGER, '{"n":1}\n')
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-qm", "base\n\nRefs: E1")
        self.git(self.work, "push", "-q", "origin", "main")
        self.git(self.work, "checkout", "-q", "-b", "work")
        self.git(self.other, "pull", "-q", "origin", "main")

    def config(self, **extra):
        cfg = {"version": "0.8.1", "schemaVersion": 1, "language": "es", "log": "docs/log.md",
               "protectedBranch": "main", "pushToProtected": "direct", "check": ["true"],
               "reviewMark": "docs/revisado.txt", "content": ["^docs/"]}
        cfg.update(extra)
        return cfg

    def git(self, cwd, *args):
        res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=ENV)
        self.assertEqual(res.returncode, 0, res.stderr)
        return res.stdout

    def put(self, repo, rel, text):
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def upstream(self, rel="b.txt", text="b\n"):
        self.put(self.other, rel, text)
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-qm", "up")
        self.git(self.other, "push", "-q", "origin", "main")

    def run_it(self, *args):
        res = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.work), *args], capture_output=True,
                             text=True, env=ENV)
        return res.returncode, res.stdout + res.stderr

    def subjects(self):
        return self.git(self.work, "log", "--format=%s").splitlines()

    def test_e28_protected_branch_as_an_option_runs_nothing(self):  # A1: "--upload-pack=<cmd>" ran <cmd>
        marker = self.tmp / "pwned"
        for value in (f"--upload-pack=touch {marker};", "-x"):
            self.put(self.work, ".claude/gw.json", json.dumps(self.config(protectedBranch=value)))
            code, out = self.run_it()
            self.assertEqual(code, 2, out)
            self.assertIn("protectedBranch", out)
            self.assertIn("must be a git branch name", out)
            self.assertIn("validate", out)
            self.assertFalse(marker.exists(), out)

    def test_e28_option_guard_holds_without_the_schema(self):  # review: the schema refused it before the guard ran
        import contextlib
        import importlib.util
        import io
        from unittest import mock
        spec = importlib.util.spec_from_file_location("merge_main_e28", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        marker = self.tmp / "pwned"
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(protectedBranch=f"--upload-pack=touch {marker};")))
        out = io.StringIO()
        with mock.patch.object(mod.config, "validate", return_value=[]), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            code = mod.main(["--root", str(self.work)])
        self.assertEqual(code, 2, out.getvalue())
        self.assertIn("starts with '-', which git reads as an option", out.getvalue())
        self.assertIn("config.py validate", out.getvalue())
        self.assertFalse(marker.exists())

    def test_e28_fetch_updates_origin_main_with_a_narrow_fetch_refspec(self):  # A1: explicit refspec
        self.git(self.work, "config", "remote.origin.fetch", "+refs/heads/work:refs/remotes/origin/work")
        self.upstream()
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "b.txt").is_file(), out)

    def test_clean_tree_merges(self):
        self.upstream()
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "b.txt").is_file())
        self.assertFalse(any(s.startswith("chore") for s in self.subjects()))

    def test_only_ledger_dirty_is_committed_then_merged(self):
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("committed " + LEDGER, out)
        self.assertEqual((self.work / LEDGER).read_text(), '{"n":1}\n{"n":2}\n')
        self.assertEqual(self.git(self.work, "status", "--porcelain"), "")
        self.assertTrue((self.work / "b.txt").is_file())
        msg = self.git(self.work, "log", "--format=%B", "-n", "2", "--skip=1")
        self.assertIn("chore(E1): ", msg)
        self.assertIn("Refs: E1", msg)
        self.assertIn("Siguiente: Fusionar origin/main", msg)

    def test_the_trailer_word_follows_languages_docs_primary_of_a_schema_2_config(self):
        for primary, word in (("es", "Siguiente: Fusionar"), ("gl", "Next: Merge")):
            with self.subTest(primary=primary):
                cfg = self.config(schemaVersion=2, languages={"docs": {"primary": primary}})
                del cfg["language"]
                self.put(self.work, ".claude/gw.json", json.dumps(cfg))
                self.git(self.work, "add", "-A")
                self.git(self.work, "commit", "-qm", "schema 2\n\nRefs: E1")
                self.upstream(f"b-{primary}.txt")
                self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n' + primary + "\n")
                code, out = self.run_it()
                self.assertEqual(code, 0, out)
                msg = self.git(self.work, "log", "--format=%B", "-n", "2", "--skip=1")
                self.assertIn(word, msg)

    def message_ok(self, rev="HEAD"):
        """The commit message at `rev` passes the real commit-message.py rules of the project's config."""
        msg = self.tmp / "msg.txt"
        msg.write_text(self.git(self.work, "log", "-1", "--format=%B", rev), encoding="utf-8")
        res = subprocess.run([sys.executable, str(ROOT / "scripts" / "commit-message.py"), "--root", str(self.work),
                              str(msg)], capture_output=True, text=True, env=ENV)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def strict(self, **extra):
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(commitRefs=True, commitNext=True, taskId="[A-H]\\d+", refsSources=["docs/log.md"], **extra)))
        self.put(self.work, "docs/log.md", "| E1 | task |\n- E9: other\n")
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-qm", "strict\n\nRefs: E1")

    def test_ledger_commit_passes_the_commit_msg_rules(self):
        self.strict()
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it("--refs", "E9")
        self.assertEqual(code, 0, out)
        self.message_ok("HEAD^")

    def test_id_comes_from_the_branch_not_from_a_merge_commit(self):
        self.strict()
        self.upstream()
        self.run_it()  # a merge commit is now HEAD
        self.assertEqual(self.git(self.work, "log", "-1", "--format=%P").count(" "), 1)
        self.upstream("c.txt", "c\n")
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("chore(E1)", " ".join(self.subjects()))

    def test_spike_branch_commits_without_scope_or_refs(self):
        self.strict()
        self.git(self.work, "checkout", "-q", "-b", "spike/idea")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "no refs")
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        msg = self.git(self.work, "log", "--format=%B", "-n", "1", "--skip=1")
        self.assertTrue(msg.startswith("chore: "), msg)
        self.assertNotIn("Refs:", msg)
        self.assertIn("Siguiente:", msg)
        self.message_ok("HEAD^")

    def test_commit_ledger_false_treats_it_as_dirty(self):
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(metrics={"commitLedger": False})))
        self.git(self.work, "commit", "-qam", "cfg")
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("uncommitted changes besides the ledger: " + LEDGER, out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)

    def test_nothing_to_merge_commits_nothing(self):
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("Already up to date", out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)
        self.assertIn(LEDGER, self.git(self.work, "status", "--porcelain"))

    def test_root_in_a_subdirectory(self):
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        res = subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.work / "docs")], capture_output=True,
                             text=True, env=ENV)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertTrue((self.work / "b.txt").is_file())

    def test_refs_option_names_the_id(self):
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it("--refs", "E9")
        self.assertEqual(code, 0, out)
        self.assertIn("Refs: E9", self.git(self.work, "log", "-1", "--format=%B", "HEAD^"))

    def test_ledger_and_other_file_dirty_refuses(self):
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        self.put(self.work, "a.txt", "changed\n")
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("uncommitted changes besides the ledger: a.txt", out)
        self.assertIn("git stash", out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)
        self.assertFalse((self.work / "b.txt").exists())

    def test_e150_an_agent_worktree_folder_is_not_a_change(self):
        self.upstream()
        self.put(self.work, ".claude/worktrees/agent-1/f.txt", "x\n")
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertIn("committed " + LEDGER, out)
        self.assertTrue((self.work / "b.txt").is_file())

    def test_e150_a_file_outside_the_worktrees_folder_still_counts(self):
        self.put(self.work, ".claude/other/f.txt", "x\n")
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn(".claude/other/f.txt", out)

    def test_untracked_file_counts_as_dirty(self):
        self.put(self.work, "new.txt", "x\n")
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("new.txt", out)

    def test_no_ledger_file_at_all(self):
        self.upstream()
        self.git(self.work, "rm", "-q", LEDGER)
        self.git(self.work, "commit", "-qm", "rm ledger")
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "b.txt").is_file())

    def test_conflict_passes_status_through_and_keeps_ledger_commit(self):
        self.upstream("a.txt", "theirs\n")
        self.put(self.work, "a.txt", "mine\n")
        self.git(self.work, "commit", "-qam", "mine")
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it("--refs", "E1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT", out)
        self.assertNotIn("NOTHING was merged", out)  # E137: a conflict did start the merge; git's own text applies
        self.assertTrue(self.git(self.work, "rev-parse", "-q", "--verify", "MERGE_HEAD").strip())
        self.assertIn("chore(E1)", " ".join(self.subjects()))
        self.assertEqual(self.git(self.work, "show", "HEAD:" + LEDGER), '{"n":1}\n{"n":2}\n')

    def mark_log(self, repo, version, extra=""):
        self.put(repo, "docs/log.md", f"<!-- galivelop-workflow v{version} -->\n\n# Log\n\nrow\n{extra}")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "mark")

    def test_e153_only_the_log_mark_in_conflict_keeps_the_higher_version(self):
        self.mark_log(self.work, "0.9.0")
        self.git(self.work, "push", "-q", "origin", "work:main")
        self.git(self.other, "pull", "-q", "origin", "main")
        self.mark_log(self.other, "0.10.1")
        self.git(self.other, "push", "-q", "origin", "main")
        self.git(self.work, "reset", "-q", "--hard", "HEAD~1")
        self.mark_log(self.work, "0.10.0")
        code, out = self.run_it("--refs", "E1")
        self.assertEqual(code, 0, out)
        self.assertIn("conflicted only on its version mark; kept 0.10.1", out)
        self.assertEqual(self.git(self.work, "show", "HEAD:docs/log.md").splitlines()[0],
                         "<!-- galivelop-workflow v0.10.1 -->")
        self.assertEqual(self.git(self.work, "rev-parse", "-q", "--verify", "HEAD^2").strip(),
                         self.git(self.work, "rev-parse", "origin/main").strip())

    def mark_conflict(self):
        self.mark_log(self.work, "0.9.0")
        self.git(self.work, "push", "-q", "origin", "work:main")
        self.git(self.other, "pull", "-q", "origin", "main")
        self.mark_log(self.other, "0.10.1")
        self.git(self.other, "push", "-q", "origin", "main")
        self.git(self.work, "reset", "-q", "--hard", "HEAD~1")
        self.mark_log(self.work, "0.10.0")

    def test_e153_without_apply_py_fails_closed_without_a_traceback(self):
        self.mark_conflict()
        scripts = self.tmp / "installed"
        scripts.mkdir()
        for name in ("merge-main.py", "config.py"):
            shutil.copy(ROOT / "scripts" / name, scripts / name)
        shutil.copy(ROOT / "schema" / "gw.schema.json", scripts / "gw.schema.json")  # installed layout: next to config.py
        res = subprocess.run([sys.executable, str(scripts / "merge-main.py"), "--root", str(self.work), "--refs", "E1"],
                             capture_output=True, text=True, env=ENV)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assertNotIn("Traceback", res.stderr)
        self.assertNotIn("ModuleNotFoundError", res.stderr)
        self.assertIn("apply.py is not next to this script", res.stderr)
        self.assertTrue(self.git(self.work, "rev-parse", "-q", "--verify", "MERGE_HEAD").strip())

    def test_e153_failed_merge_commit_says_what_is_staged_and_how_to_finish(self):
        self.mark_conflict()
        hook = self.work / ".git" / "hooks" / "commit-msg"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho hook-says-no >&2\nexit 1\n")
        hook.chmod(0o755)
        code, out = self.run_it("--refs", "E1")
        self.assertEqual(code, 1, out)
        self.assertIn("rewritten with the higher version and staged", out)
        self.assertIn("hook-says-no", out)
        self.assertIn("commit --no-edit", out)

    def test_e153_mark_plus_another_conflict_aborts_as_before(self):
        self.mark_log(self.work, "0.9.0")
        self.git(self.work, "push", "-q", "origin", "work:main")
        self.git(self.other, "pull", "-q", "origin", "main")
        self.put(self.other, "a.txt", "theirs\n")
        self.mark_log(self.other, "0.10.1")
        self.git(self.other, "push", "-q", "origin", "main")
        self.git(self.work, "reset", "-q", "--hard", "HEAD~1")
        self.put(self.work, "a.txt", "mine\n")
        self.mark_log(self.work, "0.10.0")
        code, out = self.run_it("--refs", "E1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT (content): Merge conflict in a.txt", out)
        self.assertNotIn("conflicted only on its version mark", out)
        self.assertTrue(self.git(self.work, "rev-parse", "-q", "--verify", "MERGE_HEAD").strip())
        self.assertIn("<<<<<<<", (self.work / "docs/log.md").read_text())

    def test_missing_config_fails_closed(self):
        (self.work / ".claude" / "gw.json").unlink()
        code, out = self.run_it()
        self.assertEqual(code, 2)
        self.assertIn("cannot read the config", out)
        self.assertIn("not found", out)

    def test_missing_protected_branch_fails_closed(self):
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(protectedBranch="")))
        code, out = self.run_it()
        self.assertEqual(code, 2)
        self.assertIn("$.protectedBranch: must not be empty", out)

    def test_fetch_failure_fails_with_reason(self):
        self.git(self.work, "remote", "set-url", "origin", str(self.tmp / "nowhere.git"))
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("git fetch origin main failed", out)

    def test_ledger_without_task_id_asks_for_refs(self):
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(commitRefs=True)))
        self.git(self.work, "commit", "-qam", "refs on\n\nRefs: E1")
        self.git(self.work, "checkout", "-q", "--orphan", "fresh")  # a history with no Refs: at all
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "no refs")
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("--refs <id>", out)

    def test_branch_tracking_the_protected_one_is_warned_about(self):
        # E152 (P21): a bare `git push` of a branch that tracks origin/main would aim at main
        self.git(self.work, "checkout", "-q", "-b", "topic")
        self.git(self.work, "branch", "--set-upstream-to=origin/main")
        code, out = self.run_it()
        self.assertIn("tracks origin/main", out)
        self.assertIn("git branch --unset-upstream", out)
        self.assertIn("--no-track origin/main", out)
        self.git(self.work, "branch", "--unset-upstream")
        self.assertNotIn("tracks origin/main", self.run_it()[1])

    # E137 point 2: commitRefs false needs no task id for the ledger commit
    def fresh_history(self, **cfg):
        self.put(self.work, ".claude/gw.json", json.dumps(self.config(**cfg)))
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-qm", "cfg")
        self.git(self.work, "checkout", "-q", "--orphan", "fresh")  # a history with no Refs: at all
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "no refs")

    def test_commit_refs_false_commits_the_ledger_without_refs(self):
        self.fresh_history(commitRefs=False, commitNext=True, commitFormat="conventional")
        self.git(self.work, "merge", "-q", "-s", "ours", "--allow-unrelated-histories", "--no-edit", "origin/main")
        self.upstream("c.txt", "c\n")
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "c.txt").is_file())
        msg = self.git(self.work, "log", "--format=%B", "-n", "1", "--skip=1")
        self.assertTrue(msg.startswith("chore: "), msg)
        self.assertNotIn("Refs:", msg)
        self.assertIn("Siguiente:", msg)
        self.message_ok("HEAD^")

    def test_commit_refs_absent_defaults_to_false_and_still_uses_a_known_id(self):
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()  # the base commit has Refs: E1: used when there is one
        self.assertEqual(code, 0, out)
        self.assertIn("Refs: E1", self.git(self.work, "log", "-1", "--format=%B", "HEAD^"))

    def test_commit_refs_true_without_any_id_still_asks_for_refs(self):
        self.fresh_history(commitRefs=True)
        self.upstream()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("--refs <id>", out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)

    # E137 point 1: a merge git aborts says that nothing was merged, what blocks it and the fix
    def ignored_clash(self):
        """A tracked a.txt edited but marked assume-unchanged, which origin/main also changes: git status is clean
        (so the script's own check passes) and git merge aborts."""
        self.upstream("a.txt", "theirs\n")
        self.put(self.work, "a.txt", "mine\n")
        self.git(self.work, "update-index", "--assume-unchanged", "a.txt")

    def assert_aborted(self, code, out, head, *needles):
        self.assertNotEqual(code, 0, out)
        self.assertIn("NOTHING was merged", out)
        for needle in needles:
            self.assertIn(needle, out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)
        res = subprocess.run(["git", "-C", str(self.work), "rev-parse", "-q", "--verify", "MERGE_HEAD"],
                             capture_output=True, text=True, env=ENV)
        self.assertNotEqual(res.returncode, 0, "no merge is in progress")
        self.assertEqual((self.work / "a.txt").read_text(), "mine\n")

    def test_ignored_file_that_the_merge_would_overwrite_is_named(self):
        self.ignored_clash()
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assert_aborted(code, out, head, "These files block it: a.txt", "git stash", "then run it again: python3")

    def test_abort_after_the_ledger_commit_says_head_only_has_that_commit(self):
        self.ignored_clash()
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertNotEqual(code, 0, out)
        self.assertIn("committed " + LEDGER, out)
        self.assertIn("NOTHING was merged", out)
        self.assertIn("a.txt", out)
        self.assertIn("chore(E1)", self.subjects()[0])

    def test_detached_head_merges_and_aborts_the_same_way(self):
        self.upstream()
        self.git(self.work, "checkout", "-q", "--detach")
        self.put(self.work, LEDGER, '{"n":1}\n{"n":2}\n')
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertTrue((self.work / "b.txt").is_file())
        self.assertIn("chore(E1)", " ".join(self.subjects()))
        self.setUp()  # a fresh project for the abort
        self.ignored_clash()
        self.git(self.work, "checkout", "-q", "--detach")
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assert_aborted(code, out, head, "a.txt")

    def test_unrelated_histories_say_why_and_that_nothing_was_merged(self):
        self.git(self.work, "checkout", "-q", "--orphan", "fresh")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", "unrelated\n\nRefs: E1")
        self.upstream()
        head = self.git(self.work, "rev-parse", "HEAD")
        code, out = self.run_it()
        self.assertNotEqual(code, 0, out)
        self.assertIn("NOTHING was merged", out)
        self.assertIn("refusing to merge unrelated histories", out)
        self.assertIn("git -C", out)
        self.assertEqual(self.git(self.work, "rev-parse", "HEAD"), head)

    def test_blocking_files_reads_git_lists_of_tracked_and_untracked_files(self):
        spec = importlib.util.spec_from_file_location("merge_main_mod", str(SCRIPT))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        text = ("error: Your local changes to the following files would be overwritten by merge:\n\ta.txt\n\tdir/b c.txt\n"
                "Please commit your changes or stash them before you merge.\n"
                "error: The following untracked working tree files would be overwritten by merge:\n\tn.txt\n\ta.txt\n"
                "Please move or remove them before you merge.\nAborting\n")
        self.assertEqual(mod.blocking_files(text), ["a.txt", "dir/b c.txt", "n.txt"])
        removed = "error: The following untracked working tree files would be removed by merge:\n\tgone.txt\n\tdir/x.txt\nPlease move or remove them before you merge.\nAborting\n"
        self.assertEqual(mod.blocking_files(removed), ["gone.txt", "dir/x.txt"])  # E147
        self.assertEqual(mod.blocking_files("fatal: refusing to merge unrelated histories\n"), [])


if __name__ == "__main__":
    unittest.main()
