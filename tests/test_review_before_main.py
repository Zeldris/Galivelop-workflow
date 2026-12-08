"""scripts/review-before-main.sh, the PreToolUse hook that keeps unreviewed code and red CI out of the protected
branch through pull requests, against temporary repos: a bare "origin" plus a clone laid out like a project that
applied the workflow (test_hooks.Project). The PR head is read from origin with `git ls-remote`; GitHub API calls go
to a fake `gh` (or a fake `curl`) on PATH that prints the canned JSON in GH_PR / GH_RUNS / GH_STATUS.

Covers the Installer's P1 list (docs/proposals/2026-10-21-instalador-wmf-tarkor.md) plus private-project-1's `gh pr` in Bash
and commit statuses, and the portal's mark rule (ancestor with no code after it).
"""
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from test_hooks import ROOT, Project, Snapshot

FAKE_GH = """#!/bin/sh
case "$1" in
  auth) echo "fake gh: the hook must check access by reading the repo, not gh auth status" >&2; exit 1 ;;
  api) ;;
  *) echo "fake gh: unsupported $*" >&2; exit 1 ;;
esac
# Like a GitHub App installation token: /user is 403, the repo itself can be read.
[ "$2" != "user" ] || { echo "gh: Resource not accessible by integration (HTTP 403)" >&2; exit 1; }
case "$2" in
  repos/*/*/*) ;;
  repos/*/*)
    [ -z "${GH_UNAUTH:-}" ] || { echo "not logged in" >&2; exit 1; }
    if [ -n "${GH_AUTH_ONCE:-}" ]; then [ ! -e "$GH_AUTH_ONCE" ] || exit 1; : > "$GH_AUTH_ONCE"; fi
    [ -z "${GH_PROBE_LOG:-}" ] || echo "$2" >> "$GH_PROBE_LOG"
    echo '{"full_name":"x"}'; exit 0 ;;
esac
[ -z "${GH_CALL_LOG:-}" ] || echo "$2" >> "$GH_CALL_LOG"
if [ -n "${GH_FAIL:-}" ]; then echo "gh: HTTP 502: Bad Gateway (fake)" >&2; exit 1; fi
case "$2" in
  */annotations) id="${2%/annotations}"; id="${id##*/}"
    eval "printf '%s' \\"\\${GH_NOTES_$id:-[]}\\"" ;;
  *check-runs*) printf '%s' "$GH_RUNS" ;;
  */status*) printf '%s' "$GH_STATUS" ;;
  *pulls*) printf '%s' "$GH_PR" ;;
  *) echo "fake gh: unknown path $2" >&2; exit 1 ;;
esac
"""
# Answers like the API and records the header it got on stdin (the token must not be on the command line).
FAKE_CURL = """#!/bin/sh
cat > "$CURL_LOG"
for a in "$@"; do url="$a"; done
echo "$@" >> "$CURL_LOG"
case "$url" in
  *check-runs*) printf '%s' "$GH_RUNS" ;;
  */status*) printf '%s' "$GH_STATUS" ;;
  *pulls*) printf '%s' "$GH_PR" ;;
  *) exit 22 ;;
esac
"""
GREEN_RUNS = {"total_count": 1, "check_runs": [{"name": "comprobar", "status": "completed", "conclusion": "success"}]}
NO_STATUSES = {"state": "pending", "statuses": []}


