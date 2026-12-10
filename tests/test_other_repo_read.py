"""PreToolUse hook: scripts/other-repo-read.py (E74), in a temporary project laid out like one that applied the workflow,
run the way Claude Code runs a hook: the event JSON on stdin, the answer on stdout with exit 0. A warning is
`additionalContext` and names the path and the other repository's root; "no opinion" is no output at all.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from test_hooks import BASE_CONFIG, ROOT, Project

SCRIPT = "other-repo-read.py"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-other-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.p = Project(self.tmp, hooks=())
        self.scripts = self.p.work / ".claude" / "gw" / "scripts"
        shutil.copy2(ROOT / "scripts" / SCRIPT, self.scripts / SCRIPT)
        self.other = self.tmp / "other"  # another repository: a `.git` folder
        (self.other / ".git").mkdir(parents=True)
        (self.other / "src").mkdir()
        (self.other / "src" / "a.txt").write_text("a\n")
        self.worktree = self.tmp / "wt"  # a linked worktree or submodule: `.git` is a file
        self.worktree.mkdir()
        (self.worktree / ".git").write_text("gitdir: elsewhere\n")
        (self.worktree / "b.txt").write_text("b\n")
        self.loose = self.tmp / "loose"  # inside no repository
        self.loose.mkdir()
        (self.loose / "c.txt").write_text("c\n")

    def make_workflow(self):
        """Lay `self.other` out as the workflow repo (config.is_workflow): scripts/apply.py, skills/, plugin.json."""
        (self.other / "scripts").mkdir()
        (self.other / "scripts" / "apply.py").write_text("")
        (self.other / "skills").mkdir()
        (self.other / ".claude-plugin").mkdir()
        (self.other / ".claude-plugin" / "plugin.json").write_text('{"name": "galivelop-workflow"}')

    def event(self, tool, tool_input, cwd=None, **extra):
        return dict({"hook_event_name": "PreToolUse", "cwd": str(cwd or self.p.work), "tool_name": tool,
                     "tool_input": tool_input}, **extra)

    def run_hook(self, event):
        text = event if isinstance(event, str) else json.dumps(event)
        code, out = self.p.run("python3", str(self.scripts / SCRIPT), stdin=text)
        self.assertEqual(code, 0, out)
        return out

    def warns(self, out, path, repo):
        data = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", data)
        text = data["additionalContext"]
        self.assertIn(str(path), text)
        self.assertIn(str(repo), text)
        self.assertIn("subagent", text)
        self.assertIn("otherRepoReadWarn", text)
        return text

    def silent(self, out):
        self.assertEqual(out, "")


class Warns(Base):
    def test_read(self):
        path = self.other / "src" / "a.txt"
        self.warns(self.run_hook(self.event("Read", {"file_path": str(path)})), path, self.other)

    def test_read_relative_to_cwd(self):
        out = self.run_hook(self.event("Read", {"file_path": "a.txt"}, cwd=self.other / "src"))
        self.warns(out, self.other / "src" / "a.txt", self.other)

    def test_grep_and_glob(self):
        for tool in ("Grep", "Glob"):
            out = self.run_hook(self.event(tool, {"pattern": "a", "path": str(self.other)}))
            self.warns(out, self.other, self.other)

    def test_bash_word(self):
        path = self.other / "src" / "a.txt"
        self.warns(self.run_hook(self.event("Bash", {"command": f"cat {path} | head"})), path, self.other)

    def test_bash_git_c_and_cd(self):
        self.warns(self.run_hook(self.event("Bash", {"command": f"git -C {self.other} log"})), self.other, self.other)
        self.warns(self.run_hook(self.event("Bash", {"command": f"cd {self.other} && ls"})), self.other, self.other)

    def test_glob_pattern_with_an_absolute_fixed_part(self):
        out = self.run_hook(self.event("Glob", {"pattern": f"{self.other}/**/*.py"}))
        self.warns(out, self.other, self.other)
        out = self.run_hook(self.event("Grep", {"pattern": "x", "glob": f"{self.other}/src/*.txt"}))
        self.warns(out, self.other / "src", self.other)

    def test_bash_wildcard_word(self):
        out = self.run_hook(self.event("Bash", {"command": f"cat {self.other}/src/*.py"}))
        self.warns(out, self.other / "src", self.other)

    def test_bash_glued_short_option(self):
        out = self.run_hook(self.event("Bash", {"command": f"git -C{self.other} log"}))
        self.warns(out, self.other, self.other)

    def test_bash_cwd_in_another_repo(self):
        out = self.run_hook(self.event("Bash", {"command": "git log -p"}, cwd=self.other / "src"))
        self.warns(out, self.other / "src", self.other)
        out = self.run_hook(self.event("Grep", {"pattern": "a"}, cwd=self.other))
        self.warns(out, self.other, self.other)

    def test_worktree_file_counts_as_a_repo(self):
        path = self.worktree / "b.txt"
        self.warns(self.run_hook(self.event("Read", {"file_path": str(path)})), path, self.worktree)

    def test_one_warning_with_all_paths(self):
        a, b = self.other / "src" / "a.txt", self.worktree / "b.txt"
        out = self.run_hook(self.event("Bash", {"command": f"cat {a} {b}"}))
        text = self.warns(out, a, self.other)
        self.assertIn(str(b), text)
        self.assertIn(str(self.worktree), text)
        self.assertEqual(out.count("additionalContext"), 1)


    def test_apply_script_does_not_hide_a_read_in_the_same_command(self):
        (self.other / "scripts").mkdir()
        (self.other / "scripts" / "apply.py").write_text("")
        a = self.other / "src" / "a.txt"
        out = self.run_hook(self.event("Bash", {"command": f"python3 {self.other}/scripts/apply.py x && cat {a}"}))
        self.warns(out, a, self.other)

    def test_other_script_of_the_clone_still_warns(self):
        (self.other / "scripts").mkdir()
        (self.other / "scripts" / "doctor.py").write_text("")
        (self.other / "scripts" / "apply.py").write_text("")
        path = self.other / "scripts" / "doctor.py"
        out = self.run_hook(self.event("Bash", {"command": f"python3 {path}"}))
        self.warns(out, path, self.other)
        out = self.run_hook(self.event("Bash", {"command": f"cat {self.other}/scripts/apply.py"}))
        self.warns(out, self.other / "scripts" / "apply.py", self.other)


    def test_apply_script_of_a_repo_that_is_not_the_workflow_warns(self):
        (self.other / "scripts").mkdir()
        (self.other / "scripts" / "apply.py").write_text("")
        path = self.other / "scripts" / "apply.py"
        out = self.run_hook(self.event("Bash", {"command": f"python3 {path} x"}))
        self.warns(out, path, self.other)

    def test_only_the_first_apply_script_word_is_skipped(self):
        self.make_workflow()
        path = self.other / "scripts" / "apply.py"
        out = self.run_hook(self.event("Bash", {"command": f"python3 {path} {path}"}))
        self.warns(out, path, self.other)


class ReviewScopeWorkflow(Base):
    """E140: the value of `--workflow` of review-scope.py is not a read of another repo."""

    def test_workflow_value_is_silent(self):
        self.make_workflow()
        for command in (f"python3 scripts/review-scope.py --workflow {self.other} --trivial",
                        f"python3 -B {self.p.work}/.claude/gw/scripts/review-scope.py --base origin/main "
                        f"--workflow {self.other}"):
            self.assertEqual(self.run_hook(self.event("Bash", {"command": command})), "", command)

    def test_workflow_value_that_is_not_the_workflow_warns(self):
        out = self.run_hook(self.event("Bash", {"command": f"python3 scripts/review-scope.py --workflow {self.other}"}))
        self.warns(out, self.other, self.other)

    def test_other_script_with_workflow_option_warns(self):
        self.make_workflow()
        out = self.run_hook(self.event("Bash", {"command": f"python3 other.py --workflow {self.other}"}))
        self.warns(out, self.other, self.other)

    def test_read_in_the_same_command_still_warns(self):
        self.make_workflow()
        a = self.other / "src" / "a.txt"
        out = self.run_hook(self.event("Bash", {
            "command": f"python3 scripts/review-scope.py --workflow {self.other} && cat {a}"}))
        self.warns(out, a, self.other)

    def test_workflow_option_without_value_is_silent_and_does_not_crash(self):
        self.assertEqual(self.run_hook(self.event("Bash", {"command": "python3 scripts/review-scope.py --workflow"})), "")


class Silent(Base):
    def test_apply_script_of_the_clone(self):
        self.make_workflow()
        for command in (f"python3 {self.other}/scripts/apply.py {self.p.work} --dry-run",
                        f"python3 -B {self.other}/scripts/apply.py {self.p.work} --update"):
            self.silent(self.run_hook(self.event("Bash", {"command": command})))

    def test_workflow_clone_path_is_silent(self):  # E174: gw-update orders `git -C <clone> ...`
        self.make_workflow()
        (self.p.work / ".claude" / "gw.json").write_text(
            json.dumps(dict(BASE_CONFIG, workflowClone="../other")))
        for command in (f"git -C {self.other} pull --ff-only", f"cat {self.other}/scripts/apply.py"):
            self.silent(self.run_hook(self.event("Bash", {"command": command})))
        self.silent(self.run_hook(self.event("Read", {"file_path": str(self.other / "scripts" / "apply.py")})))
        out = self.run_hook(self.event("Read", {"file_path": str(self.worktree / "b.txt")}))
        self.warns(out, self.worktree / "b.txt", self.worktree)  # any other repo still warns

    def test_detached_worktree_of_the_workflow_clone_is_silent(self):  # gw-update reads the tag from <scratch>/workflow-vY
        self.make_workflow()
        (self.other / ".git").rmdir()
        git = ["git", "-C", str(self.other), "-c", "user.name=t", "-c", "user.email=t@t"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "x"]):
            subprocess.run(git + args, check=True, capture_output=True)
        wt = self.tmp / "workflow-v9.9.9"
        subprocess.run(git + ["worktree", "add", "-q", "--detach", str(wt)], check=True, capture_output=True)
        (self.p.work / ".claude" / "gw.json").write_text(
            json.dumps(dict(BASE_CONFIG, workflowClone="../other")))
        self.silent(self.run_hook(self.event("Bash", {"command": f"cat {wt}/.claude-plugin/plugin.json"})))
        self.silent(self.run_hook(self.event("Read", {"file_path": str(wt / "scripts" / "apply.py")})))
        out = self.run_hook(self.event("Read", {"file_path": str(self.worktree / "b.txt")}))
        self.warns(out, self.worktree / "b.txt", self.worktree)

    def test_inside_the_project(self):
        self.p.write("docs/x.md", "x\n")
        self.silent(self.run_hook(self.event("Read", {"file_path": str(self.p.work / "docs" / "x.md")})))
        self.silent(self.run_hook(self.event("Bash", {"command": "cat docs/x.md; git -C . log"})))

    def test_cwd_inside_the_project(self):
        self.silent(self.run_hook(self.event("Bash", {"command": "git log -p"})))
        self.silent(self.run_hook(self.event("Grep", {"pattern": "a"})))

    def test_linked_worktree_of_the_same_project_is_not_another_repo(self):
        self.p.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x")
        wt = self.tmp / "same-project-wt"
        self.p.git("worktree", "add", "-q", "--detach", str(wt))
        (wt / "f.txt").write_text("f\n")
        self.silent(self.run_hook(self.event("Read", {"file_path": str(wt / "f.txt")})))
        self.silent(self.run_hook(self.event("Bash", {"command": f"git -C {wt} log"})))

    def test_outside_every_repo(self):
        self.silent(self.run_hook(self.event("Read", {"file_path": str(self.loose / "c.txt")})))
        self.silent(self.run_hook(self.event("Bash", {"command": f"cat {self.loose / 'c.txt'}"})))

    def test_nonexistent_bash_word(self):
        self.silent(self.run_hook(self.event("Bash", {"command": f"echo {self.other}/nope/missing.txt"})))

    def test_from_a_subagent(self):
        out = self.run_hook(self.event("Read", {"file_path": str(self.other / "src" / "a.txt")}, agent_id="abc123"))
        self.silent(out)

    def test_switched_off(self):
        (self.p.work / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, otherRepoReadWarn=False)))
        self.silent(self.run_hook(self.event("Read", {"file_path": str(self.other / "src" / "a.txt")})))

    def test_unreadable_config_still_warns_by_default(self):
        (self.p.work / ".claude" / "gw.json").write_text("{not json")
        out = self.run_hook(self.event("Read", {"file_path": str(self.other / "src" / "a.txt")}))
        self.warns(out, self.other / "src" / "a.txt", self.other)

    def test_broken_input(self):
        for text in (" ", "not json", "[]", json.dumps({"tool_name": "Read"}),
                     json.dumps({"tool_name": "Read", "tool_input": "x"}),
                     json.dumps(self.event("Bash", {"command": "cat 'unclosed " + str(self.other)})),
                     json.dumps(self.event("Edit", {"file_path": str(self.other / "src" / "a.txt")})),
                     json.dumps(self.event("Read", {"file_path": 5}))):
            self.silent(self.run_hook(text))


if __name__ == "__main__":
    unittest.main()
