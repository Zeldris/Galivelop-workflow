"""scripts/changelog.py (E138): the CHANGELOG entries between two versions, in one language."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "changelog.py"

LOG = """# Changelog

Intro.

## [0.3.0] - 2026-03-03

### ES

- tres es

### EN

- three en

## [0.2.0] - 2026-02-02

### ES

- dos es

### EN

- two en

## [0.1.1] - 2026-01-11

### ES

- uno uno es

## [0.1.0] - 2026-01-01

### ES

- uno es

### EN

- one en
"""


class Changelog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "CHANGELOG.md"
        self.file.write_text(LOG, encoding="utf-8")

    def run_it(self, *args):
        r = subprocess.run(["python3", "-B", str(SCRIPT), "--file", str(self.file), *args], capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def test_prints_only_the_language_between_the_versions_newest_first(self):
        code, out, err = self.run_it("--from", "0.1.1", "--to", "0.3.0", "--lang", "en")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("## [0.3.0]", out)
        self.assertLess(out.index("three en"), out.index("two en"))
        self.assertNotIn("tres es", out)
        self.assertNotIn("uno uno", out)  # --from is excluded
        self.assertNotIn("Intro", out)

    def test_spanish_and_a_single_step(self):
        code, out, _ = self.run_it("--from", "0.2.0", "--to", "0.3.0", "--lang", "es")
        self.assertEqual(code, 0)
        self.assertIn("tres es", out)
        self.assertNotIn("dos es", out)
        self.assertNotIn("three en", out)

    def test_same_version_prints_nothing(self):
        self.assertEqual(self.run_it("--from", "0.2.0", "--to", "0.2.0", "--lang", "es")[:2], (0, ""))

    def test_a_version_without_an_entry_is_refused_with_the_fix(self):
        code, out, err = self.run_it("--from", "0.0.9", "--to", "0.3.0", "--lang", "es")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no entry for --from 0.0.9", err)
        self.assertIn("git tag --list", err)
        code, _, err = self.run_it("--from", "0.1.0", "--to", "9.9.9", "--lang", "es")
        self.assertEqual(code, 1)
        self.assertIn("no entry for --to 9.9.9", err)

    def test_a_reversed_range_is_refused_and_says_how_to_swap(self):
        code, out, err = self.run_it("--from", "0.3.0", "--to", "0.1.0", "--lang", "es")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--from 0.3.0 is newer than --to 0.1.0", err)
        self.assertIn("--from 0.1.0 --to 0.3.0", err)

    def test_an_entry_without_the_language_section_is_named(self):
        code, out, err = self.run_it("--from", "0.1.0", "--to", "0.1.1", "--lang", "en")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("entry 0.1.1 has no `### EN` section", err)
        self.assertIn("--lang es", err)

    def test_a_bad_version_and_a_missing_file(self):
        code, _, err = self.run_it("--from", "latest", "--to", "0.3.0", "--lang", "es")
        self.assertEqual(code, 1)
        self.assertIn("--from 'latest' is not a version X.Y.Z", err)
        self.file.unlink()
        code, _, err = self.run_it("--from", "0.1.0", "--to", "0.3.0", "--lang", "es")
        self.assertEqual(code, 1)
        self.assertIn("cannot read", err)
        self.assertIn("--file <workflow>/CHANGELOG.md", err)

    def test_the_intro_between_the_heading_and_the_sections_is_kept(self):  # E147
        self.file.write_text(LOG.replace("## [0.3.0] - 2026-03-03\n", "## [0.3.0] - 2026-03-03\n\nSolo correcciones. / Fixes only.\n"), encoding="utf-8")
        code, out, _ = self.run_it("--from", "0.2.0", "--to", "0.3.0", "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("## [0.3.0] - 2026-03-03\n\nSolo correcciones. / Fixes only.\n\n### EN\n", out)

    def test_an_installed_copy_without_a_changelog_says_so(self):  # E147
        dest = Path(self.tmp.name) / ".claude" / "gw" / "scripts"
        dest.mkdir(parents=True)
        (dest / "changelog.py").write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
        r = subprocess.run(["python3", "-B", str(dest / "changelog.py"), "--from", "0.1.0", "--to", "0.3.0", "--lang", "es"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("copy installed in a project has no CHANGELOG.md", r.stderr)

    def test_the_default_file_is_the_repos_own(self):
        r = subprocess.run(["python3", "-B", str(SCRIPT), "--from", "0.10.0", "--to", "0.10.1", "--lang", "en"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("## [0.10.1]"), r.stdout[:80])


if __name__ == "__main__":
    unittest.main()
