"""PreToolUse hook scripts/scope-guard.py (C13, `scopeGuard`: frozen scope) and its git backup
(`scope-guard.py --staged --message`, from templates/githooks/commit-msg since E126; the pre-commit only with an older
or missing commit-msg), plus the task.py pieces it reads (files_of, in_files,
the deviations log, `new --related`). A temporary project laid out like one that applied the workflow; "allowed" is no
output. Every case that expects a warning or a deny checks what it says, not only the exit code."""
import json
import os
import re
import shutil
import sys
import unittest
from unittest import mock

from test_hooks import BASE_CONFIG, Base, ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import task  # noqa: E402

RECORD = """# C13 · frozen scope

## Goal

Guard the scope.

## Scope

—

## Acceptance

- [ ] works

## Files

- `src/a.py`
- `src/lib/`
- `tests/test_*.py`
- `docs/tasks/C13/…`
- run `python3 x.py` (a command, skipped)

## Change log

—

## Verification

—
"""


class ScopeBase(Base):
    config = {"taskId": "[A-H]\\d+"}
    hooks = ("pre-commit", "commit-msg")  # E126: the staged check runs in commit-msg

    def build(self):
        super().build()
        p = self.p
        p.write("docs/tasks/C13.md", RECORD)
        p.write("docs/tasks/C14.md", RECORD.replace("## Files\n", "## Other\n").replace("C13", "C14"))
        p.write("src/a.py", "a = 1\n")
        p.write("src/b.py", "b = 1\n")
        p.commit("record")
        p.git("checkout", "-q", "-b", "agent/C13-scope")

    def set_config(self, **extra):
        (self.p.work / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, **self.config, **extra), indent=2))

    def hook(self, path, tool="Edit", cwd=None, work=None):
        work = work or self.p.work
        event = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd or work),
                 "tool_input": {"file_path": path, "old_string": "a", "new_string": "b"}}
        code, out = self.p.run(sys.executable, "-B", str(work / ".claude" / "gw" / "scripts" / "scope-guard.py"),
                               stdin=json.dumps(event), cwd=str(work))
        self.assertEqual(code, 0, out)
        return out

    def load_guard(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("scope_guard", self.p.work / ".claude/gw/scripts/scope-guard.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def spec(self, out):
        data = json.loads(out)
        return data["hookSpecificOutput"]

    def deviations(self):
        f = self.p.work / ".git" / "gw" / "deviations.jsonl"
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []



class Scope(ScopeBase):
    # In scope and always allowed

    def test_in_scope_file_is_allowed(self):
        self.assertEqual(self.hook("src/a.py"), "")
        self.assertEqual(self.deviations(), [])

    def test_folder_prefix_and_glob_match(self):
        self.assertEqual(self.hook("src/lib/deep/x.py"), "")
        self.assertEqual(self.hook("tests/test_new.py"), "")
        self.assertNotEqual(self.hook("src/library.py"), "")  # a prefix is a folder, not a string prefix

    def test_record_its_folder_questions_and_log_always_allowed_even_in_block_mode(self):
        self.set_config(scopeGuard={"mode": "block"})
        for path in ("docs/tasks/C13.md", "docs/tasks/C13/2026-11-18-session-abc.md", "docs/questions.md", "docs/log.md"):
            self.assertEqual(self.hook(path), "", path)

    def test_absolute_path_and_windows_style_relative_path(self):
        self.assertEqual(self.hook(str(self.p.work / "src" / "a.py")), "")
        out = self.spec(self.hook("src\\b.py"))
        self.assertIn("`src/b.py` is outside the scope of task C13", out["additionalContext"])

    def test_windows_drive_path_and_file_outside_the_project_are_allowed(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.assertEqual(self.hook("C:\\work\\src\\b.py"), "")
        self.assertEqual(self.hook(str(self.p.tmp / "elsewhere.py")), "")

    def test_roadmap_and_pending_files_are_always_allowed(self):  # D149
        self.set_config(scopeGuard={"mode": "block"}, pendingFile="docs/records/pending.md",
                        roadmapFiles=[{"path": "docs/roadmap.md", "done": "hecho", "open": ["pendiente"]},
                                      {"path": "docs/other-roadmap.md", "done": "hecho", "open": ["pendiente"]}])
        for path in ("docs/roadmap.md", "docs/other-roadmap.md", "docs/records/pending.md"):
            self.assertEqual(self.hook(path), "", path)
        self.assertIn("outside the scope", self.hook("docs/records/other.md"))  # only the named files

    # Out of scope

    def test_out_of_scope_warns_once_then_silent_and_logs_each_time(self):
        out = self.spec(self.hook("src/b.py"))
        self.assertNotIn("permissionDecision", out)
        text = out["additionalContext"]
        self.assertIn("scope-guard: `src/b.py` is outside the scope of task C13 (`## Files` of docs/tasks/C13.md)", text)
        self.assertIn("`## Change log`", text)
        self.assertIn("task.py new <newid> --related C13", text)
        self.assertEqual(self.hook("src/b.py"), "")
        lines = self.deviations()
        self.assertEqual(len(lines), 2)
        self.assertEqual({k: lines[0][k] for k in ("task", "path", "rule", "action")},
                         {"task": "C13", "path": "src/b.py", "rule": "scope", "action": "warn"})
        self.assertRegex(lines[0]["ts"], r"^\d{4}-\d\d-\d\dT")
        code, listed = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/task.py"), "deviations",
                                  "--task", "C13")
        self.assertEqual(code, 0, listed)
        self.assertEqual(listed.count("C13  scope  warn  src/b.py"), 2, listed)

    def test_block_mode_denies_with_the_reason(self):
        self.set_config(scopeGuard={"mode": "block"})
        out = self.spec(self.hook("src/b.py", tool="Write"))
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("scope-guard (block mode): `src/b.py` is outside the scope of task C13",
                      out["permissionDecisionReason"])
        self.assertIn("--related C13", out["permissionDecisionReason"])
        self.assertEqual(self.deviations(), [])  # a deny lets nothing through

    def test_auto_follows_modes_questions(self):
        self.set_config(scopeGuard={"mode": "auto"}, modes={"questions": True})
        self.assertEqual(self.spec(self.hook("src/b.py"))["permissionDecision"], "deny")
        self.set_config(scopeGuard={"mode": "auto"}, modes={"questions": False})
        self.assertIn("additionalContext", self.spec(self.hook("src/b.py")))

    def test_block_mode_alone_ignores_modes_questions_and_off_does_nothing(self):
        self.set_config(scopeGuard={"mode": "warn"}, modes={"questions": True})
        self.assertNotIn("permissionDecision", self.spec(self.hook("src/b.py")))
        self.set_config(scopeGuard={"mode": "off"})
        self.assertEqual(self.hook("src/c.py"), "")

    def test_bad_mode_is_a_config_error_warned_not_denied(self):
        self.set_config(scopeGuard={"mode": "loud"})
        out = self.spec(self.hook("src/b.py"))
        self.assertNotIn("permissionDecision", out)
        self.assertIn(".claude/gw.json cannot be read", out["additionalContext"])
        self.assertIn("config.py validate", out["additionalContext"])
        self.assertEqual(self.hook("src/c.py"), "")  # once

    def test_other_tools_are_ignored(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.assertEqual(self.hook("src/b.py", tool="Read"), "")

    # No scope to compare with

    def test_no_task_no_record_no_files_section_are_allowed(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.p.git("checkout", "-q", "main")
        self.assertEqual(self.hook("src/b.py"), "")  # no branch task, no mark
        self.p.git("checkout", "-q", "-b", "agent/C99-x")
        self.assertEqual(self.hook("src/b.py"), "")  # no record
        self.p.git("checkout", "-q", "-b", "agent/C14-x")
        self.assertEqual(self.hook("src/b.py"), "")  # a record without `## Files`

    def test_mark_is_per_worktree(self):
        p = self.p
        self.set_config(scopeGuard={"mode": "block"})
        p.git("checkout", "-q", "main")
        p.run(sys.executable, "-B", str(p.work / ".claude/gw/scripts/task.py"), "current", "C13")
        self.assertEqual(self.spec(self.hook("src/b.py"))["permissionDecision"], "deny")  # the main tree's mark
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "block config")
        wt = p.tmp / "wt"
        p.git("worktree", "add", "-q", "-b", "feature", str(wt))
        self.assertEqual(self.hook(str(wt / "src" / "b.py"), work=wt), "")  # no mark in the linked worktree
        wt2 = p.tmp / "wt2"
        p.git("worktree", "add", "-q", "-b", "agent/C13-other", str(wt2), "main")
        out = self.spec(self.hook(str(wt2 / "src" / "b.py"), work=wt2))
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("task C13", out["permissionDecisionReason"])

    # The pre-commit backup

    def test_pre_commit_warns_about_staged_files_outside_files(self):
        p = self.p
        p.write("src/a.py", "a = 2\n")
        r = p.commit("in scope")
        self.assertNotIn("scope-guard", r.stdout + r.stderr)
        p.write("src/b.py", "b = 2\n")
        r = p.commit("out of scope")
        err = r.stdout + r.stderr
        self.assertIn("scope-guard: WARNING: these staged files are outside the scope of task C13", err)
        self.assertIn("  src/b.py", err)
        self.assertEqual(self.deviations()[-1]["action"], "commit-warn")

    def test_pre_commit_refuses_in_block_mode(self):
        p = self.p
        self.set_config(scopeGuard={"mode": "block"})
        p.git("add", "-A")
        p.git("commit", "-q", "--no-verify", "-m", "block config")
        p.write("src/b.py", "b = 3\n")
        r = p.commit("out of scope", ok=False)
        self.assertNotEqual(r.returncode, 0)
        err = r.stdout + r.stderr
        self.assertIn("scope-guard (block mode): these staged files are outside the scope of task C13", err)
        self.assertIn("git restore --staged -- 'src/b.py'", err)


class ReviewFixes(ScopeBase):
    """The /code-review findings 1-6 and 10 (C13)."""

    def staged(self, env=None):
        return self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/scope-guard.py"), "--staged",
                          env=env)

    def block(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", "block config")

    def test_1_workflow_files_from_the_config_are_always_allowed(self):
        self.block()
        sys.path.insert(0, str(ROOT / "scripts"))
        import config as gwconfig
        cfg = gwconfig.load(self.p.work)
        for rel in (gwconfig.metrics(cfg)["ledger"], cfg["reviewMark"], cfg["ciLocalLog"]):
            self.assertEqual(self.hook(rel), "", rel)
        self.p.write(gwconfig.metrics(cfg)["ledger"], "{}\n")
        self.p.write(cfg["reviewMark"], "abc\n")
        r = self.p.commit("ledger and mark")
        self.assertNotIn("scope-guard", r.stdout + r.stderr)

    def test_2_a_related_record_is_the_guards_own_way_on(self):
        self.block()
        code, out = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/task.py"), "new", "C20",
                               "--related", "C13")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.hook("docs/tasks/C20.md"), "")
        self.assertEqual(self.hook("docs/tasks/C20/2026-11-18-session-abc.md"), "")
        r = self.p.commit("new requirement")
        self.assertNotIn("scope-guard", r.stdout + r.stderr)
        self.assertNotEqual(self.hook("docs/tasks/C21.md"), "")  # an unrelated record is not

    def test_3_git_stuck_warns_in_warn_mode_and_refuses_in_block(self):
        import contextlib
        import io
        mod = self.load_guard()

        def stuck(*_):
            raise mod.task.GitStuck("`git rev-parse` took more than 10s")
        patcher = mock.patch.object(mod.task, "current_task", stuck)
        patcher.start()
        self.addCleanup(patcher.stop)
        for mode, code in (("warn", 0), ("block", 1)):
            self.set_config(scopeGuard={"mode": mode})
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(mod.staged(str(self.p.work)), code)
            self.assertIn("git did not answer (`git rev-parse` took more than 10s)", err.getvalue())
            self.assertIn("index.lock", err.getvalue())
            self.assertIn("(block mode)" if mode == "block" else "WARNING", err.getvalue())

    def test_3_own_failure_names_the_fix(self):
        fake = self.p.tmp / "fakebin"
        fake.mkdir()
        (fake / "git").write_text('#!/bin/sh\ncase "$*" in *"--name-only --no-renames -z"*) echo boom >&2; exit 2;; '
                                  'esac\nexec ' + shutil.which("git") + ' "$@"\n')
        (fake / "git").chmod(0o755)
        self.p.write("src/b.py", "b = 9\n")
        self.p.git("add", "-A")
        env = {"PATH": f"{fake}:{self.p.env['PATH']}"}
        code, out = self.staged(env)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: it failed (RuntimeError: git diff --cached failed: boom)", out)
        self.assertIn("scope-guard.py --staged", out)

    def test_4_revert_squash_and_rebase_in_progress_are_skipped(self):
        self.block()
        self.p.write("src/b.py", "b = 4\n")
        self.p.git("add", "-A")
        code, out = self.staged()
        self.assertEqual(code, 1, out)
        for name in ("REVERT_HEAD", "SQUASH_MSG", "rebase-merge"):
            path = self.p.work / ".git" / name
            path.mkdir() if name == "rebase-merge" else path.write_text("x\n")
            code, out = self.staged()
            self.assertEqual((code, out), (0, ""), name)
            shutil.rmtree(path) if name == "rebase-merge" else path.unlink()

    def test_5_growing_files_needs_a_change_log_line(self):
        self.block()
        rec = self.p.work / "docs/tasks/C13.md"
        rec.write_text(rec.read_text().replace("- `src/a.py`\n", "- `src/a.py`\n- `src/c.py`\n"))
        self.p.write("src/c.py", "c = 1\n")
        r = self.p.commit("grow", ok=False)
        self.assertNotEqual(r.returncode, 0)
        err = r.stdout + r.stderr
        self.assertIn("docs/tasks/C13.md adds to `## Files` without naming them in its `## Change log`", err)
        self.assertIn("  src/c.py", err)
        rec.write_text(rec.read_text().replace("## Change log\n\n—", "## Change log\n\n- `src/c.py`: the parser lives there"))
        r = self.p.commit("grow, explained")
        self.assertNotIn("scope-guard", r.stdout + r.stderr)

    def test_5_warn_mode_logs_the_unexplained_growth(self):
        rec = self.p.work / "docs/tasks/C13.md"
        rec.write_text(rec.read_text().replace("- `src/a.py`\n", "- `src/a.py`\n- `src/d.py`\n"))
        r = self.p.commit("grow")
        self.assertIn("WARNING: docs/tasks/C13.md adds to `## Files`", r.stdout + r.stderr)
        self.assertEqual(self.deviations()[-1]["action"], "files-unlogged")

    def test_e102_the_record_in_the_index_is_the_scope_of_the_commit(self):
        self.block()
        rec = self.p.work / "docs/tasks/C13.md"
        original = rec.read_text()
        rec.write_text(original.replace("- `src/a.py`\n", "- `src/a.py`\n- `src/c.py`\n")
                       .replace("## Change log\n\n—", "## Change log\n\n- `src/c.py`: new"))
        self.p.write("src/c.py", "c = 1\n")
        self.p.git("add", "docs/tasks/C13.md", "src/c.py")
        rec.write_text(original)  # the working tree went back, the commit in progress still holds the grown record
        code, out = self.staged()
        self.assertEqual((code, out), (0, ""))
        rec.write_text(original.replace("- `src/a.py`\n", "- `src/a.py`\n- `src/b.py`\n"))
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "src/b.py")  # the working record names it, the staged one does not
        code, out = self.staged()
        self.assertEqual(code, 1, out)
        self.assertIn("these staged files are outside the scope of task C13", out)
        self.assertIn("  src/b.py", out)

    def test_e102_deviations_hides_what_the_record_names_now(self):
        self.p.write("src/b.py", "b = 2\n")
        self.p.commit("out of scope")  # warns and logs src/b.py
        task_py = str(self.p.work / ".claude/gw/scripts/task.py")
        code, out = self.p.run(sys.executable, "-B", task_py, "deviations")
        self.assertIn("src/b.py", out)
        rec = self.p.work / "docs/tasks/C13.md"
        rec.write_text(rec.read_text().replace("- `src/a.py`\n", "- `src/a.py`\n- `src/b.py`\n"))
        code, out = self.p.run(sys.executable, "-B", task_py, "deviations")
        self.assertEqual(code, 0, out)
        self.assertNotIn("  src/b.py", out)
        self.assertIn("1 entries hidden", out)
        code, out = self.p.run(sys.executable, "-B", task_py, "deviations", "--all")
        self.assertIn("src/b.py", out)

    def test_6_pre_commit_names_each_missing_script(self):
        for name in ("task.py", "questions-guard.py", "questions.py"):
            path = self.p.work / ".claude/gw/scripts" / name
            saved = path.read_bytes()
            path.unlink()
            r = self.p.commit(f"no {name}", ok=False)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(f".claude/gw/scripts/{name} is missing; reinstall the workflow scripts: /gw-update",
                          r.stdout + r.stderr)
            path.write_bytes(saved)

    def test_10_crash_reads_the_mode_of_the_edited_worktree(self):
        import contextlib
        import io
        wt = self.p.tmp / "wt"
        self.p.git("worktree", "add", "-q", "-b", "agent/C13-wt", str(wt))
        (wt / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, **self.config, scopeGuard={"mode": "block"})))
        mod = self.load_guard()
        mod.STATE["top"] = wt
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            mod.crash(RuntimeError("boom"))
        spec = json.loads(out.getvalue())["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")
        self.assertIn("scope-guard.py failed (RuntimeError: boom)", spec["permissionDecisionReason"])
        mod.STATE.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            mod.crash(RuntimeError("boom"))
        self.assertNotIn("permissionDecision", json.loads(out.getvalue())["hookSpecificOutput"])  # the session: warn


