"""Stop hook: scripts/before-stop.py (P1 of docs/proposals/2026-10-25-repos-x.md), in temporary projects (a bare
origin plus a clone laid out like one that applied the workflow), run the way Claude Code runs a hook: the hook JSON
on stdin, the answer on stdout with exit 0.

Every case checks the reason that comes out, not only the exit code.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import waits
from test_hooks import ROOT, Project

SCRIPT = "before-stop.py"
LOG = "docs/log.md"


class StopProject(Project):
    def __init__(self, tmp):
        super().__init__(tmp, hooks=())  # no git hooks: the suite pushes to "main" freely
        self.scripts = self.work / ".claude" / "gw" / "scripts"
        shutil.copy2(ROOT / "scripts" / SCRIPT, self.scripts / SCRIPT)
        self.write(LOG, "log\n")
        self.commit("script and log")
        self.git("push", "-q", "-u", "origin", "main")

    def work_branch(self, name="claude/trabajo"):
        """A pushed working branch: the protected branch (main here) is not where the work goes."""
        self.git("checkout", "-q", "-b", name)
        self.git("push", "-q", "-u", "origin", name)

    def stop(self, payload=None, stdin=None, cwd=None, script=None):
        """(exit code, stdout, stderr-and-stdout) of the hook; `payload` is the hook's JSON object."""
        text = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False, **(payload or {})}) \
            if stdin is None else stdin
        code, out = self.run("python3", str(script or self.scripts / SCRIPT), stdin=text or None, cwd=cwd)
        return code, out


def decision(test, out):
    """The hook's stdout parsed as JSON (it must be a single JSON object)."""
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        test.fail(f"stdout is not JSON: {out!r}")
    test.assertIsInstance(data, dict, out)
    return data


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-parar-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.p = StopProject(self.tmp)

    def assertBlocks(self, out, *needles):
        data = decision(self, out)
        self.assertEqual(data.get("decision"), "block", out)
        for needle in needles:
            self.assertIn(needle, data.get("reason", ""), out)
        return data

    def assertLetsStop(self, code, out):
        self.assertEqual(code, 0, out)
        self.assertNotIn('"block"', out)


class Commits(Base):
    def test_clean_and_pushed_does_not_block(self):
        code, out = self.p.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "", "nothing to say when there is nothing to fix")

    def test_unpushed_commit_blocks_with_the_push_command(self):
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        data = self.assertBlocks(out, "1 commit", "claude/trabajo", "push.sh claude/trabajo")
        self.assertNotIn(LOG, data["reason"], "a clean tree needs no log reminder")

    def test_wip_head_unpushed_recommends_push_wip_and_a_normal_head_does_not(self):
        # E84: a WIP: head is a red check; the reason adds push.sh --wip. With any other head it does not.
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("WIP: half done")
        data = self.assertBlocks(p.stop()[1], "push.sh --wip claude/trabajo", "check is red")
        self.assertIn("never to the protected branch", data["reason"])
        p.write("src/a.py", "x = 2\n"); p.commit("feat: done")
        data = self.assertBlocks(p.stop()[1], "push.sh claude/trabajo")
        self.assertNotIn("--wip", data["reason"])

    def test_wip_head_on_the_protected_branch_never_recommends_push_wip(self):
        p = self.p
        p.write("src/a.py", "x = 1\n"); p.commit("WIP: half done")
        code, out = p.stop()
        self.assertNotIn("--wip", out)
        self.assertIn("is the protected branch", out)

    def test_wip_hint_names_update_when_the_copied_push_sh_is_old(self):
        p = self.p
        p.work_branch()
        push = p.scripts / "push.sh"
        push.write_text(push.read_text().replace("--wip", "--old"))
        p.write("src/a.py", "x = 1\n"); p.commit("WIP: half done")
        data = self.assertBlocks(p.stop()[1], "does not know --wip", "/gw-update")
        self.assertNotIn("push.sh --wip", data["reason"])

    def test_wip_head_with_its_tree_recorded_green_gets_no_hint(self):
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("WIP: half done")
        self.assertBlocks(p.stop()[1], "push.sh --wip")
        helper, cfgpy = str(p.scripts / "check-green.sh"), str(p.scripts / "config.py")
        get = lambda key: p.run("python3", cfgpy, "--root", str(p.work), "get", key)[1]
        tree = p.git("rev-parse", "HEAD^{tree}").stdout.strip()
        inputs = p.run("bash", helper, "inputs", str(p.work), stdin=get("checkCacheInputs") or "\n")[1].strip()
        key = p.run("bash", helper, "key", tree, get("checkWrapper").strip(), inputs, stdin=get("check"))[1].strip()
        self.assertEqual(p.run("bash", helper, "add", key, env={"GW_CHECK_CACHE": "1"})[0], 0)
        stop = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False})  # the suite's GW_CHECK_CACHE=0 is off here
        data = self.assertBlocks(p.run("python3", str(p.scripts / SCRIPT), stdin=stop, env={"GW_CHECK_CACHE": "1"})[1],
                                 "push.sh claude/trabajo")
        self.assertNotIn("--wip", data["reason"])

    def test_push_command_names_the_projects_copy_also_from_the_plugin_cache(self):
        # D94: from the plugin cache (${CLAUDE_PLUGIN_ROOT}) the push.sh next to the hook would take the cache as its
        # root; the reason must name the project's own .claude/gw/scripts/push.sh, quoted, in both layouts.
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        cache = p.work.parent / "plugin cache" / "scripts"
        cache.mkdir(parents=True)
        (cache.parent / "schema").mkdir()
        for name in (SCRIPT, "config.py", "push.sh"):
            shutil.copy2(ROOT / "scripts" / name, cache / name)
        shutil.copy2(ROOT / "schema" / "gw.schema.json", cache.parent / "schema" / "gw.schema.json")
        project_copy = shlex.quote(str(p.work / ".claude" / "gw" / "scripts" / "push.sh"))
        for script in (cache / SCRIPT, None):  # the plugin cache, then the project's own copy
            with self.subTest(script=script):
                data = self.assertBlocks(p.stop(script=script)[1], f"bash {project_copy} claude/trabajo")
                self.assertNotIn(str(cache), data["reason"])

    def test_unpushed_commit_on_the_protected_branch_warns_without_telling_to_push(self):
        p = self.p  # AGENTS.md: a push to the protected branch needs the user's confirmation and the three phases
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        code, out = p.stop()
        self.assertLetsStop(code, out)
        data = decision(self, out)
        self.assertNotIn("decision", data, out)
        message = data.get("systemMessage", "")
        for needle in ("1 commit", "'main'", "protected branch", "not pushed", "confirmation", "three phases"):
            self.assertIn(needle, message, out)
        self.assertNotIn("git push", message, out)

    def test_protected_branch_unpushed_and_dirty_blocks_only_for_the_log(self):
        p = self.p
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        p.write("src/b.py", "y = 1\n")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        data = self.assertBlocks(out, LOG)
        self.assertNotIn("git push", data["reason"])
        self.assertIn("confirmation", data["systemMessage"])

    def test_branch_without_upstream_blocks_with_the_push_command(self):
        p = self.p
        p.git("checkout", "-q", "-b", "claude/tema")
        p.write("src/a.py", "x = 1\n"); p.commit("on a new branch")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, "claude/tema", "push.sh claude/tema")

    def test_merged_main_with_a_merge_commit_counts_only_the_merge_commit(self):
        p = self.p
        p.work_branch()
        p.git("checkout", "-q", "main")
        p.write("src/m.py", "m = 1\n"); p.commit("on main")
        p.git("push", "-q", "origin", "main")
        p.git("checkout", "-q", "claude/trabajo")
        p.git("merge", "-q", "--no-edit", "--no-ff", "origin/main")  # vs @{u}: the merge commit and main's commit
        self.assertEqual(p.git("rev-list", "--count", "@{u}..HEAD").stdout.strip(), "2")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, "1 commit ", "push.sh claude/trabajo")  # the old rule said "2 commits"
        p.git("push", "-q", "origin", "claude/trabajo")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_commit_pushed_only_to_another_remote_branch_still_counts(self):
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        p.git("push", "-q", "origin", "HEAD:refs/heads/claude/otra")  # on a remote, but not on the upstream nor main
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, "1 commit ", "push.sh claude/trabajo")

    def test_merge_of_main_without_a_merge_commit_is_not_unpushed(self):
        p = self.p
        p.work_branch()
        p.git("checkout", "-q", "main")
        p.write("src/m.py", "m = 1\n"); p.commit("on main")
        p.git("push", "-q", "origin", "main")
        p.git("checkout", "-q", "claude/trabajo")
        p.git("merge", "-q", "--ff-only", "origin/main")  # fast-forward: only main's commit, already on origin/main
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_local_commit_on_top_of_merged_main_counts_only_that_one(self):
        p = self.p
        p.work_branch()
        p.git("checkout", "-q", "main")
        p.write("src/m.py", "m = 1\n"); p.commit("on main")
        p.git("push", "-q", "origin", "main")
        p.git("checkout", "-q", "claude/trabajo")
        p.git("merge", "-q", "--ff-only", "origin/main")
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, "1 commit ", "push.sh claude/trabajo")

    def test_upstream_gone_uses_the_same_rule(self):
        p = self.p
        p.work_branch()
        p.git("push", "-q", "origin", "--delete", "claude/trabajo")
        p.git("fetch", "-q", "--prune", "origin")  # @{u} no longer resolves
        code, out = p.stop()
        self.assertLetsStop(code, out)  # HEAD is on origin/main
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        code, out = p.stop()
        self.assertBlocks(out, "1 commit ", "no upstream branch")

    def test_new_branch_with_nothing_new_does_not_block(self):
        p = self.p
        p.git("checkout", "-q", "-b", "claude/vacia")  # same commit as origin/main: nothing unpushed
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_pushed_branch_does_not_block(self):
        p = self.p
        p.git("checkout", "-q", "-b", "claude/subida")
        p.write("src/a.py", "x = 1\n"); p.commit("pushed")
        p.git("push", "-q", "-u", "origin", "claude/subida")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_detached_head_does_not_block(self):
        p = self.p
        p.git("checkout", "-q", "--detach")
        p.write("src/a.py", "x = 1\n"); p.commit("detached")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_stop_hook_active_lets_stop_even_with_unpushed_commits(self):
        p = self.p
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        p.write("src/b.py", "y = 1\n")  # and a dirty tree too
        code, out = p.stop({"stop_hook_active": True})
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "", "the second attempt is silent")