class Hook(Snapshot):
    prefix = "gw-revision-"

    def build(self):
        p = self.p = Project(self.tmp)
        self.script = p.work / ".claude" / "gw" / "scripts" / "review-before-main.sh"
        shutil.copy2(ROOT / "scripts" / "review-before-main.sh", self.script)
        shutil.copy2(ROOT / "scripts" / "ci-status.py", self.script.parent / "ci-status.py")  # the API reader it loads
        p.commit("add the hook")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.base = p.sha()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for name, text in (("gh", FAKE_GH), ("curl", FAKE_CURL)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        p.git("checkout", "-q", "-b", "feature")
        p.write("src/code.py", "x = 1\n"); p.commit("code"); self.code = p.sha()
        self.push()

    # helpers ------------------------------------------------------------------------------------------------------
    def push(self, branch="feature"):
        self.p.git("push", "-q", "--no-verify", "-f", "origin", f"HEAD:refs/heads/{branch}")

    def mark(self, sha=None):
        p = self.p
        p.write("docs/revisado.txt", (sha or p.sha()) + "\n"); p.commit("mark")
        return p.sha()

    def hook(self, tool, data, pr=None, runs=GREEN_RUNS, statuses=NO_STATUSES, env=None):
        event = json.dumps({"tool_name": tool, "tool_input": data})
        full = dict(self.p.env, PATH=f"{self.bin}:{self.p.env['PATH']}", GH_PR=json.dumps(pr or {}),
                    GH_RUNS=json.dumps(runs), GH_STATUS=json.dumps(statuses), CURL_LOG=str(self.tmp / "curl.log"))
        for name in ("GITHUB_TOKEN", "GH_TOKEN", "CLAUDE_PROJECT_DIR"):
            full.pop(name, None)
        full.update(env or {})
        # Run from outside the repo: the root must come from the script's path.
        r = subprocess.run(["bash", str(self.script)], input=event, capture_output=True, text=True, env=full,
                           cwd=self.tmp)
        return r.returncode, r.stdout + r.stderr

    def create(self, base="main", head="feature", **kw):
        return self.hook("mcp__github__create_pull_request",
                         {"owner": "o", "repo": "r", "base": base, "head": head, "title": "t"}, **kw)

    def pr(self, sha=None, base="main"):
        return {"base": {"ref": base}, "head": {"sha": sha or self.p.sha(), "ref": "feature"},
                "html_url": "https://github.com/o/r/pull/7"}

    def merge(self, tool="merge_pull_request", **kw):
        return self.hook(f"mcp__github__{tool}", {"owner": "o", "repo": "r", "pullNumber": 7}, **kw)

    def bash(self, command, **kw):
        return self.hook("Bash", {"command": command}, **kw)

    def assertBlocked(self, result, *texts):
        code, out = result
        self.assertEqual(code, 2, out)
        for text in texts:
            self.assertIn(text, out)

    def assertAllowed(self, result):
        code, out = result
        self.assertEqual(code, 0, out)

    # Installer P1 -------------------------------------------------------------------------------------------------
    def test_other_base_allowed(self):
        code, out = self.create(base="develop")
        self.assertEqual((code, out), (0, ""))

    def test_no_mark_blocked_with_the_fix(self):
        self.assertBlocked(self.create(), "no review mark", "src/code.py", "reviewed.sh && git push")

    def test_mark_on_the_branch_head_on_github_allowed(self):
        self.mark(); self.push()
        self.assertAllowed(self.create())

    def test_reviewed_but_unpushed_blocked(self):
        self.mark()  # only local: origin/feature still has the unmarked code
        self.assertBlocked(self.create(), "no review mark", self.code[:12])

    def test_head_fetched_without_writing_refs(self):
        other = self.tmp / "other"
        self.p.git("clone", "-q", "--branch", "feature", str(self.p.bare), str(other), cwd=self.tmp)
        (other / "docs" / "revisado.txt").write_text(self.code + "\n")
        self.p.git("add", "-A", cwd=other); self.p.git("commit", "-q", "-m", "mark", cwd=other)
        self.p.git("push", "-q", "--no-verify", "origin", "HEAD:refs/heads/elsewhere", cwd=other)
        refs_before = self.p.git("for-each-ref").stdout
        self.assertAllowed(self.create(head="elsewhere"))
        self.assertEqual(self.p.git("for-each-ref").stdout, refs_before)

    def test_update_without_base_ignored(self):
        self.assertAllowed(self.hook("mcp__github__update_pull_request",
                                     {"owner": "o", "repo": "r", "pullNumber": 7, "title": "x"}))

    def test_update_to_protected_base_guarded_as_create(self):
        data = {"owner": "o", "repo": "r", "pullNumber": 7, "base": "main"}
        self.assertBlocked(self.hook("mcp__github__update_pull_request", data, pr=self.pr(base="develop")),
                           "no review mark")
        self.mark(); self.push()
        self.assertAllowed(self.hook("mcp__github__update_pull_request", data, pr=self.pr(base="develop"),
                                     runs={"total_count": 0, "check_runs": []}))

    def test_auto_merge_guarded_as_merge(self):
        self.mark(); self.push()
        red = {"total_count": 1, "check_runs": [{"name": "comprobar", "status": "in_progress", "conclusion": None}]}
        self.assertBlocked(self.merge("enable_pr_auto_merge", pr=self.pr(), runs=red), "not green",
                           "comprobar: in_progress")
        self.assertAllowed(self.merge("enable_pr_auto_merge", pr=self.pr()))

    def test_update_pull_request_branch_ignored(self):
        self.assertAllowed(self.hook("mcp__github__update_pull_request_branch",
                                     {"owner": "o", "repo": "r", "pullNumber": 7}))

    def test_head_as_owner_colon_branch(self):
        self.assertBlocked(self.create(head="someone:feature"), "no review mark")
        self.mark(); self.push()
        self.assertAllowed(self.create(head="someone:feature"))

    def test_origin_error_visible(self):
        self.p.git("remote", "set-url", "origin", str(self.tmp / "missing.git"))
        self.assertBlocked(self.create(), "cannot query origin", "missing.git", "ls-remote")

    def hang_git(self, seconds, limit):
        """A `git` ahead on PATH that sleeps on `ls-remote`, and reviewGitTimeout set to `limit` in the working tree."""
        wrapper = self.bin / "git"
        wrapper.write_text(f'#!/bin/sh\ncase "$*" in *ls-remote*) sleep {seconds};; esac\n'
                           f'exec "{shutil.which("git")}" "$@"\n')
        wrapper.chmod(0o755)
        gw = self.p.work / ".claude" / "gw.json"
        cfg = json.loads(gw.read_text())
        cfg["reviewGitTimeout"] = limit
        gw.write_text(json.dumps(cfg))

    def test_c2_a_git_that_hangs_blocks_with_the_limit_and_the_retry_command(self):
        self.hang_git(5, 1)
        code, out = self.create()
        self.assertEqual(code, 2, out)
        self.assertIn("took more than 1s", out)
        self.assertIn("so the PR cannot be checked", out)
        self.assertIn("retry: git -C", out)
        self.assertIn("ls-remote origin refs/heads/", out)
        self.assertIn("reviewGitTimeout", out)

    def test_c2_a_longer_reviewGitTimeout_lets_a_slow_git_answer(self):
        self.hang_git(2, 30)
        self.assertBlocked(self.create(), "no review mark")  # git answered (slowly): the usual rule judges the PR

    def test_c2_zero_means_no_limit(self):
        self.hang_git(2, 0)
        self.assertBlocked(self.create(), "no review mark")

    def test_branch_not_on_origin_blocked(self):
        self.assertBlocked(self.create(head="nowhere"), "not on origin", "push.sh nowhere")

    # the mark rule (portal) ---------------------------------------------------------------------------------------
    def test_code_after_mark_blocked(self):
        self.mark()
        self.p.write("src/code.py", "x = 2\n"); self.p.commit("more code"); self.push()
        self.assertBlocked(self.create(), "code changed after the review mark")

    def test_only_content_after_mark_allowed(self):
        self.mark()
        self.p.write("docs/notes.md", "after review\n"); self.p.commit("content"); self.push()
        self.assertAllowed(self.create())

    def relax(self, **changes):
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg.update(changes)
        p.write(".claude/gw.json", json.dumps(cfg)); p.commit("relax the rule"); self.push()

    def many_code_files(self, n):
        for i in range(n):
            self.p.write(f"src/m{i:02d}.py", f"x = {i}\n")
        self.p.commit("many code files"); self.push()

    def listed_files(self, result):
        text = json.dumps(result)
        return sum(1 for i in range(30) if f"src/m{i:02d}.py" in text), text

    def test_list_files_default_lists_ten_and_counts_the_rest(self):
        self.many_code_files(13)
        result = self.create()
        self.assertBlocked(result, "no review mark")
        shown, text = self.listed_files(result)
        self.assertGreaterEqual(shown, 8)
        self.assertLessEqual(shown, 10)
        self.assertRegex(text, r"and \d+ more")

    def test_list_files_key_changes_how_many_are_listed(self):
        self.many_code_files(13)
        default_shown, _ = self.listed_files(self.create())
        self.relax(reviewBeforeMainListFiles=2)
        shown, text = self.listed_files(self.create())
        self.assertLess(shown, default_shown)
        self.assertIn("more", text)

    def test_pr_cannot_widen_content_to_pass_its_own_code(self):
        self.relax(content=[".*"])
        self.assertBlocked(self.create(), "no review mark", ".claude/gw.json", "src/code.py")

    def test_pr_cannot_unprotect_its_base(self):
        self.relax(protectedBranch="release")
        self.assertBlocked(self.create(), "no review mark")
        self.assertBlocked(self.merge(pr=self.pr()), "no review mark")

    def test_pr_cannot_move_the_mark_to_a_file_it_writes(self):
        p = self.p
        self.relax(reviewMark="src/mark.txt")
        p.write("src/mark.txt", p.sha() + "\n"); p.commit("own mark"); self.push()
        self.assertBlocked(self.create(), "no review mark (docs/revisado.txt)")

    def test_reviewed_config_change_allowed(self):
        self.relax(content=[".*"])
        self.mark(); self.push()
        self.assertAllowed(self.create())

    def test_pr_to_an_open_branch_with_an_invalid_config_allowed(self):
        p = self.p
        p.git("checkout", "-q", "-b", "wip", p.base)
        p.write(".claude/gw.json", "{not json"); p.commit("broken config"); self.push("wip")
        p.git("checkout", "-q", "feature")
        self.assertAllowed(self.create(base="wip"))

    def test_branch_with_only_content_needs_no_mark(self):
        p = self.p
        p.git("checkout", "-q", "-b", "texts", p.base)
        p.write("docs/notes.md", "just text\n"); p.commit("text"); self.push("texts")
        self.assertAllowed(self.create(head="texts"))

    def test_mark_from_another_branch_blocked(self):
        p = self.p
        p.git("checkout", "-q", "-b", "stray", p.base)
        p.write("src/other.py", "y = 1\n"); p.commit("other code")
        self.mark(self.code); self.push("stray")
        self.assertBlocked(self.create(head="stray"), "not an ancestor")

    # merge: CI ----------------------------------------------------------------------------------------------------
    def test_merge_green_and_marked_allowed(self):
        self.mark(); self.push()
        self.assertAllowed(self.merge(pr=self.pr(), statuses={"statuses": [{"context": "vercel", "state": "success"}]}))

    def test_merge_without_mark_blocked_even_with_green_ci(self):
        self.assertBlocked(self.merge(pr=self.pr()), "no review mark")

    def test_merge_red_check_run_blocked(self):
        self.mark(); self.push()
        runs = {"total_count": 2, "check_runs": [GREEN_RUNS["check_runs"][0],
                                                 {"name": "macos", "status": "completed", "conclusion": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), runs=runs), "not green", "macos: failure",
                           "https://github.com/o/r/pull/7")

    # D20: ciIgnore, foreign checks that do not block --------------------------------------------------------------
    def set_ignore(self, ignore, on="main"):
        """ciIgnore in the config of the protected branch tip (what the hook reads)."""
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["ciIgnore"] = ignore
        p.git("checkout", "-q", on)
        p.write(".claude/gw.json", json.dumps(cfg, indent=2)); p.commit("ciIgnore")
        p.git("push", "-q", "--no-verify", "origin", on)
        p.git("checkout", "-q", "feature"); p.git("merge", "-q", on)
        self.mark(); self.push()

    def test_merge_ignores_a_red_foreign_status_named_in_ciignore(self):
        self.set_ignore(["vercel"])
        statuses = {"statuses": [{"context": "vercel", "state": "failure"}]}
        self.assertAllowed(self.merge(pr=self.pr(), statuses=statuses))

    def test_merge_ciignore_pattern_and_pending_foreign_check_run(self):
        self.set_ignore(["deploy-*"])
        runs = {"total_count": 2, "check_runs": [GREEN_RUNS["check_runs"][0],
                                                 {"name": "deploy-prod", "status": "in_progress", "conclusion": None}]}
        self.assertAllowed(self.merge(pr=self.pr(), runs=runs))

    def test_merge_ciignore_never_hides_the_projects_own_red_check(self):
        self.set_ignore(["vercel"])
        runs = {"total_count": 1, "check_runs": [{"name": "comprobar", "status": "completed", "conclusion": "failure"}]}
        statuses = {"statuses": [{"context": "vercel", "state": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), runs=runs, statuses=statuses), "not green", "comprobar: failure")

    def test_merge_ciignore_is_exact_not_a_prefix(self):
        self.set_ignore(["vercel"])
        statuses = {"statuses": [{"context": "vercel-preview", "state": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), statuses=statuses), "vercel-preview: failure")

    def test_merge_with_only_ignored_checks_counts_as_no_ci(self):
        self.set_ignore(["vercel"])
        statuses = {"statuses": [{"context": "vercel", "state": "success"}]}
        self.assertBlocked(self.merge(pr=self.pr(), runs={"total_count": 0, "check_runs": []}, statuses=statuses),
                           "no CI has reported")

    def test_merge_ciignore_of_the_pr_branch_does_not_count_when_main_has_none(self):
        self.mark(); self.push()
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["ciIgnore"] = ["vercel"]
        p.write(".claude/gw.json", json.dumps(cfg, indent=2)); p.commit("ignore it myself")
        self.mark(); self.push()
        statuses = {"statuses": [{"context": "vercel", "state": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), statuses=statuses), "vercel: failure")

    def test_missing_or_broken_ci_status_blocks_with_the_fix(self):
        self.mark(); self.push()
        reader = self.script.parent / "ci-status.py"
        reader.unlink()
        self.assertBlocked(self.merge(pr=self.pr()), "cannot load ci-status.py", "/gw-update")
        reader.write_text("def broken(:\n")
        self.assertBlocked(self.merge(pr=self.pr()), "cannot load ci-status.py", "/gw-update")

    def test_merge_failed_commit_status_blocked(self):
        self.mark(); self.push()
        statuses = {"statuses": [{"context": "vercel", "state": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), statuses=statuses), "vercel: failure")

    def test_merge_with_no_ci_reported_blocked(self):
        self.mark(); self.push()
        self.assertBlocked(self.merge(pr=self.pr(), runs={"total_count": 0, "check_runs": []}), "no CI",
                           "checked only locally", "with their confirmation")

    # Installer P3: a green local run of the CI (ci-local.py --record) stands in for a CI that did not start ----------
    NO_CI = {"total_count": 0, "check_runs": []}

    def local_log(self, *lines, path="docs/records/ci-local.md"):
        """Commits the local CI log with these lines (each "green", "red" or "dirty" with its sha) and pushes."""
        text = "# Local CI\n\n"
        for state, sha in lines:
            mark = " (uncommitted changes)" if state == "dirty" else ""
            what = "red: job j, step s: exit 1" if state == "red" else "green (3 steps run, event pull_request)"
            text += f"- 2026-10-26 · `{sha[:12]}`{mark} · {what}\n"
        self.p.write(path, text); self.p.commit("CI run locally")
        self.push()

    def assertNeedsLocalRun(self, result):
        self.assertBlocked(result, "no green local run", "ci-local.py --record", "checked only locally",
                           "with their confirmation")

    def test_merge_no_ci_with_green_local_run_allowed(self):
        sha = self.mark()
        self.local_log(("green", sha))
        self.assertAllowed(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_no_ci_old_spanish_log_counts_while_the_key_is_absent(self):
        sha = self.mark()
        self.local_log(("green", sha), path="docs/registros/ci-local.md")  # the head has only the old name
        self.assertAllowed(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_no_ci_green_local_run_then_only_content_allowed(self):
        sha = self.mark()
        self.local_log(("red", sha), ("green", sha))
        self.p.write("docs/notes.md", "more\n"); self.p.commit("docs"); self.push()
        self.assertAllowed(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_billing_unstarted_with_green_local_run_allowed(self):
        sha = self.mark()
        self.local_log(("green", sha))
        runs = {"total_count": 1, "check_runs": [{"id": 11, "name": "linux", "status": "completed",
                                                  "conclusion": "failure", "output": {"summary": self.BILLING}}]}
        self.assertAllowed(self.merge(pr=self.pr(), runs=runs))

    def test_merge_no_ci_with_only_dirty_or_red_local_runs_blocked(self):
        sha = self.mark()
        self.local_log(("dirty", sha), ("red", sha))
        self.assertNeedsLocalRun(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_no_ci_green_local_run_of_another_branch_blocked(self):
        p = self.p
        p.git("checkout", "-q", "-b", "other", "main")
        p.write("src/other.py", "y = 2\n"); p.commit("other"); other = p.sha()
        p.git("checkout", "-q", "feature")
        self.mark()
        self.local_log(("green", other), ("green", "0123456789ab"))
        self.assertNeedsLocalRun(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_no_ci_green_local_run_with_code_after_it_blocked(self):
        p = self.p
        before = self.code
        p.write("src/more.py", "z = 3\n"); p.commit("more code")
        self.mark()
        self.local_log(("green", before))
        self.assertNeedsLocalRun(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_no_ci_local_log_is_the_protected_branch_one(self):
        p = self.p
        gw = p.work / ".claude" / "gw.json"
        cfg = json.loads(gw.read_text())
        cfg["ciLocalLog"] = "ci/local.md"
        gw.write_text(json.dumps(cfg)); p.commit("move the local CI log in the PR only")
        sha = self.mark()
        self.local_log(("green", sha), path="ci/local.md")
        # The PR cannot pick its own log: main's config (the default place) decides.
        self.assertBlocked(self.merge(pr=self.pr(), runs=self.NO_CI), "docs/records/ci-local.md on the PR head")
        p.git("checkout", "-q", "main")
        gw.write_text(json.dumps(cfg)); p.commit("move the local CI log")
        p.git("push", "-q", "--no-verify", "origin", "main")
        p.git("checkout", "-q", "feature")
        p.git("merge", "-q", "--no-edit", "main")
        sha = self.mark()
        self.local_log(("green", sha), path="ci/local.md")
        self.assertAllowed(self.merge(pr=self.pr(), runs=self.NO_CI))

    def test_merge_real_failure_with_green_local_run_keeps_not_green(self):
        sha = self.mark()
        self.local_log(("green", sha))
        runs = {"total_count": 1, "check_runs": [{"name": "linux", "status": "completed", "conclusion": "failure"}]}
        code, out = self.merge(pr=self.pr(), runs=runs)
        self.assertBlocked((code, out), "is not green", "linux: failure")
        self.assertNotIn("ci-local.py", out)

    BILLING = "The job was not started because recent account payments have failed or your spending limit needs to be increased."

    def test_merge_check_runs_not_started_for_billing_say_so(self):
        self.mark(); self.push()
        runs = {"total_count": 2, "check_runs": [
            {"id": 11, "name": "linux", "status": "completed", "conclusion": "failure"},
            {"id": 12, "name": "macos", "status": "completed", "conclusion": "failure"}]}
        notes = json.dumps([{"message": self.BILLING}])
        code, out = self.merge(pr=self.pr(), runs=runs, env={"GH_NOTES_11": notes, "GH_NOTES_12": notes})
        self.assertBlocked((code, out), "GitHub did not start the CI of PR #", "): billing or spending limit",
                           "checked only locally", "with their confirmation")
        self.assertNotIn("is not green", out)

    def test_merge_billing_in_output_summary_without_extra_call(self):
        self.mark(); self.push()
        runs = {"total_count": 1, "check_runs": [{"id": 11, "name": "linux", "status": "completed",
                                                  "conclusion": "failure", "output": {"summary": self.BILLING}}]}
        self.assertBlocked(self.merge(pr=self.pr(), runs=runs, env={"GH_NOTES_11": "not json"}),
                           "GitHub did not start the CI", "checked only locally")

    def test_merge_billing_plus_real_failure_keeps_not_green(self):
        self.mark(); self.push()
        runs = {"total_count": 2, "check_runs": [
            {"id": 11, "name": "linux", "status": "completed", "conclusion": "failure"},
            {"id": 12, "name": "macos", "status": "completed", "conclusion": "failure"}]}
        env = {"GH_NOTES_11": json.dumps([{"message": self.BILLING}]),  # linux: not started; macos: a real failure
               "GH_NOTES_12": json.dumps([{"message": "Process completed with exit code 1."}])}
        code, out = self.merge(pr=self.pr(), runs=runs, env=env)
        self.assertBlocked((code, out), "is not green", "linux: failure", "macos: failure")
        self.assertNotIn("did not start", out)

    def test_merge_billing_plus_failed_status_keeps_not_green(self):
        self.mark(); self.push()
        runs = {"total_count": 1, "check_runs": [{"id": 11, "name": "linux", "status": "completed",
                                                  "conclusion": "failure"}]}
        code, out = self.merge(pr=self.pr(), runs=runs, env={"GH_NOTES_11": json.dumps([{"message": self.BILLING}])},
                               statuses={"statuses": [{"context": "vercel", "state": "failure"}]})
        self.assertBlocked((code, out), "is not green", "vercel: failure")
        self.assertNotIn("did not start", out)

    def test_merge_failure_without_billing_note_keeps_not_green(self):
        self.mark(); self.push()
        runs = {"total_count": 1, "check_runs": [{"id": 11, "name": "linux", "status": "completed",
                                                  "conclusion": "failure"}]}
        code, out = self.merge(pr=self.pr(), runs=runs, env={"GH_NOTES_11": json.dumps([{"message": "Process exited 1"}])})
        self.assertBlocked((code, out), "is not green", "linux: failure")
        self.assertNotIn("did not start", out)

    def test_merge_annotations_call_failing_keeps_not_green(self):
        self.mark(); self.push()
        runs = {"total_count": 1, "check_runs": [{"id": 11, "name": "linux", "status": "completed",
                                                  "conclusion": "failure"}]}
        self.assertBlocked(self.merge(pr=self.pr(), runs=runs, env={"GH_NOTES_11": "not json"}), "is not green",
                           "linux: failure")

    def test_merge_to_other_base_allowed(self):
        self.assertAllowed(self.merge(pr=self.pr(base="develop")))

    def test_api_failure_blocks(self):
        self.mark(); self.push()
        self.assertBlocked(self.merge(pr=self.pr(), env={"GH_FAIL": "1"}), "502", "retry")

    def test_no_gh_auth_and_no_token_blocks(self):
        self.mark(); self.push()
        self.assertBlocked(self.merge(pr=self.pr(), env={"GH_UNAUTH": "1"}), "GITHUB_TOKEN")

    def test_token_fallback_uses_curl_with_token_on_stdin(self):
        self.mark(); self.push()
        token = "t0k3n-for-tests"  # gw-allow-secret
        self.assertAllowed(self.merge(pr=self.pr(), env={"GH_UNAUTH": "1", "GITHUB_TOKEN": token}))
        log = (self.tmp / "curl.log").read_text()
        self.assertIn(f"Authorization: Bearer {token}", log.splitlines()[0])
        self.assertNotIn(token, "\n".join(log.splitlines()[1:]))

    # Bash (private-project-1) -------------------------------------------------------------------------------------
    def test_gh_pr_create_to_main_guarded(self):
        self.assertBlocked(self.bash('git push && gh pr create --base main --title "x" --body "y"'), "no review mark")
        self.assertBlocked(self.bash("gh pr create --fill"), "no review mark")  # no --base: the default branch

    def test_gh_pr_create_to_other_base_allowed(self):
        self.assertAllowed(self.bash("gh pr create --base develop --fill"))
        self.assertAllowed(self.bash("gh pr create --base=develop --fill"))

    def test_gh_pr_merge_guarded_with_repo_flag(self):
        self.mark(); self.push()
        red = {"total_count": 1, "check_runs": [{"name": "linux", "status": "completed", "conclusion": "failure"}]}
        self.assertBlocked(self.bash("gh pr merge 7 -R o/r --squash", pr=self.pr(), runs=red), "linux: failure")
        self.assertAllowed(self.bash("gh pr merge 7 -R o/r --squash", pr=self.pr()))

    def test_gh_pr_merge_with_global_repo_flag_guarded(self):
        self.assertBlocked(self.bash("gh -R o/r pr merge 7 --squash", pr=self.pr()), "no review mark")
        self.assertBlocked(self.bash("gh --repo o2/r2 pr merge 7", pr=self.pr(), env={"GH_FAIL": "1"}),
                           "PR #7 of o2/r2")
        self.assertBlocked(self.bash("GH_REPO=o3/r3 gh pr merge 7", pr=self.pr(), env={"GH_FAIL": "1"}),
                           "PR #7 of o3/r3")

    def test_gh_pr_merge_inside_a_shell_or_eval_guarded(self):
        for command in ('bash -c "gh pr merge 7 -R o/r"', "sh -c 'gh pr merge 7 -R o/r --squash'",
                        'zsh -lc "cd x && gh -R o/r pr merge 7"', 'eval "gh pr merge 7 -R o/r"', "eval gh pr merge 7 -R o/r"):
            self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")

    def test_gh_pr_with_tabs_and_escaped_newlines_guarded(self):
        # The pre-filter reads the raw JSON, where a tab is `\t` and a newline `\n` (backslash + letter): those are
        # word separators, and a backslash-newline continuation joins the words of one command.
        for command in ("gh\tpr\tmerge 7 -R o/r", "gh\tpr\tmerge\t7\t-R\to/r", "gh \\\npr merge 7 -R o/r",
                        "gh\\\npr merge 7 -R o/r", "gh pr \\\n  merge 7 -R o/r", "gh pr\\\r\nmerge 7 -R o/r",
                        "gh\tapi\t-X\tPUT\trepos/o/r/pulls/7/merge", "gh api -X PUT repos/o/r/pulls/7/\\\nmerge"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        for command in ("gh\tpr\tcreate\t--base\tmain", "gh \\\npr \\\ncreate --fill", "gh\\\npr create --fill"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "no review mark")
        self.assertAllowed(self.bash("gh\tpr\tcreate\t--base\tdevelop"))
        self.assertAllowed(self.bash("gh\tpr\tview\t7"))

    def test_escaped_backslash_before_a_newline_does_not_continue_the_line(self):
        # In bash `\\<newline>` is a literal backslash and the newline ends the command: the next line runs on its own.
        for command in ("echo x \\\\\ngh pr merge 7 -R o/r", "x=\\\\\ngh pr merge 1 -R o/r", "echo x \\\\\\\\\ngh pr merge 7 -R o/r"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        self.assertAllowed(self.bash("echo x \\\\\ngh pr view 7 -R o/r"))

    def test_a_newline_always_ends_a_comment(self):
        # `# x\\<newline>` does not continue the comment in bash: the next line is a command.
        for command in ("true # x\\\ngh pr merge 7 -R o/r", "true # x\\\ngh pr \\\nmerge 7 -R o/r"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")

    def test_a_repeated_reading_judges_each_action_once(self):
        # `gh pr merge 7 \\<newline>x` is read joined and with a space: same action, one set of API calls.
        self.mark(); self.push()
        log = self.tmp / "gh-calls.log"
        self.assertAllowed(self.bash("gh pr merge 7 -R o/r \\\nx", pr=self.pr(), env={"GH_CALL_LOG": str(log)}))
        calls = log.read_text().splitlines()
        self.assertEqual(len(calls), len(set(calls)), f"repeated API calls: {calls}")

    def test_multiline_quoted_text_and_heredoc_bodies_that_mention_a_merge_are_not_guarded(self):
        # Regression of fafe0ab: each physical line was judged alone, so a quote left open by a line ("cannot parse")
        # or a heredoc body inside "$(cat <<'EOF' ...)" was read as a command. This repo's own commit messages
        # mention `gh pr merge`.
        for command in ('git commit -m "Fix\n\ngh pr merge 7 is judged"', 'echo "x\nuse gh pr create later"',
                        "git commit -m 'Fix\n\ngh pr create --base main later'",
                        "git commit -m \"$(cat <<'EOF'\nTitle\n\ngh pr merge 7 is mentioned here\nEOF\n)\""):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command, pr=self.pr()))
        # ...but the command after such a text is still judged
        self.assertBlocked(self.bash('git commit -m "a\nb"\ngh pr merge 7 -R o/r', pr=self.pr()), "no review mark")
        self.assertBlocked(self.bash('echo "x\ny" && gh pr create --fill'), "no review mark")

    def test_a_command_that_cannot_be_parsed_is_blocked_if_any_reading_looks_like_a_merge(self):
        # Regression of 8f4150b: an apostrophe in a comment, `$'..'` or a heredoc body makes the text unparseable, the
        # joined readings fail too, and a continuation splits the word (`mer\\<nl>ge`) so the text as it is does not
        # look like a merge. Bash runs it: it must be blocked, with the parse reason.
        for command in ("true # don't\ngh pr mer\\\nge 7", "echo $'it\\'s'; gh pr mer\\\nge 7",
                        "cat <<EOF\ndon't\nEOF\ngh pr mer\\\nge 7",
                        "true # don't\ngh api -X PUT repos/o/r/pulls/7/\\\nmerge", "true # don't\ngh pr cre\\\nate --fill"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "cannot parse the command")
        self.assertAllowed(self.bash("true # don't\ngh pr vi\\\new 7"))

    def test_prefix_options_combined_and_exec_a(self):
        for prefix in ("sudo -Eu root", "sudo -Eu root -g wheel", "exec -a x"):
            with self.subTest(prefix=prefix):
                self.assertBlocked(self.bash(f"{prefix} gh pr merge 7 -R o/r", pr=self.pr()), "no review mark")
                self.assertAllowed(self.bash(f"{prefix} gh pr view 7"))

    def test_flags_between_pr_and_the_subcommand_are_read(self):
        for command in ("gh pr --repo o/r merge 7", "gh pr -R o/r merge 7 --squash", "gh pr --repo=o/r merge 7",
                        "gh pr -Ro/r merge 7"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        for command in ("gh pr -R o/r create --base main", "gh pr --repo o/r create --fill"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "no review mark")
        # the repo given there is the one judged
        self.assertBlocked(self.bash("gh pr --repo o2/r2 merge 7", pr=self.pr(), env={"GH_FAIL": "1"}), "PR #7 of o2/r2")
        self.assertAllowed(self.bash("gh pr -R o/r create --base develop"))
        self.assertAllowed(self.bash("gh pr -R o/r view 7"))

    def test_command_prefixes_that_take_an_argument_are_skipped(self):
        for prefix in ("nice -n 5", "nice -n5", "nice --adjustment=5", "time -p", "timeout 5", "timeout -s KILL 5",
                       "timeout --signal=KILL -k 2 5s", "env -u X", "env -u X -i FOO=1", "env -C /tmp", "stdbuf -o0",
                       "stdbuf -oL -e 0", "sudo -u root", "nohup", "timeout --foreground 5 nice -n 5"):
            with self.subTest(prefix=prefix):
                self.assertBlocked(self.bash(f"{prefix} gh pr merge 7 -R o/r", pr=self.pr()), "no review mark")
                self.assertBlocked(self.bash(f"{prefix} gh pr create --fill"), "no review mark")
                self.assertAllowed(self.bash(f"{prefix} gh pr view 7"))
                self.assertAllowed(self.bash(f"{prefix} gh pr create --base develop"))

    def test_gh_pr_merge_through_xargs_guarded(self):
        code, out = self.bash("echo 7 | xargs gh pr merge", pr=self.pr())
        self.assertEqual(code, 2, out)
        self.assertBlocked(self.bash("echo 7 | xargs -n 1 gh pr merge 7 -R o/r", pr=self.pr()), "no review mark")

    def test_gh_api_merge_guarded(self):
        for command in ("gh api -X PUT repos/o/r/pulls/7/merge", "gh api --method PUT /repos/o/r/pulls/7/merge",
                        "gh api --method=PUT repos/o/r/pulls/7/merge", "gh api repos/o/r/pulls/7/merge -f merge_method=squash"):
            self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        # {owner}/{repo}: gh fills them from the current repo, here not on github.com, so it cannot be checked
        self.assertBlocked(self.bash("gh api -XPUT 'repos/{owner}/{repo}/pulls/7/merge'", pr=self.pr()), "owner/repo")
        self.assertBlocked(self.bash("gh api -X PUT repos/o4/r4/pulls/7/merge", pr=self.pr(), env={"GH_FAIL": "1"}),
                           "PR #7 of o4/r4")
        self.assertAllowed(self.bash("gh api repos/o/r/pulls/7/merge"))  # GET: is it merged?
        self.assertAllowed(self.bash("gh api repos/o/r/pulls/7"))

    # E28 E4: other ways to merge, open or retarget a PR ----------------------------------------------------------
    def test_gh_or_curl_inside_a_substitution_is_judged_from_its_text(self):
        hidden = "inside a $(…), backtick or <(…) substitution"
        for command in ('echo "$(gh pr merge 7)"', "echo `gh pr merge 7`", 'x="$(env FOO=1 gh pr create --fill)"',
                        "cat <(gh pr merge 7)", "echo \"$(bash -c 'gh pr merge 7')\"", 'echo "$(/usr/bin/gh pr merge 7)"',
                        'echo "$(curl -X PUT https://api.github.com/repos/o/r/pulls/7/merge)"',
                        'echo "$(gh pr edit 7 --base main)"'):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), hidden)
        for command in ('echo "$(gh pr view 7)"', 'gh pr view "$(git branch --show-current)"',
                        'echo "$(gh pr edit 7 --title x)"', 'echo "$(gh api repos/o/r/pulls)"',
                        "git commit -m \"$(cat <<'EOF'\nfix: run `gh pr merge 7` after review\nEOF\n)\"",
                        "echo 'later: `gh pr create --base main`'"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command, pr=self.pr()))

    def test_gh_alias_that_hides_a_pr_action_blocked(self):
        for command in ('gh alias set m "pr merge"; gh m 7', "gh alias set c 'pr create --fill'", "gh alias set a api",
                        "gh alias set --shell m 'gh pr merge \"$1\"'", "gh alias set e 'pr edit --base main'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "`gh alias set` with an expansion", "run the gh command directly")
        for command in ("gh alias set co 'repo clone'", "gh alias list", "gh alias delete m"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_graphql_mutations_that_merge_open_or_retarget_blocked(self):
        for command in ("gh api graphql -f query='mutation{mergePullRequest(input:{pullRequestId:\"x\"}){clientMutationId}}'",
                        "gh api graphql -f query='mutation{enablePullRequestAutoMerge(input:{}){clientMutationId}}'",
                        "gh api graphql -f query='mutation{createPullRequest(input:{baseRefName:\"main\"}){clientMutationId}}'",
                        "gh api graphql -F query='mutation{updatePullRequest(input:{baseRefName:\"main\"}){clientMutationId}}'",
                        "curl -d '{\"query\":\"mutation{mergePullRequest(input:{}){clientMutationId}}\"}' "
                        "https://api.github.com/graphql"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "runs the mutation", "gh pr merge <number>")
        for command in ("gh api graphql -f query='query{viewer{login}}'",
                        "gh api graphql -f query='mutation{updatePullRequest(input:{title:\"x\"}){clientMutationId}}'"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_alias_import_and_unreadable_graphql_queries_blocked(self):
        self.assertBlocked(self.bash("gh alias import aliases.yml"), "`gh alias import` defines aliases",
                           "gh alias set <name>")
        self.assertBlocked(self.bash("gh alias import - < aliases.yml"), "`gh alias import` defines aliases")
        for command in ("gh api graphql -F query=@q.graphql", "gh api graphql --input q.json",
                        "curl -d @q.json https://api.github.com/graphql"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "reads its query from a file or stdin",
                                   "run the merge by hand after /code-review")
        self.assertAllowed(self.bash("gh api graphql -f query='query{viewer{login}}'"))
        self.assertAllowed(self.bash("gh alias list"))

    # E28 E4, second review ---------------------------------------------------------------------------------------
    def test_every_graphql_mutation_is_judged_not_only_the_first(self):
        command = ("gh api graphql -f query='mutation{a:updatePullRequest(input:{title:\"x\"}){clientMutationId} "
                   "b:mergePullRequest(input:{pullRequestId:\"x\"}){clientMutationId}}'")
        self.assertBlocked(self.bash(command), "runs the mutation mergePullRequest")

    def test_graphql_branch_writes_and_the_contents_api_blocked(self):
        for name in ("mergeBranch", "createCommitOnBranch", "updateRef", "updateRefs", "deleteRef", "enqueuePullRequest"):
            with self.subTest(mutation=name):
                self.assertBlocked(self.bash(f"gh api graphql -f query='mutation{{{name}(input:{{}}){{clientMutationId}}}}'"),
                                   f"runs the mutation {name}")
        for command in ("gh api -X PUT repos/o/r/contents/a.txt -f branch=main -f message=m -f content=eA==",
                        "gh api -X DELETE repos/o/r/contents/a.txt -f message=m -f sha=abc",
                        "curl -X PUT https://api.github.com/repos/o/r/contents/a.txt -d '{\"branch\":\"main\"}'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "writes main, the protected branch", "gh pr create --base main")
        for command in ("gh api repos/o/r/contents/a.txt",
                        "gh api -X PUT repos/o/r/contents/a.txt -f branch=feature -f message=m -f content=eA=="):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_a_substitution_body_is_judged_whole_and_needs_a_write_for_the_api(self):
        hidden = "inside a $(…), backtick or <(…) substitution"
        for command in ('echo "$(cd /tmp && gh pr merge 7)"', 'echo "$(true; gh pr merge 7)"',
                        'echo "$(echo 7 | xargs gh pr merge)"',
                        'echo "$(gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=abc)"'):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), hidden)
        for command in ("SHA=$(gh api repos/o/r/git/refs/heads/main --jq .object.sha)",
                        "B=$(gh api repos/o/r/pulls/7 --jq .base.ref)",
                        'git commit -m "use \\`gh pr merge\\` here"', 'echo "\\$(gh pr merge 7)"'):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command, pr=self.pr()))

    def test_combined_short_options_and_curl_config_are_read(self):
        for command in ("curl -sX PUT https://api.github.com/repos/o/r/pulls/7/merge", "gh api -iX PUT repos/o/r/pulls/7/merge",
                        "gh api -XPUT repos/o/r/pulls/7/merge"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        self.assertBlocked(self.bash("curl -X PATCH -sd '{\"base\":\"main\"}' https://api.github.com/repos/o/r/pulls/7",
                                     pr=self.pr(base="develop")), "no review mark")
        for command in ("curl -K opts.txt https://api.github.com/repos/o/r/pulls/7/merge", "curl -sK opts.txt",
                        "curl --config=opts.txt https://ghe.example/api/v3/repos/o/r/pulls"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "reads options from a config file", "gh pr merge <number>")
        self.assertAllowed(self.bash("curl -sL https://api.github.com/repos/o/r/pulls/7"))

    def test_aliases_with_the_word_pr_or_a_shell_blocked(self):
        for command in ("gh alias set p pr", "gh alias set p 'pr $1'", "gh alias set -s x 'echo hi'",
                        "gh alias set x '!gh pr merge 7'", "gh alias set v 'pr view'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "`gh alias set` with an expansion", "run the gh command directly")
        self.assertAllowed(self.bash("gh alias set co 'repo clone'"))
        self.assertAllowed(self.bash("gh alias set pr-list 'issue list'"))

    def test_full_api_urls_are_read_like_paths(self):
        for command in ("gh api -X PUT https://api.github.com/repos/o/r/pulls/7/merge",
                        "gh api -X PUT https://ghe.example/api/v3/repos/o/r/pulls/7/merge"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        for command in ("gh api https://ghe.example/api/graphql -f query='mutation{mergePullRequest(input:{}){x}}'",
                        "curl -d '{\"query\":\"mutation{mergePullRequest(input:{}){x}}\"}' https://ghe.example/api/graphql"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "runs the mutation mergePullRequest")

    def test_a_retarget_without_a_pr_number_hints_the_edit_command(self):
        result = self.bash("gh pr edit --base main -R o/r", pr=[])
        self.assertBlocked(result, "pass the PR number and retry: gh pr edit <number> --base main")
        self.assertNotIn("gh pr merge <number>", result[1])

    # E28 E4, third review ----------------------------------------------------------------------------------------
    def test_an_unreadable_method_on_a_write_path_in_a_substitution_counts_as_a_write(self):
        hidden = "inside a $(…), backtick or <(…) substitution"
        for command in ("echo `gh api -X 'PUT' repos/o/r/pulls/7/merge`", "cat <(gh api -X 'PUT' repos/o/r/pulls/7/merge)",
                        'echo "$(gh api -X "$M" repos/o/r/pulls/7/merge)"',
                        """echo "$(gh pr view 7 --jq ')' ; gh pr merge 7)\""""):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), hidden)
        self.assertAllowed(self.bash('B="$(gh api -X GET repos/o/r/pulls/7 --jq .base.ref)"', pr=self.pr()))

    def test_thousands_of_substitutions_are_judged_in_seconds(self):
        start = time.monotonic()
        self.assertAllowed(self.bash("echo ok"))
        limit = time.monotonic() - start + 5.0  # the hook's start-up plus 5 s; the old scan took about a minute
        head = "echo gh pr view " + "$(" * 20000
        start = time.monotonic()
        result = self.bash(head)
        self.assertLess(time.monotonic() - start, limit, "20000 `$(` took 5 s more than a trivial command")
        self.assertAllowed(result)
        start = time.monotonic()
        result = self.bash(head + " gh pr merge 7")
        self.assertLess(time.monotonic() - start, limit)
        self.assertBlocked(result, "substitution")

    def test_any_curl_config_and_shell_alias_spellings_blocked(self):
        for command in ("curl -K evil.cfg https://example.com/x", "curl -sSK opts.txt https://example.com/x"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "reads options from a config file")
        for command in ("gh alias set --shell=true m 'gh \"$@\"'", "gh alias set -- m '!gh \"$@\"'",
                        "gh alias set m '$1 merge $2'", "gh alias set m '$1 $2'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "`gh alias set` with an expansion")
        self.assertAllowed(self.bash("gh alias set rv 'pr-review list'"))
        self.assertAllowed(self.bash("gh alias set il 'issue list --label $1'"))

    def test_contents_branch_as_a_full_ref_and_contents_reads(self):
        self.assertBlocked(self.bash("gh api -X PUT repos/o/r/contents/a.txt -f branch=refs/heads/main -f message=m"),
                           "writes main, the protected branch")
        self.assertAllowed(self.bash("gh api repos/o/r/contents/README.md --jq .content # it's the readme"))

    # E28 E4, fourth review ---------------------------------------------------------------------------------------
    def test_a_body_flag_counts_only_in_the_gh_or_curl_call_itself(self):
        self.assertAllowed(self.bash("X=$(gh api repos/o/r/git/refs/heads/main --jq .object.sha | tr -d x)"))
        self.assertBlocked(self.bash("X=$(gh api repos/o/r/git/refs/heads/main -f sha=abc | tr -d x)"),
                           "inside a $(…), backtick or <(…) substitution")

    def test_alias_options_in_any_spelling(self):
        for command in ("gh alias set -s=true m 'gh \"$@\"'", "gh alias set --clobber=true m '!gh \"$@\"'",
                        "gh alias set --shell=TRUE m 'echo hi'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "`gh alias set` with an expansion")
        for command in ("gh alias set --shell=false co 'repo clone'", "gh alias set --shell=0 co 'repo clone'",
                        "gh alias set -s=F co 'repo clone'"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_a_hook_outside_the_repo_never_runs_the_projects_is_code(self):
        # From the plugin cache the hook must not run <root>/.claude/gw/scripts/is-code.sh (D5): the built-in rule.
        cache = self.tmp / "cache" / "scripts"  # laid out like the plugin: scripts/ and schema/
        cache.mkdir(parents=True)
        for name in ("review-before-main.sh", "ci-status.py", "config.py"):
            shutil.copy2(ROOT / "scripts" / name, cache / name)
        (cache.parent / "schema").mkdir()
        shutil.copy2(ROOT / "schema" / "gw.schema.json", cache.parent / "schema" / "gw.schema.json")
        ran = self.tmp / "ran"
        project_copy = self.p.work / ".claude" / "gw" / "scripts" / "is-code.sh"
        original = project_copy.read_text()
        fake = f'#!/bin/sh\n: > "{ran}"\nexit 0\n'
        self.script = cache / "review-before-main.sh"
        env = {"CLAUDE_PROJECT_DIR": str(self.p.work)}
        project_copy.write_text(fake)
        self.assertBlocked(self.create(env=env), "no review mark", "src/code.py")
        self.assertFalse(ran.exists(), "the project's is-code.sh was run")
        project_copy.write_text(original)
        self.mark(); self.push()
        project_copy.write_text(fake)
        self.assertAllowed(self.create(env=env))
        self.assertFalse(ran.exists(), "the project's is-code.sh was run")

    def test_curl_to_the_merge_endpoint_guarded(self):
        for command in ("curl -X PUT https://api.github.com/repos/o/r/pulls/7/merge",
                        "curl -sS --request PUT -H 'Accept: application/json' https://api.github.com/repos/o/r/pulls/7/merge",
                        "curl -d '{\"merge_method\":\"squash\"}' https://api.github.com/repos/o/r/pulls/7/merge"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=self.pr()), "no review mark")
        self.assertBlocked(self.bash("curl -X PUT https://api.github.com/repos/o5/r5/pulls/7/merge", pr=self.pr(),
                                     env={"GH_FAIL": "1"}), "PR #7 of o5/r5")
        self.assertAllowed(self.bash("curl https://api.github.com/repos/o/r/pulls/7"))
        self.assertAllowed(self.bash("curl -X PUT https://example.com/repos/o/r/pulls/7/merge"))

    def test_retarget_to_the_protected_branch_guarded(self):
        develop = self.pr(base="develop")
        for command in ("gh pr edit 7 --base main -R o/r", "gh pr edit 7 -B main -R o/r", "gh pr edit --title x 7 --base=main -R o/r",
                        "gh api repos/o/r/pulls/7 -X PATCH -f base=main",
                        "curl -X PATCH https://api.github.com/repos/o/r/pulls/7 -d '{\"base\":\"main\"}'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command, pr=develop), "no review mark")
        for command in ("gh pr edit 7 --title x", "gh pr edit 7 --base develop",
                        "gh api repos/o/r/pulls/7 -X PATCH -f title=x", "gh api repos/o/r/pulls/7 -f base=main -X GET"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command, pr=develop))
        self.assertBlocked(self.bash("gh api -X PATCH repos/o/r/pulls/7 --input body.json", pr=develop),
                           "sends a body this hook cannot read")
        self.mark(); self.push()
        self.assertAllowed(self.bash("gh pr edit 7 --base main -R o/r", pr=self.pr(base="develop")))

    def test_retarget_uses_the_protected_branch_of_the_config(self):
        self.relax(protectedBranch="release")
        self.p.git("push", "-q", "--no-verify", "origin", f"{self.p.base}:refs/heads/release")
        self.assertBlocked(self.bash("gh pr edit 7 --base release -R o/r", pr=self.pr(base="develop")), "no review mark")
        self.assertBlocked(self.bash("gh api repos/o/r/git/refs/heads/release -X PATCH -f sha=abc"),
                           "writes release, the protected branch")

    def test_api_create_pr_guarded(self):
        for command in ("gh api repos/o/r/pulls -f base=main -f head=feature -f title=t",
                        "gh api -X POST repos/o/r/pulls -F base=main -F head=feature",
                        "curl -X POST https://api.github.com/repos/o/r/pulls -d '{\"base\":\"main\",\"head\":\"feature\"}'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "no review mark")
        self.assertAllowed(self.bash("gh api repos/o/r/pulls"))  # GET: list them
        self.assertAllowed(self.bash("gh api repos/o/r/pulls -f base=develop -f head=feature"))
        self.assertBlocked(self.bash("gh api repos/o/r/pulls --input pr.json"), "sends a body this hook cannot read")
        self.assertBlocked(self.bash("curl https://api.github.com/repos/o/r/pulls -d @pr.json"),
                           "sends a body this hook cannot read")

    def test_e139_matcher_covers_any_github_mcp_server(self):
        import re
        for rel in (".claude/settings.json", "templates/claude/settings.json", "hooks/hooks.json"):
            data = json.loads((ROOT / rel).read_text())
            entry = [e for e in data["hooks"]["PreToolUse"] if "review-before-main.sh" in json.dumps(e)][0]
            for name in ("mcp__github__create_pull_request", "mcp__plugin_github_github__merge_pull_request",
                         "mcp__my-github__push_files", "Bash"):
                self.assertTrue(re.search(entry["matcher"], name), (rel, name))
            self.assertFalse(re.search(entry["matcher"], "mcp__gitlab__merge_pull_request"), rel)

    def test_e139_unreadable_body_message_gives_the_alternative(self):
        for command in ("gh api repos/o/r/pulls --input pr.json",
                        "curl https://api.github.com/repos/o/r/pulls -d @pr.json"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "sends a body this hook cannot read", "--body-file <file>",
                                   "-f body=")

    def test_mcp_file_writes_to_the_protected_branch_blocked(self):
        for tool in ("push_files", "create_or_update_file", "delete_file"):
            for branch in ("main", None, ""):
                data = {"owner": "o", "repo": "r", "message": "m"}
                if branch is not None:
                    data["branch"] = branch
                with self.subTest(tool=tool, branch=branch):
                    self.assertBlocked(self.hook(f"mcp__github__{tool}", data),
                                       f"{tool} writes main, the protected branch", "gh pr create --base main")
            with self.subTest(tool=tool, branch="feature"):
                self.assertAllowed(self.hook(f"mcp__github__{tool}",
                                             {"owner": "o", "repo": "r", "branch": "feature", "message": "m"}))

    def test_api_write_to_the_protected_branch_blocked(self):
        for command in ("gh api repos/o/r/git/refs/heads/main -X PATCH -f sha=abc",
                        "gh api -X DELETE repos/o/r/git/refs/heads/main",
                        "gh api repos/o/r/git/refs -f ref=refs/heads/main -f sha=abc",
                        "gh api repos/o/r/merges -f base=main -f head=feature",
                        "curl -X PATCH https://api.github.com/repos/o/r/git/refs/heads/main -d '{\"sha\":\"abc\"}'"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), "writes main, the protected branch", "gh pr create --base main")
        for command in ("gh api repos/o/r/git/refs/heads/main", "gh api repos/o/r/git/refs/heads/feature -X PATCH -f sha=abc",
                        "gh api repos/o/r/git/refs -f ref=refs/heads/topic -f sha=abc"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_long_unparseable_commands_are_judged_in_seconds_not_minutes(self):
        # P4 of docs/proposals/2026-10-25-repos-x.md: the old SUSPECT regex chained three `[\\s\\S]*` and backtracked
        # for minutes on ~50 KB of `gh pr gh pr ...`. A hook that slow would stall every Bash call of every session.
        cases = {
            "gh pr tokens": ('echo "unterminated ' + "gh pr " * 8000, " merge"),
            "pulls/ words": ('echo "unterminated gh ' + "pulls/x " * 6000, " pulls/merge"),
            "pulls/ in one token": ('echo "unterminated gh ' + "pulls/" * 8000, "merge"),
            "tabs and continuations": ('echo "unterminated gh\t' + "pr\t\\\n" * 10000, " merge"),
        }
        start = time.monotonic()
        self.assertAllowed(self.bash("echo ok"))
        # the hook's own start-up plus 5 s of judging: ~0.4 s on Linux, ~1.4 s on the macOS runner, minutes with the
        # old regex
        limit = time.monotonic() - start + 5.0
        for name, (head, tail) in cases.items():
            with self.subTest(name=name):
                self.assertGreater(len(head), 45000)
                start = time.monotonic()
                allowed = self.bash(head)
                self.assertLess(time.monotonic() - start, limit,
                                f"{name}: allowed case took 5 s more than a trivial command")
                self.assertAllowed(allowed)
                start = time.monotonic()
                blocked = self.bash(head + tail)
                self.assertLess(time.monotonic() - start, limit,
                                f"{name}: blocked case took 5 s more than a trivial command")
                self.assertBlocked(blocked, "cannot parse")

    def test_many_continuations_are_judged_in_under_a_second(self):
        # The pre-filter joins backslash-newline continuations; bash's ${x//pat/} is quadratic in the matches (5.8 s on
        # 224 KB of `echo a\<nl>`), and it runs on every Bash call.
        head = "echo a \\\n b\n" * 25000
        self.assertGreater(len(head), 200000)
        start = time.monotonic()
        allowed = self.bash(head + "true")
        self.assertLess(time.monotonic() - start, 1.0, "allowed case took 1 s or more")
        self.assertAllowed(allowed)
        self.assertBlocked(self.bash(head + "g\\\nh pr create --fill"), "no review mark")  # python3 judges it: not timed

    def test_unparseable_command_that_looks_like_a_merge_blocked(self):
        self.assertBlocked(self.bash('gh pr merge 7 --body "unterminated'), "cannot parse")
        self.assertAllowed(self.bash('echo "unterminated'))

    def test_api_backend_is_decided_once(self):
        self.mark(); self.push()
        env = {"GH_AUTH_ONCE": str(self.tmp / "authed"), "GITHUB_TOKEN": "t0k3n"}  # gw-allow-secret: fake token for the test
        self.assertAllowed(self.merge(pr=self.pr(), env=env))
        self.assertFalse((self.tmp / "curl.log").exists(), "gh and curl mixed in one run")

    def test_text_that_mentions_gh_pr_not_guarded(self):
        self.assertAllowed(self.bash('grep "gh pr merge" docs/notes.md'))
        self.assertAllowed(self.bash("echo 'run gh pr create --base main later'"))
        self.assertAllowed(self.bash('git commit -m "gh pr merge after review"'))

    def test_closed_or_merged_pr_says_so_instead_of_asking_for_a_config(self):
        for state, merged, text in (("closed", False, "is closed"), ("closed", True, "already merged")):
            pr = dict(self.pr(), state=state, merged=merged)
            self.assertBlocked(self.merge(pr=pr), text, "gh pr view 7 -R o/r")
            code, out = self.merge(pr=pr)
            self.assertNotIn("gw.json", out)
        # even when the PR's branch is gone or carries no config
        self.assertBlocked(self.bash("gh pr merge 7 -R o/r", pr=dict(self.pr(), state="closed")), "is closed")
        self.assertBlocked(self.merge(pr=dict(self.pr(), state="closed", merged_at="2026-10-01T00:00:00Z")),
                           "already merged")

    def test_access_is_checked_by_reading_the_repo_not_user(self):
        """A GitHub App installation token gets 403 on /user but can read the repo (the fake gh behaves so)."""
        self.mark(); self.push()
        probes = self.tmp / "probes.log"
        self.assertAllowed(self.merge(pr=self.pr(), env={"GH_PROBE_LOG": str(probes)}))
        self.assertFalse((self.tmp / "curl.log").exists())  # the fake gh refuses `gh auth status`: it would fall to curl
        self.assertEqual(probes.read_text().split(), ["repos/o/r"])

    def test_no_access_to_the_repo_and_no_token_fails_closed(self):
        self.mark(); self.push()
        self.assertBlocked(self.merge(pr=self.pr(), env={"GH_UNAUTH": "1"}),
                           "cannot read repos/o/r", "GITHUB_TOKEN")

    def test_update_that_reopens_a_closed_pr_is_judged_like_an_open_one(self):
        closed = dict(self.pr(), state="closed", merged=False)
        update = {"owner": "o", "repo": "r", "pullNumber": 7, "base": "main"}
        reopen = dict(update, state="open")
        self.assertBlocked(self.hook("mcp__github__update_pull_request", update, pr=closed), "is closed")
        code, out = self.hook("mcp__github__update_pull_request", reopen, pr=closed)
        self.assertEqual(code, 2, out)
        self.assertNotIn("is closed", out)
        self.assertIn("no review mark", out)  # judged on its head like any other retarget
        self.mark(); self.push()
        self.assertAllowed(self.hook("mcp__github__update_pull_request", reopen, pr=dict(closed, head={"sha": self.p.sha(), "ref": "feature"})))
        merged = dict(closed, merged=True)
        self.assertBlocked(self.hook("mcp__github__update_pull_request", reopen, pr=merged), "already merged")

    def test_unrelated_tool_exits_0_silently(self):
        code, out = self.hook("Read", {"file_path": "/etc/hosts"})
        self.assertEqual((code, out), (0, ""))
        code, out = self.bash("ls -la")
        self.assertEqual((code, out), (0, ""))

    def test_missing_config_fails_closed_for_pr_calls_only(self):
        (self.p.work / ".claude" / "gw.json").unlink()
        self.assertAllowed(self.bash("ls"))
        self.assertBlocked(self.create(), "config")



class PreFilter(unittest.TestCase):
    """The matcher includes every Bash call: unrelated commands must pass even without python3, and without starting it."""

    def setUp(self):
        self.tools = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tools, True)
        for name in ("cat", "dirname"):
            (self.tools / name).symlink_to(shutil.which(name))
        self.hook = ROOT / "scripts" / "review-before-main.sh"

    def run_hook(self, tool, data):
        return subprocess.run([shutil.which("bash"), str(self.hook)], env={"PATH": str(self.tools)},
                              input=json.dumps({"tool_name": tool, "tool_input": data}), capture_output=True, text=True)

    def bash(self, command):
        r = self.run_hook("Bash", {"command": command})
        return r.returncode, r.stderr

    def test_unrelated_bash_passes_without_python(self):
        self.assertEqual(self.bash("ls -la"), (0, ""))

    def test_github_and_projects_are_not_gh_and_pr(self):
        stub = self.tools / "python3"  # records that it started
        stub.write_text(f'#!/bin/sh\n: > "{self.tools}/started"\nexit 5\n')
        stub.chmod(0o755)
        for command in ("grep -rn github projects/", "cat docs/github-projects.md", "git clone https://github.com/o/r",
                        "echo ghost pr", "ls gh-pages/pr"):
            self.assertEqual(self.bash(command), (0, ""), command)
        self.assertFalse((self.tools / "started").exists(), "python3 was started for an unrelated command")
        self.assertEqual(self.run_hook("Write", {"content": "gh pr merge 7"}).returncode, 0)
        self.assertEqual(self.run_hook("mcp__github__pull_request_read", {"pullNumber": 7}).returncode, 0)
        self.assertFalse((self.tools / "started").exists())

    def test_real_pr_commands_do_start_python(self):
        stub = self.tools / "python3"
        stub.write_text(f'#!/bin/sh\n: > "{self.tools}/started"\nexit 2\n')
        stub.chmod(0o755)
        for command in ("gh pr merge 7", "cd x && gh -R o/r pr create --base main", "echo a\ngh pr view 7",
                        "GH_REPO=o/r gh api -X PUT repos/o/r/pulls/7/merge"):
            (self.tools / "started").unlink(missing_ok=True)
            self.assertEqual(self.bash(command)[0], 2, command)
            self.assertTrue((self.tools / "started").exists(), command)

    def test_tabs_and_escaped_newlines_are_separators_in_the_prefilter(self):
        stub = self.tools / "python3"
        stub.write_text(f'#!/bin/sh\n: > "{self.tools}/started"\nexit 2\n')
        stub.chmod(0o755)
        for command in ("gh\tpr\tmerge 7", "gh\tpr\tcreate", "gh \\\npr merge 7", "gh\\\npr merge 7", "gh pr\\\r\nmerge 7",
                        "x\tgh\tapi\t-X\tPUT\trepos/o/r/pulls/7/merge", "a;\tgh\tpr\tmerge"):
            (self.tools / "started").unlink(missing_ok=True)
            self.assertEqual(self.bash(command)[0], 2, repr(command))
            self.assertTrue((self.tools / "started").exists(), repr(command))
        (self.tools / "python3").unlink()  # unrelated or read-only calls must pass without python3
        for command in ("gh\tpr\tview\t7", "echo\tghost\tpr\tmerge", "grep\tgithub\tprojects/"):
            self.assertEqual(self.bash(command), (0, ""), repr(command))
        for command in ("gh\tpr\tmerge 7", "gh \\\npr create"):
            code, err = self.bash(command)
            self.assertEqual(code, 2, repr(command))
            self.assertIn("python3 is missing", err)

    def test_a_continuation_that_splits_a_word_is_joined_in_the_prefilter(self):
        # `g\\<nl>h pr merge 7` is `gh pr merge 7` in bash; the raw JSON has `g` + backslash x3 + `nh`.
        stub = self.tools / "python3"
        stub.write_text(f'#!/bin/sh\n: > "{self.tools}/started"\nexit 2\n')
        stub.chmod(0o755)
        for command in ("true # don't\ng\\\nh pr merge 7", "g\\\r\nh pr create", "gh p\\\nr merge 7", "gh pr mer\\\nge 7"):
            (self.tools / "started").unlink(missing_ok=True)
            self.assertEqual(self.bash(command)[0], 2, repr(command))
            self.assertTrue((self.tools / "started").exists(), repr(command))
        (self.tools / "python3").unlink()
        for command in ("g\\\nh pr view 7", "echo a\\\nb"):
            self.assertEqual(self.bash(command), (0, ""), repr(command))
        code, err = self.bash("g\\\nh pr merge 7")
        self.assertEqual(code, 2)
        self.assertIn("python3 is missing", err)

    def test_without_python_a_pr_call_fails_closed_and_an_unrelated_gh_call_passes(self):
        for command in ("gh pr merge 7", "gh pr create --fill", "cd r && gh api -X PUT repos/o/r/pulls/7/merge",
                        "true\ngh pr merge 7"):
            code, err = self.bash(command)
            self.assertEqual(code, 2, command)
            self.assertIn("python3 is missing", err)
            self.assertIn("python3 --version", err)
        for command in ("gh pr view 7", "gh pr list --state open", "gh api repos/o/r/pulls/7"):
            self.assertEqual(self.bash(command), (0, ""), command)
        for tool in ("create_pull_request", "update_pull_request", "merge_pull_request", "enable_pr_auto_merge",
                     "push_files", "create_or_update_file", "delete_file"):
            r = self.run_hook(f"mcp__github__{tool}", {"owner": "o", "repo": "r"})
            self.assertEqual(r.returncode, 2, tool)
            self.assertIn("python3 is missing", r.stderr)
        self.assertEqual(self.run_hook("mcp__github__update_pull_request_branch", {}).returncode, 0)

    def test_other_ways_to_merge_or_retarget_fail_closed_without_python(self):
        for command in ("gh alias set m 'pr merge'", "gh api graphql -f query='mutation{mergePullRequest}'",
                        "gh pr edit 7 --base main", "gh pr edit 7 -B main", "gh api repos/o/r/pulls/7 -X PATCH -f base=main",
                        "gh api repos/o/r/pulls -f base=main", "gh api repos/o/r/git/refs/heads/main -X PATCH",
                        "curl -X PUT https://api.github.com/repos/o/r/pulls/7/merge", 'echo "$(gh pr merge 7)"'):
            code, err = self.bash(command)
            self.assertEqual(code, 2, command)
            self.assertIn("python3 is missing", err)
        for command in ("gh pr edit 7 --title x", "gh api repos/o/r/pulls", "curl https://example.com/pr",
                        "gh alias list"):
            self.assertEqual(self.bash(command), (0, ""), command)

    def test_alias_import_unreadable_graphql_and_branch_writes_fail_closed_without_python(self):
        for command in ("gh alias import aliases.yml", "gh api graphql --input q.json", "gh api graphql -F query=@q.graphql",
                        "gh api graphql -f query='mutation{mergeBranch}'",
                        "gh api -X PUT repos/o/r/contents/a.txt -f branch=main",
                        "curl -K opts.txt https://api.github.com/repos/o/r/pulls/7/merge",
                        "curl -sSK opts.txt https://api.github.com/repos/o/r/pulls/7/merge",
                        "curl -T a.json https://api.github.com/repos/o/r/contents/a.txt"):
            code, err = self.bash(command)
            self.assertEqual(code, 2, command)
            self.assertIn("python3 is missing", err)
        self.assertEqual(self.bash("gh api repos/o/r/contents/a.txt"), (0, ""))

    def test_curl_config_and_upload_are_read_in_curls_own_arguments_without_python(self):
        for command in ("curl -Kcfg https://example.com/x",
                        "curl -sSKv https://example.com/x"):
            code, err = self.bash(command)
            self.assertEqual(code, 2, command)
            self.assertIn("python3 is missing", err)
        for command in ("gh pr list | ssh -K host true", "gh api repos/o/r/contents/a.txt | sort -T /tmp"):
            self.assertEqual(self.bash(command), (0, ""), command)

    def test_empty_and_odd_input_without_python(self):
        for text in ("", "not json", "{}"):
            r = subprocess.run([shutil.which("bash"), str(self.hook)], env={"PATH": str(self.tools)}, input=text,
                               capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (0, ""), repr(text))


if __name__ == "__main__":
    unittest.main()