class VersionStamp(ScopeBase):
    """B44: a copy of the workflow and a version stamp are not deviations; a real change still is."""

    def stamped(self, version="0.8.0", body="x = 1\n"):
        self.p.write("src/s.py", f"# galivelop-workflow v{version}\n{body}")

    def setUp(self):
        super().setUp()
        self.stamped()
        self.p.commit("a stamped file, outside the scope")  # warn mode: the commit goes through

    def staged_err(self, vendored=None):
        """(exit code, stderr+stdout) of `scope-guard.py --staged`; VENDORED patches what apply.py --vendored says."""
        code = ("import importlib.util, sys; from pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('sg', '.claude/gw/scripts/scope-guard.py')\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                f"v = {vendored!r}\n"
                "if v is not None:\n"
                "    m.rs.workflow_dir = lambda arg, root, cfg: Path('.')\n"
                "    m.rs.vendored = lambda root, workflow, timeout=None: v\n"
                "sys.exit(m.staged(None))\n")
        return self.p.run(sys.executable, "-B", "-c", code, cwd=str(self.p.work))

    def test_stamp_only_change_is_not_a_deviation(self):
        self.stamped("0.8.1")
        self.p.git("add", "-A")
        code, err = self.staged_err()
        self.assertEqual((code, err), (0, ""))

    def test_a_stamp_commit_in_block_mode_needs_nothing_else(self):
        self.stamped("0.8.1")
        self.p.git("add", "-A")
        self.set_config(scopeGuard={"mode": "block"})
        code, err = self.staged_err()
        self.assertEqual((code, err), (0, ""))

    def test_stamp_plus_real_change_still_counts(self):
        self.stamped("0.8.1", body="x = 2\n")
        self.p.git("add", "-A")
        code, err = self.staged_err()
        self.assertEqual(code, 0)
        self.assertIn("these staged files are outside the scope of task C13", err)
        self.assertIn("  src/s.py", err)

    def test_a_vendored_copy_is_not_a_deviation_and_an_edited_one_is(self):
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        self.assertEqual(self.staged_err({"src/b.py"}), (0, ""))
        code, err = self.staged_err(set())  # the project edited it: no longer an unchanged copy
        self.assertEqual(code, 0)
        self.assertIn("  src/b.py", err)

    def test_e30_vendored_lookup_takes_its_time_limit_from_scopeGuard_vendoredTimeout(self):
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        code = ("import importlib.util, sys; from pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('sg', '.claude/gw/scripts/scope-guard.py')\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "m.rs.workflow_dir = lambda arg, root, cfg: Path('.')\n"
                "m.rs.vendored = lambda root, workflow, timeout=None: print('LIMIT', timeout) or set()\n"
                "sys.exit(m.staged(None))\n")
        seen = []
        for value in (None, 7):
            self.set_config(scopeGuard={"mode": "warn"} if value is None else {"mode": "warn", "vendoredTimeout": value})
            out = self.p.run(sys.executable, "-B", "-c", code, cwd=str(self.p.work))[1]
            seen.append(re.search(r"LIMIT (\S+)", out).group(1))
        self.assertEqual(seen, ["30", "7"])

    def test_hook_skips_a_stamp_only_edit_but_not_a_real_one(self):
        def edit(old, new):
            event = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.p.work),
                     "tool_input": {"file_path": "src/s.py", "old_string": old, "new_string": new}}
            code, out = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/scope-guard.py"),
                                   stdin=json.dumps(event), cwd=str(self.p.work))
            self.assertEqual(code, 0, out)
            return out
        before = len(self.deviations())
        self.assertEqual(edit("# galivelop-workflow v0.8.0", "# galivelop-workflow v0.8.1"), "")
        self.assertEqual(len(self.deviations()), before)
        out = self.spec(edit("x = 1", "x = 2"))
        self.assertIn("`src/s.py` is outside the scope of task C13", out["additionalContext"])

    def hook_with_vendored(self, rel, vendored, old="a", new="b"):
        """Output of the PreToolUse hook for an edit of REL while apply.py --vendored says VENDORED (patched in)."""
        event = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.p.work),
                 "tool_input": {"file_path": rel, "old_string": old, "new_string": new}}
        code = ("import importlib.util, sys; from pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('sg', '.claude/gw/scripts/scope-guard.py')\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "m.rs.workflow_dir = lambda arg, root, cfg: Path('.')\n"
                f"m.rs.vendored = lambda root, workflow, timeout=None: {vendored!r}\n"
                "sys.exit(m.main([]))\n")
        code, out = self.p.run(sys.executable, "-B", "-c", code, stdin=json.dumps(event), cwd=str(self.p.work))
        self.assertEqual(code, 0, out)
        return out

    def hook_edit(self, old, new, rel="src/s.py"):
        event = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.p.work),
                 "tool_input": {"file_path": rel, "old_string": old, "new_string": new}}
        code, out = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/scope-guard.py"),
                               stdin=json.dumps(event), cwd=str(self.p.work))
        self.assertEqual(code, 0, out)
        return out

    def test_hook_does_not_exempt_a_vendored_copy_before_the_edit(self):
        self.p.write("src/b.py", "b = 5\n")
        out = self.spec(self.hook_with_vendored("src/b.py", {"src/b.py"}))  # before an edit a copy is always unchanged
        self.assertIn("`src/b.py` is outside the scope of task C13", out["additionalContext"])

    def test_vendored_set_is_empty_when_apply_times_out(self):
        import subprocess as sp
        mod = self.load_guard()
        mod.rs.workflow_dir = lambda arg, root, cfg: Path(".")

        def slow(*a, **k):
            raise sp.TimeoutExpired("apply.py", k.get("timeout"))
        saved, sp.run = sp.run, slow
        try:
            self.assertEqual(mod.vendored_set(self.p.work), set())  # nothing skipped: the safe side
        finally:
            sp.run = saved

    def test_no_workflow_clone_is_said_in_one_line_naming_the_fix(self):  # D150
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        code = ("import importlib.util, sys\n"
                "spec = importlib.util.spec_from_file_location('sg', '.claude/gw/scripts/scope-guard.py')\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "def nope(arg, root, cfg):\n"
                "    raise m.rs.ScopeError('no workflow copy at v0.8.0 to tell what is vendored; clone it')\n"
                "m.rs.workflow_dir = nope\n"
                "sys.exit(m.staged(None))\n")
        code, err = self.p.run(sys.executable, "-B", "-c", code, cwd=str(self.p.work))
        self.assertEqual(code, 0)
        self.assertIn("  src/b.py", err)
        lines = [l for l in err.splitlines() if "were not skipped" in l]
        self.assertEqual(len(lines), 1, err)
        self.assertIn("no workflow copy at v0.8.0 to tell what is vendored)", lines[0])
        self.assertNotIn("clone it", lines[0])  # only the first sentence, not review-scope's own command
        self.assertIn("`workflowClone`", lines[0])
        self.assertIn("GW_WORKFLOW", lines[0])

    def test_apply_failure_does_not_blame_workflow_clone(self):  # D150
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        code = ("import importlib.util, sys; from pathlib import Path\n"
                "spec = importlib.util.spec_from_file_location('sg', '.claude/gw/scripts/scope-guard.py')\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "m.rs.workflow_dir = lambda arg, root, cfg: Path('/wf')\n"
                "def boom(root, workflow, timeout=None):\n"
                "    raise m.rs.ScopeError('apply.py --vendored took more than 30s; run it by hand: python3 x')\n"
                "m.rs.vendored = boom\n"
                "sys.exit(m.staged(None))\n")
        code, err = self.p.run(sys.executable, "-B", "-c", code, cwd=str(self.p.work))
        self.assertEqual(code, 0)
        lines = [l for l in err.splitlines() if "were not skipped" in l]
        self.assertEqual(len(lines), 1, err)
        self.assertIn("(apply.py --vendored took more than 30s)", lines[0])
        self.assertIn("python3 /wf/scripts/apply.py --vendored", lines[0])
        self.assertNotIn("workflowClone", lines[0])

    def test_no_note_when_the_workflow_was_found(self):  # D150
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        code, err = self.staged_err(set())
        self.assertEqual(code, 0)
        self.assertNotIn("were not skipped", err)

    def test_vendored_set_reads_a_fake_workflow_without_mocks(self):  # D132
        wf = self.p.work.parent / "fake-wf"
        (wf / "scripts").mkdir(parents=True)
        (wf / "skills").mkdir()
        (wf / ".claude-plugin").mkdir()
        (wf / ".claude-plugin/plugin.json").write_text(json.dumps({"name": "galivelop-workflow", "version": "0.8.0"}))
        (wf / "scripts/apply.py").write_text("print('src/b.py')\n")
        self.addCleanup(shutil.rmtree, wf, True)
        mod = self.load_guard()
        with mock.patch.dict(os.environ, {"GW_WORKFLOW": str(wf)}):
            self.assertEqual(mod.vendored_set(self.p.work), {"src/b.py"})
        with mock.patch.dict(os.environ, {"GW_WORKFLOW": str(wf / "nope")}):
            self.assertEqual(mod.vendored_set(self.p.work), set())  # not a workflow: nothing skipped

    def test_skip_keys_off_make_stamps_and_copies_count_again(self):
        self.set_config(scopeGuard={"mode": "warn", "skipStamps": False, "skipVendored": False})
        self.stamped("0.8.1")
        self.p.git("add", "-A")
        code, err = self.staged_err()
        self.assertEqual(code, 0)
        self.assertIn("  src/s.py", err)  # skipStamps false: the stamp-only change is a deviation
        self.p.write("src/b.py", "b = 5\n")
        self.p.git("add", "-A")
        code, err = self.staged_err({"src/b.py"})
        self.assertIn("  src/b.py", err)  # skipVendored false: the copy counts
        out = self.spec(self.hook_edit("# galivelop-workflow v0.8.0", "# galivelop-workflow v0.8.1"))
        self.assertIn("`src/s.py` is outside the scope of task C13", out["additionalContext"])

    def test_a_json_version_outside_the_stamped_files_is_not_a_stamp(self):
        self.p.write("src/package.json", '{\n  "version": "4.17.20"\n}\n')
        self.p.git("add", "-A")
        self.p.commit("a package")
        self.p.write("src/package.json", '{\n  "version": "4.17.21"\n}\n')
        self.p.git("add", "-A")
        code, err = self.staged_err()
        self.assertIn("  src/package.json", err)

    def test_the_staged_diff_takes_a_bracket_path_literally(self):
        self.p.write("app/[id].py", "# galivelop-workflow v0.8.0\n")
        self.p.write("app/i.py", "x = 1\n")
        self.p.git("add", "-A")
        self.p.commit("two files")
        self.p.write("app/[id].py", "# galivelop-workflow v0.8.1\n")
        self.p.write("app/i.py", "x = 2\n")
        self.p.git("add", "-A")
        code, err = self.staged_err()
        self.assertIn("  app/i.py", err)
        self.assertNotIn("app/[id].py", err)  # a glob `[id]` would have read i.py's change into the stamp file's


