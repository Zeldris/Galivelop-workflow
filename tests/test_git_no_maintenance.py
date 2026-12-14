"""E179: tests/git-no-maintenance.sh turns off git background maintenance without clobbering env config."""
import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tests" / "git-no-maintenance.sh"


def run_bash(source_times, preset=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_CONFIG", "GW_GIT_"))}
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    if preset:
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="x.y", GIT_CONFIG_VALUE_0="z")
    cmd = "".join(f'. "{SCRIPT}"\n' for _ in range(source_times))
    cmd += 'echo "count=$GIT_CONFIG_COUNT"\nfor k in x.y maintenance.auto gc.auto; do echo "$k=$(git config --get $k)"; done\n'
    out = subprocess.run(["bash", "-c", cmd], env=env, capture_output=True, text=True, cwd=ROOT, check=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines())


class GitNoMaintenance(unittest.TestCase):
    def test_sets_both_keys_and_keeps_existing(self):
        got = run_bash(1)
        self.assertEqual(got["maintenance.auto"], "false")
        self.assertEqual(got["gc.auto"], "0")
        self.assertEqual(got["x.y"], "z")
        self.assertEqual(got["count"], "3")

    def test_without_preset_config(self):
        got = run_bash(1, preset=False)
        self.assertEqual((got["count"], got["maintenance.auto"], got["gc.auto"]), ("2", "false", "0"))

    def test_sourcing_twice_is_idempotent(self):
        got = run_bash(2)
        self.assertEqual(got["count"], "3")
        self.assertEqual(got["maintenance.auto"], "false")
        self.assertEqual(got["x.y"], "z")

    def test_check_sh_sources_it(self):
        text = (ROOT / "tests" / "check.sh").read_text()
        self.assertIn('. "$root/tests/git-no-maintenance.sh"', text)
        self.assertLess(text.index("git-no-maintenance.sh"), text.index("old-python.sh"))
        self.assertIn("\n. \"$root/tests/git-no-maintenance.sh\"\n", text)
        self.assertLess(text.index("git-no-maintenance.sh"), text.index("E22 runs alongside"))

    def test_shellcheck_directive_first_line(self):
        self.assertEqual(SCRIPT.read_text().splitlines()[0], "# shellcheck shell=bash")


if __name__ == "__main__":
    unittest.main()