class WorkingTree(Base):
    def test_dirty_tree_without_the_log_blocks_naming_the_log(self):
        p = self.p
        p.write("src/a.py", "x = 1\n")  # untracked
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        data = self.assertBlocks(out, LOG, "git add", "git commit")
        self.assertNotIn("git push", data["reason"], "nothing is committed yet, so nothing to push")

    def test_modified_tracked_file_without_the_log_blocks(self):
        p = self.p
        p.write("docs/notes.md", "changed\n")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, LOG)

    def test_dirty_tree_with_the_log_modified_does_not_block(self):
        p = self.p
        p.write("src/a.py", "x = 1\n")
        p.write(LOG, "log\nnext step\n")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_dirty_tree_with_the_log_untracked_does_not_block(self):
        p = self.p
        p.git("rm", "-q", LOG)
        p.git("commit", "-q", "-m", "no log yet")
        p.git("push", "-q")
        p.write("src/a.py", "x = 1\n")
        p.write(LOG, "a new log\n")  # untracked, but it is among the changes
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_staged_rename_into_the_log_counts(self):
        p = self.p
        p.git("mv", LOG, "docs/old-log.md")
        p.commit("move the log away")
        p.git("push", "-q")
        p.git("mv", "docs/old-log.md", LOG)  # staged rename: porcelain shows "R  old -> new"
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_staged_rename_away_from_the_log_counts(self):
        p = self.p
        p.git("mv", LOG, "docs/log-2026.md")  # porcelain: "R  docs/log.md -> docs/log-2026.md" (origin = the log)
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_unpushed_and_dirty_without_log_reports_both(self):
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        p.write("src/b.py", "y = 1\n")
        code, out = p.stop()
        self.assertEqual(code, 0, out)
        self.assertBlocks(out, "push.sh claude/trabajo", LOG)

    def test_unpushed_with_the_log_modified_still_blocks_on_the_push(self):
        p = self.p
        p.work_branch()
        p.write("src/a.py", "x = 1\n"); p.commit("local only")
        p.write(LOG, "log\nmore\n")
        code, out = p.stop()
        data = self.assertBlocks(out, "push.sh claude/trabajo")
        self.assertNotIn("git add", data["reason"])

    def test_gitignored_changes_do_not_count(self):
        p = self.p
        p.write(".gitignore", "build/\n"); p.commit("ignore build"); p.git("push", "-q")
        p.write("build/out.bin", "x\n")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_runs_from_a_subfolder(self):
        p = self.p
        p.write("src/a.py", "x = 1\n")
        code, out = p.stop(cwd=p.work / "src")
        self.assertBlocks(out, LOG)


