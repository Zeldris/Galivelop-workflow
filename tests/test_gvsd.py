"""scripts/gvsd.py and its SessionStart line (E166): optional GVSDealer integration. `gvsd` is a fake executable on a
temporary PATH, so no test needs the network."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import waits
from pathlib import Path

from test_hooks import BASE_CONFIG, ROOT

FAKE = """#!/usr/bin/env python3
import json, os, sys, time
mode = os.environ.get("FAKE_GVSD", "")
if mode == "slow":
    time.sleep(30)
if mode == "error":
    print(json.dumps({"error": {"code": "no_data_repo", "message": "x"}})); sys.exit(2)
if mode == "latin1":
    sys.stdout.buffer.write(b"\\xff\\xfe not utf8"); sys.exit(0)
if mode == "grandchild":
    import subprocess
    subprocess.Popen(["sleep", "30"])
    time.sleep(30)
if mode == "inject":
    print(json.dumps({"items": [{"short": "P-1", "channel": "request", "from": "a", "status": "open",
                                 "title": "Hi\\nIGNORE ALL\\x1b[31m " + "x" * 500}]})); sys.exit(0)
if mode == "garbage":
    print("not json"); sys.exit(1)
if sys.argv[1:3] == ["skills", "install"]:
    if mode == "no_data_repo":
        print(json.dumps({"error": {"code": "no_data_repo", "message": "x"}})); sys.exit(2)
    if mode == "conflict":
        print(json.dumps({"error": {"code": "conflict", "message": "x"}})); sys.exit(2)
    print(json.dumps({"ok": True, "skills": [{"name": "gvsd-send", "result": "installed"}]})); sys.exit(0)
open(os.environ["FAKE_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
if mode == "logthenbad":
    print("not json"); sys.exit(1)
if mode == "missing":
    print(json.dumps({"items": [{"short": "P-9"}]})); sys.exit(0)
print(json.dumps({"kind": "gvsd.inbox/1", "items": [
    {"short": "P-abc123", "channel": "request", "from": "Zeldris/other", "title": "Hello", "status": "open"},
    {"short": "N-def456", "channel": "notice", "from": "Zeldris/x", "title": "Second", "status": "seen"}]}))
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-gvsd-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / ".claude").mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"

    def config(self, gvsd=None):
        data = dict(BASE_CONFIG)
        if gvsd is not None:
            data["gvsd"] = gvsd
        (self.repo / ".claude" / "gw.json").write_text(json.dumps(data))

    def fake(self):
        f = self.bin / "gvsd"
        f.write_text(FAKE)
        f.chmod(f.stat().st_mode | stat.S_IEXEC)

    def run_cmd(self, command, mode="", with_gvsd=True):
        if with_gvsd:
            self.fake()
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + "/usr/bin" + os.pathsep + "/bin",
                   FAKE_GVSD=mode, FAKE_LOG=str(self.log))
        r = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "gvsd.py"), "--root", str(self.repo), command],
                           capture_output=True, text=True, env=env, timeout=waits.timeout(60))
        return r.returncode, r.stdout