class RefsScope(ScopeBase):
    """E126, P2: `--staged --message` accepts the `## Files` of every id in `Refs:`."""

    def build(self):
        super().build()
        self.p.write("docs/tasks/C15.md", RECORD.replace("C13", "C15").replace("`src/a.py`", "`src/b.py`"))
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", "second record")

    def staged(self, message=None, args=None):
        script = str(self.p.work / ".claude/gw/scripts/scope-guard.py")
        if message is not None:
            f = self.p.tmp / "msg"
            f.write_bytes(message if isinstance(message, bytes) else message.encode())
            args = ["--message", str(f)]
        return self.p.run(sys.executable, "-B", script, "--staged", *(args or []))

    def stage(self, **files):
        for name, text in files.items():
            self.p.write(f"src/{name}.py", text)
        self.p.git("add", "-A")

    def test_files_of_a_refs_id_are_in_scope(self):
        self.stage(a="a = 2\n", b="b = 2\n")
        for message in ("fix: x\n\nRefs: C15\n", "fix: x\n\nRefs: C13, C15\n", "fix: x\n\nrefs: C13\nRefs: C15\n",
                        "fix: x\n\nRefs: C15 C13\nSiguiente: y\n# a comment\n"):
            self.assertEqual(self.staged(message), (0, ""), message)
        self.assertEqual(self.deviations(), [])

    def test_only_what_no_record_names_is_reported(self):
        self.stage(b="b = 2\n", c="c = 1\n")
        code, out = self.staged("fix: x\n\nRefs: C15\n")
        self.assertEqual(code, 0, out)
        self.assertIn("outside the scope of task C13 and of C15 (`Refs:`)", out)
        self.assertIn("docs/tasks/C13.md, docs/tasks/C15.md", out)
        self.assertIn("  src/c.py", out)
        self.assertNotIn("  src/b.py", out)
        self.assertEqual([(d["task"], d["path"]) for d in self.deviations()], [("C13", "src/c.py")])

    def test_without_refs_in_the_trailers_only_the_current_task_counts(self):
        self.stage(b="b = 2\n")
        for message in ("", "fix: x\n", "fix: x\n\nRefs: C15\n\nbody after, so that was no trailer block\n",
                        "fix: x\n\nRefs: C99, C14, ../C15, nonsense\n", b"fix: \xff\xfe\n"):
            code, out = self.staged(message)
            self.assertEqual(code, 0, out)
            self.assertIn("outside the scope of task C13 (`## Files` of docs/tasks/C13.md)", out, message)
            self.assertIn("  src/b.py", out)

    def test_a_message_that_cannot_be_read_says_so_and_stays_strict(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.stage(b="b = 2\n")
        code, out = self.staged(args=["--message", str(self.p.tmp / "missing")])
        self.assertEqual(code, 1, out)
        self.assertIn("cannot be read", out)
        self.assertIn("so only task C13 counts", out)
        self.assertIn("  src/b.py", out)

    def test_block_mode_and_root_in_either_order(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", "block config")
        self.stage(b="b = 2\n")
        f = self.p.tmp / "msg"
        f.write_text("fix: x\n\nRefs: C15\n")
        for args in (["--root", str(self.p.work), "--message", str(f)], ["--message", str(f), "--root", str(self.p.work)]):
            self.assertEqual(self.staged(args=args), (0, ""), args)
        code, out = self.staged()  # without the message, as before
        self.assertEqual(code, 1, out)
        self.assertIn("outside the scope of task C13", out)
        self.assertIn("  src/b.py", out)

    def test_incomplete_or_unknown_argument_names_the_usage(self):
        for args in (["--message"], ["--other", "x"]):
            code, out = self.staged(args=args)
            self.assertEqual(code, 1, out)
            self.assertIn("unknown or incomplete argument", out)
            self.assertIn("--staged [--root <path>] [--message <file>]", out)

    # E126 (Q-71): the real hooks, commit-msg passing the message

    def block_mode(self):
        self.set_config(scopeGuard={"mode": "block"})
        self.p.git("add", "-A")
        self.p.git("commit", "-q", "--no-verify", "-m", "block config")

    def test_commit_msg_passes_the_message_so_refs_count(self):
        self.block_mode()
        self.stage(b="b = 2\n")
        r = self.p.git("commit", "-q", "-m", "fix: x\n\nRefs: C15", ok=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("scope-guard", r.stdout + r.stderr)

    def test_commit_msg_refuses_what_no_refs_record_names_in_block_mode(self):
        self.block_mode()
        self.stage(c="c = 1\n")
        r = self.p.git("commit", "-q", "-m", "fix: x\n\nRefs: C15", ok=False)
        err = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, err)
        self.assertIn("commit-msg: scope-guard (block mode): these staged files are outside the scope of task C13 and of "
                      "C15 (`Refs:`)", err)
        self.assertIn("  src/c.py", err)
        self.assertIn("git restore --staged -- 'src/c.py'", err)

    def replace_hook(self, name, text):
        path = self.p.work / ".githooks" / name
        path.write_text("#!/bin/sh\n" + text + "exit 0\n")
        path.chmod(0o755)

    def test_an_older_commit_msg_leaves_the_check_in_pre_commit(self):  # kept as .gw-new by an update
        self.block_mode()
        self.stage(b="b = 2\n")
        self.replace_hook("commit-msg", "# an older or chained copy\n")  # after staging: the hook is not committed
        r = self.p.git("commit", "-q", "-m", "fix: x\n\nRefs: C15", ok=False)
        err = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, err)
        self.assertIn("commit-msg does not run the task scope check with the commit message", err)
        self.assertIn("update the hooks: /gw-update", err)
        self.assertIn("pre-commit: scope-guard (block mode): these staged files are outside the scope of task C13", err)
        self.assertIn("  src/b.py", err)

    def test_without_commit_msg_the_pre_commit_checks_quietly(self):
        self.stage(c="c = 1\n")
        (self.p.work / ".githooks/commit-msg").unlink()
        r = self.p.git("commit", "-q", "-m", "fix: x", ok=False)
        err = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, err)
        self.assertIn("pre-commit: scope-guard: WARNING: these staged files are outside the scope of task C13", err)
        self.assertNotIn("/gw-update", err)
        self.assertEqual([d["action"] for d in self.deviations()], ["commit-warn"])

    def test_an_older_pre_commit_is_said_by_commit_msg(self):
        self.stage(a="a = 2\n")
        self.replace_hook("pre-commit", "# runs scope-guard.py --staged (before E126)\n")
        r = self.p.git("commit", "-q", "-m", "fix: x", ok=False)
        err = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, err)
        self.assertIn("pre-commit is older than this hook and checks the task scope again, without `Refs:`", err)
        self.assertIn("update the hooks: /gw-update", err)

    def test_the_new_pair_checks_once_and_quietly(self):
        self.stage(c="c = 1\n")
        r = self.p.git("commit", "-q", "-m", "fix: x\n\nRefs: C15", ok=False)
        err = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, err)
        self.assertEqual(err.count("these staged files are outside the scope"), 1, err)
        self.assertIn("commit-msg: scope-guard: WARNING:", err)
        self.assertNotIn("/gw-update", err)
        self.assertEqual([d["action"] for d in self.deviations()], ["commit-warn"])

    def test_commit_msg_fails_closed_without_the_scope_guard(self):
        (self.p.work / ".githooks/pre-commit").unlink()  # it checks the same scripts first
        self.stage(a="a = 2\n")
        for name in ("scope-guard.py", "questions-guard.py", "task.py"):
            path = self.p.work / ".claude/gw/scripts" / name
            saved = path.read_bytes()
            path.unlink()
            r = self.p.git("commit", "-q", "-m", "fix: x", ok=False)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn(f"commit-msg: {path} is missing; reinstall the workflow scripts: /gw-update", r.stdout + r.stderr)
            path.write_bytes(saved)

    def test_a_refs_record_growing_without_its_change_log_is_reported(self):
        path = self.p.work / "docs/tasks/C15.md"
        path.write_text(path.read_text().replace("- `src/b.py`", "- `src/b.py`\n- `src/c.py`"))
        self.stage(c="c = 1\n")
        code, out = self.staged("fix: x\n\nRefs: C15\n")
        self.assertEqual(code, 0, out)
        self.assertIn("docs/tasks/C15.md adds to `## Files` without naming them", out)
        self.assertIn("git add docs/tasks/C15.md", out)
        self.assertNotIn("outside the scope", out)  # the staged record is the scope
        self.assertEqual([(d["task"], d["action"]) for d in self.deviations()], [("C15", "files-unlogged")])