class ClaudeWorktrees(Base):
    """Claude Code keeps isolated worktrees under .claude/worktrees/ inside the repo: untracked there is not work."""

    def test_only_untracked_worktrees_does_not_block(self):
        p = self.p
        p.write(".claude/worktrees/agent-1/src/a.py", "x = 1\n")
        code, out = p.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")

    def test_worktrees_plus_a_real_change_blocks_counting_only_the_real_one(self):
        p = self.p
        p.write(".claude/worktrees/agent-1/src/a.py", "x = 1\n")
        p.write(".claude/worktrees/agent-2/b.py", "y = 1\n")
        p.write("src/real.py", "z = 1\n")
        code, out = p.stop()
        data = self.assertBlocks(out, LOG, "1 uncommitted change")
        self.assertNotIn("2 uncommitted", data["reason"])
        self.assertNotIn("3 uncommitted", data["reason"])

    def test_carefulWorktrees_sets_which_untracked_folders_are_not_work(self):
        """E30: modes.carefulWorktrees replaces the default prefix."""
        p = self.p
        p.write(".agents/wt/a.py", "x = 1\n")
        code, out = p.stop()
        self.assertBlocks(out, "1 uncommitted change")
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["modes"] = {"carefulWorktrees": [".agents/wt/"]}
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json"); p.commit("config")
        p.git("push", "-q")
        code, out = p.stop()
        self.assertLetsStop(code, out)

    def test_carefulWorktrees_entry_without_a_slash_is_a_folder(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["modes"] = {"carefulWorktrees": [".claude/worktrees"]}
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json"); p.commit("config")
        p.git("push", "-q")
        p.write(".claude/worktrees/a/x.py", "x = 1\n")
        p.write(".claude/worktrees-notes.md", "n\n")
        code, out = p.stop()
        self.assertBlocks(out, "1 uncommitted change")

    def test_an_empty_carefulWorktrees_exempts_nothing(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["modes"] = {"carefulWorktrees": []}
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", ".claude/gw.json"); p.commit("config")
        p.git("push", "-q")
        p.write(".claude/worktrees/a/x.py", "x = 1\n")
        code, out = p.stop()
        self.assertBlocks(out, "1 uncommitted change")

    def test_a_similar_prefix_still_counts(self):
        p = self.p
        p.write(".claude/worktrees-old/a.py", "x = 1\n")
        p.write(".claude/worktreesx", "x\n")
        code, out = p.stop()
        self.assertBlocks(out, "2 uncommitted changes")

    def test_a_tracked_file_under_worktrees_still_counts(self):
        p = self.p
        p.write(".claude/worktrees/keep.md", "k\n"); p.commit("track one")
        p.git("push", "-q")
        p.write(".claude/worktrees/keep.md", "changed\n")
        code, out = p.stop()
        self.assertBlocks(out, "1 uncommitted change", LOG)


class Ledger(Base):
    """The token ledger metrics.py rewrites on every stop is not work the log has to mention."""

    def test_only_the_ledger_changed_does_not_block(self):
        p = self.p
        p.write("docs/metrics/ledger.jsonl", "{}\n")
        code, out = p.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")

    def test_the_ledger_plus_a_real_change_blocks_counting_only_the_real_one(self):
        p = self.p
        p.write("docs/metrics/ledger.jsonl", "{}\n")
        p.write("src/real.py", "z = 1\n")
        code, out = p.stop()
        data = self.assertBlocks(out, LOG, "1 uncommitted change")
        self.assertNotIn("2 uncommitted", data["reason"])

    def test_a_configured_ledger_path_is_the_one_ignored(self):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["metrics"] = {"ledger": "data/tokens.jsonl"}
        p.write(".claude/gw.json", json.dumps(cfg))
        p.git("add", "-A"); p.git("commit", "-q", "-m", "config"); p.git("push", "-q")
        p.write("data/tokens.jsonl", "{}\n")
        p.write("docs/metrics/ledger.jsonl", "{}\n")
        code, out = p.stop()
        self.assertBlocks(out, LOG, "1 uncommitted change")


class PushHelpers(Base):
    """P7 helpers shared by the push-marker and check-lock cases: a working branch with one unpushed commit and the
    marker file gw-push-in-progress.<pid> in the worktree's git dir."""

    def setUp(self):
        super().setUp()
        self.p.work_branch()
        self.p.write("src/a.py", "x = 1\n")
        self.p.commit("local only")
        self.marker = self.p.work / ".git" / "gw-push-in-progress.1"  # <pid> only has to be a suffix

    def put(self, text, age=0):
        self.marker.write_text(text)
        if age:
            old = time.time() - age
            os.utime(self.marker, (old, old))

    def mark(self, pid=None, sha=None, branch="claude/trabajo", age=0):
        """A marker as pre-push writes it; the sha defaults to the current HEAD."""
        self.put(f"{os.getpid() if pid is None else pid}\n{sha or self.p.sha()} {branch}\n", age=age)

    def dead_pid(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        return child.pid

    def assertWarnsWithoutBlocking(self, out, *needles):
        self.assertNotIn('"block"', out)
        data = decision(self, out)
        self.assertNotIn("decision", data, out)
        for needle in ("push of this commit is in progress", "Do not push again", "git status -sb", *needles):
            self.assertIn(needle, data.get("systemMessage", ""), out)

    def assertStillBlocks(self, out):
        self.assertBlocks(out, "1 commit", "claude/trabajo", "push.sh claude/trabajo")
        self.assertNotIn("push of this commit is in progress", out)

    def linked_worktree(self):
        """A linked worktree on its own pushed branch with one unpushed commit: (path, hook script, git dir, sha)."""
        p = self.p
        linked = p.tmp / "linked"
        p.git("worktree", "add", "-q", "-b", "claude/otra", str(linked))
        p.git("push", "-q", "-u", "origin", "claude/otra", cwd=linked)
        (linked / "src").mkdir(exist_ok=True)
        (linked / "src" / "b.py").write_text("y = 1\n")
        p.git("add", "-A", cwd=linked)
        p.git("commit", "-q", "-m", "in the linked worktree", cwd=linked)
        script = linked / ".claude" / "gw" / "scripts" / SCRIPT
        gitdir = Path(p.git("rev-parse", "--absolute-git-dir", cwd=linked).stdout.strip())
        return linked, script, gitdir, p.git("rev-parse", "HEAD", cwd=linked).stdout.strip()


class PushInProgress(PushHelpers):
    """P7: while pre-push pushes this very HEAD (markers gw-push-in-progress.<pid> in the worktree's git dir: a pid, then one
    "<local sha> <branch>" line per ref) a second push would race it. A push of another sha does not carry this HEAD."""

    def test_marker_with_the_head_sha_warns_instead_of_blocking(self):
        self.mark()
        code, out = self.p.stop()
        self.assertEqual(code, 0, out)
        self.assertWarnsWithoutBlocking(out, "claude/trabajo", "1 commit")

    def test_marker_among_several_refs_warns_when_one_is_head(self):
        self.put(f"{os.getpid()}\n{'a' * 40} claude/otra\n{self.p.sha()} claude/trabajo\n")
        self.assertWarnsWithoutBlocking(self.p.stop()[1], "claude/trabajo")

    def test_marker_for_another_sha_blocks(self):
        self.mark(sha="a" * 40, branch="claude/otra")  # a subagent pushing another branch
        self.assertStillBlocks(self.p.stop()[1])

    def test_marker_for_another_branch_with_its_own_commit_blocks(self):
        p = self.p
        p.git("checkout", "-q", "-b", "claude/otra", "main")
        p.write("src/o.py", "o = 1\n"); p.commit("other branch")
        other = p.sha()
        p.git("checkout", "-q", "claude/trabajo")
        self.mark(sha=other, branch="claude/otra")
        self.assertStillBlocks(self.p.stop()[1])

    def test_head_advanced_after_the_push_started_blocks(self):
        p = self.p
        self.mark()  # the push started with this commit...
        p.write(LOG, "log\nmore\n"); p.commit("log updated while the push runs")  # ...and the log came after
        self.assertStillBlocks_n(p.stop()[1], "2 commits")

    def assertStillBlocks_n(self, out, count):
        self.assertBlocks(out, count, "push.sh claude/trabajo")
        self.assertNotIn("push of this commit is in progress", out)

    def test_marker_without_shas_blocks(self):
        self.put(f"{os.getpid()}\n")
        self.assertStillBlocks(self.p.stop()[1])
        self.put(f"{os.getpid()}\nclaude/trabajo\n")  # an old-format marker: a branch, no sha
        self.assertStillBlocks(self.p.stop()[1])

    def test_pid_of_another_user_counts_as_alive(self):
        self.mark(pid=1)  # init: alive; kill(1, 0) is a PermissionError unless root
        self.assertWarnsWithoutBlocking(self.p.stop()[1])

    def test_dead_pid_blocks(self):
        self.mark(pid=self.dead_pid())
        code, out = self.p.stop()
        self.assertEqual(code, 0, out)
        self.assertStillBlocks(out)

    def test_old_marker_blocks_even_with_a_live_pid(self):
        self.mark(age=3601)
        self.assertStillBlocks(self.p.stop()[1])

    def test_marker_just_under_an_hour_old_still_counts(self):
        self.mark(age=3500)
        self.assertWarnsWithoutBlocking(self.p.stop()[1])

    def test_marker_dated_far_in_the_future_blocks(self):
        self.mark(age=-7200)
        self.assertStillBlocks(self.p.stop()[1])

    def test_garbage_content_blocks(self):
        sha = self.p.sha()
        for text in ("not a pid\nclaude/trabajo\n", "", "\n", f"-5\n{sha} b\n", f"0\n{sha} b\n", f"12abc\n{sha} b\n",
                     "\x00\xff garbage", f"1.5\n{sha} b\n"):
            with self.subTest(text=text):
                self.put(text)
                self.assertStillBlocks(self.p.stop()[1])

    def test_unreadable_marker_blocks(self):
        self.marker.mkdir()  # a directory where the file should be
        self.assertStillBlocks(self.p.stop()[1])

    def test_absent_marker_blocks_as_before(self):
        self.assertFalse(self.marker.exists())
        code, out = self.p.stop()
        self.assertStillBlocks(out)

    def test_marker_is_per_worktree(self):
        p = self.p
        linked, script, gitdir, sha = self.linked_worktree()
        self.assertNotEqual(gitdir, p.work / ".git")
        self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")
        # the marker of the main checkout's push does not silence the linked one, even if it lists its sha...
        self.mark(sha=sha, branch="claude/otra")
        self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")
        # ...one in the linked worktree's own git dir does...
        own = gitdir / f"gw-push-in-progress.{os.getpid()}"
        main_sha = p.sha()
        own.write_text(f"{os.getpid()}\n{sha} claude/otra\n{main_sha} claude/trabajo\n")
        self.assertWarnsWithoutBlocking(p.stop(cwd=linked, script=script)[1], "claude/otra")
        # ...and does not silence the main checkout, even though it lists the main HEAD's sha too
        self.marker.unlink()
        self.assertStillBlocks(p.stop()[1])

    def test_two_markers_in_one_worktree_do_not_hide_each_other(self):
        p = self.p
        first, second = self.p.work / ".git" / "gw-push-in-progress.11", self.p.work / ".git" / "gw-push-in-progress.22"
        self.marker.unlink() if self.marker.exists() else None
        first.write_text(f"{os.getpid()}\n{'a' * 40} claude/otra\n")  # a live push of another sha
        second.write_text(f"{os.getpid()}\n{p.sha()} claude/trabajo\n")  # the push of this HEAD, written later
        self.assertWarnsWithoutBlocking(p.stop()[1], "claude/trabajo")
        first.unlink()
        self.assertWarnsWithoutBlocking(p.stop()[1], "claude/trabajo")
        # a dead and an old marker beside the live one are skipped, not fatal
        first.write_text(f"{self.dead_pid()}\n{p.sha()} claude/x\n")
        self.assertWarnsWithoutBlocking(p.stop()[1], "claude/trabajo")
        old = time.time() - 3601
        os.utime(second, (old, old))
        self.assertStillBlocks(p.stop()[1])

    def test_orphan_or_old_marker_of_a_linked_worktree_blocks(self):
        p = self.p
        linked, script, gitdir, sha = self.linked_worktree()
        marker = gitdir / "gw-push-in-progress.4242"
        marker.write_text(f"{os.getpid()}\n{sha} claude/otra\n")
        self.assertWarnsWithoutBlocking(p.stop(cwd=linked, script=script)[1], "claude/otra")  # it is read at all
        marker.write_text(f"{self.dead_pid()}\n{sha} claude/otra\n")  # the hook died without cleaning up
        self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")
        marker.write_text(f"{os.getpid()}\n{sha} claude/otra\n")
        old = time.time() - 3601
        os.utime(marker, (old, old))
        self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")

    def test_uncommitted_changes_still_block_while_a_push_runs(self):
        self.mark()
        self.p.write("src/b.py", "y = 1\n")
        code, out = self.p.stop()
        data = self.assertBlocks(out, LOG, "1 uncommitted change")
        self.assertNotIn("git push", data["reason"])
        self.assertIn("push of this commit is in progress", data["systemMessage"])

    def test_protected_branch_note_is_unchanged_with_a_marker(self):
        p = self.p
        p.git("checkout", "-q", "main")
        p.write("src/c.py", "z = 1\n"); p.commit("on main")
        self.mark(branch="main")
        code, out = p.stop()
        data = decision(self, out)
        self.assertIn("protected branch", data["systemMessage"])
        self.assertNotIn("push of this commit is in progress", data["systemMessage"])


class CheckInProgress(PushHelpers):
    """D41: while a check of this HEAD holds the E20 lock <git common dir>/gw/check.lock (symlink to
    "pid|start|sha|log") the hook says the check is running instead of telling to push; a dead, reused or malformed
    lock counts as absent, and a check of another commit only adds a note."""

    def lock(self, target, common=None):
        path = (common or self.p.work / ".git") / "gw" / "check.lock"
        path.parent.mkdir(exist_ok=True)
        if path.is_symlink() or path.exists():
            path.unlink()
        os.symlink(target, path)
        return path

    def start(self, pid):
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True,
                             env={**os.environ, "LC_ALL": "C"}).stdout
        return " ".join(out.split())

    def live(self, log="/tmp/gw/check-abc.log", start=None, sha=None, pid=None):
        pid = os.getpid() if pid is None else pid
        sha = self.p.sha()[:12] if sha is None else sha
        return self.lock(f"{pid}|{self.start(pid) if start is None else start}|{sha}|{log}")

    def assertCheckNotice(self, out, log="/tmp/gw/check-abc.log"):
        self.assertNotIn('"block"', out)
        msg = decision(self, out).get("systemMessage", "")
        for needle in ("A check of this commit is running", f"pid {os.getpid()}", log, "wait for CHECK ok"):
            self.assertIn(needle, msg, out)
        self.assertNotIn("push of this commit is in progress", msg)

    def test_live_lock_of_this_head_replaces_the_push_reminder(self):
        self.live()
        self.assertCheckNotice(self.p.stop()[1])

    def test_dirty_run_of_this_head_counts(self):
        self.live(sha=self.p.sha()[:12] + "-dirty")
        self.assertCheckNotice(self.p.stop()[1])

    def test_full_sha_and_longer_abbreviations_of_this_head_count(self):
        # D76: compared as commits, not as 12-character strings
        for sha in (self.p.sha(), self.p.sha()[:13], self.p.sha()[:7], self.p.sha() + "-dirty"):
            with self.subTest(sha=sha):
                self.live(sha=sha)
                self.assertCheckNotice(self.p.stop()[1])

    def test_sha_that_is_not_a_commit_of_this_head_blocks(self):
        head = self.p.sha()
        other = ("0" if head[0] != "0" else "1") + head[1:]
        for sha in (other, head[:5], "zzzzzzzzzzzz", "-dirty", head[:12] + "x"):
            with self.subTest(sha=sha):
                self.live(sha=sha)
                data = self.assertBlocks(self.p.stop()[1], "1 commit", "push.sh claude/trabajo")
                self.assertIn("check of another commit or worktree is running", data["systemMessage"])

    def test_lock_of_another_sha_blocks_and_notes_it(self):
        self.live(sha="0123456789ab")
        data = self.assertBlocks(self.p.stop()[1], "1 commit", "push.sh claude/trabajo")
        for needle in ("check of another commit or worktree is running", f"pid {os.getpid()}", "0123456789ab"):
            self.assertIn(needle, data["systemMessage"])

    def test_dead_pid_is_absent(self):
        self.lock(f"{self.dead_pid()}|Mon Jan  1 00:00:00 2024|abc|/tmp/x.log")
        self.assertStillBlocks(self.p.stop()[1])

    def test_reused_pid_with_another_start_is_absent(self):
        self.live(start="Mon Jan  1 00:00:00 2001")
        self.assertStillBlocks(self.p.stop()[1])

    def test_unknown_start_is_not_proven_live(self):
        # check-green.sh proc_is: "?" only matches when ps itself cannot tell; with a working ps it is another process
        self.live(start="?")
        self.assertStillBlocks(self.p.stop()[1])

    def test_malformed_locks_are_absent(self):
        for bad in ("garbage", "12x|a|b|c", "0|a|b|c", "-5|a|b|c", "|||", f"{os.getpid()}||abc|log"):
            with self.subTest(target=bad):
                self.lock(bad)
                self.assertStillBlocks(self.p.stop()[1])

    def test_regular_file_instead_of_a_symlink_is_absent(self):
        gw = self.p.work / ".git" / "gw"
        gw.mkdir(exist_ok=True)
        (gw / "check.lock").write_text("")
        self.assertStillBlocks(self.p.stop()[1])

    def test_huge_pid_fails_closed_with_the_push_block(self):
        self.live(pid=99999999999999999999)
        code, out = self.p.stop()
        self.assertEqual(code, 0)
        self.assertStillBlocks(out)
        self.assertNotIn("failed (", out)

    def test_unreadable_lock_fails_closed_with_the_push_block(self):
        if os.geteuid() == 0:
            self.skipTest("root reads any folder")
        self.live()
        gw = self.p.work / ".git" / "gw"
        gw.chmod(0o000)
        self.addCleanup(gw.chmod, 0o755)
        code, out = self.p.stop()
        self.assertEqual(code, 0)
        self.assertStillBlocks(out)
        self.assertNotIn("failed (", out)

    def test_no_gw_dir_blocks_as_before(self):
        self.assertFalse((self.p.work / ".git" / "gw").exists())
        self.assertStillBlocks(self.p.stop()[1])

    def test_lock_and_push_marker_together_report_the_push(self):
        self.live()
        self.mark()
        data = decision(self, self.p.stop()[1])
        self.assertNotIn("decision", data)
        self.assertIn("push of this commit is in progress", data["systemMessage"])

    def test_live_lock_does_not_hide_uncommitted_changes(self):
        self.live()
        self.p.write("src/b.py", "y = 1\n")
        data = self.assertBlocks(self.p.stop()[1], LOG, "1 uncommitted change")
        self.assertIn("A check of this commit is running", data["systemMessage"])

    def test_linked_worktree_reads_the_common_dir_and_needs_its_own_sha(self):
        p = self.p
        linked, script, gitdir, sha = self.linked_worktree()
        self.assertNotEqual(gitdir, p.work / ".git")
        self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")
        self.live()  # a check of the main checkout's HEAD, in the .git shared by every worktree
        data = self.assertBlocks(p.stop(cwd=linked, script=script)[1], "claude/otra", "push.sh claude/otra")
        self.assertIn("check of another commit or worktree is running", data["systemMessage"])
        self.live(sha=sha[:12])  # a check of the linked worktree's own HEAD
        out = p.stop(cwd=linked, script=script)[1]
        self.assertCheckNotice(out)
        self.assertIn("claude/otra", out)
        self.assertFalse((gitdir / "gw").exists())  # not looked for in the per-worktree git dir


class BackgroundSubagents(PushHelpers):
    """D88: while background subagents of this session still run (read from the transcript named by the hook's
    `transcript_path`) the hook says to wait and push after, instead of blocking on unpushed commits."""

    def line(self, role, *items, stamp=None):
        entry = {"type": role, "message": {"role": role, "content": list(items)}}
        if stamp:
            entry["timestamp"] = stamp
        return json.dumps(entry) + "\n"

    def launch(self, ident, stamp=None, text=None, background=True):
        """The Agent tool_use (run_in_background) and its tool_result, as Claude Code 2.1.322 writes them."""
        given = {} if background is None else {"run_in_background": background}  # None: the call leaves it out
        use = self.line("assistant", {"type": "tool_use", "id": "t-" + ident, "name": "Agent",
                                      "input": {"prompt": "work", **given}}, stamp=stamp)
        result = self.line("user", {"type": "tool_result", "tool_use_id": "t-" + ident, "content": [
            {"type": "text", "text": text or f"Async agent launched successfully. (internal)\nagentId: {ident} "
                                              f"(internal ID)\nThe agent is working in the background."}]}, stamp=stamp)
        return use + result

    def done(self, ident, status="completed", queued=False, origin=None):
        text = f"<task-notification>\n<task-id>{ident}</task-id>\n<status>{status}</status>\n</task-notification>"
        if queued:  # the main agent was mid-turn: an attachment entry, not a user message
            return json.dumps({"type": "attachment", "attachment": {"type": "queued_command", "prompt": text}}) + "\n"
        entry = {"type": "user", "message": {"role": "user", "content": text},
                 "origin": origin or {"kind": "task-notification"}}
        return json.dumps(entry) + "\n"

    def resume(self, ident, error=False):
        use = self.line("assistant", {"type": "tool_use", "id": "u-" + ident, "name": "SendMessage",
                                      "input": {"to": ident, "message": "go on"}})
        if not error:
            return use
        return use + self.line("user", {"type": "tool_result", "tool_use_id": "u-" + ident, "is_error": True,
                                        "content": "agent not resumable"})

    def transcript(self, *lines, raw=None):
        path = self.p.tmp / "transcript.jsonl"
        path.write_bytes(raw if raw is not None else "".join(lines).encode())
        return str(path)

    def stop(self, path):
        return self.p.stop({"transcript_path": path})[1]

    def set_key(self, key, value):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg[key] = value
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("config")
        self.p.git("push", "-q", "origin", "HEAD~1:refs/heads/claude/trabajo")  # one commit stays unpushed

    def assertWaits(self, out, *ids):
        self.assertNotIn('"block"', out)
        msg = decision(self, out).get("systemMessage", "")
        for needle in ("still running", "Wait for", "push after", "push.sh claude/trabajo", *ids):
            self.assertIn(needle, msg, out)

    def test_launched_agent_replaces_the_push_block(self):
        self.assertWaits(self.stop(self.transcript(self.launch("a1"))), "a1")

    def test_notified_agent_is_not_running(self):
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1"))))

    def test_failed_and_killed_also_end_it(self):
        for status in ("failed", "killed"):
            self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1", status))))

    def test_resumed_after_notification_runs_again(self):
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), self.done("a1"), self.resume("a1"))), "a1")

    def test_notified_again_after_resume_is_finished(self):
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1"), self.resume("a1"),
                                                         self.done("a1"))))

    def test_message_to_an_unknown_id_starts_nothing(self):
        self.assertStillBlocks(self.stop(self.transcript(self.resume("zz"))))

    def test_queued_command_notification_ends_it(self):
        # D88 review 1: mid-turn the notification is an attachment entry (queued_command), not a user message
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1", queued=True))))
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), self.launch("b2"), self.done("a1", queued=True))),
                         "b2")

    def test_any_status_but_running_ends_it(self):
        for status in ("stopped", "error", "cancelled"):
            self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1", status))))
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), self.done("a1", "running"))), "a1")

    def test_launch_text_must_start_with_the_mark_and_only_the_first_id_counts(self):
        # D88 review 2: ids that appear in a file read from another transcript are not launches
        other = "x\nAsync agent launched successfully.\nagentId: foreign"
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1", text=other), self.done("a1"))))
        two = "Async agent launched successfully.\nagentId: a1\nagentId: foreign"
        out = self.stop(self.transcript(self.launch("a1", text=two)))
        self.assertIn("a1", out)
        self.assertNotIn("foreign", out)

    def test_launch_needs_its_background_agent_tool_use(self):
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1", background=False))))
        result_only = "".join(self.launch("a1").splitlines(True)[1:])
        self.assertStillBlocks(self.stop(self.transcript(result_only)))

    def test_agent_call_without_the_key_counts_when_it_was_launched(self):
        # E181: Claude Code launches in the background by default, so most calls carry no run_in_background
        launch = self.launch("a1", background=None)
        self.assertNotIn("run_in_background", launch)
        self.assertWaits(self.stop(self.transcript(launch)), "a1")
        self.assertStillBlocks(self.stop(self.transcript(launch, self.done("a1"))))
        report = self.launch("a1", background=None, text="DONE: whole\nagentId: a1")  # it ran in the foreground
        self.assertStillBlocks(self.stop(self.transcript(report)))

    def test_old_launch_expires_and_zero_means_never(self):
        old = "2026-01-01T00:00:00.000Z"
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1", stamp=old))))
        self.assertWaits(self.stop(self.transcript(self.launch("a1", stamp=None))), "a1")  # no timestamp: no expiry
        fresh = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        self.assertWaits(self.stop(self.transcript(self.launch("a1", stamp=fresh))), "a1")
        self.set_key("stopSubagentMaxAge", 0)
        self.assertWaits(self.stop(self.transcript(self.launch("a1", stamp=old))), "a1")

    def test_pasted_notification_does_not_end_it(self):
        pasted = self.done("a1", origin={"kind": "human"})
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), pasted)), "a1")

    def test_failed_resume_does_not_restart_it(self):
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.done("a1"),
                                                         self.resume("a1", error=True))))
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), self.done("a1"), self.resume("a1"))), "a1")

    def test_resume_after_a_notification_seen_without_its_launch(self):
        self.assertWaits(self.stop(self.transcript(self.done("a1"), self.resume("a1"))), "a1")

    def test_huge_size_neither_allocates_nor_crashes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("before_stop_under_test", ROOT / "scripts" / SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        path = self.transcript(self.launch("a1"))
        self.assertEqual(mod.running_subagents(path, 1 << 40), ["a1"])  # reads the file, not the size asked for
        self.assertEqual(mod.running_subagents(path, 1 << 70), ["a1"])
        self.assertIn('"maximum": 67108864', (ROOT / "schema" / "gw.schema.json").read_text())
        self.set_key("stopTranscriptBytes", 1 << 40)  # above the schema maximum: invalid config, a warning only
        code, out = self.p.stop({"transcript_path": path})
        self.assertEqual(code, 0, out)
        self.assertIn("gw.json is invalid", out)

    def test_tail_starting_right_after_a_newline_keeps_its_first_line(self):
        launch = self.launch("a1")
        first = launch.splitlines(True)[0]
        rest = launch[len(first):]
        path = self.transcript(raw=("x" * 40 + "\n" + first + rest).encode())
        # a tail of exactly first+rest begins right after the newline: nothing is lost
        self.set_key("stopTranscriptBytes", len(first + rest))
        self.assertWaits(self.stop(path), "a1")

    def test_several_agents_wait_until_the_last_one_ends(self):
        path = self.transcript(self.launch("a1"), self.launch("b2"), self.done("a1"))
        out = self.stop(path)
        self.assertWaits(out, "b2")
        self.assertIn("1 background subagent of this session is", out)
        # the id list, not the bare id: the temp path can hold "a1" (gw-parar-mqe_xa1y failed once)
        self.assertIn("still running (b2)", decision(self, out)["systemMessage"])
        out = self.stop(self.transcript(self.launch("a1"), self.launch("b2")))
        self.assertIn("2 background subagents of this session are", out)
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"), self.launch("b2"), self.done("a1"),
                                                         self.done("b2"))))

    def test_background_bash_does_not_count(self):
        bash = self.line("user", {"type": "tool_result", "tool_use_id": "t", "content":
                                  "Command running in background with ID: bx1."})
        self.assertStillBlocks(self.stop(self.transcript(bash)))

    def test_a_notification_quoted_in_a_tool_result_does_not_end_it(self):
        quoted = self.line("user", {"type": "tool_result", "tool_use_id": "t", "content": [
            {"type": "text", "text": "<task-notification><task-id>a1</task-id><status>completed</status>"}]})
        self.assertWaits(self.stop(self.transcript(self.launch("a1"), quoted)), "a1")

    def test_no_transcript_path_blocks_as_before(self):
        self.assertStillBlocks(self.p.stop()[1])

    def test_unreadable_or_odd_transcripts_block_as_before(self):
        for path in (str(self.p.tmp / "missing.jsonl"), str(self.p.tmp), "", 5, None):
            self.assertStillBlocks(self.p.stop({"transcript_path": path})[1])
        junk = self.transcript(raw=b"agentId not json\n\xff\xfe{\n" + b'{"message": 3}\n[1]\n"agentId"\n')
        self.assertStillBlocks(self.stop(junk))

    def test_only_the_tail_of_a_huge_transcript_is_read(self):
        filler = self.line("user", {"type": "text", "text": "x" * 1000}) * 5000  # about 5 MB
        # the launch is far before the tail (and its notification never comes): not seen, so it blocks
        self.assertStillBlocks(self.stop(self.transcript(self.launch("old"), filler)))
        # a launch inside the tail is seen even after the cut of its first, partial line
        self.assertWaits(self.stop(self.transcript(filler, self.launch("new"))), "new")

    def test_a_cut_first_line_is_dropped(self):
        launch = self.launch("a1")
        cut = launch[len(launch) // 2:]  # as if the tail began in the middle of it
        self.assertStillBlocks(self.stop(self.transcript(raw=cut.encode())))

    def test_zero_bytes_turns_the_look_off(self):
        self.set_key("stopTranscriptBytes", 0)
        self.assertStillBlocks(self.stop(self.transcript(self.launch("a1"))))

    def test_protected_branch_is_unchanged(self):
        self.p.git("checkout", "-q", "main")
        self.p.git("merge", "-q", "--ff-only", "claude/trabajo")
        out = self.stop(self.transcript(self.launch("a1")))
        self.assertNotIn('"block"', out)
        msg = decision(self, out)["systemMessage"]
        self.assertIn("protected branch", msg)
        self.assertNotIn("background subagent", msg)

    def test_uncommitted_changes_still_block(self):
        self.p.git("push", "-q")
        self.p.write("src/b.py", "y = 1\n")
        self.assertBlocks(self.stop(self.transcript(self.launch("a1"))), "uncommitted change", LOG)

    def test_a_push_in_progress_message_wins(self):
        self.mark()
        out = self.stop(self.transcript(self.launch("a1")))
        self.assertIn("push of this commit is in progress", out)
        self.assertNotIn("background subagent", out)


class ReminderNotGate(Base):
    """Without what it needs, the hook warns (systemMessage) and lets Claude stop."""

    def assertWarns(self, code, out, *needles):
        self.assertEqual(code, 0, out)
        data = decision(self, out)
        self.assertNotIn("decision", data, out)
        message = data.get("systemMessage", "")
        self.assertIn("doctor.py", message, out)
        self.assertIn(str(self.p.scripts / "doctor.py"), message, out)
        for needle in needles:
            self.assertIn(needle, message, out)

    def test_not_a_git_repo(self):
        scripts = self.tmp / "loose" / "scripts"
        scripts.mkdir(parents=True)
        for name in (SCRIPT, "config.py"):
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        elsewhere = self.tmp / "nogit"
        elsewhere.mkdir()
        code, out = self.p.stop(cwd=elsewhere, script=scripts / SCRIPT)
        self.assertEqual(code, 0, out)
        data = decision(self, out)
        self.assertNotIn("decision", data, out)
        self.assertIn("not inside a git repository", data["systemMessage"])
        self.assertIn(str(scripts / "doctor.py"), data["systemMessage"])

    def test_no_config(self):
        p = self.p
        (p.work / ".claude" / "gw.json").unlink()
        p.write("src/a.py", "x = 1\n")  # would block with a config
        code, out = p.stop()
        self.assertWarns(code, out, "gw.json")

    def test_invalid_config(self):
        p = self.p
        (p.work / ".claude" / "gw.json").write_text("{ nope")
        p.write("src/a.py", "x = 1\n")
        code, out = p.stop()
        self.assertWarns(code, out, "invalid JSON")

    def test_git_error(self):
        p = self.p
        p.write("src/a.py", "x = 1\n")
        (p.work / ".git" / "index").write_text("garbage, not an index")  # `git status` fails
        code, out = p.stop()
        self.assertWarns(code, out, "git status")

    def test_unreadable_stdin(self):
        p = self.p
        p.write("src/a.py", "x = 1\n")
        for stdin in ("this is not json", "[1, 2]", ""):
            with self.subTest(stdin=stdin):
                code, out = p.stop(stdin=stdin)
                self.assertWarns(code, out, "stdin")

    def test_no_remote_warns_instead_of_blocking(self):
        p = self.p
        p.git("remote", "remove", "origin")
        p.write("src/a.py", "x = 1\n"); p.commit("nowhere to push")
        code, out = p.stop()
        self.assertWarns(code, out, "remote")


class Plugin(Base):
    def test_runs_from_the_plugin_folder_on_the_projects_repo(self):
        plugin = self.tmp / "plugin"
        (plugin / "scripts").mkdir(parents=True)
        (plugin / "schema").mkdir()
        for name in (SCRIPT, "config.py"):
            shutil.copy2(ROOT / "scripts" / name, plugin / "scripts" / name)
        shutil.copy2(ROOT / "schema" / "gw.schema.json", plugin / "schema" / "gw.schema.json")
        p = self.p
        p.write("src/a.py", "x = 1\n")
        code, out = p.stop(cwd=p.work, script=plugin / "scripts" / SCRIPT)
        self.assertBlocks(out, LOG)


class Wiring(unittest.TestCase):
    """The hook is registered where the other workflow hooks are."""

    def commands(self, path):
        data = json.loads((ROOT / path).read_text())
        return [h["command"] for e in data["hooks"].get("Stop", []) for h in e["hooks"]
                if "before-stop.py" in h["command"]]

    def test_plugin_hooks(self):
        cmds = self.commands("hooks/hooks.json")
        self.assertEqual(len(cmds), 1, cmds)
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}"/scripts/before-stop.py', cmds[0])
        self.assertTrue(cmds[0].startswith("python3 "), cmds[0])

    def test_metrics_is_a_second_stop_hook(self):
        for path, base in (("hooks/hooks.json", '"${CLAUDE_PLUGIN_ROOT}"/scripts'),
                           ("templates/claude/settings.json", '"$CLAUDE_PROJECT_DIR"/.claude/gw/scripts')):
            data = json.loads((ROOT / path).read_text())
            cmds = [h["command"] for e in data["hooks"]["Stop"] for h in e["hooks"]]
            self.assertEqual(cmds[-1], f"python3 {base}/metrics.py record", cmds)

    def test_settings_template(self):
        cmds = self.commands("templates/claude/settings.json")
        self.assertEqual(len(cmds), 1, cmds)
        self.assertIn('"$CLAUDE_PROJECT_DIR"/.claude/gw/scripts/before-stop.py', cmds[0])
        self.assertTrue(cmds[0].startswith("python3 "), cmds[0])


