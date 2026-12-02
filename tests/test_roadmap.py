"""scripts/roadmap.py (D55): see or mark one roadmap row in every language. Every failing case checks the message,
not only the exit code, and that nothing was written."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_hooks import BASE_CONFIG, ROOT

sys.dont_write_bytecode = True
SCRIPT = ROOT / "scripts" / "roadmap.py"
FILES = [
    {"path": "docs/roadmap.md", "done": "hecho", "open": ["pendiente", "en curso"]},
    {"path": "docs/roadmap.en.md", "done": "done", "open": ["pending", "in progress"]},
]
ES = """# Roadmap

## `0.6` «Medir»

| Id | Tarea | Estado |
|---|---|---|
| D55 | `roadmap.py show` con `a | b` en código y \\| escapado | pendiente |
| E27 | Otra | hecha (2026-11-11) |
| D5 | Corta | en curso |
"""
EN = """# Roadmap

## `0.6` "Measure"

| Id | Task | Status |
|---|---|---|
| D55 | `roadmap.py show` with `a | b` in code and \\| escaped | pending |
| E27 | Another | done (2026-11-11) |
| D5 | Short | in progress |
"""


class Roadmap(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-roadmap-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        subprocess.run(["git", "-C", str(self.tmp), "init", "-q"], check=True)
        self.configure(FILES)
        self.write("docs/roadmap.md", ES)
        self.write("docs/roadmap.en.md", EN)

    def write(self, rel, text):
        (self.tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / rel).write_text(text, encoding="utf-8")

    def read(self, rel):
        return (self.tmp / rel).read_text(encoding="utf-8")

    def configure(self, files):
        self.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, roadmapFiles=files), indent=2) + "\n")

    def run_cli(self, *args):
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--root", str(self.tmp), *args],
                           capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr

    def assertUnchanged(self):
        self.assertEqual(self.read("docs/roadmap.md"), ES)
        self.assertEqual(self.read("docs/roadmap.en.md"), EN)

    def test_check_passes_when_files_match(self):
        code, out, err = self.run_cli("check")
        self.assertEqual((code, out, err), (0, "", ""))

    def test_check_names_the_id_missing_in_en(self):
        self.write("docs/roadmap.md", ES + "| D9 | Nueva | pendiente |\n")
        code, _out, err = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("version 0.6: docs/roadmap.en.md lacks D9; add those rows there", err)
        self.assertNotIn("docs/roadmap.md lacks", err)

    def test_check_names_the_id_missing_in_es(self):
        self.write("docs/roadmap.en.md", EN + "| D9 | New | pending |\n")
        code, _out, err = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("version 0.6: docs/roadmap.md lacks D9", err)

    def test_check_flags_a_version_in_one_file_only(self):
        self.write("docs/roadmap.md", ES + "\n## `0.7` «Otra» — texto\n\n| Id | T | E |\n|---|---|---|\n| Q1 | a | x |\n")
        code, _out, err = self.run_cli("check")
        self.assertEqual(code, 1)
        self.assertIn("version 0.7: no `## `0.7`` section in docs/roadmap.en.md", err)

    def test_check_matches_versions_by_token_not_heading_text(self):
        self.write("docs/roadmap.en.md", EN.replace('"Measure"', "— totally different words"))
        self.assertEqual(self.run_cli("check")[0], 0)

    def test_check_is_a_no_op_with_zero_or_one_file(self):
        for files in ([], FILES[:1]):
            self.configure(files)
            self.write("docs/roadmap.md", ES + "| D9 | Nueva | pendiente |\n")
            self.assertEqual(self.run_cli("check")[0], 0)

    def test_show_prints_the_row_of_each_language_with_its_section(self):
        code, out, err = self.run_cli("show", "D5")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "docs/roadmap.md:9 (`0.6` «Medir»)", "| D5 | Corta | en curso |",
            'docs/roadmap.en.md:9 (`0.6` "Measure")', "| D5 | Short | in progress |"])

    def test_list_prints_id_status_and_description_of_a_version(self):
        self.write("docs/roadmap.md", ES + "\n### Extra\n\n| Id | Tarea | Estado |\n|---|---|---|\n"
                   "| Z1 | " + "x" * 100 + " | pendiente |\n\n## `0.7` «Otra»\n\n| Id | T | E |\n|---|---|---|\n"
                   "| Q1 | fuera | pendiente |\n")
        code, out, err = self.run_cli("list", "0.6")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "D55  pendiente  `roadmap.py show` con `a | b` en código y \\| escapado",
            "E27  hecha (2026-11-11)  Otra", "D5  en curso  Corta", "Z1  pendiente  " + "x" * 80])

    def test_list_matches_the_headings_own_version_only(self):
        self.write("docs/roadmap.md", ES + "\n## `0.60` «Otra»\n\n| Id | T | E |\n|---|---|---|\n| Q1 | no | pendiente |\n"
                   "\n## `0.7` «Preguntar» (tras `0.6`)\n\n| Id | T | E |\n|---|---|---|\n| Q2 | no | pendiente |\n")
        code, out, err = self.run_cli("list", "0.6")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Q1", out)
        self.assertNotIn("Q2", out)
        self.assertIn("D55", out)

    def test_list_status_filters_ignoring_case(self):
        code, out, err = self.run_cli("list", "0.6", "--status", "EN CURSO")
        self.assertEqual((code, out), (0, "D5  en curso  Corta\n"), err)

    def test_list_reads_only_the_first_file(self):
        code, out, _ = self.run_cli("list", "0.6", "--status", "hecha")
        self.assertEqual(out, "E27  hecha (2026-11-11)  Otra\n")

    def test_list_without_version_prints_the_open_rows_of_every_version(self):
        self.write("docs/roadmap.md", ES + "\n## `0.7` «Otra»\n\n| Id | T | E |\n|---|---|---|\n"
                   "| Q1 | fuera | pendiente |\n| Q2 | listo | hecha (2026-11-11) |\n")
        code, out, err = self.run_cli("list")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "0.6  D55  pendiente  `roadmap.py show` con `a | b` en código y \\| escapado",
            "0.6  D5  en curso  Corta", "0.7  Q1  pendiente  fuera"])

    def test_list_takes_rows_of_other_sections_that_name_the_version_as_destination(self):
        """E125: a patch has no `## ` section; its rows live in another table and name it as their destination."""
        self.write("docs/roadmap.md", ES + "\n## `0.7` «Otra»\n\n| Id | Tarea | Estado |\n|---|---|---|\n"
                   "| E95 | Barrido, para el parche `0.6.1` (retro de la `0.6`, P2) | pendiente |\n"
                   "| E96 | Arreglo (recogida de la `0.6`; usuario 2026-11-29; `0.6.1`) | hecho (2026-11-30) |\n"
                   "| E97 | Solo (`0.6.1`) | en curso |\n"
                   "| E98 | Origen (retro de la `0.6.1`, P2; usuario; `0.6.2`) | pendiente |\n"
                   "| E99 | Origen (recogida de la `0.6.1`) | pendiente |\n")
        code, out, err = self.run_cli("list", "0.6.1")
        self.assertEqual(code, 0, err)
        self.assertEqual([line.split()[0] for line in out.splitlines()], ["E95", "E96", "E97"])
        code, out, err = self.run_cli("list", "0.6.1", "--status", "pendiente")
        self.assertEqual((code, out.split()[:2]), (0, ["E95", "pendiente"]), err)
        self.assertEqual(len(out.splitlines()), 1)
        code, out, _err = self.run_cli("list", "0.6.2")
        self.assertEqual((code, out.split()[:1]), (0, ["E98"]))

    def test_list_destination_words_come_from_the_config(self):
        """E125: roadmapDestinationWords replaces the default phrases."""
        self.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, roadmapFiles=FILES,
                                                      roadmapDestinationWords=["pour le correctif"])) + "\n")
        self.write("docs/roadmap.md", ES + "| E95 | Balayage, pour le correctif `0.6.1` | pendiente |\n"
                   "| E96 | Barrido, para el parche `0.6.1` | pendiente |\n")
        code, out, err = self.run_cli("list", "0.6.1")
        self.assertEqual((code, [line.split()[0] for line in out.splitlines()]), (0, ["E95"]), err)

    def test_list_takes_english_destination_rows_too(self):
        self.write("docs/roadmap.md", ES + "| E95 | Sweep, for patch `0.6.1` (retro of `0.6`) | pending |\n"
                   "| E98 | From (harvest of `0.6.1`) | pending |\n")
        code, out, err = self.run_cli("list", "0.6.1")
        self.assertEqual((code, [line.split()[0] for line in out.splitlines()]), (0, ["E95"]), err)

    def test_list_unknown_version_says_how_to_find_the_sections(self):
        code, out, err = self.run_cli("list", "9.9")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("no section for version '9.9' in docs/roadmap.md", err)
        self.assertIn("grep -n '^## ' docs/roadmap.md", err)

    def test_done_marks_every_language_and_keeps_pipes_inside_code(self):
        code, out, err = self.run_cli("done", "D55", "--date", "2026-11-11", "--note", "nota", "--note", "note")
        self.assertEqual(code, 0, err)
        self.assertIn("| D55 | `roadmap.py show` con `a | b` en código y \\| escapado | hecho (2026-11-11; nota) |\n",
                      self.read("docs/roadmap.md"))
        self.assertIn("| D55 | `roadmap.py show` with `a | b` in code and \\| escaped | done (2026-11-11; note) |\n",
                      self.read("docs/roadmap.en.md"))
        self.assertEqual(len(out.splitlines()), 2)
        # Nothing else moved.
        self.assertEqual(self.read("docs/roadmap.md").replace("hecho (2026-11-11; nota)", "pendiente"), ES)

    def test_done_without_notes_writes_only_the_date(self):
        code, _, err = self.run_cli("done", "D5", "--date", "2026-01-02")
        self.assertEqual(code, 0, err)
        self.assertIn("| D5 | Corta | hecho (2026-01-02) |", self.read("docs/roadmap.md"))
        self.assertIn("| D5 | Short | done (2026-01-02) |", self.read("docs/roadmap.en.md"))

    def test_a_pipe_in_a_note_is_escaped_and_the_row_stays_findable(self):
        code, _, err = self.run_cli("done", "D5", "--date", "2026-01-02", "--note", "a|b", "--note", "c|d")
        self.assertEqual(code, 0, err)
        self.assertIn("| D5 | Corta | hecho (2026-01-02; a\\|b) |\n", self.read("docs/roadmap.md"))
        code, out, err = self.run_cli("show", "D5")
        self.assertEqual(code, 0, err)
        self.assertIn("| D5 | Short | done (2026-01-02; c\\|d) |", out)
        code, _, err = self.run_cli("done", "D5", "--date", "2026-01-03", "--force")
        self.assertEqual(code, 0, err)
        self.assertIn("| D5 | Corta | hecho (2026-01-03) |\n", self.read("docs/roadmap.md"))

    def test_the_open_status_ignores_case_and_markdown_emphasis(self):
        self.write("docs/roadmap.md", ES.replace("| pendiente |", "| Pendiente |")
                   .replace("| D5 | Corta | en curso |", "| D5 | Corta | **en curso** |"))
        self.write("docs/roadmap.en.md", EN.replace("| pending |", "| _`Pending`_ |"))
        code, _, err = self.run_cli("done", "D55", "--date", "2026-01-02")
        self.assertEqual(code, 0, err)
        code, _, err = self.run_cli("done", "D5", "--date", "2026-01-02")
        self.assertEqual(code, 0, err)  # Spanish `**en curso**`, English plain `in progress`
        self.assertIn("| D5 | Corta | hecho (2026-01-02) |", self.read("docs/roadmap.md"))

    def test_open_rows_strip_markup_and_skip_the_filler_row(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import roadmap
        self.write("docs/roadmap.md", ES.replace("| D5 | Corta | en curso |", "| D5 | Corta | **En curso** |")
                   + "| — | — | — |\n")
        ids = [r[0] for r in roadmap.open_rows(self.tmp, FILES, "0.6")]
        self.assertEqual(ids, ["D55", "D5"])  # `**En curso**` is open; the «—» row is no task
        self.assertEqual(roadmap.FILLER_IDS, {"", "—", "–", "-"})

    def test_an_own_row_sent_to_another_version_is_listed_under_its_destination_only(self):
        self.write("docs/roadmap.md", ES + "| E95 | Barrido, para el parche `0.6.1` (retro de la `0.6`) | pendiente |\n")
        code, out, err = self.run_cli("list", "0.6")
        self.assertEqual(code, 0, err)
        self.assertNotIn("E95", out)
        self.assertIn("D55", out)
        code, out, err = self.run_cli("list", "0.6.1")
        self.assertEqual((code, [l.split()[0] for l in out.splitlines()]), (0, ["E95"]), err)

    def test_a_task_that_is_not_open_is_refused_unless_forced(self):
        code, _, err = self.run_cli("done", "E27", "--date", "2026-11-12")
        self.assertEqual(code, 1)
        self.assertIn("E27 is not open", err)
        self.assertIn("--force", err)
        self.assertIn("open statuses in roadmapFiles: ", err)
        self.assertIn("add the status to `open` in .claude/gw.json", err)
        self.assertUnchanged()
        code, _, err = self.run_cli("done", "E27", "--date", "2026-11-12", "--force")
        self.assertEqual(code, 0, err)
        self.assertIn("| E27 | Otra | hecho (2026-11-12) |", self.read("docs/roadmap.md"))

    def test_a_row_missing_in_one_language_writes_nothing(self):
        self.write("docs/roadmap.en.md", EN.replace("| D55 |", "| D56 |"))
        code, _, err = self.run_cli("done", "D55", "--date", "2026-11-11")
        self.assertEqual(code, 1)
        self.assertIn("docs/roadmap.en.md: no row for D55", err)
        self.assertEqual(self.read("docs/roadmap.md"), ES)

    def test_a_status_that_is_not_open_in_the_second_file_writes_nothing(self):
        self.write("docs/roadmap.en.md", EN.replace("in progress |", "discarded |"))
        code, _, err = self.run_cli("done", "D5", "--date", "2026-11-11")
        self.assertEqual(code, 1)
        self.assertIn("docs/roadmap.en.md:9: D5 is not open", err)
        self.assertEqual(self.read("docs/roadmap.md"), ES)

    def test_two_rows_for_one_id_are_refused(self):
        self.write("docs/roadmap.md", ES + "| D5 | Repetida | pendiente |\n")
        code, _, err = self.run_cli("show", "D5")
        self.assertEqual(code, 1)
        self.assertIn("2 rows for D5 (lines 9, 10)", err)

    def test_the_wrong_number_of_notes_is_refused(self):
        code, _, err = self.run_cli("done", "D55", "--note", "solo una")
        self.assertEqual(code, 1)
        self.assertIn("1 --note for 2 roadmap files", err)
        self.assertUnchanged()

    def test_a_bad_date_is_refused(self):
        code, _, err = self.run_cli("done", "D55", "--date", "11/11/2026")
        self.assertEqual(code, 1)
        self.assertIn("is not YYYY-MM-DD", err)
        self.assertUnchanged()

    def test_an_id_is_a_whole_cell_not_a_prefix(self):
        code, _, err = self.run_cli("show", "D")
        self.assertEqual(code, 1)
        self.assertIn("docs/roadmap.md: no row for D", err)

    def test_no_roadmap_files_says_how_to_turn_it_on(self):
        self.configure([])
        code, _, err = self.run_cli("show", "D55")
        self.assertEqual(code, 1)
        self.assertIn("roadmapFiles is empty", err)

    def test_a_missing_file_names_the_config_key(self):
        self.configure(FILES + [{"path": "docs/roadmap.fr.md", "done": "fait", "open": ["à faire"]}])
        code, _, err = self.run_cli("done", "D55", "--date", "2026-11-11")
        self.assertEqual(code, 1)
        self.assertIn("cannot read docs/roadmap.fr.md", err)
        self.assertUnchanged()

    def test_an_invalid_config_fails_closed(self):
        self.configure([{"path": "/abs/roadmap.md", "done": "hecho", "open": ["pendiente"]}])
        code, _, err = self.run_cli("show", "D55")
        self.assertEqual(code, 2)
        self.assertIn("roadmap", err)


if __name__ == "__main__":
    unittest.main()
