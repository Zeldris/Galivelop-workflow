"""scripts/check.sh: the summary of the run, the log file and the --quiet mode (trimmed output of what fails).
Each case runs the real script in a temporary git repo with its own `check` list."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import waits

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent


class CheckSummary(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-check-summary-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        shutil.copytree(ROOT / "scripts", self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "schema" / "gw.schema.json", self.repo / "scripts" / "gw.schema.json")
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, check=True)

    def configure(self, check, wrapper="", lock_wait=None, tail=None, release=None, front=None):
        cfg = {"version": "0.4.3", "schemaVersion": 1, "language": "en", "protectedBranch": "main",
               "pushToProtected": "direct", "content": ["^docs/"], "check": check, "checkWrapper": wrapper}
        if release is not None:
            cfg["releaseCheckBranches"] = release
        if front is not None:
            cfg["front"] = front
        if lock_wait is not None:
            cfg["checkLockWait"] = lock_wait
        if tail is not None:
            cfg["checkTailLines"] = tail
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude" / "gw.json").write_text(json.dumps(cfg))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def run_check(self, *args, env=None):
        full = dict(os.environ, GW_CHECK_CACHE="0")
        full.pop("GW_CHECK_QUIET", None)
        full.update(env or {})
        r = subprocess.run(["bash", str(self.repo / "scripts" / "check.sh"), *args], capture_output=True, text=True,
                           env=full, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout, r.stderr

    def default_log(self):
        logs = sorted((self.repo / ".git" / "gw").glob("check-*.log"))
        self.assertEqual(len(logs), 1, logs)
        return logs[0]

    def log(self):
        return self.default_log().read_text()

    def quiet_env(self, **extra):
        return dict({"GW_CHECK_QUIET": "1"}, **extra)

    def fake_front(self, code, message=""):
        """scripts/front.py replaced by one that prints its arguments (and a message on stderr) and exits `code`."""
        (self.repo / "scripts" / "front.py").write_text(
            "import sys\nprint('front-args: ' + ' '.join(sys.argv[1:]))\n"
            f"sys.stderr.write({message!r})\nsys.exit({code})\n")

    def test_front_tokens_add_run_full_after_the_commands(self):
        """Finding 2 (E5): the closing check runs `front.py run full` when the project has front.tokens."""
        self.fake_front(0)
        self.configure(["echo first-output"], front={"tokens": "design/tokens.json"})
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"front-args: --root {self.repo} run full", out)
        summary = out.split("check: summary")[1]
        self.assertRegex(summary, r"ok +\d+s +echo first-output\n")
        self.assertRegex(summary, r"ok +\d+s +python3 .*front\.py' --root .* run full\n")

    def test_a_run_full_that_cannot_run_makes_the_check_red_with_its_reason(self):
        self.fake_front(3, "front: run full needs Linux or Docker running; start Docker\n")
        self.configure(["echo first-output"], front={"tokens": "design/tokens.json"})
        code, out, err = self.run_check()
        self.assertEqual(code, 1, out + err)
        self.assertIn("run full needs Linux or Docker running", err)
        self.assertRegex(out, r"CHECK FAILED: python3 .*front\.py' --root .* run full")

    def test_without_front_tokens_front_does_not_run(self):
        self.fake_front(0)
        self.configure(["echo first-output"])
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("front-args", out)
        self.assertNotIn("run full", out)

    def test_green_run_streams_and_prints_one_ok_line_per_command(self):
        self.configure(["echo first-output", "echo second-output"])
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("first-output", out)
        summary = out.split("check: summary")[1]
        self.assertRegex(summary, r"ok +\d+s +echo first-output\n")
        self.assertRegex(summary, r"ok +\d+s +echo second-output\n")
        self.assertIn("check: all green", out)

    def test_the_default_mode_also_writes_the_log_in_the_common_dir_named_by_the_sha(self):
        self.configure(["echo first-output"])
        self.assertEqual(self.run_check()[0], 0)
        sha = self.git("rev-parse", "--short=12", "HEAD").stdout.strip()
        self.assertIn("first-output", (self.repo / ".git" / "gw" / f"check-{sha}.log").read_text())

    def test_the_default_mode_leaves_stdout_a_pipe_not_a_tee_and_stderr_apart(self):
        self.configure(["echo to-$((1+1)); echo err-$((2+2)) >&2"])
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("\nto-2\n", out)
        self.assertNotIn("err-4", out)
        self.assertIn("err-4", err)

    def run_check_on_tty(self, *args, env=None, stdin_tty=False):
        """Runs check.sh with a pseudo-terminal as its stdout/stderr (what a person at a terminal has)."""
        import pty
        master, slave = pty.openpty()
        env = dict(os.environ, GW_CHECK_CACHE="0", **(env or {}))
        env.pop("GW_CHECK_QUIET", None)
        proc = subprocess.Popen(["bash", str(self.repo / "scripts" / "check.sh"), *args],
                                stdin=slave if stdin_tty else subprocess.DEVNULL, stdout=slave, stderr=slave, env=env)
        os.close(slave)
        chunks = []
        while True:
            try:
                data = os.read(master, 4096)
            except OSError:
                break
            if not data:
                break
            chunks.append(data)
        os.close(master)
        code = proc.wait()
        return code, b"".join(chunks).decode(errors="replace").replace("\r", "")

    def test_the_default_mode_keeps_the_terminal_for_the_command(self):
        # E39: with a terminal, the command still sees one (isatty), so it keeps its colours and progress bars.
        self.configure(["if [ -t 1 ] && [ -t 2 ]; then echo tty=$((1+0)); else echo tty=$((0+0)); fi"])
        code, out = self.run_check_on_tty()
        self.assertEqual(code, 0, out)
        self.assertIn("\ntty=1\n", out)
        self.assertIn("\ntty=1\n", self.log(), "the log still gets the output")
        self.assertNotIn("\r", self.log())

    def test_on_a_terminal_every_command_of_the_list_runs(self):
        # script(1) must not read the list the loop is reading: with its stdin on it, it ate the commands that were left.
        self.configure(["echo first=$((1+0))", "echo second=$((2+0))", "echo third=$((3+0))"])
        code, out = self.run_check_on_tty()
        self.assertEqual(code, 0, out)
        for line in ("first=1", "second=2", "third=3"):
            self.assertIn("\n" + line + "\n", self.log(), line + " did not run")
        self.assertEqual(out.count(" ok "), 3, out)

    def fake_bsd_bin(self, ps_line=None):
        # macOS: script(1) turns EOF on its stdin into a ^D written to the pty, echoed as "^D" before the output, and
        # fails on a fifo (tcgetattr). A fake BSD script (and uname saying Darwin) does the same: it accepts a terminal,
        # refuses a fifo and prints ^D when its stdin ends at once.
        fake = self.tmp / "bin"
        fake.mkdir()
        names = ["uname", "script"]
        if ps_line is not None:
            (fake / "ps").write_text("#!/bin/bash\necho '%s'\n" % ps_line)
            names.append("ps")
        (fake / "uname").write_text("#!/bin/bash\necho Darwin\n")
        (fake / "script").write_text(
            "#!/bin/bash\n"
            "[ \"$1\" = --version ] && { echo 'usage: script [-q] file [command ...]' >&2; exit 1; }\n"
            "[ \"$1\" = -q ] && shift\n"
            "log=$1; shift\n"
            "if [ -t 0 ]; then :\n"
            "elif [ -p /dev/stdin ]; then echo 'script: tcgetattr/ioctl: Operation not supported on socket' >&2; exit 1\n"
            "else start=$SECONDS; IFS= read -r -t 2 _; [ $((SECONDS - start)) -ge 1 ] || printf '^D\\b\\b'; fi\n"
            "\"$@\" > \"$log\" 2>&1; rc=$?\n"
            "cat \"$log\"; exit $rc\n")
        for name in names:
            (fake / name).chmod(0o755)
        self.configure(["echo first=$((1+0))", "echo second=$((2+0))"])
        return {"PATH": str(fake) + os.pathsep + os.environ["PATH"]}

    def assert_both_ran(self, code, out):
        self.assertEqual(code, 0, out)
        for line in ("first=1", "second=2"):
            self.assertIn("\n" + line + "\n", self.log(), line + " did not run")

    def test_with_bsd_script_its_stdin_is_the_terminal_of_stdout_so_no_eof_reaches_the_pty(self):
        code, out = self.run_check_on_tty(env=self.fake_bsd_bin())
        self.assert_both_ran(code, out)
        self.assertNotIn("^D", out)

    def test_with_bsd_script_and_a_terminal_on_stdin_it_reads_that_one_not_the_list(self):
        code, out = self.run_check_on_tty(env=self.fake_bsd_bin(), stdin_tty=True)
        self.assert_both_ran(code, out)
        self.assertNotIn("^D", out)

    def test_with_bsd_script_in_the_background_of_its_terminal_it_gets_dev_null(self):
        # script would set the terminal raw and be stopped by SIGTTOU: /dev/null instead, and the ^D is accepted
        code, out = self.run_check_on_tty(env=self.fake_bsd_bin(ps_line="  100   200"))
        self.assert_both_ran(code, out)
        self.assertIn("^D", out)

    def test_on_a_terminal_the_command_runs_with_bash_whatever_shell_is_set_and_the_log_has_no_script_lines(self):
        self.configure(["[[ 1 == 1 ]] && echo bashism=$((1+0))"])
        old = os.environ.get("SHELL")
        os.environ["SHELL"] = "/bin/sh"
        self.addCleanup(lambda: os.environ.__setitem__("SHELL", old) if old else os.environ.pop("SHELL", None))
        code, out = self.run_check_on_tty()
        self.assertEqual(code, 0, out)
        self.assertIn("\nbashism=1\n", out)
        self.assertNotIn("Script started", self.log())
        self.assertNotIn("Script done", self.log())

    def test_the_default_mode_on_a_terminal_keeps_the_exit_code_and_the_failed_section(self):
        self.configure(["echo FAILED: unit; exit 3"])
        code, out = self.run_check_on_tty()
        self.assertEqual(code, 1, out)
        self.assertIn("(exit 3)", out)
        self.assertIn("(failed: unit)", out)

    def test_quiet_log_keeps_a_header_and_the_full_output_of_every_command(self):
        self.configure(["echo first-output", "echo to-stderr >&2"])
        self.assertEqual(self.run_check("-q")[0], 0)
        log = self.log()
        self.assertIn("== echo first-output\nfirst-output\n", log)
        self.assertIn("== echo to-stderr >&2\nto-stderr\n", log)

    def test_a_failure_stops_the_run_and_the_summary_names_it_with_its_exit_code(self):
        self.configure(["echo one", "echo boom; exit 3", "echo never-reached"])
        code, out, err = self.run_check()
        self.assertEqual(code, 1, out + err)
        summary = out.split("check: summary")[1]
        self.assertRegex(summary, r"ok +\d+s +echo one\n")
        self.assertRegex(summary, r"FAILED +\d+s +echo boom; exit 3 \(exit 3\)\n")
        self.assertNotIn("never-reached", out + err)
        self.assertIn("failed: 'echo boom; exit 3'", err)

    def test_quiet_hides_a_passing_command_and_shows_only_the_tail_of_the_failing_one(self):
        self.configure(["echo passing-$((6*7))", "for i in $(seq 1 100); do echo line-$i; done; exit 2"])
        code, out, err = self.run_check("--quiet", env={"GW_CHECK_TAIL": "5"})
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("passing-42", out)
        self.assertIn("last 5 lines of the failed command", out)
        self.assertIn("line-100\n", out)
        self.assertIn("line-96\n", out)
        self.assertNotIn("line-95\n", out)
        self.assertIn("line-1\n", self.log())  # the log is complete
        self.assertIn("passing-42", self.log())
        self.assertIn("failed: ", err)

    def test_check_tail_lines_default_is_forty(self):
        self.configure(["for i in $(seq 1 100); do echo line-$i; done; exit 2"])
        code, out, err = self.run_check("--quiet")
        self.assertEqual(code, 1, out + err)
        self.assertIn("last 40 lines of the failed command", out)
        self.assertIn("line-61\n", out)
        self.assertNotIn("line-60\n", out)

    def test_check_tail_lines_key_sets_the_tail_and_the_env_var_wins(self):
        self.configure(["for i in $(seq 1 100); do echo line-$i; done; exit 2"], tail=3)
        code, out, err = self.run_check("--quiet")
        self.assertEqual(code, 1, out + err)
        self.assertIn("last 3 lines of the failed command", out)
        self.assertNotIn("line-97\n", out)
        code, out, err = self.run_check("--quiet", env={"GW_CHECK_TAIL": "5"})
        self.assertIn("last 5 lines of the failed command", out)

    PROT = ['echo "prot=$GW_PUSH_PROTECTED"']

    def test_release_check_branches_default_makes_a_version_branch_protected(self):
        self.configure(self.PROT)
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("prot=false", out)  # the default branch is not version/*
        self.git("checkout", "-q", "-b", "version/1.2.0")
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("prot=true", out)
        self.assertIn("check: branch version/1.2.0 matches releaseCheckBranches: running with GW_PUSH_PROTECTED=true", out)

    def test_release_check_branches_default_covers_the_v_slash_version_branch(self):
        self.configure(self.PROT)
        self.git("checkout", "-q", "-b", "v/0.11.0")
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("prot=true", out)
        self.assertIn("check: branch v/0.11.0 matches releaseCheckBranches: running with GW_PUSH_PROTECTED=true", out)

    def test_release_check_branches_given_value_and_empty_list(self):
        self.configure(self.PROT, release=["rel-*"])
        self.git("checkout", "-q", "-b", "rel-x/y")
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("prot=true", out)  # * crosses /
        self.git("checkout", "-q", "-b", "version/1.2.0")
        self.assertIn("prot=false", self.run_check()[1])  # the given list replaces the default
        self.configure(self.PROT, release=[])
        self.assertIn("prot=false", self.run_check()[1])

    def test_release_check_branches_a_detached_head_matches_nothing(self):
        self.configure(self.PROT, release=["*"])
        self.git("checkout", "-q", "--detach")
        rc, out, _ = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("prot=false", out)

    def test_release_check_branches_bad_value_is_refused_with_the_key_named(self):
        self.configure(self.PROT, release="version/*")
        rc, out, err = self.run_check()
        self.assertEqual(rc, 1)
        self.assertNotIn("prot=", out)
        self.assertIn("releaseCheckBranches", err)  # the config fails validation first, naming the key
        self.assertIn("cannot read 'check' from .claude/gw.json", err)
        self.assertIn("validate", err)

    def test_check_tail_lines_bad_value_is_refused_with_the_key_named(self):
        self.configure(["echo hi; exit 2"], tail=0)
        code, out, err = self.run_check("--quiet")
        self.assertNotEqual(code, 0)
        self.assertIn("checkTailLines", out + err)

    def test_quiet_failure_shows_the_tail_of_that_command_and_the_log_path(self):
        self.configure(["echo earlier-output", "echo only-here; exit 4"])
        code, out, err = self.run_check("--quiet")
        self.assertEqual(code, 1, out + err)
        tail = out.split("of the failed command:")[1]
        self.assertIn("only-here", tail)
        self.assertNotIn("earlier-output", tail)
        self.assertNotIn("== echo", tail)
        self.assertIn("full output: " + str(self.default_log()), out)

    def test_quiet_green_run_repeats_the_flaky_lines_of_test_run(self):
        self.configure(["echo $((6*7)); printf 'test-run: %s\\n' 'flaky: tests/test_x.py::A (passed on retry; 2 times recorded)'",
                        "echo noisy-2"])
        code, out, err = self.run_check(env=self.quiet_env())
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("\n42\n", out)
        self.assertEqual(out.count("test-run: flaky: tests/test_x.py::A (passed on retry; 2 times recorded)"), 1)
        self.assertLess(out.index("check: summary"), out.index("test-run: flaky:"))
        code, out, err = self.run_check()  # not quiet: the command already streamed it, no repeat
        self.assertEqual(out.count("test-run: flaky:"), 1)

    def test_quiet_green_run_prints_no_command_output(self):
        self.configure(["echo noisy-$((6*7))"])
        code, out, err = self.run_check(env=self.quiet_env())
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("noisy-42", out)
        self.assertRegex(out, r"ok +\d+s +echo noisy-")

    def test_a_bad_argument_fails_with_the_usage(self):
        self.configure(["true"])
        code, out, err = self.run_check("--loud")
        self.assertEqual(code, 2, out + err)
        self.assertIn("unexpected argument '--loud'; usage: bash", err)

    def test_an_unwritable_log_fails_before_running_anything(self):
        self.configure(["echo still-runs"])
        code, out, err = self.run_check("-q", env={"GW_CHECK_LOG": str(self.tmp / "no-dir" / "x.log")})
        self.assertEqual(code, 1, out + err)
        self.assertIn("cannot write the log", err)
        self.assertNotIn("still-runs", out)

    def test_a_relative_log_is_resolved_from_the_current_directory(self):
        self.configure(["echo rel-output"])
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        full = dict(os.environ, GW_CHECK_CACHE="0", GW_CHECK_LOG="out/my.log")
        (elsewhere / "out").mkdir()
        r = subprocess.run(["bash", str(self.repo / "scripts" / "check.sh"), "-q"], capture_output=True, text=True,
                           env=full, stdin=subprocess.DEVNULL, cwd=elsewhere)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("rel-output", (elsewhere / "out" / "my.log").read_text())
        self.assertFalse((self.repo / "out").exists())

    def test_a_log_inside_the_work_tree_is_refused_with_its_reason(self):
        self.configure(["echo must-not-run"])
        code, out, err = self.run_check("-q", env={"GW_CHECK_LOG": str(self.repo / "check.log")})
        self.assertEqual(code, 1, out + err)
        self.assertIn("is inside the work tree and would change it; set GW_CHECK_LOG to a path outside", err)
        self.assertNotIn("must-not-run", out)
        self.assertFalse((self.repo / "check.log").exists())

    def test_a_git_ignored_log_inside_the_work_tree_is_accepted(self):
        (self.repo / ".gitignore").write_text("*.log\n")
        self.configure(["echo fine"])
        code, out, err = self.run_check("-q", env={"GW_CHECK_LOG": str(self.repo / "check.log")})
        self.assertEqual(code, 0, out + err)
        self.assertIn("fine", (self.repo / "check.log").read_text())

    def test_quiet_accepts_true_and_yes(self):
        self.configure(["echo hidden-$((6*7))"])
        for value in ("true", "yes"):
            code, out, err = self.run_check(env=self.quiet_env(GW_CHECK_QUIET=value))
            self.assertEqual(code, 0, out + err)
            self.assertNotIn("hidden-42", out)

    def test_an_interrupt_in_quiet_mode_keeps_the_partial_log_and_records_no_green(self):
        self.configure(["echo partial-output; sleep 30"])
        full = dict(os.environ, GW_CHECK_CACHE="", GW_CHECK_QUIET="1")
        p = subprocess.Popen(["bash", str(self.repo / "scripts" / "check.sh")], env=full, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(lambda: p.poll() is None and os.killpg(p.pid, signal.SIGKILL))
        def find():
            return next(iter((self.repo / ".git" / "gw").glob("check-*.log")), self.repo / "none")
        waits.wait_for(lambda: find().exists() and "partial-output" in find().read_text())
        log = find()
        self.assertIn("partial-output", log.read_text())
        os.killpg(p.pid, signal.SIGINT)
        out, err = p.communicate(timeout=waits.timeout(20))
        self.assertNotEqual(p.returncode, 0, out + err)
        self.assertIn("partial-output", log.read_text())
        self.assertNotIn("all green", out)
        self.assertFalse((self.repo / ".git" / "gw-check-green").exists())

    def test_a_green_run_still_records_the_tree_for_the_pre_push(self):
        self.configure(["echo ok"])
        code, out, err = self.run_check(env={"GW_CHECK_CACHE": ""})
        self.assertEqual(code, 0, out + err)
        self.assertIn("the next push of this same tree will skip the check", out)
        self.assertEqual(len((self.repo / ".git" / "gw-check-green").read_text().splitlines()), 1)

    def test_the_quiet_log_inside_the_git_dir_does_not_change_the_recorded_tree(self):
        self.configure(["echo ok"])
        code, out, err = self.run_check("-q", env={"GW_CHECK_CACHE": ""})
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("work tree changed", out + err)
        self.assertIn("will skip the check", out)

    # --- E20: the registry in the common dir, the lock and the closing CHECK line
    def lock_dir(self, repo=None):
        return (repo or self.repo) / ".git" / "gw" / "check.lock"

    def lock_exists(self):
        return os.path.lexists(self.lock_dir())

    def lock_target(self):
        return os.readlink(self.lock_dir())

    @staticmethod
    def start_of(pid):
        r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True,
                           env=dict(os.environ, LC_ALL="C"))
        return " ".join(r.stdout.split())

    def make_lock(self, pid, start=None):
        self.lock_dir().parent.mkdir(parents=True, exist_ok=True)
        start = self.start_of(pid) if start is None else start
        os.symlink(f"{pid}|{start}|abc123abc123|/some/log", self.lock_dir())

    def start_check(self, *args, env=None):
        full = dict(os.environ, GW_CHECK_CACHE="0", **(env or {}))
        p = subprocess.Popen(["bash", str(self.repo / "scripts" / "check.sh"), *args], env=full, text=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
        self.addCleanup(lambda: p.poll() is None and os.killpg(p.pid, signal.SIGKILL))
        self.addCleanup(lambda: (p.stdout.close(), p.stderr.close()))
        return p

    def wait_for(self, predicate):
        self.assertTrue(waits.wait_for(predicate), "timed out waiting")

    def test_the_last_line_is_check_ok_and_a_failure_names_the_failed_section(self):
        self.configure(["echo fine"])
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out.splitlines()[-1], "CHECK ok: nothing failed")
        self.assertEqual(self.log().splitlines()[-1], "CHECK ok: nothing failed")
        cmd = ("echo '== first'; echo 'FAILED: first-section'; echo '== second'; echo '== third'; "
               "echo 'FAILED: third-section'; echo '== last'; exit 1")
        self.configure(["echo fine", cmd])
        code, out, err = self.run_check()
        self.assertEqual(code, 1, out + err)
        # every section that printed FAILED is named, not just the last `==` seen
        self.assertEqual(out.splitlines()[-1], f"CHECK FAILED: {cmd} (failed: first-section, third-section)")

    def test_a_failure_without_failed_lines_names_no_section(self):
        self.configure(["echo '== looks-like-a-section'; exit 1"])
        code, out, err = self.run_check()
        self.assertEqual(code, 1, out + err)
        self.assertEqual(out.splitlines()[-1], "CHECK FAILED: echo '== looks-like-a-section'; exit 1")

    def test_a_dirty_tree_puts_dirty_in_the_log_name(self):
        self.configure(["echo ok"])
        (self.repo / "untracked.txt").write_text("x")
        self.assertEqual(self.run_check()[0], 0)
        sha = self.git("rev-parse", "--short=12", "HEAD").stdout.strip()
        self.assertTrue((self.repo / ".git" / "gw" / f"check-{sha}-dirty.log").exists())
        self.assertFalse((self.repo / ".git" / "gw" / f"check-{sha}.log").exists())

    def test_a_linked_worktree_writes_the_log_in_the_common_dir(self):
        self.configure(["echo from-worktree"])
        wt = self.tmp / "wt"
        self.git("worktree", "add", "-q", "-b", "other", str(wt))
        r = subprocess.run(["bash", str(wt / "scripts" / "check.sh")], capture_output=True, text=True,
                           env=dict(os.environ, GW_CHECK_CACHE="0"), stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        logs = list((self.repo / ".git" / "gw").glob("check-*.log"))
        self.assertEqual(len(logs), 1, logs)
        self.assertIn("from-worktree", logs[0].read_text())
        self.assertFalse((wt / ".git" / "gw").exists())

    def test_a_green_run_releases_the_lock_and_creates_gw_when_the_git_dir_has_none(self):
        self.configure(["echo ok"])
        shutil.rmtree(self.repo / ".git" / "gw", ignore_errors=True)
        self.assertEqual(self.run_check()[0], 0)
        self.assertTrue((self.repo / ".git" / "gw").is_dir())
        self.assertFalse(self.lock_exists())

    def test_an_orphan_lock_is_discarded(self):
        self.configure(["echo ran-anyway"])
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.make_lock(dead.pid)
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("discarding a stale lock", err)
        self.assertIn(f"pid {dead.pid} is not running", err)
        self.assertIn("ran-anyway", out)
        self.assertFalse(self.lock_exists())

    def test_a_running_check_makes_the_second_exit_naming_its_pid_and_sha(self):
        self.configure(["echo started; sleep 30"])
        first = self.start_check()
        self.wait_for(lambda: self.lock_exists())
        code, out, err = self.run_check()
        self.assertEqual(code, 3, out + err)
        self.assertIn(f"another check is running (pid {first.pid}", err)
        self.assertIn(self.lock_target().split("|")[2], err)
        self.assertIn("checkLockWait", err)
        self.assertNotIn("check: running", out)  # the second one ran nothing
        self.assertTrue(self.lock_exists(), "the first one keeps its lock")

    def test_with_check_lock_wait_the_second_check_waits_for_the_lock(self):
        self.configure(["echo ran-after-wait"], lock_wait=60)
        holder = subprocess.Popen(["sleep", "60"])
        self.addCleanup(holder.kill)
        self.make_lock(holder.pid)
        waiter = self.start_check()
        line = waiter.stderr.readline()  # the signal that it is waiting, not a fixed sleep
        self.assertIn(f"waiting for the check of pid {holder.pid}", line)
        self.assertIsNone(waiter.poll())
        holder.kill()  # the holder dies without cleaning: its lock is now an orphan
        holder.wait()  # reaped, or it would stay a zombie
        out, err = waiter.communicate(timeout=waits.timeout(30))
        self.assertEqual(waiter.returncode, 0, out + err)
        self.assertIn("ran-after-wait", out)

    def test_a_reused_pid_is_not_the_holder(self):
        self.configure(["echo ran-anyway"])
        other = subprocess.Popen(["sleep", "60"])  # alive, but not the process that took the lock
        self.addCleanup(other.kill)
        self.make_lock(other.pid, start="Mon Jan  1 00:00:00 2001")
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertIn("discarding a stale lock", err)
        self.assertIn("ran-anyway", out)
        self.assertIsNone(other.poll(), "the unrelated process is left alone")

    def test_a_lock_that_is_no_longer_ours_is_not_removed_on_exit(self):
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.kill)
        theirs = f"{other.pid}|{self.start_of(other.pid)}|feedfeedfeed|/their/log"
        lock = ".git/gw/check.lock"
        self.configure([f"rm -f {lock}; ln -s '{theirs}' {lock}"])  # someone else holds it by the time we finish
        code, out, err = self.run_check()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.lock_target(), theirs)

    def test_two_checks_started_together_run_one_at_a_time(self):
        marker = self.tmp / "ran.log"
        self.configure([f"echo x >> {marker}; sleep 3"])
        procs = [self.start_check(), self.start_check()]
        results = [(p.communicate(timeout=waits.timeout(30)), p.returncode) for p in procs]
        codes = sorted(rc for _, rc in results)
        self.assertEqual(codes, [0, 3], results)
        self.assertEqual(marker.read_text(), "x\n", "the command ran once")
        loser = next(res for res, rc in results if rc == 3)
        self.assertIn("another check is running (pid ", loser[1])

    def test_a_background_child_holding_the_output_does_not_hang_the_check(self):
        pidfile = self.tmp / "bg.pid"
        self.configure([f"sleep {waits.timeout(60):g} & echo $! > {pidfile}; echo started"])  # scaled with the wait
        cfg = json.loads((self.repo / ".claude" / "gw.json").read_text())
        cfg["checkOutputGrace"] = 1
        (self.repo / ".claude" / "gw.json").write_text(json.dumps(cfg))
        self.git("commit", "-qam", "grace")
        p = self.start_check()
        out, err = p.communicate(timeout=waits.timeout(30))  # without the grace it would wait the 60 s of the child
        self.addCleanup(lambda: os.kill(int(pidfile.read_text()), signal.SIGKILL))
        self.assertEqual(p.returncode, 0, out + err)
        self.assertFalse(self.lock_exists(), "the lock is released")

    def test_no_fifo_is_left_in_tmpdir_after_an_interrupt(self):
        tmpdir = self.tmp / "tmpd"
        tmpdir.mkdir()
        # the command outlasts the wait, so only the interrupt can end the check in time (a slow macOS runner
        # took over 20 s to tear it down)
        self.configure([f"echo partial; sleep {waits.timeout(180):g}"])  # scaled with the wait
        p = self.start_check(env={"TMPDIR": str(tmpdir)})
        self.wait_for(lambda: any(tmpdir.glob("gw-check-fifo.*")))
        os.killpg(p.pid, signal.SIGINT)
        p.communicate(timeout=waits.timeout(90))
        self.assertEqual(list(tmpdir.glob("gw-check-fifo.*")), [])

    def test_check_lock_wait_gives_up_after_its_seconds(self):
        self.configure(["echo never"], lock_wait=2)
        holder = subprocess.Popen(["sleep", "30"])
        self.addCleanup(holder.kill)
        self.make_lock(holder.pid)
        started = time.time()
        code, out, err = self.run_check()
        self.assertEqual(code, 3, out + err)
        self.assertGreaterEqual(time.time() - started, 2)
        self.assertIn(f"pid {holder.pid}", err)
        self.assertIn("rm ", err)  # the safe remedy, not kill

    def stale_lock_with_steal(self, steal_owner):
        """A stale lock (dead pid) and the steal mutex held by steal_owner ("pid|start", or None for none)."""
        dead = subprocess.Popen(["true"])
        dead.wait()
        lock = self.lock_dir()
        lock.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(f"{dead.pid}|Thu Jan  1 00:00:00 2000|oldsha|/old/log", lock)
        if steal_owner is not None:
            steal = Path(str(lock) + ".steal")
            steal.mkdir()
            (steal / "pid").write_text(steal_owner + "\n")
        return lock

    def acquire(self):
        return subprocess.run(["bash", str(self.repo / "scripts" / "check-green.sh"), "lock-acquire", "999999", "mysha",
                               "0", "-"], cwd=self.repo, capture_output=True, text=True)

    def test_a_stale_lock_is_not_replaced_while_another_check_is_replacing_it(self):
        """Two checks must not both judge the same stale lock: with the steal mutex held by a live check, we are busy."""
        live = subprocess.Popen(["sleep", "30"])
        self.addCleanup(live.kill)
        lock = self.stale_lock_with_steal(f"{live.pid}|{self.start_of(live.pid)}")
        old = os.readlink(lock)
        r = self.acquire()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("another check is replacing a stale lock", r.stderr)
        self.assertEqual(os.readlink(lock), old, "the lock is left alone")
        self.assertTrue(os.path.isdir(str(lock) + ".steal"), "the other check's mutex is untouched")

    def test_a_steal_mutex_left_by_a_dead_check_is_cleaned_and_the_lock_taken(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        lock = self.stale_lock_with_steal(f"{dead.pid}|Thu Jan  1 00:00:00 2000")
        r = self.acquire()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.readlink(lock).startswith("999999|"))
        self.assertFalse(os.path.exists(str(lock) + ".steal"), "the mutex is always released")

    def acquire_as(self, owner, sha, log, env=None):
        return subprocess.run(["bash", str(self.repo / "scripts" / "check-green.sh"), "lock-acquire", str(owner), sha,
                               "0", log], cwd=self.repo, capture_output=True, text=True,
                              env=dict(os.environ, **(env or {})))

    def test_the_same_pid_acquiring_again_updates_the_sha_and_the_log(self):
        """D76: a hook that checks several refs takes the lock again for the same pid: the lock must name this run."""
        self.configure(["true"])
        r = self.acquire_as(999999, "sha1", "/log/one")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.acquire_as(999999, "sha2", "/log/two")
        self.assertEqual(r.returncode, 0, r.stderr)
        parts = self.lock_target().split("|")
        self.assertEqual((parts[0], parts[2], parts[3]), ("999999", "sha2", "/log/two"))
        self.assertEqual(list((self.repo / ".git" / "gw").glob("check.lock.*")), [], "no temp link is left")

    def test_a_steal_mutex_without_a_pid_does_not_block_the_lock(self):
        """D76: an owner that died before writing its pid (or a pid file that is empty) must not block forever."""
        for content in (None, ""):
            with self.subTest(pid_file=content):
                lock = self.stale_lock_with_steal(None)
                steal = Path(str(lock) + ".steal")
                steal.mkdir()
                if content is not None:
                    (steal / "pid").write_text(content)
                r = self.acquire()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue(os.readlink(lock).startswith("999999|"))
                self.assertFalse(steal.exists())
                lock.unlink()

    def test_a_process_of_another_user_holds_the_lock_even_if_ps_cannot_tell(self):
        """D76: kill -0 says EPERM for another user's process, which is alive (before-stop.py accepts it too)."""
        if os.geteuid() != 0 or not shutil.which("setpriv"):
            self.skipTest("needs root and setpriv to run a process as another user")
        stub = self.tmp / "bin"
        stub.mkdir()
        (stub / "ps").write_text("#!/bin/sh\nexit 1\n")  # ps that tells nothing, as with a restricted /proc
        (stub / "ps").chmod(0o755)
        other = subprocess.Popen(["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "sleep", "30"])
        self.addCleanup(other.kill)
        time.sleep(0.5)
        self.configure(["true"])
        self.make_lock(other.pid, start="?")
        r = self.acquire_as(999999, "mysha", "-", env={"PATH": f"{stub}:{os.environ['PATH']}"})
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn(f"another check is running (pid {other.pid}", r.stderr)

    def prune_setup(self, keep, count=25):
        self.configure(["true"])
        cfg = json.loads((self.repo / ".claude" / "gw.json").read_text())
        if keep is not None:
            cfg["checkLogKeep"] = keep
        (self.repo / ".claude" / "gw.json").write_text(json.dumps(cfg))
        gw = self.repo / ".git" / "gw"
        gw.mkdir(parents=True, exist_ok=True)
        for i in range(count):  # check-000 is the oldest
            f = gw / f"check-{i:03d}.log"
            f.write_text("x")
            os.utime(f, (1_000_000 + i, 1_000_000 + i))
        (gw / "other.txt").write_text("keep me")
        return gw

    def test_old_check_logs_are_pruned_to_the_default_of_twenty(self):
        gw = self.prune_setup(None)
        r = self.acquire_as(999999, "mysha", str(gw / "check-mysha.log"))
        self.assertEqual(r.returncode, 0, r.stderr)
        left = sorted(f.name for f in gw.glob("check-*.log"))
        self.assertEqual(left, [f"check-{i:03d}.log" for i in range(5, 25)])
        self.assertTrue((gw / "other.txt").exists())

    def test_check_log_keep_is_configurable(self):
        gw = self.prune_setup(3)
        self.assertEqual(self.acquire_as(999999, "mysha", "-").returncode, 0)
        self.assertEqual(sorted(f.name for f in gw.glob("check-*.log")), ["check-022.log", "check-023.log", "check-024.log"])

    def test_check_log_keep_zero_keeps_all(self):
        gw = self.prune_setup(0)
        self.assertEqual(self.acquire_as(999999, "mysha", "-").returncode, 0)
        self.assertEqual(len(list(gw.glob("check-*.log"))), 25)

    def test_the_log_of_the_run_that_starts_is_never_pruned(self):
        gw = self.prune_setup(2)
        mine = gw / "check-000.log"  # the oldest
        self.assertEqual(self.acquire_as(999999, "mysha", str(mine)).returncode, 0)
        self.assertTrue(mine.exists())
        self.assertEqual(sorted(f.name for f in gw.glob("check-*.log")), ["check-000.log", "check-023.log", "check-024.log"])

    def test_a_waiting_check_does_not_prune(self):
        gw = self.prune_setup(1)
        holder = subprocess.Popen(["sleep", "30"])
        self.addCleanup(holder.kill)
        self.make_lock(holder.pid)
        self.assertEqual(self.acquire_as(999999, "mysha", "-").returncode, 3)
        self.assertEqual(len(list(gw.glob("check-*.log"))), 25)

    def test_ctrl_c_releases_the_lock_and_keeps_the_log(self):
        self.configure(["echo partial; sleep 30"])
        p = self.start_check()
        self.wait_for(lambda: any("partial" in f.read_text() for f in (self.repo / ".git" / "gw").glob("check-*.log")))
        self.assertTrue(self.lock_exists())
        os.killpg(p.pid, signal.SIGINT)
        out, err = p.communicate(timeout=waits.timeout(20))
        self.assertEqual(p.returncode, 130, out + err)
        self.assertFalse(self.lock_exists(), "the lock must be released on Ctrl-C")
        self.assertTrue(list((self.repo / ".git" / "gw").glob("check-*.log")))

    def test_a_kill_releases_the_lock(self):
        self.configure(["echo partial; sleep 30"])
        p = self.start_check()
        # Wait for the command's output, not just the lock: a TERM sent before `sleep` starts is held by bash until the
        # current command ends (30 s), longer than the timeout below.
        self.wait_for(lambda: any("partial" in f.read_text() for f in (self.repo / ".git" / "gw").glob("check-*.log")))
        self.assertTrue(self.lock_exists())
        time.sleep(0.3)
        os.killpg(p.pid, signal.SIGTERM)
        out, err = p.communicate(timeout=waits.timeout(20))
        self.assertEqual(p.returncode, 143, out + err)
        self.assertFalse(self.lock_exists())


if __name__ == "__main__":
    unittest.main()