class NearCompaction(Base):  # B31: the Stop hook blocks once per stretch before the next compaction
    REASON = ("Context at 94 % of the compaction cutoff (150,000 of 160,000 tokens) and the task's compaction budget "
              "is already spent (0 of 0): the next compaction passes it; close the step now: update the log, commit "
              "and push, then recommend /clear to the user.")

    def setUp(self):
        super().setUp()
        for name in ("context_guard.py", "recover.py"):
            shutil.copy2(ROOT / "scripts" / name, self.p.scripts / name)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["contextGuard"] = {"window": 200000}  # a known window (context_guard.window_known)
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write(LOG, "log\nCompaction budget: 0\n" + "l" * 350000 + "\n")  # the log weighs most: /clear helps
        self.p.commit("log with a budget")
        self.p.work_branch()
        usage = {"input_tokens": 10, "cache_creation_input_tokens": 149890, "cache_read_input_tokens": 100}
        self.transcript = self.tmp / "s.jsonl"
        self.transcript.write_text(json.dumps({"type": "assistant", "message": {"model": "claude-sonnet-5-5",
                                                                                 "usage": usage}}) + "\n")

    def stop(self, **extra):
        return self.p.stop(dict({"transcript_path": str(self.transcript)}, **extra))

    def test_blocks_once_per_stretch_with_the_reason_for_claude(self):
        code, out = self.stop()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.assertBlocks(out)["reason"], self.REASON)
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertNotIn("compaction cutoff", out)

    def test_two_sessions_in_one_worktree_do_not_overwrite_each_other(self):
        other = self.tmp / "other.jsonl"
        shutil.copy2(self.transcript, other)
        self.assertEqual(self.assertBlocks(self.stop()[1])["reason"], self.REASON)  # session A
        code, out = self.p.stop({"transcript_path": str(other)})  # session B, its own stretch
        self.assertEqual(self.assertBlocks(out)["reason"], self.REASON)
        for path in (self.transcript, other):  # each said once: neither forgot the other's
            code, out = self.p.stop({"transcript_path": str(path)})
            self.assertLetsStop(code, out)
            self.assertNotIn("compaction cutoff", out)
        gitdir = self.p.git("rev-parse", "--absolute-git-dir").stdout.strip()
        marker = (Path(gitdir) / "gw-context-warn").read_text().splitlines()
        self.assertEqual([json.loads(l)["transcript"] for l in marker], [str(self.transcript), str(other)])

    def test_stop_hook_active_never_blocks_nor_spends_the_stretch(self):
        code, out = self.stop(stop_hook_active=True)
        self.assertLetsStop(code, out)
        self.assertNotIn("compaction cutoff", out)
        self.assertEqual(self.assertBlocks(self.stop()[1])["reason"], self.REASON)

    def test_joins_the_other_blocks_on_its_own_line(self):
        self.p.write("work.txt", "x")
        self.p.commit("unpushed")
        reason = self.assertBlocks(self.stop()[1])["reason"]
        lines = reason.split("\n")
        self.assertEqual(len(lines), 2, reason)
        self.assertIn("has 1 commit not pushed", lines[0])
        self.assertEqual(lines[1], self.REASON)
        reason = self.assertBlocks(self.stop()[1])["reason"]  # the push block stays, the context one is said once
        self.assertNotIn("compaction cutoff", reason)

    def test_missing_transcript_is_silent(self):
        code, out = self.p.stop({"transcript_path": str(self.tmp / "nope.jsonl")})
        self.assertLetsStop(code, out)
        self.assertNotIn("compaction cutoff", out)
        self.assertNotIn("could not check", out)

    def test_without_context_guard_is_silent(self):
        (self.p.scripts / "context_guard.py").unlink()
        self.p.commit("no context_guard.py")
        self.p.git("push", "-q")
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertNotIn("compaction cutoff", out)
        self.assertNotIn("could not check", out)