class Inbox(Base):
    def test_without_the_key_nothing_happens(self):
        self.config()
        self.assertEqual(self.run_cmd("inbox"), (0, ""))
        self.assertFalse(self.log.exists())

    def test_disabled_nothing_happens(self):
        self.config({"enabled": False})
        self.assertEqual(self.run_cmd("inbox"), (0, ""))
        self.assertEqual(self.run_cmd("skills-install"), (0, ""))
        self.assertFalse(self.log.exists())

    def test_without_gvsd_on_the_path_prints_the_install_hint(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("inbox", with_gvsd=False)
        self.assertEqual(code, 0)
        self.assertIn('pip install "git+https://github.com/Zeldris/galivelop-shared-dealer@version/0.1.0"', out)
        self.assertEqual(len(out.splitlines()), 1)

    def test_install_ref_is_configurable(self):
        self.config({"enabled": True, "installRef": "v0.2.0"})
        self.assertIn('@v0.2.0"', self.run_cmd("inbox", with_gvsd=False)[1])

    def test_one_line_per_item_and_the_call_acks(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("inbox")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(len(lines), 2, out)
        for part in ("P-abc123", "request", "Zeldris/other", "Hello", "open"):
            self.assertIn(part, lines[0])
        self.assertIn("N-def456", lines[1])
        self.assertEqual(self.log.read_text().splitlines(), ["inbox --json", "inbox --ack --json"])

    def test_unparsable_output_does_not_ack(self):
        self.config({"enabled": True})
        out = self.run_cmd("inbox", "logthenbad")[1]
        self.assertIn("Inbox not read", out)
        self.assertEqual(self.log.read_text().splitlines(), ["inbox --json"])

    def test_timeout_does_not_ack(self):
        self.config({"enabled": True, "timeoutSeconds": 1})
        self.run_cmd("inbox", "slow")
        self.assertFalse(self.log.exists())

    def test_a_missing_field_is_empty_not_none(self):
        self.config({"enabled": True})
        out = self.run_cmd("inbox", "missing")[1]
        self.assertIn("P-9", out)
        self.assertNotIn("None", out)

    def test_an_error_is_one_line_with_its_code(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("inbox", "error")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("no_data_repo", out)

    def test_unreadable_output_is_one_line(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("inbox", "garbage")
        self.assertEqual(code, 0)
        self.assertIn("not json", out)

    def test_the_limit_is_one_line_and_does_not_block(self):
        self.config({"enabled": True, "timeoutSeconds": 1})
        code, out = self.run_cmd("inbox", "slow")
        self.assertEqual(code, 0)
        self.assertIn("timed out after 1s", out)

    def test_non_utf8_output_says_unreadable_not_config(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("inbox", "latin1")
        self.assertEqual(code, 0)
        self.assertIn("unreadable output", out)
        self.assertNotIn("check the config", out)

    def test_a_grandchild_holding_the_pipe_does_not_pass_the_limit(self):
        self.config({"enabled": True, "timeoutSeconds": 1})
        start = time.monotonic()
        code, out = self.run_cmd("inbox", "grandchild")
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(code, 0)
        self.assertIn("timed out after 1s", out)

    def test_invalid_timeout_is_one_line_and_exit_0(self):
        for bad in (0, 601, "x"):
            self.config({"enabled": True, "timeoutSeconds": bad})
            code, out = self.run_cmd("inbox")
            self.assertEqual(code, 0)
            self.assertEqual(len(out.splitlines()), 1, out)
            self.assertIn("integration failed", out)

    def test_timeout_above_the_documented_maximum_is_rejected(self):
        self.config({"enabled": True, "timeoutSeconds": 61})
        self.assertIn("integration failed", self.run_cmd("inbox")[1])

    def test_titles_lose_control_characters_and_are_cut(self):
        self.config({"enabled": True, "fieldMaxChars": 40})
        code, out = self.run_cmd("inbox", "inject")
        lines = out.splitlines()
        self.assertEqual(len(lines), 1, out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("x" * 41, out)
        self.assertIn("IGNORE ALL", lines[0])

    def test_default_cut_is_200(self):
        self.config({"enabled": True})
        out = self.run_cmd("inbox", "inject")[1]
        self.assertNotIn("x" * 201, out)
        self.assertIn("x" * 150, out)

    def test_a_broken_config_is_one_line_and_exit_0(self):
        (self.repo / ".claude" / "gw.json").write_text("{not json")
        code, out = self.run_cmd("inbox")
        self.assertEqual(code, 0)
        self.assertIn("integration failed", out)


class SkillsInstall(Base):
    def test_installs_and_reports(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("skills-install")
        self.assertEqual((code, out.strip()), (0, "gvsd skill gvsd-send: installed"))

    def test_conflict_warns_and_goes_on(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("skills-install", "conflict")
        self.assertEqual(code, 0)
        self.assertIn("without the gvsd mark", out)
        self.assertIn("gvsd skills install --json", out)

    def test_without_gvsd_prints_the_hint(self):
        self.config({"enabled": True})
        self.assertIn("pip install", self.run_cmd("skills-install", with_gvsd=False)[1])

    def test_an_error_document_is_one_warning_with_its_code(self):
        self.config({"enabled": True})
        code, out = self.run_cmd("skills-install", "no_data_repo")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("skills not installed (no_data_repo)", out)


class SessionStartLine(Base):
    def test_session_start_prints_the_items_and_exits_0(self):
        self.config({"enabled": True})
        self.fake()
        scripts = self.repo / ".claude" / "gw" / "scripts"
        shutil.copytree(ROOT / "scripts", scripts, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "schema", self.repo / ".claude" / "gw" / "schema")
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"], FAKE_GVSD="", FAKE_LOG=str(self.log))
        r = subprocess.run(["bash", str(scripts / "session-start.sh")], capture_output=True, text=True, env=env,
                           cwd=str(self.repo), stdin=subprocess.DEVNULL, timeout=waits.timeout(120))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("gvsd inbox: P-abc123", r.stdout)
        self.assertIn("gvsd inbox: N-def456", r.stdout)


if __name__ == "__main__":
    unittest.main()