class Sweep(ScopeBase):
    """E126, the C13 minor findings 7 and 9."""

    def break_config(self):
        (self.p.work / ".claude/gw.json").write_text("{ nope")

    def test_broken_config_is_said_again_after_it_was_fixed(self):
        self.break_config()
        self.assertIn("cannot be read", self.hook("src/b.py"))
        self.assertEqual(self.hook("src/b.py"), "")
        self.set_config()
        self.hook("src/a.py")
        self.break_config()
        self.assertIn("cannot be read", self.hook("src/b.py"))

    def test_broken_config_is_forgotten_in_a_linked_worktree_too(self):
        wt = self.p.tmp / "wt"
        self.p.git("worktree", "add", "-q", "-b", "agent/C13-wt", str(wt))
        good = (wt / ".claude/gw.json").read_text()
        for _ in range(2):
            (wt / ".claude/gw.json").write_text("{ nope")
            self.assertIn("cannot be read", self.hook(str(wt / "src/b.py"), work=wt))
            (wt / ".claude/gw.json").write_text(good)
            self.hook(str(wt / "src/a.py"), work=wt)

    def test_forgetting_keeps_the_other_keys(self):
        self.assertIn("outside the scope", self.hook("src/b.py"))
        self.break_config()
        self.hook("src/b.py")
        self.set_config()
        self.assertEqual(self.hook("src/b.py"), "")  # its own once-only warning is kept
        self.assertNotIn("broken-config", (self.p.work / ".git/gw/scope-warned").read_text())

    def test_forget_keeps_a_key_added_after_its_first_read(self):
        mod = self.load_guard()
        mark = self.p.work / ".git/gw/scope-warned"
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text("broken-config\n")
        reads = []

        class Racing(type(mark)):  # another subagent's warn_once appends right after forget's first read
            def read_text(self, *a, **k):
                text = super().read_text(*a, **k)
                if not reads:
                    with open(self, "a", encoding="utf-8") as f:
                        f.write("C13: src/x.py\n")
                reads.append(1)
                return text
        with mock.patch.object(mod, "mark_path", return_value=Racing(str(mark))):
            mod.forget(self.p.work, "broken-config")
        self.assertEqual(mark.read_text(), "C13: src/x.py\n")
        self.assertEqual(sorted(p.name for p in mark.parent.iterdir()), ["scope-warned"])  # no temp file left

    def test_a_failing_questions_guard_check_still_records_and_warns(self):
        import contextlib
        import io
        mod = self.load_guard()
        event = {"tool_name": "Edit", "cwd": str(self.p.work), "tool_input": {"file_path": "src/b.py"}}
        out = io.StringIO()
        with mock.patch.object(mod.qg, "would_deny", side_effect=OSError("boom")), \
                mock.patch.object(mod.qg, "read_event", return_value=event), \
                mock.patch.object(mod.qg, "home_root", return_value=self.p.work), contextlib.redirect_stdout(out):
            mod.hook()
        self.assertIn("`src/b.py` is outside the scope of task C13", out.getvalue())
        self.assertEqual([(d["path"], d["action"]) for d in self.deviations()], [("src/b.py", "warn")])

    def test_git_stuck_is_said_again_after_git_answers(self):
        import contextlib
        import io
        mod = self.load_guard()
        real = mod.task.current_task

        def stuck(*_):
            raise mod.task.GitStuck("slow")
        event = {"tool_name": "Edit", "cwd": str(self.p.work), "tool_input": {"file_path": "src/a.py"}}

        def run(current):
            out = io.StringIO()
            with mock.patch.object(mod.task, "current_task", current), \
                    mock.patch.object(mod.qg, "read_event", return_value=event), \
                    mock.patch.object(mod.qg, "home_root", return_value=self.p.work), contextlib.redirect_stdout(out):
                mod.hook()
            return out.getvalue()
        self.assertIn("git did not answer (slow)", run(stuck))
        self.assertEqual(run(stuck), "")
        self.assertEqual(run(real), "")
        self.assertIn("git did not answer (slow)", run(stuck))

    def ask(self, text=None):
        q = ("# Questions\n\n## Q1\n\n- Status: open\n- Refs: C13\n- Question: which one?\n" if text is None else text)
        if text is None:
            code, out = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/questions.py"), "add",
                                   "--refs", "C13", "--rec", "a", "which one?")
            self.assertEqual(code, 0, out)
        else:
            self.p.write("docs/questions.md", q)

    def test_an_edit_the_questions_guard_denies_is_not_recorded(self):
        self.set_config(modes={"questions": True}, scopeGuard={"mode": "warn"})
        self.ask()
        self.assertEqual(self.hook("src/b.py"), "")
        self.assertEqual(self.deviations(), [])
        # documentation is not denied, so it counts at once
        self.assertIn("outside the scope", self.hook("docs/other.md"))
        code, out = self.p.run(sys.executable, "-B", str(self.p.work / ".claude/gw/scripts/questions.py"), "accept-risk",
                               "--refs", "C13")
        self.assertEqual(code, 0, out)
        self.assertIn("`src/b.py` is outside the scope", self.hook("src/b.py"))  # the warning was not spent
        self.assertEqual([d["path"] for d in self.deviations()], ["docs/other.md", "src/b.py"])

    def test_an_unreadable_questions_file_denies_so_nothing_is_recorded(self):
        self.set_config(modes={"questions": True}, scopeGuard={"mode": "warn"})
        (self.p.work / "docs/questions.md").write_bytes(b"\xff\xfe\x00")
        self.assertEqual(self.hook("src/b.py"), "")
        self.assertEqual(self.deviations(), [])

    def test_guide_mode_questions_do_not_stop_the_record(self):
        self.set_config(modes={"questions": False})
        self.ask()
        self.assertIn("outside the scope", self.hook("src/b.py"))
        self.assertEqual(len(self.deviations()), 1)