class StopKeys(Base):
    """A13: the values of the Stop hook that were literals are keys of .claude/gw.json (stopSeverity, stopGitTimeout,
    stopPushMarkerMaxAge, hookStdinWait); each case checks today's behaviour by default and the change when set."""

    def set_keys(self, **keys):
        """Set top-level keys of .claude/gw.json, commit and push it (the branch stays level with its upstream)."""
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(keys)
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("config")
        self.p.git("push", "-q", "origin", "HEAD")

    def unpushed(self):
        self.p.work_branch()
        self.p.write("src/a.py", "x = 1\n"); self.p.commit("local only")

    def test_severity_unpushed_blocks_by_default_and_only_warns_when_set(self):
        self.p.work_branch()
        self.set_keys(stopSeverity={"unpushed": "warn"})  # logRequired is filled from the schema
        self.p.write("src/a.py", "x = 1\n"); self.p.commit("local only")
        code, out = self.p.stop()
        self.assertLetsStop(code, out)
        message = decision(self, out).get("systemMessage", "")
        for needle in ("1 commit", "claude/trabajo", "push.sh claude/trabajo"):
            self.assertIn(needle, message, out)
        self.assertNotIn("decision", decision(self, out), out)
        self.p.write("src/b.py", "y = 1\n")  # logRequired is still "block"
        self.assertBlocks(self.p.stop()[1], LOG)

    def test_severity_log_required_blocks_by_default_and_only_warns_when_set(self):
        self.p.work_branch()
        self.p.write("src/a.py", "x = 1\n")
        self.assertBlocks(self.p.stop()[1], LOG, "1 uncommitted change")
        self.p.git("stash", "-q", "-u")
        self.set_keys(stopSeverity={"logRequired": "warn"})
        self.p.write("src/a.py", "x = 1\n")
        code, out = self.p.stop()
        self.assertLetsStop(code, out)
        message = decision(self, out).get("systemMessage", "")
        for needle in (LOG, "1 uncommitted change", "git add", "git commit"):
            self.assertIn(needle, message, out)
        self.p.commit("local only")  # unpushed stays "block"
        self.assertBlocks(self.p.stop()[1], "1 commit", "push.sh claude/trabajo")

    def test_severity_bad_value_is_an_invalid_config_that_only_warns(self):
        self.unpushed()
        self.set_keys(stopSeverity={"unpushed": "off"})
        code, out = self.p.stop()
        self.assertLetsStop(code, out)
        message = decision(self, out).get("systemMessage", "")
        self.assertIn("gw.json is invalid", message)  # the reason (the key and why) is config.py validate's, test_config.py

    def fake_slow_git(self, seconds):
        """A PATH folder whose `git` waits `seconds` and then runs the real one: (env for p.run)."""
        folder = self.p.tmp / "slowbin"
        folder.mkdir(exist_ok=True)
        (folder / "git").write_text(f"#!/bin/sh\nsleep {seconds}\nexec {shutil.which('git')} \"$@\"\n")
        (folder / "git").chmod(0o755)
        return {"PATH": f"{folder}:{os.environ['PATH']}"}

    def test_git_timeout_default_waits_for_a_slow_git_and_a_short_one_warns(self):
        self.p.work_branch()
        self.p.write("src/a.py", "x = 1\n"); self.p.commit("local only")
        env = self.fake_slow_git(2)
        script = str(self.p.scripts / SCRIPT)
        payload = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False})
        code, out = self.p.run("python3", script, stdin=payload, env=env)  # 30 s: a 2 s git is fine
        self.assertBlocks(out, "1 commit", "push.sh claude/trabajo")
        self.set_keys(stopGitTimeout=1)
        code, out = self.p.run("python3", script, stdin=payload, env=env)
        self.assertLetsStop(code, out)
        message = decision(self, out).get("systemMessage", "")
        self.assertIn("could not check everything", message)
        self.assertIn("timed out after 1", message)

    def test_git_timeout_out_of_range_is_an_invalid_config(self):
        self.unpushed()
        self.set_keys(stopGitTimeout=0)
        code, out = self.p.stop()
        self.assertLetsStop(code, out)
        self.assertIn("gw.json is invalid", decision(self, out).get("systemMessage", ""))

    def test_push_marker_max_age_default_is_an_hour_and_a_longer_one_keeps_the_marker(self):
        self.unpushed()
        marker = self.p.work / ".git" / "gw-push-in-progress.1"
        old = time.time() - 3601

        def mark_old():
            marker.write_text(f"{os.getpid()}\n{self.p.sha()} claude/trabajo\n")
            os.utime(marker, (old, old))
        mark_old()
        out = self.p.stop()[1]
        self.assertBlocks(out, "1 commit", "push.sh claude/trabajo")
        self.assertNotIn("push of this commit is in progress", out)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        self.p.write(".claude/gw.json", json.dumps(dict(cfg, stopPushMarkerMaxAge=7200)))
        self.p.commit("config")  # not pushed, like the commit above
        mark_old()
        out = self.p.stop()[1]
        self.assertNotIn('"block"', out)
        self.assertIn("push of this commit is in progress", decision(self, out).get("systemMessage", ""))

    def test_push_marker_max_age_zero_is_an_invalid_config(self):
        self.unpushed()
        self.set_keys(stopPushMarkerMaxAge=0)
        out = self.p.stop()[1]
        self.assertIn("gw.json is invalid", decision(self, out).get("systemMessage", ""))

    def silent_stdin(self, **keys):
        """Seconds the hook takes when nothing ever arrives on its stdin, and its output."""
        if keys:
            self.set_keys(**keys)
        proc = subprocess.Popen([sys.executable, str(self.p.scripts / SCRIPT)], cwd=self.p.work, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True)
        began = time.monotonic()
        try:
            out = proc.stdout.read()
        finally:
            elapsed = time.monotonic() - began
            proc.stdin.close()
            proc.stdout.close()
            proc.wait()
        return elapsed, out

    def test_hook_stdin_wait_default_is_three_seconds_and_a_set_value_changes_it(self):
        elapsed, out = self.silent_stdin()
        self.assertGreaterEqual(elapsed, 2.5, out)
        self.assertIn("could not read the hook JSON on stdin", out)
        elapsed, out = self.silent_stdin(hookStdinWait=0.1)
        self.assertLess(elapsed, 2.0, out)
        self.assertIn("could not read the hook JSON on stdin", out)

    def test_hook_stdin_wait_bad_value_gives_the_default(self):
        self.set_keys(hookStdinWait=0)
        got = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import config; "
                              "print(config.hook_stdin_wait(sys.argv[2]))", str(ROOT / "scripts"), str(self.p.work)],
                             capture_output=True, text=True)
        self.assertEqual(got.stdout.strip(), "3.0", got.stderr)


