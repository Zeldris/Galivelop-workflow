import signal
import subprocess
import sys
import unittest
from pathlib import Path

import waits

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "exec-default-signals.py"


def ignore_interrupts():  # what `cmd &` in a non-interactive shell leaves behind
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGQUIT, signal.SIG_IGN)


class ExecDefaultSignals(unittest.TestCase):
    def run_cmd(self, *cmd, preexec=None):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *cmd], capture_output=True, text=True,
                              preexec_fn=preexec, timeout=waits.timeout(30))

    def test_a_command_started_with_interrupts_ignored_dies_of_sigint(self):
        r = self.run_cmd("bash", "-c", "kill -INT $$; sleep 1; echo survived", preexec=ignore_interrupts)
        self.assertEqual(r.returncode, -signal.SIGINT, r.stdout + r.stderr)
        self.assertNotIn("survived", r.stdout)

    def test_sigpipe_is_default_again_so_a_closed_pipe_kills_the_writer(self):
        r = self.run_cmd("bash", "-c", "yes | head -n1; echo ${PIPESTATUS[0]} ${PIPESTATUS[1]}")
        self.assertEqual(r.stdout, "y\n141 0\n", r.stdout + r.stderr)
        self.assertNotIn("Broken pipe", r.stderr)

    def test_the_command_and_its_arguments_run_as_given(self):
        r = self.run_cmd("bash", "-c", 'echo "$1"', "x", "two words")
        self.assertEqual((r.returncode, r.stdout), (0, "two words\n"), r.stderr)

    def test_without_a_command_it_says_how_to_call_it(self):
        r = self.run_cmd()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("usage: python3 scripts/exec-default-signals.py", r.stderr)

    def test_a_missing_command_names_it(self):
        r = self.run_cmd("no-such-command-xyz")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot run no-such-command-xyz", r.stderr)


if __name__ == "__main__":
    unittest.main()