class Parsing(unittest.TestCase):
    def test_files_of(self):
        self.assertEqual(task.files_of(RECORD), ["src/a.py", "src/lib/", "tests/test_*.py", "docs/tasks/C13/"])
        self.assertIsNone(task.files_of("# X\n\n## Goal\n\nx\n"))
        self.assertEqual(task.files_of("## Files\n\n`./a\\b.py`, `/abs`, `../up`, `C:/x`\n"), ["a/b.py"])

    def test_in_files(self):
        self.assertTrue(task.in_files("src/lib", ["src/lib/"]))
        self.assertTrue(task.in_files("a/b/c.py", ["a/*.py"]))  # fnmatch: * crosses folders
        self.assertFalse(task.in_files("src/libx.py", ["src/lib"]))

    def test_related_of(self):
        self.assertEqual(task.related_of("# X\n\nRelated: C14, C15\n"), ["C14", "C15"])


class NewRelated(Base):
    config = {"taskId": "[A-H]\\d+"}
    hooks = ()

    def test_new_related_links_both_records(self):
        p = self.p
        script = str(p.work / ".claude/gw/scripts/task.py")
        code, out = p.run(sys.executable, "-B", script, "new", "C20", "--related", "C13")
        self.assertEqual(code, 1)
        self.assertIn("docs/tasks/C13.md does not exist", out)
        self.assertEqual(p.run(sys.executable, "-B", script, "new", "C13")[0], 0)
        code, out = p.run(sys.executable, "-B", script, "new", "C20", "--related", "C13")
        self.assertEqual(code, 0, out)
        self.assertIn("Related: C13", (p.work / "docs/tasks/C20.md").read_text())
        old = (p.work / "docs/tasks/C13.md").read_text()
        self.assertIn("Related: C20", old)
        self.assertEqual(task.related_of(old), ["C20"])


if __name__ == "__main__":
    unittest.main()