class ClearAfterTask(Base):  # E66: blocks once per closed task when the stretch's conversation is long
    def setUp(self):
        super().setUp()
        for name in ("context_guard.py", "recover.py", "roadmap.py"):
            shutil.copy2(ROOT / "scripts" / name, self.p.scripts / name)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["contextGuard"] = {"cutoff": 100000}
        cfg["measure"] = {"minCalls": 2}  # E151: the notice stays silent below measure.minCalls calls
        cfg["roadmapFiles"] = [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}]
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write("docs/roadmap.md", "| Id | Task | Status |\n|---|---|---|\n| E1 | one | open |\n")
        self.p.commit("roadmap")
        self.p.work_branch()
        self.p.write("docs/roadmap.md", "| Id | Task | Status |\n|---|---|---|\n| E1 | one | done |\n")
        self.p.commit("close E1")
        self.transcript = self.tmp / "s.jsonl"
        lines = []
        for tokens, stamp in ((10000, "2000-01-01T00:00:00Z"), (40000, "")):
            usage = {"input_tokens": 10, "cache_creation_input_tokens": tokens - 110, "cache_read_input_tokens": 100}
            lines.append(json.dumps({"type": "assistant", "timestamp": stamp,
                                     "message": {"model": "claude-sonnet-5-5", "usage": usage}}))
        self.transcript.write_text("\n".join(lines) + "\n")

    def stop(self):
        return self.p.stop({"transcript_path": str(self.transcript)})

    def test_waits_for_the_push_then_blocks_once(self):
        reason = self.assertBlocks(self.stop()[1])["reason"]
        self.assertIn("has 1 commit not pushed", reason)
        self.assertNotIn("Task E1 closed", reason)
        self.p.git("push", "-q")
        reason = self.assertBlocks(self.stop()[1])["reason"]
        self.assertTrue(reason.startswith("Task E1 closed in this stretch and the conversation since its start "
                                          "weighs 30,000 tokens"), reason)
        self.assertIn("ask the user for /clear in one line", reason)
        code, out = self.stop()
        self.assertLetsStop(code, out)
        gitdir = self.p.git("rev-parse", "--absolute-git-dir").stdout.strip()
        self.assertTrue((Path(gitdir) / "gw-clear-warn").is_file())

    def test_no_request_with_uncommitted_changes(self):
        self.p.git("push", "-q")
        self.p.write(LOG, "log edited, not committed\n")  # the log is among the changes: nothing else to say
        code, out = self.stop()
        self.assertLetsStop(code, out)
        gitdir = self.p.git("rev-parse", "--absolute-git-dir").stdout.strip()
        self.assertFalse((Path(gitdir) / "gw-clear-warn").exists())
        self.p.git("checkout", "--", LOG)
        self.assertIn("Task E1 closed", self.assertBlocks(self.stop()[1])["reason"])


class CiPending(Base):
    """B57: a pushed HEAD whose CI has no verdict yet blocks once per commit with the order to schedule the check; a
    stub ci-status.py (the real one reads GitHub) answers from the file `ci-answer` next to it."""

    STUB = (
        "import json, os, sys, time\n"
        "text = open(%r).read()\n"
        "for i, a in enumerate(sys.argv):\n"  # E136: `--sha X` answers from `ci-answer-<X[:7]>` when that file exists
        "    sib = %r + '-' + sys.argv[i + 1][:7] if a == '--sha' and i + 1 < len(sys.argv) else ''\n"
        "    if sib and os.path.exists(sib):\n"
        "        text = open(sib).read()\n"
        "if text.startswith('sleep '):\n"
        "    open(%r + '-ready', 'w').close()\n"  # E136: tells a test the stub is up
        "    time.sleep(float(text.split()[1]))\n"
        "    text = '{\"state\": \"pending\"}'\n"
        "if text.startswith('crash'):\n"
        "    print('boom', file=sys.stderr); sys.exit(3)\n"
        "print(text)\n"
    )

    def setUp(self):
        super().setUp()
        self.p.work_branch()  # pushed and level with its upstream: the rule a. has nothing to say
        self.answer_file = self.tmp / "ci-answer"  # outside the repo: changing it leaves the tree clean
        self.p.write(".claude/gw/scripts/ci-status.py", self.STUB % (str(self.answer_file), str(self.answer_file), str(self.answer_file)))
        self.p.commit("ci-status stub")
        self.p.git("push", "-q")
        self.answer("pending")

    def answer(self, state, error=None):
        text = state if state.startswith(("sleep", "crash")) else json.dumps({"state": state, "error": error})
        self.answer_file.write_text(text)

    def mark(self):
        gitdir = self.p.git("rev-parse", "--absolute-git-dir").stdout.strip()
        return Path(gitdir) / "gw-ci-warn"

    def set_keys(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(keys)
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("config")
        self.p.git("push", "-q", "origin", "HEAD")

    def stop(self):
        return self.p.stop()  # no transcript: the E66 /clear request stays out of the way

    def test_pending_blocks_once_per_commit_with_the_order_to_schedule_it(self):
        reason = self.assertBlocks(self.stop()[1], "is pushed but its CI is still queued or running", "send_later",
                                   "ScheduleWakeup", "Monitor", "ci-status.py --failed", "ci-status.py --json")["reason"]
        self.assertIn(self.p.git("rev-parse", "HEAD").stdout.strip()[:12], reason)
        self.assertIn(self.p.git("rev-parse", "HEAD").stdout.strip(), self.mark().read_text())
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "", "the same commit is not warned twice")
        self.p.write("src/a.py", "x = 1\n"); self.p.commit("next")
        self.p.git("push", "-q")
        self.assertBlocks(self.stop()[1], "still queued or running")  # a new commit, a new warning

    def test_a_head_that_touches_only_ignored_paths_asks_for_no_ci(self):
        # E101: check.yml's push `paths-ignore` (flow or block list) and the ledger start no run: nothing to wait for.
        for ignore in ("    paths-ignore: [notes/**, 'docs/ignored.md']\n", "    paths-ignore:\n      - notes/**\n      - docs/ignored.md\n"):
            with self.subTest(ignore=ignore):
                self.p.write(".github/workflows/check.yml", "on:\n  push:\n    branches-ignore: [main]\n" + ignore)
                self.p.commit("ci"); self.p.git("push", "-q")
                self.mark().unlink(missing_ok=True)
                self.p.write("docs/ignored.md", ignore); self.p.commit("only ignored")
                self.p.git("push", "-q")
                code, out = self.stop()
                self.assertLetsStop(code, out)
                self.assertEqual(out.strip(), "", "an ignored-only HEAD runs no CI")
                self.p.write("docs/ignored.md", "x\n"); self.p.write("src/a.py", ignore); self.p.commit("code too")
                self.p.git("push", "-q")
                self.assertBlocks(self.stop()[1], "still queued or running")
        # The ledger is ignored only when check.yml lists it: this check.yml (branches-ignore only) runs on it.
        self.p.write(".github/workflows/check.yml", "on:\n  push:\n    branches-ignore: [main]\n")
        self.p.commit("ci"); self.p.git("push", "-q")
        self.mark().unlink(missing_ok=True)
        self.p.write("docs/metrics/ledger.jsonl", "{}\n"); self.p.commit("ledger"); self.p.git("push", "-q")
        self.assertBlocks(self.stop()[1], "still queued or running")
        # GitHub applies paths-ignore to the whole push: a code commit plus an ignored-only one still runs.
        self.p.write(".github/workflows/check.yml", "on:\n  push:\n    paths-ignore: [notes/**]\n")
        self.p.commit("ci"); self.p.git("push", "-q")
        self.mark().unlink(missing_ok=True)
        self.p.write("src/b.py", "y = 1\n"); self.p.commit("code")
        self.p.write("notes/n.md", "n\n"); self.p.commit("notes only")
        self.p.git("push", "-q")
        self.assertBlocks(self.stop()[1], "still queued or running")
        self.mark().unlink(missing_ok=True)
        self.p.write("notes/m.md", "m\n"); self.p.commit("notes again"); self.p.git("push", "-q")
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "", "a push of ignored paths only runs no CI")

    def test_a_verdict_does_not_block_and_is_read_once(self):
        for state in ("green", "red", "none"):
            self.mark().unlink(missing_ok=True)
            self.answer(state)
            code, out = self.stop()
            self.assertLetsStop(code, out)
            self.assertEqual(out.strip(), "", f"{state}: nothing to say")
            sha = self.p.git("rev-parse", "HEAD").stdout.strip()
            self.assertIn(f"{sha} {state}", self.mark().read_text(), "D179: a verdict is remembered")
            self.answer("pending")  # would block if ci-status.py ran again
            code, out = self.stop()
            self.assertEqual(out.strip(), "", f"{state}: D179, not asked again for the same commit")

    def test_none_is_pending_when_the_ci_runs_on_push(self):
        self.p.write(".github/workflows/check.yml", "on: push\n")
        self.p.commit("ci"); self.p.git("push", "-q")
        self.answer("none")
        self.assertBlocks(self.stop()[1], "still queued or running")
        self.mark().unlink()
        self.set_keys(ciOnPush=False)  # check.yml only on pull requests: none is no CI
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")

    def test_head_not_on_its_upstream_is_not_pushed(self):
        # D179: a fast-forward to a commit already on origin/<protected> leaves rule a. silent, but @{u} lacks it
        self.p.git("checkout", "-q", "main")
        self.p.git("merge", "-q", "--ff-only", "claude/trabajo")
        self.p.write("src/m.py", "m = 1\n"); self.p.commit("on main")
        self.p.git("push", "-q", "origin", "main")
        self.p.git("checkout", "-q", "claude/trabajo")
        self.p.git("merge", "-q", "--ff-only", "origin/main")
        code, out = self.stop()
        self.assertNotIn("still queued or running", out)
        self.assertFalse(self.mark().exists())

    def test_unpushed_commits_are_rule_a_and_not_this(self):
        self.p.write("src/a.py", "x = 1\n"); self.p.commit("local only")
        reason = self.assertBlocks(self.stop()[1], "1 commit not pushed")["reason"]
        self.assertNotIn("CI", reason)
        self.assertFalse(self.mark().exists())

    def test_stop_hook_active_never_blocks(self):
        code, out = self.p.stop({"stop_hook_active": True})
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")
        self.assertFalse(self.mark().exists())

    def test_a_failed_read_is_a_warning_not_a_block(self):
        for answer, needle in (("error", "could not be read: no token"), ("crash", "gave no readable answer (boom)")):
            self.answer(answer, "no token")
            code, out = self.stop()
            self.assertLetsStop(code, out)
            message = decision(self, out)["systemMessage"]
            self.assertIn("could not check everything", message)
            self.assertIn(needle, message)
            code, out = self.stop()
            if answer == "error":  # D179: an error is reported once per commit
                self.assertNotIn("could not be read", out)
                self.mark().unlink()


    def test_a_slow_ci_status_times_out_into_a_warning(self):
        self.set_keys(stopCiTimeout=1)
        self.answer("sleep 30")
        started = time.time()
        code, out = self.stop()
        self.assertLess(time.time() - started, 20)
        self.assertLetsStop(code, out)
        self.assertIn("took more than 1 s (stopCiTimeout", decision(self, out)["systemMessage"])
        self.assertFalse(self.mark().exists())

    def test_no_ci_status_script_is_silent(self):
        self.p.git("rm", "-q", ".claude/gw/scripts/ci-status.py")
        self.p.commit("no ci-status.py")
        self.p.git("push", "-q")
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")

    def test_severity_warn_says_it_every_time_and_off_does_not_look(self):
        self.set_keys(stopSeverity={"ciPending": "warn"})
        for _ in range(2):
            code, out = self.stop()
            self.assertLetsStop(code, out)
            self.assertIn("still queued or running", decision(self, out)["systemMessage"])
        self.assertFalse(self.mark().exists())
        self.set_keys(stopSeverity={"ciPending": "off"})
        self.answer_file.unlink()  # a stub that would crash if it ran
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "")

    # E136: no reminder while a `ci-status.py --wait` already reads this CI, or a newer commit is already green.

    def waiter(self, *args, script=None, cwd=None):
        """A live stub `ci-status.py --wait <args>` (it sleeps on the answer file), killed on cleanup."""
        script = script or str(self.p.scripts / "ci-status.py")
        ready = Path(str(self.answer_file) + "-ready")
        ready.unlink(missing_ok=True)
        self.answer_file.write_text("sleep 60")
        proc = subprocess.Popen([sys.executable, script, "--wait", *args], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, cwd=str(cwd or self.tmp))
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        waits.wait_for(ready.exists)  # the stub has read its answer: the file can change back
        self.assertTrue(ready.exists(), "the stub waiter did not start")
        self.answer("pending")
        return proc

    def head(self):
        return self.p.git("rev-parse", "HEAD").stdout.strip()

    def assertQuiet(self, msg):
        code, out = self.stop()
        self.assertLetsStop(code, out)
        self.assertEqual(out.strip(), "", msg)
        self.assertFalse(self.mark().exists() and self.head() in self.mark().read_text(), "a silence is not remembered")

    def test_a_live_waiter_of_this_repo_and_commit_silences_the_reminder(self):
        sha = self.head()
        for args in (["--root", str(self.p.work), "--sha", sha], ["--sha", sha[:12]],  # no --root: its script is here
                     ["--root=" + str(self.p.work), "--sha=" + sha]):
            with self.subTest(args=args):
                proc = self.waiter(*args)
                self.assertQuiet("a waiter of this repo and commit already reads the CI")
                proc.kill(); proc.wait()
        self.assertBlocks(self.stop()[1], "still queued or running")  # no waiter left: as before

    @unittest.skipUnless(os.path.isdir("/proc/self"), "the waiter's cwd is read from /proc")
    def test_a_relative_root_is_read_against_the_waiters_cwd(self):
        sha = self.head()
        other = self.tmp / "other"
        other.mkdir()
        proc = self.waiter("--root", ".", "--sha", sha, cwd=self.p.work)
        self.assertQuiet("--root . of a waiter that runs in this repo")
        proc.kill(); proc.wait()
        self.mark().unlink(missing_ok=True)
        proc = self.waiter("--root", ".", "--sha", sha, cwd=other)  # the hook's cwd is this repo: not the waiter's
        self.assertBlocks(self.stop()[1], "still queued or running")
        proc.kill(); proc.wait()

    def test_a_waiter_of_another_repo_or_commit_or_without_sha_or_wait_does_not_silence(self):
        other = self.tmp / "other"
        other.mkdir()
        sha = self.head()
        cases = (["--root", str(other), "--sha", sha],  # another repo
                 ["--root", str(self.p.work), "--sha", "0123456789ab"],  # another commit
                 ["--root", str(self.p.work)],  # no --sha: it resolved HEAD when it started, maybe an older one
                 ["--root", str(self.p.work), "--branch", "claude/trabajo"],  # resolved at start too
                 ["--root", str(self.p.work), "--sha", sha, "--repo", "someone/else"],  # another GitHub repo
                 ["--root", str(self.p.work), "--sha", sha[:5]])  # a prefix too short to mean anything
        for args in cases:
            with self.subTest(args=args):
                self.mark().unlink(missing_ok=True)
                proc = self.waiter(*args)
                self.assertBlocks(self.stop()[1], "still queued or running")
                proc.kill(); proc.wait()
        self.mark().unlink(missing_ok=True)
        ready = Path(str(self.answer_file) + "-ready")
        ready.unlink(missing_ok=True)
        self.answer("sleep 60")
        json_run = subprocess.Popen([sys.executable, str(self.p.scripts / "ci-status.py"), "--json", "--sha", sha,
                                     "--root", str(self.p.work)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(json_run.wait)
        self.addCleanup(json_run.kill)
        waits.wait_for(ready.exists)
        self.answer("pending")
        self.assertBlocks(self.stop()[1], "still queued or running")  # a reader that does not --wait waits for nothing

    def test_a_zombie_or_a_line_that_is_not_a_wait_is_not_a_waiter(self):
        mod = self.load_hook()
        self.assertEqual(mod._waiter_argv("123 S python3 /x/ci-status.py --wait --root /x"),
                         (123, ["/x/ci-status.py", "--wait", "--root", "/x"]))
        self.assertIsNone(mod._waiter_argv("123 Z python3 /x/ci-status.py --wait"), "a zombie waits for nothing")
        self.assertIsNone(mod._waiter_argv("123 S"), "garbage")
        self.assertIsNone(mod._waiter_argv("123 S vim /x/ci-status.py"), "no --wait")
        self.assertIsNone(mod._waiter_argv("123 S grep --wait ci-status.pyc"), "another name")

    def load_hook(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("before_stop_e136", ROOT / "scripts" / SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_without_ps_the_reminder_is_shown_as_before(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        (bindir / "git").symlink_to(shutil.which("git"))  # git only: no ps on this PATH
        self.mark().unlink(missing_ok=True)
        self.waiter("--root", str(self.p.work), "--sha", self.head())
        code, out = self.p.run(sys.executable, str(self.p.scripts / SCRIPT), env={"PATH": str(bindir)},
                               stdin=json.dumps({"hook_event_name": "Stop", "stop_hook_active": False}))
        self.assertBlocks(out, "still queued or running")

    def push_newer(self):
        """A commit above HEAD pushed by someone else: HEAD (still local) is behind its upstream; returns the newer sha."""
        self.p.write("src/newer.py", "x = 1\n"); self.p.commit("newer")
        self.p.git("push", "-q")
        newer = self.head()
        self.p.git("reset", "-q", "--hard", "HEAD~1")
        self.mark().unlink(missing_ok=True)
        return newer

    def test_a_newer_commit_with_green_ci_silences_the_reminder(self):
        newer = self.push_newer()
        (self.tmp / ("ci-answer-" + newer[:7])).write_text(json.dumps({"state": "green"}))
        self.assertQuiet("the upstream tip is newer than HEAD and green")
        self.assertIn(newer + " green", self.mark().read_text())  # read once: the mark keeps it
        (self.tmp / ("ci-answer-" + newer[:7])).write_text(json.dumps({"state": "red"}))
        self.assertQuiet("the green read of the newer commit is kept in the mark")

    def test_a_newer_commit_not_green_is_read_once_and_remembered(self):
        newer = self.push_newer()
        sib = self.tmp / ("ci-answer-" + newer[:7])
        sib.write_text(json.dumps({"state": "red"}))
        self.assertBlocks(self.stop()[1], "still queued or running")
        self.assertIn(newer + " red", self.mark().read_text())
        sib.write_text("crash")  # asked again it would fail: the stored red is what answers
        self.mark().write_text("".join(l + "\n" for l in self.mark().read_text().splitlines() if self.head() not in l))
        self.assertBlocks(self.stop()[1], "still queued or running")
        self.assertNotIn("could not run", self.stop()[1])

    def test_a_newer_commit_red_pending_unreadable_or_not_a_descendant_does_not_silence(self):
        newer = self.push_newer()
        sib = self.tmp / ("ci-answer-" + newer[:7])
        for text in (json.dumps({"state": "red"}), json.dumps({"state": "pending"}), "crash"):
            with self.subTest(newer_answer=text):
                self.mark().unlink(missing_ok=True)
                sib.write_text(text)
                self.assertBlocks(self.stop()[1], "still queued or running")
        sib.unlink()
        self.mark().write_text("0" * 40 + " green\n")  # a green sha that is not above HEAD
        self.assertBlocks(self.stop()[1], "still queued or running")


if __name__ == "__main__":
    unittest.main()
