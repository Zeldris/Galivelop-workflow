"""The workflow's utility scripts, end to end, in temporary projects: handoff.py, prepush-branches.sh, merge-branch.sh,
red-without-fix.sh, related-tests.sh and md-links.py.

Same conventions as test_hooks.py (it provides the temporary project): git runs isolated from this machine's
configuration and every commit that matters has a fixed date, so the suite does not depend on today's date.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_hooks import BASE_CONFIG, Project, ROOT, Snapshot, VERSION, ZERO

sys.dont_write_bytecode = True
SCRIPTS = ("handoff.py", "prepush-branches.sh", "merge-branch.sh", "check.sh", "check-green.sh", "red-without-fix.sh", "related-tests.sh",
           "md-links.py")
DAY = {"GIT_AUTHOR_DATE": "2026-10-21T12:00:00+0000", "GIT_COMMITTER_DATE": "2026-10-21T12:00:00+0000"}
LOG = "docs/log.md"


def log_text(a="doing A", b="doing B", updated="2026-10-21"):
    return f"""# Log

## Current state

| Field | Value |
|---|---|
| **Updated** | {updated} |
| **Tests** | green |
| **Branches** | `feat-a`, `feat-b` |
| **Task in progress · `feat-a`** | {a} |
| **Task in progress · `feat-b`** | {b} |

## Done

1. nothing yet
"""


def set_config(p, **keys):
    """Rewrite the project's .claude/gw.json with `keys` added (E30: a value other than the default)."""
    path = p.work / ".claude" / "gw.json"
    cfg = json.loads(path.read_text())
    cfg.update(keys)
    p.write(".claude/gw.json", json.dumps(cfg))


class Utils(Project):
    """The base project plus the utility scripts (committed and pushed) and a log with two branch rows."""

    def __init__(self, tmp, config=None, check="exit 0"):
        super().__init__(tmp, dict({"logRows": True}, **(config or {})), check)
        scripts = self.work / ".claude" / "gw" / "scripts"
        for name in SCRIPTS:
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        self.write(LOG, log_text())
        self.commit("scripts and log", env=DAY)
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.base = self.sha()
        self.scripts = scripts

    def script(self, name, *args, **kw):
        interpreter = ["python3"] if name.endswith(".py") else ["bash"]
        return self.run(*interpreter, str(self.scripts / name), *args, **kw)

    def branch(self, name, start=None):
        self.git("checkout", "-q", "-b", name, start or self.base)


class Base(Snapshot):
    config = None
    prefix = "gw-utilidades-"

    def build(self):
        self.p = Utils(self.tmp, self.config)


class HandoffRows(Base):
    def test_check_accepts_a_well_formed_log(self):
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_row_over_600_characters_refused(self):
        self.p.write(LOG, log_text(a="x" * 601))
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn("601 characters (limit 600)", out)
        self.p.write(LOG, log_text(a="x" * 600))
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)

    def test_check_fix_hint_never_suggests_amend(self):
        # at commit time (commit-msg) the commit does not exist yet: --amend would rewrite the PREVIOUS commit
        self.p.write(LOG, log_text(a="x" * 601))
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn(f"handoff: fix: edit {LOG}, stage it (git add {LOG}) and repeat the same commit: git commit -m \"...\"", out)
        self.assertNotIn("--amend", out)

    def test_check_at_push_hints_a_new_commit_not_amend(self):
        # at push time the commit exists (and may not be the tip): the fix is a new commit
        self.p.write(LOG, log_text(a="x" * 601))
        code, out = self.p.script("handoff.py", "check", "--at", "push")
        self.assertEqual(code, 1, out)
        self.assertIn(f"handoff: fix: edit {LOG} and make a new commit with the fix: git add {LOG} && git commit", out)
        self.assertNotIn("--amend", out)

    def test_two_rows_for_one_branch_refused(self):
        self.p.write(LOG, log_text() + "\n| **Task in progress · `feat-a`** | again |\n")
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn("two rows for feat-a", out)

    def test_updated_older_than_the_commit_day_refused(self):
        self.p.write(LOG, log_text(updated="2026-10-01"))
        code, out = self.p.script("handoff.py", "check", "--date", "2026-10-21")
        self.assertEqual(code, 1, out)
        self.assertIn("2026-10-01", out)
        self.assertEqual(self.p.script("handoff.py", "check", "--date", "2026-10-01")[0], 0)

    def test_off_without_logrows(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        p = Utils(self.tmp, {"logRows": False})
        p.write(LOG, log_text(a="x" * 900))
        self.assertEqual(p.script("handoff.py", "check")[0], 0)
        code, out = p.script("handoff.py", "close-row", "feat-a")[:2]
        self.assertEqual(code, 1)  # D58: close-row warns, like set-row
        self.assertIn("logRows is off", out)
        self.assertNotIn("Merged", (p.work / LOG).read_text())

    def lost_row_log(self):
        return log_text().replace("| **Task in progress · `feat-b`** | doing B |\n", "")

    def test_lost_task_row_refused_with_the_reason(self):  # D135: another branch's row removed
        self.p.write(LOG, self.lost_row_log())
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn('the "Task in progress" row of feat-b is gone from the state table', out)
        self.assertIn("restore it (git show HEAD:", out)
        self.assertIn("close-row --branch feat-b", out)

    def test_own_lost_task_row_refused_and_close_row_is_accepted(self):
        self.p.write(LOG, log_text().replace("| **Task in progress · `feat-a`** | doing A |\n", ""))
        self.assertIn("row of feat-a is gone", self.p.script("handoff.py", "check")[1])
        self.p.write(LOG, log_text())
        self.p.script("handoff.py", "close-row", "feat-a")  # the closed row stays: the branch is closed, not lost
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)
        self.assertIn("Merged, branch finished", (self.p.work / LOG).read_text())

    def test_close_row_text_follows_languages_docs_primary_of_a_schema_2_config(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.pop("language", None)
        cfg.update(schemaVersion=2, languages={"docs": {"primary": "es"}})
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write(LOG, log_text())
        code, out = self.p.script("handoff.py", "close-row", "feat-a")
        self.assertEqual(code, 0, out)
        self.assertIn("Al fusionarse, rama terminada", (self.p.work / LOG).read_text())

    def test_renamed_task_row_is_not_lost(self):
        self.p.write(LOG, log_text().replace("| **Task in progress · `feat-b`**", "| **Next task · `feat-b`**"))
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_lost_task_row_is_a_commit_time_rule_not_a_push_one(self):
        self.p.write(LOG, self.lost_row_log())
        self.assertEqual(self.p.script("handoff.py", "check", "--at", "push")[0], 0)  # a later commit may restore it
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn("row of feat-b is gone", out)

    def commit_log(self, text):
        self.p.write(LOG, text)
        self.p.git("add", LOG)
        self.p.commit("log", env=dict(DAY, GW_SHARED_LOG="1"))

    def test_closed_row_in_head_can_be_deleted(self):
        self.p.script("handoff.py", "close-row", "feat-b")
        self.commit_log((self.p.work / LOG).read_text())
        self.p.write(LOG, self.lost_row_log())
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_head_row_without_branch_does_not_block_adding_it(self):
        self.commit_log(log_text().replace("| **Task in progress · `feat-b`** |", "| **Task in progress** |"))
        self.p.write(LOG, log_text())
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_lost_row_allowed_in_a_shared_log(self):
        self.p.write(LOG, self.lost_row_log())
        for var in ("GW_SHARED_LOG", "BITACORA_COMPARTIDA"):
            code, out = self.p.script("handoff.py", "check", env={var: "1"})
            self.assertEqual(code, 0, out)

    def test_lost_row_allowed_while_reverting(self):
        self.p.write(LOG, self.lost_row_log())
        git_dir = Path(self.p.git("rev-parse", "--absolute-git-dir").stdout.strip())
        (git_dir / "REVERT_HEAD").write_text("0" * 40 + "\n")
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_lost_task_row_is_off_without_logrows(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        p = Utils(self.tmp, {"logRows": False})
        p.write(LOG, self.lost_row_log())
        self.assertEqual(p.script("handoff.py", "check")[0], 0)

    def test_lost_task_row_with_no_log_at_head_compares_nothing(self):
        self.p.git("rm", "-q", LOG)
        self.p.commit("no log", env=dict(DAY, GW_SHARED_LOG="1"))
        self.p.write(LOG, self.lost_row_log())
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)

    def test_lost_task_row_on_the_first_commit_compares_nothing(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        p = Utils(self.tmp)
        p.git("checkout", "-q", "--orphan", "fresh")  # no HEAD commit
        p.write(LOG, self.lost_row_log())
        self.assertEqual(p.script("handoff.py", "check")[0], 0)


class HandoffSizeAndDone(Base):
    """`check` on the state-table cells and the Done section (any log, warnings unless --strict) and `done`."""
    config = {"logRows": False}  # these rules do not depend on logRows

    def log(self, text, name="x.md", newline=None):
        path = self.tmp / name
        data = text.replace("\n", newline) if newline else text
        path.write_bytes(data.encode("utf-8"))
        return path

    def check(self, text, *flags, **kw):
        return self.p.script("handoff.py", "check", str(self.log(text, **kw)), *flags)

    @staticmethod
    def doc(cell="short", done=None):
        done = ["1. 2026-10-25 — a", "2. 2026-10-24 — b"] if done is None else done
        return ("# Log\n\n## Estado actual\n\n| Campo | Valor |\n|---|---|\n"
                f"| **Siguiente paso** | {cell} |\n| Rama | `x` |\n\n## Hecho (5 últimas)\n\n" + "\n".join(done)
                + "\n\n## Pendiente\n\n- nothing\n")

    @staticmethod
    def items(n):
        return [f"{i}. 2026-10-{30 - i} — item {i}" for i in range(1, n + 1)]

    def test_long_cell_warns_with_exit_0_and_fails_with_strict(self):
        text = self.doc(cell="x" * 801)
        code, out = self.check(text)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: a cell of the state table (\"Siguiente paso\") has 801 characters (limit 800)", out)
        self.assertIn("handoff.py done", out)  # the message ends with the command that helps
        code, out = self.check(text, "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("has 801 characters (limit 800)", out)
        self.assertNotIn("WARNING", out)
        self.assertEqual(self.check(self.doc(cell="x" * 800), "--strict")[0], 0)

    def set_handoff(self, **sizes):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["handoff"] = sizes
        self.p.write(".claude/gw.json", json.dumps(cfg))

    def test_a13_handoff_limits_come_from_the_config_and_default_to_the_old_ones(self):
        self.set_handoff(cellLimit=120, doneItems=2)
        code, out = self.check(self.doc(cell="x" * 121), "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("has 121 characters (limit 120)", out)
        self.assertEqual(self.check(self.doc(cell="x" * 120), "--strict")[0], 0)
        code, out = self.check(self.doc(done=self.items(3)), "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("the Done section has 3 items (limit 2)", out)
        code, out, new = self.run_done(self.doc(done=self.items(3)))
        self.assertEqual(code, 0, out)
        self.assertIn("2 oldest dropped", out)
        self.assertEqual(new.count("\n2. 2026"), 1)
        self.assertNotIn("\n3. 2026", new)
        self.set_handoff(rowLimit=60)  # only the keys it names change; the rest keep their defaults
        self.assertEqual(self.check(self.doc(cell="x" * 801), "--strict")[0], 1)
        self.assertEqual(self.check(self.doc(done=self.items(5)), "--strict")[0], 0)

    def test_a13_handoff_row_limit_applies_to_branch_rows_and_set_row(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["logRows"] = True  # the branch-row rules need it; the size rules of the rest do not
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.set_handoff(rowLimit=60)
        code, out = self.check(log_text(a="x" * 61))
        self.assertEqual(code, 1, out)
        self.assertIn("61 characters (limit 60)", out)
        self.assertEqual(self.check(log_text(a="x" * 60))[0], 0)
        self.p.git("checkout", "-q", "-b", "feat-a")
        code, out = self.p.script("handoff.py", "set-row", "y" * 61)
        self.assertEqual(code, 1, out)
        self.assertIn("the text has 61 characters (limit 60)", out)

    def test_a13_a_bad_handoff_value_is_a_config_error_with_its_reason(self):
        self.set_handoff(doneItems=0)
        code, out = self.check(self.doc())
        self.assertEqual(code, 2, out)
        self.assertIn("handoff.doneItems: must be at least 1, got 0", out)

    def test_d96_a_cell_over_the_hard_cap_fails_without_strict_and_names_the_fix(self):
        code, out = self.check(self.doc(cell="x" * 1600))  # exactly at the cap (no handoff key): only the warning
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: a cell of the state table (\"Siguiente paso\") has 1600 characters (limit 800)", out)
        code, out = self.check(self.doc(cell="x" * 1601))
        self.assertEqual(code, 1, out)
        self.assertIn("a cell of the state table (\"Siguiente paso\") has 1601 characters, over the hard cap "
                      "(handoff.cellHardLimit = 1600; it fails even without --strict)", out)
        self.assertIn("handoff.py done \"<text>\"", out)
        self.assertIn("handoff.py set-row \"<short text>\" --branch <branch>", out)
        self.assertNotIn("WARNING: handoff: a cell", out)  # one message per cell, the failure
        code, out = self.check(self.doc(cell="x" * 1601), "--strict")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("has 1601 characters"), 1, out)

    def test_d96_hard_cap_from_the_config_zero_turns_it_off(self):
        self.set_handoff(cellLimit=120)  # no cellHardLimit: the default 1600
        self.assertEqual(self.check(self.doc(cell="x" * 1601))[0], 1)
        self.set_handoff(cellHardLimit=0)
        code, out = self.check(self.doc(cell="x" * 10115))
        self.assertEqual(code, 0, out)
        self.assertIn("has 10115 characters (limit 800)", out)
        self.set_handoff(cellLimit=100, cellHardLimit=200)  # the hard cap may not be below cellLimit (D96)
        self.assertEqual(self.check(self.doc(cell="x" * 200))[0], 0)
        code, out = self.check(self.doc(cell="x" * 201))
        self.assertEqual(code, 1, out)
        self.assertIn("over the hard cap (handoff.cellHardLimit = 200;", out)
        self.set_handoff(cellHardLimit=-1)
        code, out = self.check(self.doc())
        self.assertEqual(code, 2, out)
        self.assertIn("handoff.cellHardLimit: must be at least 0, got -1", out)

    def test_d96_hard_cap_below_the_soft_limit_is_rejected_with_the_reason(self):
        for sizes in ({"cellHardLimit": 500}, {"cellLimit": 900, "cellHardLimit": 800}):  # the first: default cellLimit 800
            self.set_handoff(**sizes)
            code, out = self.check(self.doc())
            self.assertEqual(code, 2, out)
            self.assertIn("handoff: cellHardLimit (", out)
            self.assertIn("must not be below cellLimit", out)
            self.assertIn("or set cellHardLimit to 0 (off)", out)
        for sizes in ({"cellHardLimit": 800}, {"cellLimit": 900, "cellHardLimit": 0}):  # equal, and off, are fine
            self.set_handoff(**sizes)
            self.assertEqual(self.check(self.doc())[0], 0)

    def test_d96_only_cell_limit_raised_stays_valid_and_lifts_the_default_hard_cap(self):
        # A project that only raised cellLimit above the default hard cap (1600) is valid: the hard cap it did not set
        # rises to cellLimit, so a cell between the two passes and one above cellLimit fails with the reason.
        self.set_handoff(cellLimit=2000)
        code, out = self.check(self.doc(cell="x" * 1800))
        self.assertEqual(code, 0, out)
        self.assertNotIn("must not be below cellLimit", out)
        self.assertNotIn("over the hard cap", out)
        code, out = self.check(self.doc(cell="x" * 2001))
        self.assertEqual(code, 1, out)
        self.assertIn("over the hard cap (handoff.cellHardLimit = 2000;", out)

    def test_cell_rules_ignore_other_tables_headers_and_escaped_pipes(self):
        other = self.doc().replace("## Pendiente\n\n", "## Pendiente\n\n| a | " + "y" * 900 + " |\n\n")
        self.assertEqual(self.check(other, "--strict")[0], 0)
        escaped = self.doc(cell="a \\| " + "z" * 790)  # 795 characters: the escaped pipe does not split the cell
        self.assertEqual(self.check(escaped, "--strict")[0], 0)
        code, out = self.check(self.doc(cell="a | " + "z" * 801), "--strict")  # an unescaped pipe does: 2 cells, 1 too long
        self.assertEqual(code, 1, out)
        self.assertIn("has 801 characters", out)
        english = self.doc(cell="w" * 801).replace("## Estado actual", "## Current state")
        self.assertEqual(self.check(english, "--strict")[0], 1)

    def test_log_without_the_sections_has_nothing_to_check(self):
        for text in ("", "\n", "# Log\n\nplain text\n", "## Estado actual\n\nno table here\n",
                     "| **Rama** | " + "q" * 900 + " |\n"):
            code, out = self.check(text, "--strict")
            self.assertEqual((code, out.strip()), (0, ""), text)

    def test_table_without_value_rows_is_fine(self):
        text = "## Estado actual\n\n| Campo | Valor |\n|---|---|\n\n## Hecho (5 últimas)\n\n"
        self.assertEqual(self.check(text, "--strict")[0], 0)

    def test_six_items_warn_and_fail_with_strict(self):
        text = self.doc(done=self.items(6))
        code, out = self.check(text)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: the Done section has 6 items (limit 5)", out)
        code, out = self.check(text, "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("has 6 items (limit 5)", out)
        self.assertEqual(self.check(self.doc(done=self.items(5)), "--strict")[0], 0)

    def test_bad_numbering_is_reported(self):
        for done, shown in ((["1. a", "3. b"], "1, 3"), (["2. a", "3. b"], "2, 3"), (["1. a", "1. b"], "1, 1")):
            code, out = self.check(self.doc(done=done), "--strict")
            self.assertEqual(code, 1, done)
            self.assertIn(f"the Done items are numbered {shown}; number them 1..n in order", out)
            self.assertIn("do not edit the Done section by hand", out)
            self.assertIn("handoff.py done", out)

    def test_glued_item_is_reported(self):
        done = ["1. 2026-10-25 — first (`abc`).2. 2026-10-24 — second glued", "3. 2026-10-23 — third"]
        code, out = self.check(self.doc(done=done), "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("an item is glued to the end of another one", out)
        self.assertIn("put each item on its own line", out)
        self.assertIn("do not edit the Done section by hand, add entries with: ", out)
        self.assertIn(" done \"<text>\"", out)  # the command that adds an entry: handoff.py done
        self.assertIn("numbered 1, 3", out)  # the glued one is not counted as an item of its own

    def test_a_version_number_before_a_date_is_not_a_glued_item(self):
        done = ["1. 2026-10-25 — released v1.2. 2026-10-24 is the date before", "2. 2026-10-24 — b"]
        self.assertEqual(self.check(self.doc(done=done), "--strict")[0], 0)
        self.assertEqual(self.check(self.doc(done=["1. 2026-10-25 — a (`x`).2. 2026-10-24 — b"]), "--strict")[0], 1)

    def test_done_messages_end_with_the_command_that_fixes_them(self):
        for done in (self.items(6), ["1. a", "3. b"], ["1. 2026-10-25 — a.2. 2026-10-24 — b"]):
            out = self.check(self.doc(done=done), "--strict")[1]
            self.assertRegex(out, r"(handoff\.py done \"<text>\"\)|rerun: python3 \S+handoff\.py check \S+ --strict)", done)

    def test_unreadable_log_without_logrows_warns_and_does_not_block(self):
        path = self.tmp / "latin.md"
        path.write_bytes("## Estado actual\n\n| a | caf\xe9 |\n".encode("latin-1"))
        code, out = self.p.script("handoff.py", "check", str(path))
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: cannot read", out)
        self.assertIn("save it as UTF-8", out)
        code, out = self.p.script("handoff.py", "check", str(path), "--strict")
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read", out)
        code, out = self.p.script("handoff.py", "check", str(self.tmp / "missing.md"))
        self.assertEqual((code, "WARNING: handoff: cannot read" in out), (0, True), out)

    def test_unreadable_log_with_logrows_still_fails(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": True})
        path = self.tmp / "latin.md"
        path.write_bytes("caf\xe9\n".encode("latin-1"))
        code, out = self.p.script("handoff.py", "check", str(path))
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read", out)

    def test_date_must_be_a_real_date(self):
        path = self.log(self.doc())
        for bad in ("2026-13-45", "2026-02-30", "26-10-25", "tomorrow"):
            for args in (("check", str(path), "--date", bad), ("done", "t", str(path), "--date", bad)):
                code, out = self.p.script("handoff.py", *args)
                self.assertEqual(code, 2, (args, out))
                self.assertIn("--date must be YYYY-MM-DD and a real date", out)
        self.assertEqual(path.read_bytes().decode("utf-8"), self.doc())

    def test_continuation_lines_and_numbers_inside_text_are_not_items(self):
        done = ["1. 2026-10-25 — a long one,", "   2. indented sub point, dated 2026-10-24", "2. 2026-10-24 — b"]
        self.assertEqual(self.check(self.doc(done=done), "--strict")[0], 0)

    def test_crlf_log_is_checked(self):
        text = self.doc(cell="x" * 801, done=self.items(6))
        code, out = self.check(text, "--strict", newline="\r\n")
        self.assertEqual(code, 1, out)
        self.assertIn("has 801 characters", out)
        self.assertIn("has 6 items", out)
        self.assertEqual(self.check(self.doc(), "--strict", newline="\r\n")[0], 0)

    def test_logrows_keeps_its_rules_and_the_new_ones_stack(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": True})
        text = log_text(a="x" * 601).replace("1. nothing yet", "\n".join(self.items(6)))
        code, out = self.check(text)
        self.assertEqual(code, 1, out)  # the row rule still fails on its own
        self.assertIn("601 characters (limit 600)", out)
        self.assertIn("WARNING: handoff: the Done section has 6 items", out)

    def test_repo_templates_follow_the_rules(self):
        for template in ("es", "en"):
            code, out = self.p.script("handoff.py", "check", str(ROOT / "templates" / template / "log.md"), "--strict")
            self.assertEqual(code, 0, out)

    # done

    def run_done(self, text, entry="new one", **kw):
        path = self.log(text, **kw)
        code, out = self.p.script("handoff.py", "done", entry, str(path), "--date", "2026-10-26")
        return code, out, path.read_bytes().decode("utf-8")

    def test_done_inserts_on_top_and_renumbers_leaving_the_rest_identical(self):
        text = self.doc()
        code, out, new = self.run_done(text)
        self.assertEqual(code, 0, out)
        self.assertEqual(new, text.replace("1. 2026-10-25 — a\n2. 2026-10-24 — b",
                                           "1. 2026-10-26 — new one\n2. 2026-10-25 — a\n3. 2026-10-24 — b"))
        self.assertEqual(self.check(new, "--strict")[0], 0)

    def test_done_rotates_after_five_and_keeps_multiline_items_whole(self):
        done = ["1. 2026-10-25 — a", "2. 2026-10-24 — b", "   continued b", "3. 2026-10-23 — c",
                "4. 2026-10-22 — d", "   continued d", "   and more d", "5. 2026-10-21 — e", "   continued e (dropped)"]
        code, out, new = self.run_done(self.doc(done=done), "multi   word\nentry")
        self.assertEqual(code, 0, out)
        self.assertIn("1 oldest dropped", out)
        expected = ["1. 2026-10-26 — multi word entry", "2. 2026-10-25 — a", "3. 2026-10-24 — b", "   continued b",
                    "4. 2026-10-23 — c", "5. 2026-10-22 — d", "   continued d", "   and more d"]
        self.assertEqual(new, self.doc(done=expected))
        self.assertEqual(self.check(new, "--strict")[0], 0)

    def test_done_keeps_a_free_paragraph_after_the_items_when_the_last_one_drops(self):
        done = self.items(5) + ["", "The full history is in git log.", "Second line of it."]
        code, out, new = self.run_done(self.doc(done=done))
        self.assertEqual(code, 0, out)
        self.assertIn("1 oldest dropped", out)
        self.assertEqual(new, self.doc(done=["1. 2026-10-26 — new one"] + [
            f"{i + 1}. 2026-10-{30 - i} — item {i}" for i in range(1, 5)] + done[5:]))

    def test_done_with_many_items_drops_all_the_extra_ones(self):
        code, out, new = self.run_done(self.doc(done=self.items(8)))
        self.assertEqual(code, 0, out)
        self.assertIn("4 oldest dropped", out)
        self.assertEqual(new, self.doc(done=["1. 2026-10-26 — new one"] + [
            f"{i + 1}. 2026-10-{30 - i} — item {i}" for i in range(1, 5)]))

    def test_done_fails_closed_without_the_section_and_changes_nothing(self):
        text = "# Log\n\n## Estado actual\n\ntext\n\n## Pendiente\n\n1. not a done item\n"
        code, out, new = self.run_done(text)
        self.assertEqual(code, 1, out)
        self.assertIn("has no \"## Hecho\" / \"## Done\" section", out)
        self.assertIn("rerun: python3", out)
        self.assertEqual(new, text)
        code, out, new = self.run_done("")
        self.assertEqual((code, new), (1, ""))

    def test_done_in_an_empty_section_and_at_the_end_of_the_file(self):
        code, out, new = self.run_done("## Done (last 5)\n\n## Pending\n")
        self.assertEqual((code, new), (0, "## Done (last 5)\n\n1. 2026-10-26 — new one\n\n## Pending\n"), out)
        code, out, new = self.run_done("# L\n\n## Done (last 5)\n")
        self.assertEqual((code, new), (0, "# L\n\n## Done (last 5)\n\n1. 2026-10-26 — new one\n"), out)
        code, out, new = self.run_done("# L\n\n## Done (last 5)")
        self.assertEqual((code, new), (0, "# L\n\n## Done (last 5)\n\n1. 2026-10-26 — new one\n"), out)
        code, out, new = self.run_done("# L\n\n## Done (last 5)\n\n1. 2026-10-25 — a")  # no newline after the last item
        self.assertEqual((code, new), (0, "# L\n\n## Done (last 5)\n\n1. 2026-10-26 — new one\n2. 2026-10-25 — a"), out)

    def test_done_drops_the_templates_placeholder_item(self):
        for lang, heading, example, other in (("es", "Hecho (5 últimas)", "_(fecha — qué se cerró)_", "Pendiente"),
                                              ("en", "Done (last 5)", "_(date — what was closed)_", "Pending")):
            text = f"# L\n\n## {heading}\n\n1. {example}\n   second line of the example)_\n\n## {other}\n"
            code, out, new = self.run_done(text)
            self.assertEqual((code, new), (0, f"# L\n\n## {heading}\n\n1. 2026-10-26 — new one\n\n## {other}\n"), (lang, out))
        with_real = "## Done (last 5)\n\n1. 2026-10-25 — real\n2. _(date — example)_\n\n## Pending\n"
        code, out, new = self.run_done(with_real)
        self.assertEqual(new, "## Done (last 5)\n\n1. 2026-10-26 — new one\n2. 2026-10-25 — real\n\n## Pending\n", out)
        for template in ("es", "en"):  # the real templates
            body = (ROOT / "templates" / template / "log.md").read_text(encoding="utf-8")
            code, out, new = self.run_done(body)
            self.assertEqual(code, 0, out)
            self.assertIn("1. 2026-10-26 — new one", new)
            self.assertNotIn("1. _(", new)
            self.assertNotIn("_(fecha — qué se cerró", new)
            self.assertNotIn("_(date — what was closed", new)

    def test_done_keeps_crlf_and_blank_lines_between_items(self):
        text = self.doc(done=["1. 2026-10-25 — a", "", "2. 2026-10-24 — b"])
        code, out, new = self.run_done(text, newline="\r\n")
        self.assertEqual(code, 0, out)
        want = self.doc(done=["1. 2026-10-26 — new one", "", "2. 2026-10-25 — a", "", "3. 2026-10-24 — b"])
        self.assertEqual(new, want.replace("\n", "\r\n"))

    def test_done_defaults_to_today_and_to_the_logs_file(self):
        before = (self.p.work / LOG).read_text()
        code, out = self.p.script("handoff.py", "done", "from the default file")
        self.assertEqual(code, 0, out)
        today = datetime.date.today().isoformat()
        self.assertEqual((self.p.work / LOG).read_text(),
                         before.replace("1. nothing yet", f"1. {today} — from the default file\n2. nothing yet"))

    def test_done_does_not_repeat_a_date_given_in_the_text(self):
        before = (self.p.work / LOG).read_text()
        code, out = self.p.script("handoff.py", "done", "2026-01-02 — **X1 hecha**: y", "--date", "2026-01-03")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.p.work / LOG).read_text(),
                         before.replace("1. nothing yet", "1. 2026-01-03 — **X1 hecha**: y\n2. nothing yet"))

    def test_done_bad_usage_is_exit_2(self):
        path = self.log(self.doc())
        missing = str(self.tmp / "missing.md")
        for args, message in ((("done", "text", str(path), "--date", "tomorrow"), "--date must be YYYY-MM-DD"),
                              (("done", "   ", str(path)), "TEXT is empty"),
                              (("done", "text", missing), "cannot read")):
            code, out = self.p.script("handoff.py", *args)
            self.assertEqual(code, 2, args)
            self.assertIn(message, out)
        self.assertEqual(self.p.script("handoff.py", "done")[0], 2)
        self.assertEqual(path.read_bytes().decode("utf-8"), self.doc())


class HandoffOwnRow(Base):
    def commit_log(self, **kw):
        self.p.write(LOG, log_text(**kw))
        self.p.commit("edit the log", env=dict(DAY, GW_SHARED_LOG="1"))  # the pre-commit would refuse a foreign row
        return self.p.sha()

    def test_own_row_and_free_rows_accepted(self):
        self.p.branch("feat-a")
        sha = self.commit_log(a="A moved on", updated="2026-10-22")
        self.assertEqual(self.p.script("handoff.py", "own-row", sha, "feat-a")[0], 0)

    def test_other_branch_row_refused(self):
        self.p.branch("feat-a")
        sha = self.commit_log(b="A rewrote B")
        code, out = self.p.script("handoff.py", "own-row", sha, "feat-a")
        self.assertEqual(code, 1, out)
        self.assertIn("Task in progress · feat-b", out)
        self.assertIn("BITACORA_COMPARTIDA=1 git push", out)

    def test_shared_row_refused_and_allowed_with_env_or_flag(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("`feat-a`, `feat-b`", "`feat-a`, `feat-b`, `feat-c`"))
        self.p.commit("edit a shared row", env=dict(DAY, GW_SHARED_LOG="1"))
        sha = self.p.sha()
        code, out = self.p.script("handoff.py", "own-row", sha, "feat-a")
        self.assertEqual(code, 1, out)
        self.assertIn("Branches", out)
        for env in ({"BITACORA_COMPARTIDA": "1"}, {"GW_SHARED_LOG": "1"}):
            self.assertEqual(self.p.script("handoff.py", "own-row", sha, "feat-a", env=env)[0], 0, env)
        self.assertEqual(self.p.script("handoff.py", "own-row", sha, "feat-a", "--shared")[0], 0)

    def test_free_rows_come_from_handoff_free_rows(self):  # E30 (A2)
        set_config(self.p, handoff={"freeRows": ["Branches"]})
        self.p.branch("feat-a")
        sha = self.commit_log(updated="2026-10-22")  # "Updated" is no longer a free row here
        code, out = self.p.script("handoff.py", "own-row", sha, "feat-a")
        self.assertEqual(code, 1, out)
        self.assertIn('the commit changes the row "Updated"', out)
        self.p.write(LOG, log_text(updated="2026-10-22").replace("`feat-a`, `feat-b`", "`feat-a`, `feat-b`, `feat-c`"))
        self.p.commit("edit a shared row", env=dict(DAY, GW_SHARED_LOG="1"))
        self.assertEqual(self.p.script("handoff.py", "own-row", self.p.sha(), "feat-a")[0], 0)  # "Branches" is free now

    def stage_log(self, **kw):
        self.p.write(LOG, log_text(**kw))
        self.p.git("add", LOG)

    def staged(self):
        return self.p.script("handoff.py", "own-row", "--staged")

    def test_staged_own_row_and_free_rows_accepted(self):
        self.p.branch("feat-a")
        self.stage_log(a="A moved on", updated="2026-10-22")
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_other_branch_row_refused_naming_the_fix(self):
        self.p.branch("feat-a")
        self.stage_log(b="A rewrote B")
        code, out = self.staged()
        self.assertEqual(code, 1, out)
        self.assertIn("Task in progress · feat-b", out)
        self.assertIn("not feat-a's", out)
        self.assertIn(f"git restore --staged {LOG}", out)
        self.assertIn("GW_SHARED_LOG=1 git commit", out)
        self.assertIn("GW_SHARED_LOG=1 git push", out)

    def test_staged_shared_row_refused_and_allowed_with_env_or_flag(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("`feat-a`, `feat-b`", "`feat-a`, `feat-b`, `feat-c`"))
        self.p.git("add", LOG)
        code, out = self.staged()
        self.assertEqual(code, 1, out)
        self.assertIn("Branches", out)
        self.assertEqual(self.p.script("handoff.py", "own-row", "--staged", env={"GW_SHARED_LOG": "1"})[0], 0)
        self.assertEqual(self.p.script("handoff.py", "own-row", "--staged", "--shared")[0], 0)

    def test_staged_passes_when_the_log_is_not_staged(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text(b="unstaged edit of B"))  # in the work tree only
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_judges_the_index_not_the_work_tree(self):
        self.p.branch("feat-a")
        self.stage_log(a="A moved on")
        self.p.write(LOG, log_text(b="unstaged edit of B"))
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_detached_head_warns_and_passes(self):
        self.p.git("checkout", "-q", "--detach")
        self.stage_log(b="A rewrote B")
        code, out = self.staged()
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", out)
        self.assertIn("detached HEAD", out)

    def test_staged_branch_without_a_row_changes_nothing_foreign(self):
        self.p.branch("feat-new")  # no row for it in the log
        self.stage_log(updated="2026-10-22")
        self.assertEqual(self.staged(), (0, ""))
        self.stage_log(b="touched B")
        self.assertEqual(self.staged()[0], 1)

    def test_staged_malformed_row_is_left_to_check_and_does_not_crash(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("| **Task in progress · `feat-a`** |", "| **Task in progress · feat-a** |"))
        self.p.git("add", LOG)
        code, out = self.staged()
        self.assertNotIn("Traceback", out)
        self.assertEqual(code, 0, out)  # not a foreign row; `check` (commit-msg) reports the malformed one

    def test_staged_skipped_while_closing_a_merge(self):
        self.p.branch("feat-a")
        self.stage_log(b="came from the other side")
        merge_head = self.p.git("rev-parse", "--git-path", "MERGE_HEAD").stdout.strip()
        (self.p.work / merge_head).write_text(self.p.sha() + "\n")
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_without_logrows_is_a_no_op(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": False})
        self.p.branch("feat-a")
        self.stage_log(b="A rewrote B")
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_skipped_after_a_squash_merge(self):
        self.p.branch("feat-a")
        self.stage_log(b="came from the squashed branch")
        squash = self.p.git("rev-parse", "--git-path", "SQUASH_MSG").stdout.strip()
        (self.p.work / squash).write_text("Squashed commit\n")
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_new_log_passes_and_deleted_log_is_not_a_crash(self):
        self.p.branch("feat-a")
        self.p.git("rm", "-q", LOG)
        self.p.git("commit", "-q", "--no-verify", "-m", "drop the log", env=DAY)
        self.stage_log(b="a new log with B's row")  # absent at HEAD: created, every row is new
        self.assertEqual(self.staged(), (0, ""))

    def test_staged_fails_closed_when_git_cannot_read_the_index(self):
        self.p.branch("feat-a")
        self.stage_log(b="A rewrote B")
        index = self.p.git("rev-parse", "--git-path", "index").stdout.strip()
        (self.p.work / index).write_bytes(b"corrupt")
        code, out = self.staged()
        self.assertEqual(code, 1, out)
        self.assertIn("cannot read the staged changes", out)
        self.assertIn("git status", out)

    def test_staged_with_a_broken_config_warns_and_passes(self):
        self.p.branch("feat-a")
        self.p.write(".claude/gw.json", "{ not json")
        code, out = self.staged()
        self.assertEqual(code, 0, out)
        self.assertIn("skipping the own-row check", out)

    def test_own_row_usage(self):
        for args in (("own-row",), ("own-row", "HEAD"), ("own-row", "--staged", "HEAD", "feat-a")):
            code, out = self.p.script("handoff.py", *args)
            self.assertEqual(code, 2, f"{args}: {out}")
            self.assertIn("own-row takes COMMIT BRANCH, or --staged alone", out)


class HandoffTasks(Base):
    PLAN = "docs/plan.md"

    def plan(self, text, message="plan"):
        self.p.write(self.PLAN, text)
        self.p.commit(message, env=DAY)
        return self.p.sha()

    def test_in_progress_task_whose_entry_did_not_change_warns_but_passes(self):
        self.p.branch("feat-a")
        base = self.plan("- [ ] **INS-7** 🚧 half done, missing the form\n- [ ] **INS-8** later\n")
        self.p.write("src/x.py", "x = 1\n")
        self.p.commit("Work on INS-7 and INS-8", env=DAY)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "in-progress", base, self.p.sha())
        self.assertEqual(code, 0, out)
        self.assertIn("warning", out)
        self.assertIn("INS-7", out)
        self.assertNotIn("INS-8", out)  # not marked 🚧
        self.plan("- [ ] **INS-7** 🚧 half done, the form is missing now\n- [ ] **INS-8** later\n", "update INS-7")
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "in-progress", base, self.p.sha())
        self.assertEqual(code, 0, out)
        self.assertNotIn("warning", out)

    def test_closed_task_must_be_in_done(self):
        self.p.branch("feat-a")
        base = self.plan("- [ ] **INS-3** the thing\n- [ ] **TASK-1** other\n")
        self.plan("- [x] **INS-3** the thing\n- [ ] **TASK-1** other\n", "close INS-3")
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
        self.assertEqual(code, 1, out)
        self.assertIn("INS-3", out)
        self.assertIn(f"handoff: fix: edit {LOG} and make a new commit with the fix: git add {LOG} && git commit", out)
        self.assertNotIn("--amend", out)
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. ~~INS-3~~ done"))
        self.p.commit("log", env=DAY)
        self.assertEqual(self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())[0], 0)

    def test_staged_closure_must_be_in_done(self):
        self.p.branch("feat-a")
        self.plan("- [ ] **INS-3** the thing\n")
        self.p.write(self.PLAN, "- [x] **INS-3** the thing\n")
        self.p.git("add", self.PLAN)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", "--staged")
        self.assertEqual(code, 1, out)
        self.assertIn("INS-3 is closed in the plan", out)
        self.assertIn("handoff.py done 'INS-3: <what was done>'", out)
        self.assertIn(f"git add {LOG}", out)  # the commit does not exist yet: no --amend
        self.assertNotIn("--amend", out)
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. ~~INS-3~~ done"))
        self.p.git("add", LOG)
        self.assertEqual(self.p.script("handoff.py", "--plan", self.PLAN, "closed", "--staged")[0], 0)

    def test_staged_reads_the_index_not_the_work_tree(self):
        self.p.branch("feat-a")
        self.plan("- [ ] **INS-3** the thing\n- [ ] **INS-4** other\n")
        self.p.write(self.PLAN, "- [x] **INS-3** the thing\n- [ ] **INS-4** other\n")
        self.p.git("add", self.PLAN)
        self.p.write(self.PLAN, "- [x] **INS-3** the thing\n- [x] **INS-4** other\n")  # not staged
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. ~~INS-3~~ done"))  # not staged either
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", "--staged")
        self.assertEqual(code, 1, out)
        self.assertIn("INS-3", out)
        self.assertNotIn("INS-4", out)

    def test_staged_takes_no_range(self):
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", "--staged", "HEAD", "HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("--staged alone", out)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", "HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("takes BASE SHA", out)

    def test_closed_on_the_configured_protected_branch_needs_no_done_entry(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"protectedBranch": "trunk"})
        self.p.branch("feat-a")
        base = self.plan("- [ ] **INS-3** the thing\n")
        sha = self.plan("- [x] **INS-3** the thing\n", "close INS-3 (from trunk)")
        self.p.git("push", "-q", "--no-verify", "origin", "HEAD:trunk")
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, sha)
        self.assertEqual(code, 0, out)

    def test_struck_multiline_task_and_custom_id_regex(self):
        self.p.branch("feat-a")
        base = self.plan("- TASK-1 one\n- TASK-2 two\n")
        self.plan("- ~~TASK-1 one\n  continued~~\n- TASK-2 two\n", "close TASK-1")
        args = ("--plan", self.PLAN, "--id-regex", r"TASK-\d+", "closed", base, self.p.sha())
        code, out = self.p.script("handoff.py", *args)
        self.assertEqual(code, 1, out)
        self.assertIn("TASK-1", out)
        self.assertNotIn("TASK-2", out)

    def test_task_id_with_capturing_groups_does_not_crash_closed_and_still_checks(self):
        self.p.branch("feat-a")
        base = self.plan("- INS-1 one\n- FLU-2 two\n- INS-3 three\n- INS-1 to INS-3 range\n")
        self.plan("- ~~INS-1 to INS-3 range~~\n- INS-1 one\n- FLU-2 two\n", "close")
        args = ("--plan", self.PLAN, "--id-regex", r"(INS|FLU)-\d+", "closed", base, self.p.sha())
        code, out = self.p.script("handoff.py", *args)
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("INS-1 is closed in the plan", out)
        self.assertIn("INS-3 is closed in the plan", out)
        self.assertNotIn("FLU-2", out)
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. ~~INS-1 to INS-3~~ done"))
        self.p.commit("log", env=DAY)
        args = args[:-1] + (self.p.sha(),)
        self.assertEqual(self.p.script("handoff.py", *args)[0], 0)

    def test_task_id_from_the_config_with_groups(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"taskId": r"(INS|FLU)-\d+"})
        self.p.branch("feat-a")
        base = self.plan("- FLU-9 nine\n")
        self.plan("- ~~FLU-9 nine~~\n", "close FLU-9")
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
        self.assertEqual(code, 1, out)
        self.assertIn("FLU-9 is closed in the plan", out)
        self.assertIn("handoff.py done 'FLU-9: <what was done>'", out)

    def test_backreference_in_the_id_regex_is_a_usage_error(self):
        code, out = self.p.script("handoff.py", "--id-regex", r"(a)\1", "closed", "HEAD", "HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("back-reference", out)

    def test_only_struck_or_dated_lines_in_done_record_a_task(self):
        self.p.branch("feat-a")
        base = self.plan("- [ ] **INS-3** the thing\n")
        self.plan("- [x] **INS-3** the thing\n", "close INS-3")
        for text in ("1. INS-3 done, not struck", "- [x] **INS-3** ticked", "1. mentioned later: INS-3 pending"):
            self.p.write(LOG, log_text().replace("1. nothing yet", text))
            self.p.commit("log", env=DAY)
            code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
            self.assertEqual(code, 1, f"{text}: {out}")
            self.assertIn("INS-3 is closed in the plan", out)
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. 2026-10-21 — closed INS-3 with the fix"))
        self.p.commit("log", env=DAY)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
        self.assertEqual(code, 0, out)
        # the id on an indented continuation line of a dated entry counts; a new unstruck item after it does not
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. 2026-10-21 — the fix\n   that closes INS-3"))
        self.p.commit("log", env=DAY)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
        self.assertEqual(code, 0, out)
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. 2026-10-21 — the fix\n   - INS-3 pending"))
        self.p.commit("log", env=DAY)
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "closed", base, self.p.sha())
        self.assertEqual(code, 1, out)
        self.assertIn("INS-3 is closed in the plan", out)

    def test_check_fails_on_a_task_row_without_a_branch_even_with_good_rows(self):
        self.p.write(LOG, log_text().replace("| **Branches**", "| **Tarea en curso** | no branch here |\n| **Branches**"))
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 1, out)
        self.assertIn("task row without a branch", out)
        self.assertIn("Tarea en curso", out)
        self.p.write(LOG, log_text())
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)


class PlanRepo(Base):
    """A project with a plan, pushed to origin/main; no tests of its own."""
    PLAN = "docs/plan.md"
    START = "- [ ] **INS-1** first\n- [ ] **INS-2** second\n"

    def setUp(self):
        super().setUp()
        self.plan(self.START)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        self.base = self.p.sha()

    def plan(self, text, message="plan"):
        self.p.write(self.PLAN, text)
        self.p.commit(message, env=DAY)
        return self.p.sha()


class HandoffClash(PlanRepo):
    """WMF P2: two branches that open the same task id for different tasks."""

    def clash(self, *args):
        return self.p.script("handoff.py", "--plan", self.PLAN, "clash", *args)

    def two_branches(self, a="the form", b="the export"):
        self.p.branch("feat-b", self.base)
        b_sha = self.plan(self.START + f"- [ ] **INS-3** {b}\n", "B opens INS-3")
        self.p.branch("feat-a", self.base)
        a_sha = self.plan(self.START + f"- [ ] **INS-3** {a}\n", "A opens INS-3")
        return a_sha, b_sha

    def test_same_id_for_two_tasks_refused_with_a_free_id(self):
        a, b = self.two_branches()
        code, out = self.clash(a, b)
        self.assertEqual(code, 1, out)
        self.assertIn('INS-3 is a new task on this branch ("the form")', out)
        self.assertIn(f'on {b} ("the export")', out)
        self.assertIn("give yours a free id (INS-4)", out)
        self.assertIn("fix: renumber the task", out)

    def test_same_task_brought_over_passes_whatever_its_markup_state_or_detail(self):
        a, b = self.two_branches("The form: with a date", "~~**the form**~~ ✅ 2026-10-21 done")
        self.assertEqual(self.clash(a, b), (0, ""))

    def test_ids_the_merge_base_has_and_indented_mentions_are_not_clashes(self):
        self.p.branch("feat-b", self.base)
        b = self.plan("- [ ] **INS-1** first, renamed\n- [ ] **INS-2** second\n  - INS-3 later maybe\n")
        self.p.branch("feat-a", self.base)
        a = self.plan(self.START + "| INS-3 | a table task |\n")
        self.assertEqual(self.clash(a, b), (0, ""))

    def test_table_rows_and_struck_entries_are_entries(self):
        self.p.branch("feat-b", self.base)
        b = self.plan(self.START + "| INS-3 | the export |\n")
        self.p.branch("feat-a", self.base)
        a = self.plan(self.START + "- ~~**INS-3 · the form**~~ ✅ 2026-10-21\n")
        code, out = self.clash(a, b)
        self.assertEqual(code, 1, out)
        self.assertIn('("the form")', out)
        self.assertIn('("the export")', out)

    def test_warn_prints_and_passes_and_skips_missing_refs(self):
        a, b = self.two_branches()
        code, out = self.clash("--warn", a, "origin/gone", b)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: INS-3 is a new task", out)
        self.assertNotIn("fix:", out)
        code, out = self.clash(a, "origin/gone")
        self.assertEqual(code, 2, out)
        self.assertIn("origin/gone is not a commit in this clone; fetch it: git fetch origin", out)

    def test_no_common_history_fails_closed_unless_warn(self):
        a, _ = self.two_branches()
        self.p.git("checkout", "-q", "--orphan", "lonely")
        orphan = self.plan(self.START + "- [ ] **INS-3** the export\n", "orphan")
        code, out = self.clash(a, orphan)
        self.assertEqual(code, 2, out)
        self.assertIn("no common history here; fetch more of it: git fetch --deepen=200 origin", out)
        self.assertEqual(self.clash("--warn", a, orphan), (0, ""))

    def test_merge_that_kept_both_tasks_refused_until_one_is_renumbered(self):
        a, b = self.two_branches()
        self.p.git("merge", "-q", "--no-edit", "-s", "ours", b)  # keeps A's plan: one title, nothing to report
        self.assertEqual(self.clash("--merge", self.p.sha()), (0, ""))
        self.p.git("reset", "-q", "--hard", a)
        both = self.START + "- [ ] **INS-3** the form\n- [ ] **INS-3** the export\n"
        self.p.git("merge", "-q", "--no-commit", "-s", "ours", b)
        self.p.write(self.PLAN, both)
        self.p.git("add", self.PLAN)
        self.p.git("commit", "-q", "--no-verify", "--no-edit")
        merge = self.p.sha()
        code, out = self.clash("--merge", merge)
        self.assertEqual(code, 1, out)
        self.assertIn('keeps two different tasks with the id INS-3: "the form" on this branch and "the export" '
                      "on the merged one; give this branch's a free id (INS-4)", out)
        self.assertIn("in a new commit: git commit -a", out)
        fixed = self.plan(both.replace("INS-3** the form", "INS-4** the form"), "renumber")
        self.assertEqual(self.clash("--merge", merge, "--tip", fixed), (0, ""))
        self.assertEqual(self.clash("--merge", a), (0, ""))  # not a merge

    def test_merging_checks_the_index_of_a_merge_in_progress(self):
        a, b = self.two_branches()
        self.assertEqual(self.clash("--merging"), (0, ""))  # no merge in progress
        self.p.git("merge", "-q", "--no-commit", "-s", "ours", b)
        self.p.write(self.PLAN, self.START + "- [ ] **INS-3** the form\n- [ ] **INS-3** the export\n")
        self.p.write("other.md", "not staged\n")
        code, out = self.clash("--merging")
        self.assertEqual(code, 0, out)  # the work tree has both, the index does not yet
        self.p.git("add", self.PLAN)
        code, out = self.clash("--merging")
        self.assertEqual(code, 1, out)
        self.assertIn("give this branch's a free id (INS-4)", out)
        self.assertIn("then: git add -A && git commit", out)
        self.p.write(self.PLAN, self.START + "- [ ] **INS-4** the form\n- [ ] **INS-3** the export\n")
        self.p.git("add", self.PLAN)
        self.assertEqual(self.clash("--merging"), (0, ""))

    def test_bad_usage_is_exit_2(self):
        for args in ((), ("HEAD",), ("--merging", "HEAD"), ("--merge", "HEAD", "--warn"), ("--tip", "HEAD", "HEAD", "HEAD"),
                     ("--merging", "--merge", "HEAD")):
            code, out = self.clash(*args)
            self.assertEqual(code, 2, f"{args}: {out}")
            self.assertIn("clash takes REV OTHER", out)

    def test_usage_survives_an_unreadable_config(self):
        (self.p.work / ".claude" / "gw.json").unlink()
        (self.p.work / ".claude" / "gw.json").mkdir()  # reading it raises OSError (IsADirectoryError)
        code, out = self.clash("HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("handoff.py clash HEAD origin/main", out)
        self.assertNotIn("Traceback", out)

    def test_usage_example_names_the_protected_branch(self):  # E30 (A10)
        code, out = self.clash("HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("handoff.py clash HEAD origin/main", out)
        set_config(self.p, protectedBranch="release")
        code, out = self.clash("HEAD")
        self.assertEqual(code, 2, out)
        self.assertIn("handoff.py clash HEAD origin/release", out)

    def test_off_without_a_plan_or_without_logrows(self):
        a, b = self.two_branches()
        code, out = self.p.script("handoff.py", "clash", a, b)  # no plan in the config
        self.assertEqual((code, out), (0, ""))
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": False})
        self.plan(self.START)
        self.base = self.p.sha()
        a, b = self.two_branches()
        self.assertEqual(self.clash(a, b), (0, ""))


class HandoffNextId(PlanRepo):
    """D48 (WMF P2): the next free id before opening a task, looking past this branch."""

    def handoff(self, *args):
        code, out = self.p.script("handoff.py", *args)
        return code, out.strip()

    def next_id(self, *args):
        return self.handoff("--plan", self.PLAN, "next-id", *args)

    def test_one_past_the_highest_on_any_branch_remote_or_work_tree(self):
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))
        self.assertEqual(self.next_id("INS-"), (0, "INS-3"))
        self.assertEqual(self.next_id("INS-1"), (0, "INS-3"))  # a whole id gives its prefix's next one
        self.p.branch("feat-b", self.base)
        self.plan(self.START + "- [ ] **INS-5** the export\n")
        self.p.git("push", "-q", "--no-verify", "origin", "feat-b")
        self.p.git("checkout", "-q", "main")
        self.p.git("branch", "-q", "-D", "feat-b")  # only origin/feat-b has it now
        self.assertEqual(self.next_id("INS"), (0, "INS-6"))
        self.p.write(self.PLAN, self.START + "| INS-9 | saved, not committed |\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-10"))
        self.p.git("add", self.PLAN)
        self.p.git("checkout", "--", self.PLAN)
        self.assertEqual(self.next_id("INS"), (0, "INS-10"))  # the index too

    DOTTED = ("--id-regex", r"[A-Z]\d+\.\d+")

    def next_dotted(self, *args):
        return self.handoff("--plan", self.PLAN, *self.DOTTED, "next-id", *args)

    def commit_on(self, branch, message):
        self.p.git("checkout", "-q", branch)
        self.p.git("commit", "-q", "--no-verify", "--allow-empty", "-m", message)

    def test_dotted_ids_letter_alone_gives_the_next_minor(self):  # E143
        self.p.write(self.PLAN, "- [x] **R9.1** one\n- [x] **R9.2** two\n")
        self.assertEqual(self.next_dotted("R"), (0, "R9.3"))
        self.assertEqual(self.next_dotted("R9."), (0, "R9.3"))
        self.p.write(self.PLAN, "- [x] **R9.2** two\n- [ ] **R10.1** three\n")
        self.assertEqual(self.next_dotted("R"), (0, "R10.2"))  # the highest major, then its minor

    def test_dotted_unknown_letter_starts_at_one_and_none_suggests_r1_dot(self):  # E143
        self.p.write(self.PLAN, "- [x] **R9.1** one\n")
        self.assertEqual(self.next_dotted("S"), (0, "S1.1"))
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]\d+\.\d+", "next-id", "R")
        self.assertEqual(code, 2, out)
        self.assertNotIn("R1.", out.replace("R1.1", ""))
        self.assertIn("pattern", out)

    def test_dotted_error_suggests_the_letter_alone(self):  # E143
        self.p.write(self.PLAN, "- [x] **D9.1** one\n")
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]\d+\.\d+", "next-id", "ZZ")
        self.assertEqual(code, 2, out)
        self.assertIn("for example: handoff.py next-id D", out)
        self.assertNotIn("D9.", out)

    def test_id_only_in_a_commit_on_main_counts(self):  # E143: the plan row was archived, the commit stays
        self.p.git("checkout", "-q", "-b", "feat-x")
        self.commit_on("main", "feat(INS-7): export\n\nRefs: INS-7, INS-8\nSiguiente: x")
        self.p.git("checkout", "-q", "feat-x")  # the work tree has neither the row nor the commit
        self.assertEqual(self.next_id("INS"), (0, "INS-9"))

    def test_dotted_id_only_in_a_commit_counts(self):  # E143
        self.p.git("checkout", "-q", "-b", "feat-x")
        self.commit_on("main", "fix(R9.2): x\n\nRefs: R9.2\nSiguiente: y")
        self.p.git("checkout", "-q", "feat-x")
        self.assertEqual(self.next_dotted("R"), (0, "R9.3"))

    def test_id_only_in_a_commit_on_another_remote_branch_counts(self):  # E143
        self.p.git("checkout", "-q", "-b", "feat-b")
        self.commit_on("feat-b", "feat(INS-6): y\n\nRefs: INS-6\nSiguiente: z")
        self.p.git("push", "-q", "--no-verify", "origin", "feat-b")
        self.p.git("checkout", "-q", "main")
        self.p.git("branch", "-q", "-D", "feat-b")
        self.assertEqual(self.next_id("INS"), (0, "INS-7"))

    def test_a_scope_that_only_starts_like_an_id_is_not_that_id(self):  # E147
        self.commit_on("main", "perf(INS5): x\n\nRefs: INS-4")
        self.commit_on("main", "fix(INSX): y")
        self.assertEqual(self.next_id("INS"), (0, "INS-5"))  # `INS5`/`INSX` are no ids of the pattern INS-\d+

    def test_a_scope_with_several_ids_and_a_wip_prefix_counts(self):  # E147
        self.commit_on("main", "WIP: feat(INS-7, INS-9): x")
        self.assertEqual(self.next_id("INS"), (0, "INS-10"))

    def test_plain_next_after_an_old_dotted_id_when_the_pattern_allows_both(self):  # E147
        self.p.write(self.PLAN, "- [x] **R3.1** old\n- [x] **R12** new\n")
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"R\d+(\.\d+)?", "next-id", "R")
        self.assertEqual((code, out), (0, "R13"))

    def test_text_in_a_commit_body_is_not_a_used_id(self):  # E143: only the scope and Refs: count
        self.commit_on("main", "chore: x\n\nlike INS-30 said\n\nRefs: INS-4")
        self.assertEqual(self.next_id("INS"), (0, "INS-5"))

    def test_shallow_clone_and_no_remote_do_not_fail(self):  # E143
        self.p.git("remote", "remove", "origin")
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))
        shallow = self.tmp / "shallow"
        self.p.git("clone", "-q", "--depth", "1", "file://" + str(self.p.work), str(shallow))
        self.assertTrue((shallow / ".git" / "shallow").exists())
        code, out = self.p.script("handoff.py", "--root", str(shallow), "--plan", self.PLAN, "next-id", "INS")
        self.assertEqual(code, 0, out)

    def test_a_repo_without_commits_gives_the_first_id(self):  # E143
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {})
        self.p.write(self.PLAN, "# Plan\n")
        self.assertEqual(self.next_dotted("R"), (0, "R1.1"))

    def test_id_in_a_later_table_cell_counts(self):  # B52
        self.p.write(self.PLAN, self.START + "| Phase | **INS-7** | the export |\n| 2 | Depends | see INS-9 later |\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-8"))  # INS-7 is seen; INS-9 sits mid-text in a cell, not at its start

    def test_a_hyphen_inside_a_later_cell_opens_no_id(self):  # D179
        self.p.write(self.PLAN, self.START + "| 2 | see INS-3-INS-31 and more |\n| Next | patch INS-4-INS-56 x |\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))

    def test_clash_reads_only_the_first_cell(self):  # D179: a later cell's id is no entry for clash
        self.p.branch("feat-b", self.base)
        b = self.plan(self.START + "| - | the export | INS-3 |\n")
        self.p.branch("feat-a", self.base)
        a = self.plan(self.START + "- [ ] **INS-3** the form\n")
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "clash", a, b)
        self.assertEqual((code, out.strip()), (0, ""))

    def test_ids_used_in_the_pending_file_are_skipped(self):  # D157
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, plan=[self.PLAN], pendingFile="docs/pending.md")))
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))
        self.p.write("docs/pending.md", "# Pending\n\n- see INS-7 later\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-8"))
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, plan=[self.PLAN], pendingFile="docs/none.md")))
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))  # a missing pending file is not an error

    def test_an_id_glued_to_a_word_in_the_pending_file_is_not_that_id(self):  # D157: \b before the id
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, plan=[self.PLAN], pendingFile="docs/pending.md")))
        self.p.write("docs/pending.md", "# Pending\n\n- abcINS-9 and xINS-8 are not ids; INS-7 is\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-8"))

    def test_a_pending_id_starting_with_a_non_word_char_is_seen(self):  # review of 0.9: \b needed a word char before it
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, pendingFile="docs/pending.md")))
        self.p.write(self.PLAN, "- [ ] **#3** one\n")
        self.p.write("docs/pending.md", "# Pending\n\n- see #7 later\n")
        self.assertEqual(self.handoff("--plan", self.PLAN, "--id-regex", r"#\d+", "next-id", "#"), (0, "#8"))

    def test_a_prefix_is_whole_and_ids_without_a_dash_keep_none(self):
        self.p.write(self.PLAN, self.START + "- [ ] **INSX-40** other prefix\n")
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))
        self.assertEqual(self.next_id("INSX"), (0, "INSX-41"))
        self.assertEqual(self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]\d+", "next-id", "Q"),
                         (2, "handoff: Q1 does not match the task id pattern ([A-H]\\d+); no id in the plan matches that "
                             "pattern. If the plan's ids follow another pattern, pass --id-regex REGEX (or set `taskId` "
                             "in .claude/gw.json)"))
        self.p.write(self.PLAN, "- [ ] **D7** one\n| D12 | two |\n- [ ] **DE3** other\n")
        self.assertEqual(self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]{1,2}\d+", "next-id", "D"),
                         (0, "D13"))
        self.assertEqual(self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]{1,2}\d+", "next-id", "F"),
                         (0, "F1"))

    def test_unknown_prefix_lists_the_valid_ones_and_points_to_id_regex(self):
        self.p.write(self.PLAN, "- [ ] **D7** one\n| E2 | two |\n")
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]\d+", "next-id", "Q")
        self.assertEqual(code, 2, out)
        self.assertIn("the prefixes this plan accepts: D, E; for example: handoff.py next-id D", out)
        self.assertIn("--id-regex REGEX (or set `taskId` in .claude/gw.json)", out)
        self.p.write(self.PLAN, "- [ ] **T-1.x** other pattern\n")  # ids of another pattern: none match
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"[A-H]\d+", "next-id", "Q")
        self.assertEqual(code, 2, out)
        self.assertIn("no id in the plan matches that pattern", out)
        self.assertIn("--id-regex REGEX", out)
        self.assertEqual(self.handoff("--plan", self.PLAN, "next-id", "F", "--id-regex", r"F\d+(?:\.x)?"), (0, "F1"))

    def test_plan_root_and_id_regex_work_after_the_subcommand_too(self):
        self.p.write(self.PLAN, "- [ ] **D7** one\n")
        rx = r"[A-H]\d+"
        self.assertEqual(self.handoff("--id-regex", rx, "next-id", "D", "--plan", self.PLAN), (0, "D8"))
        self.assertEqual(self.handoff("next-id", "D", "--plan", self.PLAN, "--id-regex", rx), (0, "D8"))
        self.assertEqual(self.handoff("next-id", "D", "--root", str(self.p.work), "--plan", self.PLAN, "--id-regex", rx),
                         (0, "D8"))
        # both given: the subcommand's value wins
        self.p.write("docs/other.md", "- [ ] **D20** other\n")
        self.assertEqual(self.handoff("--plan", "docs/other.md", "next-id", "D", "--plan", self.PLAN,
                                      "--id-regex", rx), (0, "D8"))

    def test_clash_suggests_a_free_id_without_a_dash(self):
        self.p.branch("feat-b", self.base)
        b = self.plan("- [ ] **D1** first\n- [ ] **D2** the export\n")
        self.p.branch("feat-a", self.base)
        a = self.plan("- [ ] **D1** first\n- [ ] **D2** the form\n")
        code, out = self.handoff("--plan", self.PLAN, "--id-regex", r"D\d+", "clash", a, b)
        self.assertEqual(code, 1, out)
        self.assertIn("give yours a free id (D3)", out)

    def test_works_without_logrows_and_fails_closed_without_a_plan_or_a_fetch(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": False})
        self.plan(self.START)
        self.assertEqual(self.next_id("INS"), (0, "INS-3"))
        self.assertEqual(self.handoff("next-id", "INS"),
                         (2, "handoff: no plan to read task ids from and no task file in the task record path; set `plan` in "
                             ".claude/gw.json, pass --plan PATH, or create docs/tasks/<id>.md "
                             f"(python3 {self.p.work / '.claude' / 'gw' / 'scripts' / 'task.py'} new <id>)"))
        self.p.write("docs/tasks/INS-7.md", "# INS-7\n")  # E173: no `plan`: the id comes from the task file
        self.assertEqual(self.handoff("next-id", "INS"), (0, "INS-8"))
        self.p.git("remote", "set-url", "origin", str(self.tmp / "gone.git"))
        code, out = self.next_id("INS", "--fetch")
        self.assertEqual(code, 1, out)
        self.assertIn("handoff: git fetch failed, so the remote branches may be stale", out)
        self.assertNotIn("INS-3", out)


class HandoffCloseRow(Base):
    def test_close_row_writes_merged_text_only_in_that_row(self):
        code, out = self.p.script("handoff.py", "close-row", "feat-a")
        self.assertEqual(code, 0, out)
        text = (self.p.work / LOG).read_text()
        self.assertIn("| **Task in progress · `feat-a`** | Merged, branch finished: nothing is pending on it. |", text)
        self.assertIn("| **Task in progress · `feat-b`** | doing B |", text)
        self.assertIn("  | **Task in progress · `feat-a`** | Merged, branch finished: nothing is pending on it. |\n"
                      "  50/600 characters", out)  # E61: the row as written and n/limit
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)

    def test_closed_text_comes_from_handoff_closed_text(self):  # E30 (A3)
        set_config(self.p, handoff={"closedText": {"en": "Shipped and done."}})
        code, out = self.p.script("handoff.py", "close-row", "feat-a")
        self.assertEqual(code, 0, out)
        text = (self.p.work / LOG).read_text()
        self.assertIn("| **Task in progress · `feat-a`** | Shipped and done. |", text)
        self.assertNotIn("Merged, branch finished", text)

    def test_a_row_closed_with_the_default_text_is_not_lost_once_the_text_is_overridden(self):  # E30
        closed = "| **Task in progress · `feat-b`** | Merged, branch finished: nothing is pending on it. |\n"
        self.p.write(LOG, log_text().replace("| **Task in progress · `feat-b`** | doing B |\n", closed))
        self.p.commit("closed b", env={"GW_SHARED_LOG": "1"})
        set_config(self.p, handoff={"closedText": {"en": "Shipped and done."}})
        self.p.write(LOG, log_text().replace("| **Task in progress · `feat-b`** | doing B |\n", ""))
        code, out = self.p.script("handoff.py", "check")
        self.assertEqual(code, 0, out)

    def test_close_row_takes_branch_option_or_current_branch_like_set_row(self):  # D71
        self.assertEqual(self.p.script("handoff.py", "close-row", "--branch", "feat-b", "--text", "x1")[0], 0)
        self.assertIn("| **Task in progress · `feat-b`** | x1 |", (self.p.work / LOG).read_text())
        self.p.branch("feat-a")
        self.assertEqual(self.p.script("handoff.py", "close-row", "--text", "x2")[0], 0)  # current branch
        self.assertIn("| **Task in progress · `feat-a`** | x2 |", (self.p.work / LOG).read_text())
        code, out = self.p.script("handoff.py", "close-row", "feat-a", "--branch", "feat-b")
        self.assertEqual(code, 2, out)
        self.assertIn("two different branches", out)
        self.p.git("checkout", "-q", "--detach")
        code, out = self.p.script("handoff.py", "close-row")
        self.assertEqual(code, 2, out)
        self.assertIn("detached HEAD", out)
        self.assertIn("close-row --branch <branch>", out)

    def test_close_row_with_text_and_unknown_branch(self):
        self.assertEqual(self.p.script("handoff.py", "close-row", "feat-b", "--text", "done, merged")[0], 0)
        self.assertIn("| **Task in progress · `feat-b`** | done, merged |", (self.p.work / LOG).read_text())
        code, out = self.p.script("handoff.py", "close-row", "nope")
        self.assertEqual(code, 1, out)
        self.assertIn("found 0 rows for nope", out)


class OldestPython(unittest.TestCase):
    """The scripts run on Python 3.8+, and the local check may run on a newer one: no argument that 3.8 lacks."""

    def test_no_newline_argument_to_path_read_or_write_text(self):
        import ast
        found = []
        for d in ("scripts", "skills", "templates"):
            for path in sorted((ROOT / d).rglob("*.py")):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                            and node.func.attr in ("read_text", "write_text")
                            and any(k.arg == "newline" for k in node.keywords)):
                        found.append(f"{path.relative_to(ROOT)}:{node.lineno}")
        self.assertEqual(found, [], "Path.read_text(newline=) is 3.13+ and write_text(newline=) 3.10+; use open()")


class HandoffSetRow(Base):
    def row(self, branch="feat-a"):
        return next(l for l in (self.p.work / LOG).read_text().splitlines() if f"`{branch}`**" in l)

    def test_set_row_rewrites_only_the_current_branchs_row(self):
        self.p.branch("feat-a")
        code, out = self.p.script("handoff.py", "set-row", "now doing A2")
        self.assertEqual(code, 0, out)
        self.assertIn("(12 characters)", out)
        self.assertEqual(self.row(), "| **Task in progress · `feat-a`** | now doing A2 |")
        self.assertIn("  | **Task in progress · `feat-a`** | now doing A2 |\n  12/600 characters", out)  # E61
        self.assertEqual(self.row("feat-b"), "| **Task in progress · `feat-b`** | doing B |")
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)
        self.assertEqual(self.p.script("handoff.py", "set-row", "again", "--branch", "feat-b")[0], 0)
        self.assertEqual(self.row("feat-b"), "| **Task in progress · `feat-b`** | again |")

    def test_set_row_create_adds_the_missing_row_under_the_last_one(self):  # E113
        self.p.branch("feat-c")
        code, out = self.p.script("handoff.py", "set-row", "new")
        self.assertEqual(code, 1)
        self.assertIn("set-row --create", out)
        self.assertNotIn("feat-c", (self.p.work / LOG).read_text())
        code, out = self.p.script("handoff.py", "set-row", "--create", "new")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.row("feat-c"), "| **Task in progress · `feat-c`** | new |")
        lines = (self.p.work / LOG).read_text().splitlines()
        self.assertEqual(lines[lines.index(self.row("feat-b")) + 1], self.row("feat-c"))
        self.assertEqual(self.p.script("handoff.py", "check")[0], 0)

    def test_set_row_create_without_branch_rows_stays_in_the_state_section(self):  # E121
        self.p.branch("feat-c")
        text = ("# Log\n\n## Estado actual\n\nSin tabla aún.\n\n## Otra sección\n\n| a | b |\n|---|---|\n| x | y |\n")
        self.p.write(LOG, text)
        code, out = self.p.script("handoff.py", "set-row", "--create", "new")
        self.assertEqual(code, 0, out)
        got = (self.p.work / LOG).read_text()
        state, other = got.split("## Otra sección")
        self.assertIn("| **Tarea en curso · `feat-c`** | new |", state, "the row is in the state section")
        self.assertIn("| Campo | Valor |", state)
        self.assertNotIn("feat-c", other, "not in another section's table")
        self.assertIn("| x | y |", other)

    def test_set_row_and_close_row_set_todays_date_in_the_updated_row(self):  # D154
        today = datetime.date.today().isoformat()
        self.p.branch("feat-a")
        self.assertEqual(self.p.script("handoff.py", "set-row", "now")[0], 0)
        self.assertIn(f"| **Updated** | {today} |", (self.p.work / LOG).read_text())
        self.p.write(LOG, log_text())  # back to the stale 2026-10-21
        self.assertEqual(self.p.script("handoff.py", "close-row")[0], 0)
        self.assertIn(f"| **Updated** | {today} |", (self.p.work / LOG).read_text())
        self.assertNotIn("2026-10-21", (self.p.work / LOG).read_text())

    def test_set_row_updates_the_spanish_actualizado_row(self):  # D154
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("| **Updated** | 2026-10-21 |", "| **Actualizado** | `2026-10-21` extra |"))
        self.assertEqual(self.p.script("handoff.py", "set-row", "now")[0], 0)
        text = (self.p.work / LOG).read_text()
        self.assertIn(f"| **Actualizado** | `{datetime.date.today().isoformat()}` extra |", text)
        self.assertNotIn("2026-10-21", text)

    def test_today_is_local_time_like_the_hooks_date_f(self):  # D154: the commit-msg compares with `date +%F`
        import importlib.util
        import time
        spec = importlib.util.spec_from_file_location("handoff_today", ROOT / "scripts" / "handoff.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["handoff_today"] = mod
        spec.loader.exec_module(mod)
        old = os.environ.get("TZ")
        try:
            for tz in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):  # UTC+14 and UTC-11: never the same day for long
                os.environ["TZ"] = tz
                time.tzset()
                want = subprocess.run(["date", "+%F"], capture_output=True, text=True, env=dict(os.environ)).stdout.strip()
                self.assertEqual(mod.today(), want, tz)
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()

    def test_set_row_without_an_updated_row_adds_none(self):  # D154
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("| **Updated** | 2026-10-21 |\n", ""))
        self.assertEqual(self.p.script("handoff.py", "set-row", "now")[0], 0)
        self.assertNotIn("Updated", (self.p.work / LOG).read_text())

    def test_set_row_keeps_the_rest_of_the_file_byte_for_byte_and_crlf(self):
        self.p.branch("feat-a")
        path = self.p.work / LOG
        path.write_bytes(log_text().replace("\n", "\r\n").encode())
        self.assertEqual(self.p.script("handoff.py", "set-row", "A | with a pipe")[0], 0)
        import datetime
        want = log_text(updated=datetime.date.today().isoformat()).replace("| doing A |", "| A \\| with a pipe |").replace("\n", "\r\n")
        self.assertEqual(path.read_bytes().decode(), want)

    def test_set_row_limit_is_600_and_writes_nothing_over_it(self):
        self.p.branch("feat-a")
        before = (self.p.work / LOG).read_bytes()
        code, out = self.p.script("handoff.py", "set-row", "x" * 601)
        self.assertEqual(code, 1, out)
        self.assertIn("601 characters (limit 600)", out)
        self.assertEqual((self.p.work / LOG).read_bytes(), before)
        self.assertEqual(self.p.script("handoff.py", "set-row", "x" * 600)[0], 0)

    def test_set_row_without_a_row_for_the_branch_fails_and_writes_nothing(self):
        self.p.branch("feat-new")
        before = (self.p.work / LOG).read_bytes()
        code, out = self.p.script("handoff.py", "set-row", "text")
        self.assertEqual(code, 1, out)
        self.assertIn("found 0 rows for feat-new", out)
        self.assertEqual((self.p.work / LOG).read_bytes(), before)

    def test_set_row_two_rows_for_the_branch_fails(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text() + "\n| **Task in progress · `feat-a`** | again |\n")
        code, out = self.p.script("handoff.py", "set-row", "text")
        self.assertEqual(code, 1, out)
        self.assertIn("found 2 rows for feat-a", out)

    def test_set_row_detached_head_needs_a_branch_name(self):
        self.p.git("checkout", "-q", "--detach")
        code, out = self.p.script("handoff.py", "set-row", "text")
        self.assertEqual(code, 2, out)
        self.assertIn("detached HEAD", out)
        self.assertIn("--branch", out)
        self.assertEqual(self.p.script("handoff.py", "set-row", "text", "--branch", "feat-b")[0], 0)

    def test_set_row_bad_text_is_exit_2(self):
        self.p.branch("feat-a")
        for text in ("", "   ", "two\nlines"):
            code, out = self.p.script("handoff.py", "set-row", text)
            self.assertEqual(code, 2, repr(text))
            self.assertIn("one non-empty line", out)

    def test_set_row_without_logrows_writes_nothing(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": False})
        self.p.branch("feat-a")
        before = (self.p.work / LOG).read_bytes()
        code, out = self.p.script("handoff.py", "set-row", "text")
        self.assertEqual(code, 1, out)
        self.assertIn("logRows is off", out)
        self.assertIn('set "logRows": true in .claude/gw.json', out)
        self.assertEqual((self.p.work / LOG).read_bytes(), before)

    def _off_project(self, config):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, config)
        self.p.branch("feat-a")

    def test_close_row_without_logrows_writes_nothing(self):
        # logRows false, absent: warns, exit 1, log untouched (same as set-row)
        for absent in (False, True):
            self._off_project({"logRows": False})
            if absent:  # the key missing altogether: the same as off
                cfg = self.p.work / ".claude" / "gw.json"
                data = json.loads(cfg.read_text(encoding="utf-8"))
                del data["logRows"]
                cfg.write_text(json.dumps(data), encoding="utf-8")
            before = (self.p.work / LOG).read_bytes()
            code, out = self.p.script("handoff.py", "close-row", "feat-b")
            self.assertEqual(code, 1, out)
            self.assertIn("logRows is off", out)
            self.assertIn('set "logRows": true in .claude/gw.json, then rerun close-row', out)
            self.assertEqual((self.p.work / LOG).read_bytes(), before)

    def test_close_row_with_logrows_on_still_works(self):
        self.p.branch("feat-a")
        code, out = self.p.script("handoff.py", "close-row", "feat-b")
        self.assertEqual(code, 0, out)
        self.assertNotIn("logRows is off", out)

    def test_close_row_with_a_broken_config_is_exit_2(self):
        self.p.branch("feat-a")
        (self.p.work / ".claude" / "gw.json").write_text("{not json", encoding="utf-8")
        code, out = self.p.script("handoff.py", "close-row", "feat-b")
        self.assertEqual(code, 2, out)
        self.assertNotIn("logRows is off", out)


class PrepushBranches(Base):
    def run_hook(self, sha, remote_sha=ZERO, ref="feat-a", env=None):
        stdin = f"refs/heads/{ref} {sha} refs/heads/{ref} {remote_sha}\n"
        changed, pushed = self.tmp / "changed", self.tmp / "pushed"
        changed.write_text("")
        pushed.write_text("")
        code, out = self.p.script("prepush-branches.sh", str(changed), str(pushed), stdin=stdin, env=env)
        return code, out, changed.read_text().split(), pushed.read_text().split()

    def edit(self, **kw):
        self.p.write(LOG, log_text(**kw))
        self.p.commit("edit the log", env=dict(DAY, GW_SHARED_LOG="1"))
        return self.p.sha()

    def test_own_row_passes_and_lists_files_and_commits(self):
        self.p.branch("feat-a")
        sha = self.edit(a="A moved on")
        code, out, changed, pushed = self.run_hook(sha)
        self.assertEqual(code, 0, out)
        self.assertEqual(changed, [LOG])
        self.assertEqual(pushed, [sha])

    def test_d96_a_state_cell_over_the_hard_cap_blocks_the_push(self):
        self.p.branch("feat-a")
        self.p.write(LOG, log_text().replace("| green |", "| " + "x" * 1601 + " |"))
        self.p.commit("a long Tests cell", env=dict(DAY, GW_SHARED_LOG="1"))
        code, out, _, _ = self.run_hook(self.p.sha())
        self.assertEqual(code, 1, out)
        self.assertIn('a cell of the state table ("Tests") has 1601 characters, over the hard cap', out)
        self.assertIn("handoff: in commit", out)

    def test_other_row_refused_unless_shared(self):
        self.p.branch("feat-a")
        sha = self.edit(b="A rewrote B")
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 1, out)
        self.assertIn("Task in progress · feat-b", out)
        for var in ("BITACORA_COMPARTIDA", "GW_SHARED_LOG"):
            self.assertEqual(self.run_hook(sha, env={var: "1"})[0], 0, var)

    def test_row_over_the_limit_refused(self):
        self.p.branch("feat-a")
        sha = self.edit(a="x" * 700)
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 1, out)
        self.assertIn("700 characters", out)

    def test_bad_log_in_a_new_commit_hints_a_new_commit_not_amend(self):
        self.p.branch("feat-a")
        sha = self.edit(a="x" * 700)
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 1, out)
        self.assertIn(f"handoff: fix: edit {LOG} and make a new commit with the fix: git add {LOG} && git commit", out)
        self.assertNotIn("--amend", out)

    def test_following_the_hint_lets_the_push_through(self):
        # the bad log stays in an intermediate commit; the hint's new commit fixes the pushed state
        self.p.branch("feat-a")
        self.edit(a="x" * 700)
        sha = self.edit(a="A fixed it")
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 0, out)

    def test_a_good_intermediate_log_does_not_hide_a_bad_tip(self):
        self.p.branch("feat-a")
        self.edit(a="A moved on")
        sha = self.edit(a="x" * 700)
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 1, out)
        self.assertIn("700 characters", out)
        self.assertIn(f"in commit {sha[:7]}", out)

    def test_commit_from_another_local_branch_may_use_its_row(self):
        self.p.branch("feat-b")
        self.edit(b="B moved on")
        self.p.branch("feat-a", "main")
        self.p.git("merge", "-q", "--ff-only", "feat-b")
        sha = self.p.sha()
        self.assertEqual(self.run_hook(sha)[0], 0)

    def test_closed_id_check_reads_the_roadmap_as_the_pushed_tip_has_it(self):  # D178
        p = self.p
        shutil.copy2(ROOT / "scripts" / "roadmap.py", p.work / ".claude" / "gw" / "scripts" / "roadmap.py")
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        p.write(".claude/gw.json", json.dumps(dict(cfg, pendingFile="docs/pending.md", taskId="[A-H]\\d+",
                                                   roadmapFiles=[{"path": "docs/roadmap.md", "done": "done", "open": ["pending"]}])))
        p.branch("feat-a")
        p.write("docs/pending.md", "# Pending\n\n## Pending\n\n- [ ] P1: E84 again\n")
        p.write("docs/roadmap.md", "| id | task | status |\n|---|---|---|\n| E84 | a | pending |\n")
        p.write(LOG, log_text(a="A moved on") + "\n## Pending\n\nPending items live in docs/pending.md.\n")
        p.commit("open entry", env=dict(DAY, GW_SHARED_LOG="1"))
        sha = p.sha()
        p.write("docs/roadmap.md", "| id | task | status |\n|---|---|---|\n| E84 | a | done |\n")  # uncommitted
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 0, out)
        self.assertNotIn("cites E84", out)

    def test_pending_file_is_read_as_the_pushed_tip_has_it(self):
        # B38: the pre-push checked the log of the pushed commit but the pending file of the working copy.
        p = self.p
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        p.write(".claude/gw.json", json.dumps(dict(cfg, pendingFile="docs/pending.md")))
        p.branch("feat-a")
        p.write("docs/pending.md", "# Pending\n\n- one\n")  # no "## Pending" section in the commit
        p.write(LOG, log_text(a="A moved on") + "\n## Pending\n\nPending items live in docs/pending.md.\n")
        p.commit("move pending out", env=dict(DAY, GW_SHARED_LOG="1"))
        sha = p.sha()
        p.write("docs/pending.md", "# Pending\n\n## Pending\n\n- one\n")  # fixed only in the working copy
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 0, out)
        self.assertIn("docs/pending.md (pendingFile) has no \"## Pendiente\" / \"## Pending\" section", out)
        (p.work / "docs" / "pending.md").unlink()
        p.commit("drop it", env=dict(DAY, GW_SHARED_LOG="1"))
        sha = p.sha()
        p.write("docs/pending.md", "# Pending\n\n## Pending\n\n- one\n")  # only in the working copy
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 0, out)
        self.assertIn("the pending file docs/pending.md (pendingFile) does not exist", out)
        self.assertEqual(list(self.tmp.glob("gw-log.*")), [])

    def test_noop_without_logrows(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"logRows": False})
        self.p.branch("feat-a")
        sha = self.edit(b="A rewrote B", a="x" * 900)
        code, out, changed, pushed = self.run_hook(sha)
        self.assertEqual((code, out, changed, pushed), (0, "", [], []))

    def test_single_branch_clone_falls_back_to_unpushed_commits(self):
        p = self.p
        p.git("push", "-q", "--no-verify", "origin", "main:other")
        p.git("update-ref", "-d", "refs/remotes/origin/main")  # a single-branch clone has no origin/main
        p.branch("feat-a")
        p.write("src/x.txt", "x\n")
        p.commit("add x", env=DAY)
        sha = p.sha()
        code, out, changed, _ = self.run_hook(sha)
        self.assertEqual(code, 0, out)
        self.assertEqual(changed, ["src/x.txt"])
        sha = self.edit(b="A rewrote B")
        code, out, _, _ = self.run_hook(sha)
        self.assertEqual(code, 1, out)

    def test_forks_from_the_configured_protected_branch(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        p = self.p = Utils(self.tmp, {"protectedBranch": "trunk"})
        p.git("push", "-q", "--no-verify", "origin", "main:trunk")
        p.git("update-ref", "-d", "refs/remotes/origin/main")  # only trunk is the protected branch here
        p.branch("feat-a")
        p.write("src/x1.txt", "1\n"); p.commit("x1", env=DAY)
        p.git("push", "-q", "--no-verify", "origin", "HEAD:refs/heads/feat-a-old")  # already on a remote ref
        p.write("src/x2.txt", "2\n"); p.commit("x2", env=DAY)
        code, out, changed, _ = self.run_hook(p.sha())
        self.assertEqual(code, 0, out)
        self.assertEqual(changed, ["src/x1.txt", "src/x2.txt"])

    def test_protected_branch_row_is_never_borrowed(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"protectedBranch": "feat-b"})
        self.p.branch("feat-b")
        self.edit(b="B moved on")
        self.p.branch("feat-a", "main")
        self.p.git("merge", "-q", "--ff-only", "feat-b")
        code, out, _, _ = self.run_hook(self.p.sha())
        self.assertEqual(code, 1, out)

    def test_pre_push_calls_it(self):
        self.p.branch("feat-a")
        self.edit(b="A rewrote B")
        code, out = self.p.push("origin", "feat-a")
        self.assertNotEqual(code, 0, out)
        self.assertIn("Task in progress · feat-b", out)
        self.assertIn("prepush-branches.sh refused the push", out)
        code, out = self.p.push("origin", "feat-a", env={"BITACORA_COMPARTIDA": "1"})
        self.assertEqual(code, 0, out)


    def test_task_id_clash_with_the_protected_branch_refused_and_with_another_branch_warned(self):
        plan, env = "docs/plan.md", {"GW_PLAN": "docs/plan.md"}
        start = "- [ ] **INS-1** first\n"
        self.p.write(plan, start); self.p.commit("plan", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        base = self.p.sha()
        self.p.write(plan, start + "- [ ] **INS-2** the export\n"); self.p.commit("main opens INS-2", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        self.p.branch("feat-b", base)
        self.p.write(plan, start + "- [ ] **INS-3** the import\n"); self.p.commit("B opens INS-3", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "feat-b")
        self.p.branch("feat-a", base)
        self.p.write(plan, start + "- [ ] **INS-3** the form\n"); self.p.commit("A opens INS-3", env=DAY)
        code, out, _, _ = self.run_hook(self.p.sha(), env=env)
        self.assertEqual(code, 0, out)
        self.assertIn('WARNING: handoff: INS-3 is a new task on this branch ("the form") and on refs/remotes/origin/feat-b', out)
        self.p.write(plan, start + "- [ ] **INS-2** the form\n"); self.p.commit("A opens INS-2", env=DAY)
        code, out, _, _ = self.run_hook(self.p.sha(), env=env)
        self.assertEqual(code, 1, out)
        self.assertIn('INS-2 is a new task on this branch ("the form") and on refs/remotes/origin/main ("the export")', out)
        self.assertIn("give yours a free id (INS-3)", out)

    def test_prepush_clash_branches_limits_how_many_other_branches_are_compared(self):
        plan, env = "docs/plan.md", {"GW_PLAN": "docs/plan.md"}
        start = "- [ ] **INS-1** first\n"
        self.p.write(plan, start); self.p.commit("plan", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        base = self.p.sha()
        self.p.branch("feat-b", base)
        self.p.write(plan, start + "- [ ] **INS-3** the import\n"); self.p.commit("B opens INS-3", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "feat-b")
        self.p.branch("feat-c", base)  # newer than feat-b, and with no clash
        self.p.write(plan, start + "- [ ] **INS-4** other\n")
        self.p.commit("C opens INS-4", env=dict(DAY, GIT_COMMITTER_DATE="2026-10-22T12:00:00+0000"))
        self.p.git("push", "-q", "--no-verify", "origin", "feat-c")
        self.p.branch("feat-a", base)
        self.p.write(plan, start + "- [ ] **INS-3** the form\n"); self.p.commit("A opens INS-3", env=DAY)
        sha = self.p.sha()
        warning = 'WARNING: handoff: INS-3 is a new task on this branch ("the form") and on refs/remotes/origin/feat-b'
        code, out, _, _ = self.run_hook(sha, env=env)  # default 10: both other branches are compared
        self.assertEqual(code, 0, out)
        self.assertIn(warning, out)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["prepushClashBranches"] = 1
        self.p.write(".claude/gw.json", json.dumps(cfg))
        code, out, _, _ = self.run_hook(sha, env=env)  # the working copy says 1, the pushed commit has no key: 10
        self.assertEqual(code, 0, out)
        self.assertIn(warning, out, "the key is read from the pushed commit, not from the working copy")
        self.p.commit("one branch", env=DAY)
        sha_one = self.p.sha()
        code, out, _, _ = self.run_hook(sha_one, env=env)  # the pushed commit says 1: only feat-c is compared
        self.assertEqual(code, 0, out)
        self.assertNotIn("WARNING: handoff: INS-3", out)
        cfg["prepushClashBranches"] = 0
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("zero branches", env=DAY)
        code, out, _, _ = self.run_hook(self.p.sha(), env=env)
        self.assertEqual(code, 1, out)
        self.assertIn("$.prepushClashBranches: must be at least 1, got 0", out)

    def test_new_merge_that_kept_two_tasks_under_one_id_refused(self):
        plan, env = "docs/plan.md", {"GW_PLAN": "docs/plan.md"}
        start = "- [ ] **INS-1** first\n"
        self.p.write(plan, start); self.p.commit("plan", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        base = self.p.sha()
        self.p.write(plan, start + "- [ ] **INS-2** the export\n"); self.p.commit("main opens INS-2", env=DAY)
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        self.p.branch("feat-a", base)
        self.p.write(plan, start + "- [ ] **INS-2** the form\n"); self.p.commit("A opens INS-2", env=DAY)
        self.p.git("merge", "-q", "--no-commit", "-s", "ours", "origin/main")
        self.p.write(plan, start + "- [ ] **INS-2** the form\n- [ ] **INS-2** the export\n")
        self.p.git("add", plan)
        self.p.git("commit", "-q", "--no-verify", "--no-edit")
        code, out, _, _ = self.run_hook(self.p.sha(), env=env)
        self.assertEqual(code, 1, out)
        self.assertIn("the merge keeps two different tasks with the id INS-2", out)
        self.assertIn("handoff: in merge", out)
        self.p.write(plan, start + "- [ ] **INS-3** the form\n- [ ] **INS-2** the export\n"); self.p.commit("renumber", env=DAY)
        code, out, _, _ = self.run_hook(self.p.sha(), env=env)
        self.assertEqual(code, 0, out)


class MergeBranch(Base):
    def agent(self, name="worktree-agent-1", path="a.txt", text="from the agent\n", message="agent work", env=DAY):
        """A subagent's branch with its worktree (under .claude/worktrees/) and one commit."""
        wt = self.p.work / ".claude" / "worktrees" / name
        self.p.git("worktree", "add", "-q", "-b", name, str(wt))
        (wt / path).write_text(text)
        self.p.git("add", "-A", cwd=wt)
        self.p.git("commit", "-q", "-m", message, cwd=wt, env=env)
        return wt

    def merge_trailers(self):
        """The Refs values of the last commit, as git parses them."""
        body = self.p.git("log", "-1", "--format=%B").stdout
        r = subprocess.run(["git", "interpret-trailers", "--parse"], input=body, capture_output=True, text=True)
        return [line for line in r.stdout.splitlines() if line.startswith("Refs:")]

    def test_a_check_that_stops_early_shows_the_last_checkTailLines_lines(self):  # E30
        self.p.write(".claude/gw/scripts/check.sh", 'for i in $(seq 1 60); do echo "LINE$i"; done; exit 1\n')
        self.p.commit("noisy red check", env=DAY)
        self.agent(name="agent/D16-x")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertNotEqual(code, 0, out)
        self.assertIn("the check did not pass", out)
        self.assertIn("LINE21", out)  # the default 40 lines: 21..60
        self.assertNotIn("LINE20\n", out)
        set_config(self.p, checkTailLines=5)
        self.p.commit("short tail", env=DAY)
        self.agent(name="agent/D16-y", path="b.txt")
        code, out = self.p.script("merge-branch.sh", "agent/D16-y", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertNotEqual(code, 0, out)
        self.assertIn("LINE56", out)
        self.assertNotIn("LINE55\n", out)

    def test_refs_from_the_branch_name_and_its_commits_join_the_message(self):
        self.agent(name="agent/D16-x", message="work\n\nRefs: D12")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.merge_trailers(), ["Refs: D16, D12"])

    def test_refs_are_not_repeated_when_the_message_has_them(self):
        self.agent(name="agent/D16-x", message="work\n\nRefs: D12, D16 D13")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.merge_trailers(), ["Refs: D16, D12, D13"])
        self.assertEqual(self.p.git("log", "-1", "--format=%B").stdout.count("Refs:"), 1)

    def test_e172_a_dirty_ledger_in_the_tree_is_committed_alone_before_the_merge(self):
        ledger = "docs/metrics/ledger.jsonl"
        self.p.write(ledger, '{"n": 1}\n'); self.p.commit("ledger", env=DAY)
        self.agent(name="agent/D16-x", path=ledger, text='{"n": 1}\n{"n": 2}\n')
        self.p.write("other.txt", "x\n"); self.p.git("add", "other.txt"); self.p.commit("other", env=DAY)
        (self.p.work / ledger).write_text('{"n": 1}\n{"n": 3}\n')
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertNotEqual(code, 0, out)  # both sides edit the same line: a real conflict, not a dirty-tree refusal
        self.assertIn("committed docs/metrics/ledger.jsonl before merging", out)
        self.assertNotIn("would be overwritten", out)

    def test_e172_a_spike_branch_needs_no_refs_for_the_ledger_commit(self):
        set_config(self.p, commitRefs=True)
        ledger = "docs/metrics/ledger.jsonl"
        self.p.write(ledger, '{"n": 1}\n'); self.p.commit("ledger", env=DAY)
        self.p.git("switch", "-q", "-c", "spike/y")
        self.p.write("y.txt", "y\n"); self.p.git("add", "y.txt"); self.p.commit("spike y", env=DAY)
        self.p.git("switch", "-q", "-c", "spike/x", "HEAD~1")
        (self.p.work / ledger).write_text('{"n": 1}\n{"n": 2}\n')
        code, out = self.p.script("merge-branch.sh", "spike/y", "Merge y", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertNotIn("no task id", out)
        subjects = self.p.git("log", "--format=%B", "-3", "--no-merges").stdout
        self.assertIn("chore: commit the metrics ledger before merging spike/y", subjects)
        self.assertNotIn("Refs:", subjects.split("spike y")[0])

    def test_e172_a_dirty_file_the_branch_changes_leaves_no_ledger_commit_behind(self):
        ledger = "docs/metrics/ledger.jsonl"
        self.p.write(ledger, '{"n": 1}\n'); self.p.write("src/a.py", "a\n"); self.p.commit("base", env=DAY)
        self.agent(name="agent/D16-x", path="src/a.py", text="from the agent\n")
        (self.p.work / ledger).write_text('{"n": 1}\n{"n": 2}\n')
        (self.p.work / "src" / "a.py").write_text("dirty\n")
        head = self.p.git("rev-parse", "HEAD").stdout
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertNotIn("committed docs/metrics/ledger.jsonl", out)
        self.assertEqual(self.p.git("rev-parse", "HEAD").stdout, head)

    def test_e172_the_ledger_commit_subject_follows_the_docs_language(self):
        set_config(self.p, languages={"docs": {"primary": "es"}})
        self.p.commit("lang", env=DAY)
        ledger = "docs/metrics/ledger.jsonl"
        self.p.write(ledger, '{"n": 1}\n'); self.p.commit("ledger", env=DAY)
        self.agent(name="agent/D16-x")
        (self.p.work / ledger).write_text('{"n": 1}\n{"n": 2}\n')
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Fusionar\n\nRefs: D16\nSiguiente: x", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertIn("chore(D16): commitea el ledger de métricas antes de fusionar agent/D16-x",
                      self.p.git("log", "--format=%s", "-3").stdout)

    def test_e172_a_ledger_dirty_in_the_subagent_worktree_does_not_block_its_removal(self):
        ledger = "docs/metrics/ledger.jsonl"
        self.p.write(ledger, '{"n": 1}\n'); self.p.commit("ledger", env=DAY)
        wt = self.agent(name="agent/D16-x")
        (wt / ledger).write_text('{"n": 1}\n{"n": 2}\n')
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertIn("ledger lines of", out)
        self.assertNotIn("not removed", out)
        self.assertFalse(wt.exists(), out)
        self.assertIn('{"n": 2}', (self.p.work / ledger).read_text())

    def test_a_message_that_already_has_the_refs_is_left_alone(self):
        self.agent(name="agent/D16-x")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nRefs: D16", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.p.git("log", "-1", "--format=%B").stdout.strip(), "Merge agent\n\nRefs: D16")

    def test_a_branch_without_ids_leaves_the_message_as_it_is(self):
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.p.git("log", "-1", "--format=%B").stdout.strip(), "Merge agent 1")

    def test_a_name_id_without_the_shape_of_an_id_is_ignored_but_the_commit_refs_count(self):
        self.agent(name="agent/misc", message="work\n\nRefs: D5")
        code, out = self.p.script("merge-branch.sh", "agent/misc", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.merge_trailers(), ["Refs: D5"])

    def test_the_id_in_the_name_is_checked_against_the_config_task_id(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["taskId"] = "T[0-9]+"
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("task id", env=DAY)
        self.agent(name="agent/D16-x", path="a.txt")
        self.agent(name="agent/T7-y", path="b.txt")
        self.p.script("merge-branch.sh", "agent/D16-x", "Merge one", "--reviewed")
        self.assertEqual(self.merge_trailers(), [], "D16 does not match the configured taskId")
        self.p.script("merge-branch.sh", "agent/T7-y", "Merge two", "--reviewed")
        self.assertEqual(self.merge_trailers(), ["Refs: T7"])

    def test_a13_task_id_set_to_the_schema_default_still_reads_ids_from_branch_names(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.pop("taskId", None)
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("no task id", env=DAY)
        self.agent(name="agent/D16-x", path="a.txt")
        self.p.script("merge-branch.sh", "agent/D16-x", "Merge one", "--reviewed")
        self.assertEqual(self.merge_trailers(), ["Refs: D16"], "unset: the branch-name shape [A-Za-z]+[0-9]+")
        cfg["taskId"] = "[A-Z]{2,5}-\\d+[a-z]?"  # the schema default written out: the same as unset
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("default task id", env=DAY)
        self.agent(name="agent/D17-y", path="b.txt")
        self.p.script("merge-branch.sh", "agent/D17-y", "Merge two", "--reviewed")
        self.assertEqual(self.merge_trailers(), ["Refs: D17"])

    def test_every_old_refs_line_goes_and_the_new_one_leads_so_the_next_step_line_stays_last(self):
        self.agent(name="agent/D16-x", message="work\n\nRefs: D12")
        msg = "Merge agent\n\nRefs: D1\nRefs: D2\nSiguiente: lo que sea"
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", msg, "--reviewed")
        self.assertEqual(code, 0, out)
        body = self.p.git("log", "-1", "--format=%B").stdout.strip().splitlines()
        self.assertEqual(body[-1], "Siguiente: lo que sea")
        self.assertEqual([l for l in body if l.startswith("Refs:")], ["Refs: D1, D2, D16, D12"])

    def test_values_that_do_not_look_like_an_id_are_not_copied_from_the_commits(self):
        self.agent(name="agent/D16-x", message="work\n\nRefs: D11 (parcial)")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.merge_trailers(), ["Refs: D16, D11"])

    def next_config(self, **keys):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(commitNext=True, **keys)
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("next config", env=DAY)

    def test_a_blank_check_stops_the_merge_before_it_is_done(self):
        # D77: a `check` with no real command would leave a merge done and nothing to judge it.
        self.agent(name="agent/D16-x")
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["check"] = [" "]
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("blank check", env=DAY)
        before = self.p.sha()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 2, out)
        self.assertIn("'check' in .claude/gw.json has no command, so nothing was merged", out)
        self.assertEqual(self.p.sha(), before, "nothing was merged")

    def test_an_unreadable_check_or_wrapper_stops_the_merge_before_it_is_done(self):
        # D77: if `config.py get check` or `get checkWrapper` fails, the merge never starts (a shim fails that key).
        self.agent(name="agent/D16-x")
        scripts = self.p.work / ".claude" / "gw" / "scripts"
        real = (scripts / "config.py").read_text()
        (scripts / "config_real.py").write_text(real)
        self.addCleanup((scripts / "config.py").write_text, real)
        for key, reason in (("check", "cannot read 'check'"), ("checkWrapper", "cannot read 'checkWrapper'")):
            with self.subTest(key=key):
                (scripts / "config.py").write_text(
                    "import runpy, sys\n"
                    "if sys.argv[-2:] == ['get', %r]:\n"
                    "    sys.exit(1)\n"
                    "runpy.run_path(__file__.replace('config.py', 'config_real.py'), run_name='__main__')\n" % key)
                before = self.p.sha()
                code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
                self.assertEqual(code, 2, out)
                self.assertIn(reason, out)
                self.assertIn("nothing was merged", out)
                self.assertEqual(self.p.sha(), before, "nothing was merged")

    def test_commit_next_stops_a_merge_message_without_the_trailer(self):
        self.agent(name="agent/D16-x")
        self.next_config()
        before = self.p.sha()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 2, out)
        self.assertIn("no `Next:` trailer", out)
        self.assertIn("GW_NO_NEXT=1", out)
        self.assertEqual(self.p.sha(), before, "nothing was merged")

    def test_commit_next_accepts_the_trailer_in_the_language_of_the_project(self):
        self.agent(name="agent/D16-x")
        self.next_config(language="es")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nNext: wrong word", "--reviewed")
        self.assertEqual(code, 2, out)
        self.assertIn("no `Siguiente:` trailer", out)
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nSiguiente: probar", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.p.git("log", "-1", "--format=%B").stdout.strip().splitlines()[-1], "Siguiente: probar")

    def test_commit_next_word_follows_languages_docs_primary_of_a_schema_2_config(self):
        for primary, word in (("es", "Siguiente"), ("gl", "Next")):
            with self.subTest(primary=primary):
                self.agent(name=f"agent/D16-{primary}")
                cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
                cfg.pop("language", None)
                cfg.update(schemaVersion=2, languages={"docs": {"primary": primary}}, commitNext=True)
                self.p.write(".claude/gw.json", json.dumps(cfg))
                self.p.commit("schema 2 config", env=DAY)
                code, out = self.p.script("merge-branch.sh", f"agent/D16-{primary}", "Merge agent", "--reviewed")
                self.assertEqual(code, 2, out)
                self.assertIn(f"no `{word}:` trailer", out)

    def test_commit_next_escape_merges_without_it(self):
        self.agent(name="agent/D16-x")
        self.next_config()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed", env={"GW_NO_NEXT": "1"})
        self.assertEqual(code, 0, out)
        self.assertNotIn("Next:", self.p.git("log", "-1", "--format=%B").stdout)

    def test_commit_next_with_refs_keeps_next_last(self):
        self.agent(name="agent/D16-x")
        self.next_config()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nNext: continue", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.p.git("log", "-1", "--format=%B").stdout.strip().splitlines()[-2:], ["Refs: D16", "Next: continue"])

    def test_commit_next_fails_closed_when_the_config_cannot_be_read(self):
        self.agent(name="agent/D16-x")
        self.next_config()
        before = self.p.sha()
        real = self.p.scripts / "config.py"
        real.rename(self.p.scripts / "config_real.py")
        real.write_text("import runpy, sys\nif sys.argv[-1] == 'commitNext':\n    sys.exit(1)\nrunpy.run_path(%r, run_name='__main__')\n" % str(self.p.scripts / "config_real.py"))
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read commitNext", out)
        self.assertIn("config.py", out)
        self.assertEqual(self.p.sha(), before, "nothing was merged")

    def test_commit_next_fails_closed_when_interpret_trailers_fails(self):
        self.agent(name="agent/D16-x")
        self.next_config()
        fake = self.tmp / "fakebin2"
        fake.mkdir()
        real_git = shutil.which("git")
        (fake / "git").write_text('#!/bin/sh\n[ "$1" = interpret-trailers ] && exit 1\nexec %s "$@"\n' % real_git)
        (fake / "git").chmod(0o755)
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent\n\nNext: x", "--reviewed",
                                  env={"PATH": f"{fake}:{os.environ['PATH']}"})
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read the trailers of the merge message", out)
        self.assertNotIn("has no `Next:` trailer", out)

    def test_a_failing_interpret_trailers_stops_before_the_merge(self):
        fake = self.tmp / "fakebin"
        fake.mkdir()
        real = shutil.which("git")
        (fake / "git").write_text(f'#!/bin/bash\n[ "$1" = interpret-trailers ] && exit 1\nexec {real} "$@"\n')
        (fake / "git").chmod(0o755)
        self.agent(name="agent/D16-x")
        before = self.p.sha()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed",
                                  env={"PATH": f"{fake}:{self.p.env['PATH']}"})
        self.assertEqual(code, 2, out)
        self.assertIn("cannot read the Refs trailers", out)
        self.assertIn("then retry: bash", out)
        self.assertEqual(self.p.sha(), before, "no merge happened")
        self.assertIn("agent/D16-x", self.branches())

    def test_the_current_branch_is_never_cleaned_even_when_named_agent(self):
        self.p.git("checkout", "-q", "-b", "agent/D3-cur")
        self.p.git("branch", "agent/D4-other")
        code, out = self.p.script("merge-branch.sh", "agent/D3-cur", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertIn("agent/D3-cur", self.branches())

    def test_cleans_an_agent_branch_and_its_worktree(self):
        wt = self.agent(name="agent/D16-x")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("agent/D16-x", self.branches())

    def set_cfg(self, **changes):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg.update(changes)
        self.p.write(".claude/gw.json", json.dumps(cfg)); self.p.commit("merge keys", env=DAY)

    def test_merge_cleanup_false_leaves_the_worktree_and_the_branch(self):
        self.set_cfg(mergeCleanup=False)
        wt = self.agent(name="agent/D16-x")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertTrue(wt.exists(), out)
        self.assertIn("agent/D16-x", self.branches())
        self.assertIn("mergeCleanup", out)

    def test_branch_prefixes_agent_adds_a_pattern_that_is_cleaned(self):
        self.set_cfg(branchPrefixes={"agent": ["bot/*"]})
        wt = self.agent(name="bot/one")
        other = self.agent(name="agent/D1-y")
        code, out = self.p.script("merge-branch.sh", "bot/one", "Merge bot", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("bot/one", self.branches())
        code, out = self.p.script("merge-branch.sh", "agent/D1-y", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertTrue(other.exists(), "agent/* is no longer in the list, so it is kept")
        self.assertIn("agent/D1-y", self.branches())

    def test_branch_prefixes_keep_protects_a_branch_from_cleanup(self):
        self.set_cfg(branchPrefixes={"keep": ["agent/D16-*"]})
        wt = self.agent(name="agent/D16-x")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertTrue(wt.exists(), out)
        self.assertIn("agent/D16-x", self.branches())

    def test_an_agent_branch_without_a_worktree_is_deleted_once_merged(self):
        self.p.git("branch", "agent/D1-x")
        self.p.git("checkout", "-q", "agent/D1-x")
        (self.p.work / "b.txt").write_text("x\n")
        self.p.git("add", "-A"); self.p.git("commit", "-q", "-m", "w", env=DAY)
        self.p.git("checkout", "-q", "-")
        code, out = self.p.script("merge-branch.sh", "agent/D1-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertNotIn("agent/D1-x", self.branches(), "an agent/* branch with no worktree is deleted once merged")

    def test_merge_message_with_refs_passes_the_commit_msg_hook(self):
        self.agent(name="agent/D16-x", message="work\n\nRefs: D12")
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        # A copy inside the project, after the merge: the hook reads the config of the repo it lives in (the
        # template's would read this repo's `.claude/gw.json`, with its own commitNext).
        hook = self.p.work / ".githooks" / "commit-msg"
        shutil.copy2(ROOT / "templates" / "githooks" / "commit-msg", hook)
        msg = self.p.work / "msg.txt"
        msg.write_text(self.p.git("log", "-1", "--format=%B").stdout)
        r = subprocess.run(["bash", str(hook), str(msg)], cwd=self.p.work, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def branches(self):
        return self.p.git("branch", "--format=%(refname:short)").stdout.split()

    def test_merges_runs_check_and_removes_worktree_and_branch(self):
        self.p.write("check.sh", "echo ran >> check.log\n")
        self.p.commit("check writes a log", env=DAY)
        wt = self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.p.work / "a.txt").is_file())
        self.assertEqual((self.p.work / "check.log").read_text(), "ran\n")
        self.assertEqual(self.p.git("log", "-1", "--format=%s").stdout.strip(), "Merge agent 1")
        self.assertEqual(len(self.p.git("log", "-1", "--format=%P").stdout.split()), 2, "merge, not rebase")
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("worktree-agent-1", self.branches())
        self.assertNotIn("--reviewed", out.replace("no --reviewed", ""))

    def test_check_wrapper_prefixes_every_check(self):
        self.p.write("wrap.sh", 'echo "wrapped: $*" >> wrap.log; "$@"\n')
        self.p.write("check.sh", "echo ran >> check.log\n")
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["checkWrapper"] = "bash wrap.sh"
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("wrapper", env=DAY)
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertIn("check OK: CHECK ok: nothing failed", out)
        log = next((self.p.work / ".git" / "gw").glob("check-*.log"))
        self.assertIn("== bash wrap.sh bash -c 'bash check.sh'", log.read_text())
        self.assertEqual((self.p.work / "wrap.log").read_text(), "wrapped: bash -c bash check.sh\n")

    def test_the_check_registry_stays_and_the_green_is_recorded_for_the_pre_push(self):
        with open(self.p.work / ".git" / "info" / "exclude", "a") as f:
            f.write(".claude/worktrees/\n")  # as in a real project: the agents' worktrees are ignored
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed",
                                  env={"GW_CHECK_CACHE": ""})  # the test project turns the cache off by default
        self.assertEqual(code, 0, out)
        logs = list((self.p.work / ".git" / "gw").glob("check-*.log"))
        self.assertEqual(len(logs), 1, logs)
        self.assertIn(str(logs[0]), out, "the log path is shown")
        self.assertEqual(logs[0].read_text().splitlines()[-1], "CHECK ok: nothing failed")
        self.assertFalse((self.p.work / ".git" / "gw" / "check.lock").exists())
        self.assertEqual(len((self.p.work / ".git" / "gw-check-green").read_text().splitlines()), 1,
                         "the green is recorded so the pre-push does not repeat the check")

    def test_a_failing_check_shows_its_summary_and_log_path_not_the_last_lines(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, check="echo noisy-line-xyz; exit 1")
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"FAILED +\d+s +bash check.sh \(exit 1\)")
        self.assertIn("CHECK FAILED: bash check.sh", out)
        self.assertNotIn("noisy-line-xyz", out, "no tail of the output")
        log = next((self.p.work / ".git" / "gw").glob("check-*.log"))
        self.assertIn("full log: " + str(log), out)
        self.assertIn("noisy-line-xyz", log.read_text(), "the registry is not deleted")

    def test_a_check_that_stops_before_running_shows_its_reason(self):
        gw = self.p.work / ".git" / "gw"
        gw.parent.mkdir(exist_ok=True)
        gw.write_text("a file where the folder should be\n")  # check.sh cannot create <git dir>/gw
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertIn("cannot create", out)
        self.assertIn("The merge is ALREADY done", out)

    def test_a_busy_lock_shows_the_check_line_once(self):
        holder = subprocess.Popen(["sleep", "30"])
        self.addCleanup(holder.kill)
        self.addCleanup(holder.wait)
        start = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(holder.pid)], capture_output=True, text=True,
                                        env=dict(os.environ, LC_ALL="C")).stdout.split())
        lock = self.p.work / ".git" / "gw" / "check.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(f"{holder.pid}|{start}|abc123abc123|/some/log", lock)
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertEqual(out.count("another check is running"), 1, out)

    def test_a_check_already_running_stops_the_merge_check_naming_its_pid(self):
        holder = subprocess.Popen(["sleep", "30"])
        self.addCleanup(holder.kill)
        self.addCleanup(holder.wait)
        start = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(holder.pid)], capture_output=True, text=True,
                                        env=dict(os.environ, LC_ALL="C")).stdout.split())
        lock = self.p.work / ".git" / "gw" / "check.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(f"{holder.pid}|{start}|abc123abc123|/some/log", lock)
        wt = self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertIn(f"another check is running (pid {holder.pid}, sha abc123abc123)", out)
        self.assertIn("The merge is ALREADY done", out)
        self.assertIn("git reset --hard HEAD^1", out)
        self.assertTrue(wt.exists())

    def test_reminds_about_review_without_the_flag(self):
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 0, out)
        self.assertIn("no --reviewed", out)

    def test_conflict_stops_and_keeps_everything(self):
        wt = self.agent(path="docs/notes.md", text="agent notes\n")
        self.p.write("docs/notes.md", "main notes\n")
        self.p.commit("main edits the same file", env=DAY)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT", out)
        self.assertIn("docs/notes.md", out)
        self.assertIn("git merge --abort", out)
        self.assertTrue((self.p.work / ".git" / "MERGE_HEAD").is_file())
        self.assertTrue(wt.exists())
        self.assertIn("worktree-agent-1", self.branches())

    def conflict(self, log, other=None):
        """An agent branch and main that both edit `log` (and `other`, if given) so the merge conflicts."""
        wt = self.agent(path=log, text="agent log\n", env=dict(DAY, GW_SHARED_LOG="1"))  # on purpose: it forces the conflict
        if other:
            (wt / other).parent.mkdir(parents=True, exist_ok=True)
            (wt / other).write_text("agent other\n")
            self.p.git("add", "-A", cwd=wt)
            self.p.git("commit", "-q", "-m", "agent other", cwd=wt, env=DAY)
            self.p.write(other, "main other\n")
        self.p.write(log, "main log\n")
        self.p.commit("main edits", env=dict(DAY, GW_SHARED_LOG="1"))

    def test_conflict_only_in_the_log_gives_the_commands(self):
        self.conflict(LOG)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn(f"CONFLICT only in the hand-off log ({LOG})", out)
        self.assertIn("git merge-file --union", out)
        self.assertIn(f"WARNING: git checkout --ours -- {LOG}", out)
        self.assertIn("DROPS the other's entries", out)
        self.assertIn("git merge --abort", out)
        self.assertIn("check.sh --quiet", out)
        self.assertIn("git branch -d worktree-agent-1", out)
        self.assertTrue((self.p.work / ".git" / "MERGE_HEAD").is_file())

    def test_conflict_in_the_log_and_another_file_does_not_claim_it_is_only_the_log(self):
        self.conflict(LOG, other="docs/notes.md")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertNotIn("only in the hand-off log", out)
        self.assertIn("docs/notes.md", out)
        self.assertIn(f"the hand-off log ({LOG}) is one of them, but NOT the only one", out)
        self.assertIn("<the other files>", out)

    def test_conflict_elsewhere_keeps_the_old_message(self):
        self.conflict("docs/notes.md")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("docs/notes.md", out)
        self.assertNotIn("hand-off log", out)

    def test_the_log_path_comes_from_the_config(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = "notes/relay.md"
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write("notes/relay.md", "relay\n")
        self.p.commit("log moves", env=DAY)
        self.conflict("notes/relay.md")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT only in the hand-off log (notes/relay.md)", out)
        self.assertIn("git show :2:notes/relay.md", out)

    def test_a_non_ascii_log_name_is_recognised(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["log"] = "docs/bitácora.md"
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write("docs/bitácora.md", "relay\n")
        self.p.commit("log moves", env=DAY)
        self.conflict("docs/bitácora.md")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT only in the hand-off log (docs/bitácora.md)", out)

    def test_the_printed_join_command_keeps_both_sides_entries(self):
        base = self.p.work / LOG
        self.p.write(LOG, "head\nshared\n"); self.p.commit("log base", env=dict(DAY, GW_SHARED_LOG="1"))
        wt = self.agent(path=LOG, text="head\nagent entry\nshared\n", env=dict(DAY, GW_SHARED_LOG="1"))
        self.p.write(LOG, "head\nmain entry\nshared\n"); self.p.commit("main entry", env=dict(DAY, GW_SHARED_LOG="1"))
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        cmd = [l.split(":  ", 1)[1] for l in out.splitlines() if l.startswith("  join both sides:")][0]
        r = subprocess.run(["bash", "-c", cmd], cwd=self.p.work / "docs", capture_output=True, text=True)  # from a subdirectory
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.p.git("status", "--porcelain", "--untracked-files=all").stdout.count("??"), 0, "no leftovers in the tree")
        text = base.read_text()
        self.assertIn("agent entry", text)
        self.assertIn("main entry", text)
        self.assertIn("shared", text)
        self.assertTrue(wt.exists())

    def test_an_unreadable_log_key_falls_back_to_the_generic_message(self):
        self.conflict(LOG)
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        del cfg["log"]  # no `log` in the config: `get log` still answers with its default, which is not this file
        self.p.write(".claude/gw.json", json.dumps(cfg))
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT (the merge stays open", out)
        self.assertNotIn("only in the hand-off log", out)

    def test_the_suggested_cleanup_skips_a_branch_the_script_never_deletes(self):
        self.conflict(LOG)
        self.p.git("branch", "-m", "worktree-agent-1", "claude/side")  # a session branch: cleanup_branch never deletes it
        code, out = self.p.script("merge-branch.sh", "claude/side", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("check.sh --quiet", out)
        self.assertNotIn("git branch -d", out)

    def test_the_suggested_cleanup_without_a_worktree_has_no_worktree_remove(self):
        self.conflict(LOG)
        self.p.git("worktree", "remove", "--force", str(self.p.work / ".claude" / "worktrees" / "worktree-agent-1"))
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertNotIn("git worktree remove", out)
        self.assertIn("git branch -d worktree-agent-1", out)

    def test_no_conflict_prints_no_log_advice(self):
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertNotIn("hand-off log", out)

    def test_failing_check_says_how_to_undo_and_keeps_the_branch(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, check="exit 1")
        wt = self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("CHECK FAILED", out)
        self.assertIn("git reset --hard HEAD^1", out)
        self.assertTrue(wt.exists())
        self.assertIn("worktree-agent-1", self.branches())

    def related(self, command="bash related.sh {files}"):
        """Commit a relatedTests config whose command logs its arguments and passes only for files holding `good`."""
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": [command]}
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.write("related.sh", 'echo "$@" >> related.log\ngrep -q good "$@"\n')
        self.p.commit("related tests", env=DAY)

    def test_runs_the_related_tests_on_the_files_the_merge_brought(self):
        self.related()
        wt = self.agent(text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.p.work / "related.log").read_text(), "a.txt\n", "ran once, on the merged file only")
        self.assertIn("related tests OK", out)
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("worktree-agent-1", self.branches())

    def test_failing_related_tests_say_so_how_to_rerun_and_keep_the_branch(self):
        self.related()
        before = self.p.sha()
        wt = self.agent(text="bad\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertIn("RELATED TESTS FAILED", out)
        self.assertIn("related-tests: failed (fast): bash related.sh a.txt", out)
        self.assertIn('f=$(mktemp) && git diff --name-only --no-renames', out)
        self.assertIn('related-tests.sh "$f"', out)
        self.assertNotIn("changed.txt", out, "the rerun command must not write into the project root")
        self.assertIn("git reset --hard HEAD^1", out)
        self.assertNotIn("CHECK FAILED", out, "the check itself passed")
        self.assertEqual(self.p.git("rev-parse", "HEAD^1").stdout.strip(), before, "the merge is done")
        self.assertEqual((self.p.work / "related.log").read_text(), "a.txt\n")
        self.assertTrue(wt.exists())
        self.assertIn("worktree-agent-1", self.branches())

    def test_related_tests_are_skipped_when_the_script_is_not_installed_and_nothing_is_configured(self):
        (self.p.scripts / "related-tests.sh").unlink()
        for i, empty in enumerate((None, {}, {"fast": [], "slow": []})):
            with self.subTest(relatedTests=empty):
                if empty is not None:
                    cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
                    cfg["relatedTests"] = empty
                    self.p.write(".claude/gw.json", json.dumps(cfg))
                    self.p.commit("empty related tests", env=DAY)
                wt = self.agent(name=f"worktree-agent-{i}", path=f"a{i}.txt", text="bad\n")
                code, out = self.p.script("merge-branch.sh", f"worktree-agent-{i}", "Merge agent", "--reviewed")
                self.assertEqual(code, 0, out)
                self.assertNotIn("related tests", out)
                self.assertNotIn("RELATED TESTS", out)
                self.assertFalse(wt.exists(), out)

    def test_configured_related_tests_with_the_script_missing_fail_closed_and_keep_the_branch(self):
        self.related()
        (self.p.scripts / "related-tests.sh").unlink()
        before = self.p.sha()
        wt = self.agent(text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertIn("RELATED TESTS CANNOT RUN: relatedTests is configured but", out)
        self.assertIn("related-tests.sh is not installed", out)
        self.assertIn("/gw-update", out)
        self.assertIn("git reset --hard HEAD^1", out)
        self.assertNotIn("CHECK FAILED", out, "the check itself passed")
        self.assertEqual(self.p.git("rev-parse", "HEAD^1").stdout.strip(), before, "the merge is done")
        self.assertFalse((self.p.work / "related.log").exists())
        self.assertTrue(wt.exists())
        self.assertIn("worktree-agent-1", self.branches())

    def test_session_branches_are_merged_but_not_deleted(self):
        self.p.git("checkout", "-q", "-b", "claude/topic")
        self.p.write("t.txt", "t\n")
        self.p.commit("topic", env=DAY)
        self.p.git("checkout", "-q", "main")
        code, out = self.p.script("merge-branch.sh", "claude/topic", "Merge topic")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.p.work / "t.txt").is_file())
        self.assertIn("claude/topic", self.branches())

    # D117: --defer-check merges and cleans up without the check or the related tests, and says so.
    DEFERRED = "CHECK DEFERRED (--defer-check): neither the check nor the related tests ran on this merge"

    def test_defer_check_merges_and_cleans_up_without_check_or_related_tests(self):
        self.p.write("check.sh", "echo ran >> check.log\n")
        self.p.commit("check writes a log", env=DAY)
        self.related()
        wt = self.agent(name="agent/D16-x")  # a.txt holds no `good`: the related tests would fail if they ran
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--reviewed", "--defer-check")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.p.git("log", "-1", "--format=%P").stdout.split()), 2, "merged")
        self.assertEqual(self.merge_trailers(), ["Refs: D16"], "same Refs handling")
        self.assertIn(self.DEFERRED, out)
        self.assertIn("no green was recorded", out)
        self.assertIn("merge the LAST branch without --defer-check, which runs the full check and the related tests "
                      "of the whole wave", out)
        self.assertFalse((self.p.work / "check.log").exists(), "the check did not run")
        self.assertFalse((self.p.work / "related.log").exists(), "the related tests did not run")
        self.assertEqual(list((self.p.work / ".git" / "gw").glob("check-*.log")), [])
        self.assertFalse((self.p.work / ".git" / "gw-check-green").exists(), "no green recorded")
        self.assertNotIn("check OK", out)
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("agent/D16-x", self.branches())
        self.assertNotIn("no --reviewed", out)

    def test_defer_check_and_reviewed_go_in_any_order(self):
        for i, flags in enumerate((("--defer-check", "--reviewed"), ("--reviewed", "--defer-check"), ("--defer-check",))):
            with self.subTest(flags=flags):
                wt = self.agent(name=f"worktree-agent-{i}", path=f"f{i}.txt")
                code, out = self.p.script("merge-branch.sh", f"worktree-agent-{i}", "Merge agent", *flags)
                self.assertEqual(code, 0, out)
                self.assertIn(self.DEFERRED, out)
                self.assertFalse(wt.exists(), out)
                self.assertEqual("no --reviewed" in out, "--reviewed" not in flags, out)

    def test_defer_check_does_not_need_the_check_scripts_installed(self):
        self.related()
        (self.p.scripts / "check.sh").unlink()
        (self.p.scripts / "related-tests.sh").unlink()
        self.agent()
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--defer-check")
        self.assertEqual(code, 0, out)
        self.assertIn(self.DEFERRED, out)
        self.assertNotIn("CANNOT RUN", out)

    def test_defer_check_still_fails_closed_on_a_blank_check(self):
        # The full check at the end of the wave needs `check`: better to stop at the first merge.
        self.agent(name="agent/D16-x")
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["check"] = [" "]
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.commit("blank check", env=DAY)
        before = self.p.sha()
        code, out = self.p.script("merge-branch.sh", "agent/D16-x", "Merge agent", "--defer-check")
        self.assertEqual(code, 2, out)
        self.assertIn("'check' in .claude/gw.json has no command, so nothing was merged", out)
        self.assertEqual(self.p.sha(), before, "nothing was merged")

    def test_defer_check_still_stops_on_a_conflict(self):
        wt = self.agent(path="docs/notes.md", text="agent notes\n")
        self.p.write("docs/notes.md", "main notes\n")
        self.p.commit("main edits the same file", env=DAY)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--defer-check", "--reviewed")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT", out)
        self.assertIn("docs/notes.md", out)
        self.assertNotIn("CHECK DEFERRED", out)
        self.assertTrue((self.p.work / ".git" / "MERGE_HEAD").is_file())
        self.assertTrue(wt.exists())
        self.assertIn("worktree-agent-1", self.branches())

    def test_defer_check_on_a_log_conflict_leaves_the_check_out_of_the_commands(self):
        self.conflict(LOG)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--defer-check")
        self.assertEqual(code, 1, out)
        self.assertIn("CONFLICT only in the hand-off log", out)
        self.assertRegex(out, r"then run: git worktree remove .* && git branch -d worktree-agent-1")
        self.assertNotIn("check.sh --quiet", out)

    def test_unknown_flags_are_rejected_before_merging(self):
        self.agent()
        before = self.p.sha()
        for flags in (("--defer",), ("--reviewed", "--nope"), ("--defer-check", "extra")):
            with self.subTest(flags=flags):
                code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", *flags)
                self.assertEqual(code, 2, out)
                self.assertIn("usage: bash", out)
                self.assertIn("[--reviewed] [--defer-check]", out)
                self.assertIn("unknown argument: " + flags[-1], out)
                self.assertEqual(self.p.sha(), before, "nothing was merged")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1")
        self.assertEqual(code, 2, out)
        self.assertIn("usage: bash", out)

    def test_unknown_branch_and_already_merged(self):
        self.assertEqual(self.p.script("merge-branch.sh", "nope", "m")[0], 2)
        code, out = self.p.script("merge-branch.sh", "main", "m")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to merge", out)
        self.assertIn("no check, related tests or cleanup ran", out)  # B41: said, not silent
        self.assertNotIn("check OK", out)

    # B41: the wave of --defer-check merges is closed by the last merge, with the related tests of all its branches.
    def wave_file(self):
        return self.p.work / ".git" / "gw" / "merge-wave-main"

    def test_the_last_merge_runs_the_related_tests_of_the_whole_wave(self):
        self.related()
        base = self.p.sha()
        self.agent(name="worktree-agent-1", path="a.txt", text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--defer-check")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.wave_file().read_text().strip(), base, "the wave base is HEAD before its first merge")
        self.assertIn(f"Wave open since {base[:7]}", out)
        self.agent(name="worktree-agent-2", path="b.txt", text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-2", "Merge agent 2", "--defer-check")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.wave_file().read_text().strip(), base, "a later deferred merge keeps the base")
        self.agent(name="worktree-agent-3", path="c.txt", text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-3", "Merge agent 3", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.p.work / "related.log").read_text(), "a.txt b.txt c.txt\n", "the whole wave, once")
        self.assertIn(f"related tests OK (whole wave since {base[:7]})", out)
        self.assertFalse(self.wave_file().exists(), "the wave is closed")

    def test_a_red_wave_stays_open_and_a_rerun_after_the_fix_closes_it(self):
        self.related()
        self.p.write("related.sh", 'echo "$@" >> related.log\nfor f; do grep -q good "$f" || exit 1; done\n')
        self.p.commit("every file must hold good", env=DAY)
        self.agent(name="worktree-agent-1", path="a.txt", text="bad\n")
        self.assertEqual(self.p.script("merge-branch.sh", "worktree-agent-1", "Merge 1", "--defer-check")[0], 0)
        self.agent(name="worktree-agent-2", path="b.txt", text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-2", "Merge agent 2")
        self.assertEqual(code, 1, out)
        self.assertIn("RELATED TESTS FAILED", out)
        self.assertEqual((self.p.work / "related.log").read_text(), "a.txt b.txt\n", "the deferred branch counts")
        self.assertIn("stays open: once fixed and committed, rerun this script on worktree-agent-2 without "
                      "--defer-check to close it", out)
        self.assertTrue(self.wave_file().is_file())
        code, out = self.p.script("merge-branch.sh", "worktree-agent-2", "Merge agent 2")  # rerun before the fix
        self.assertEqual(code, 1, out)
        self.assertIn("RELATED TESTS FAILED. Nothing was merged now (the wave is being closed)", out)
        self.assertNotIn("HEAD^1", out, "nothing to undo: HEAD may be the fix itself")
        self.p.write("a.txt", "good\n")
        self.p.git("add", "a.txt")
        self.p.git("commit", "-q", "-m", "fix a", env=DAY)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-2", "Merge agent 2", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to merge, worktree-agent-2 is already in the current branch; closing the open wave", out)
        self.assertIn("check OK", out)
        self.assertIn("related tests OK (whole wave since", out)
        self.assertFalse(self.wave_file().exists())
        self.assertNotIn("worktree-agent-2", self.branches(), "and cleans up")

    def test_a_wave_opens_only_once_its_first_merge_is_in(self):
        self.related()
        self.agent(text="good\n")
        self.assertEqual(self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")[0], 0)
        self.agent(name="worktree-agent-2", path="b.txt", text="good\n")
        self.p.git("merge", "-q", "--no-edit", "worktree-agent-2", env=DAY)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-2", "Merge agent 2", "--defer-check")
        self.assertEqual(code, 0, out)
        self.assertIn("no wave was opened (nothing ran)", out)
        self.assertFalse(self.wave_file().exists(), "nothing merged: no wave to close later")
        self.conflict(LOG)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--defer-check")
        self.assertEqual(code, 1, out)
        self.assertTrue(self.wave_file().is_file(), "a merge left open by a conflict is in the wave")

    def test_a_stale_wave_base_is_dropped(self):
        self.related()
        self.wave_file().parent.mkdir(parents=True, exist_ok=True)
        self.wave_file().write_text("0123456789012345678901234567890123456789\n")
        self.agent(text="good\n")
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.p.work / "related.log").read_text(), "a.txt\n", "only this merge")
        self.assertNotIn("whole wave", out)
        self.assertFalse(self.wave_file().exists())

    def test_a_log_conflict_closing_a_wave_names_its_related_tests(self):
        self.related()
        self.agent(name="worktree-agent-9", path="z.txt", text="good\n")
        self.assertEqual(self.p.script("merge-branch.sh", "worktree-agent-9", "Merge 9", "--defer-check")[0], 0)
        self.conflict(LOG)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"then run: bash \S+check\.sh --quiet && f=\$\(mktemp\) && git diff --name-only "
                              r"--no-renames [0-9a-f]{7} HEAD .*related-tests\.sh .* && rm -f \S+merge-wave-main")

    def test_d136_a_locked_worktree_is_left_with_its_branch_and_the_merge_exits_0(self):
        for reason in (None, "agent running (pid 42)"):
            with self.subTest(reason=reason):
                name = "agent/D136-%s" % ("plain" if reason is None else "reason")
                wt = self.agent(name=name, path=name.split("-")[1] + ".txt")
                self.p.git("worktree", "lock", *(("--reason", reason) if reason else ()), str(wt))
                code, out = self.p.script("merge-branch.sh", name, "Merge agent", "--reviewed")
                self.assertEqual(code, 0, out)
                self.assertIn("merged " + name, out)
                self.assertIn("it may be a live agent or a stale lock", out)
                self.assertIn("(%s)" % (reason or "no reason given"), out)
                self.assertIn("git worktree unlock", out)
                self.assertIn("git branch -d", out)
                self.assertEqual(len([l for l in out.splitlines() if "may be a live agent" in l]), 1, out)
                self.assertTrue(wt.exists(), "the locked worktree stays")
                self.assertIn(name, self.branches(), "its branch stays too")

    def test_d136_an_unlocked_worktree_is_still_removed(self):
        wt = self.agent(name="agent/D136-free")
        code, out = self.p.script("merge-branch.sh", "agent/D136-free", "Merge agent", "--reviewed")
        self.assertEqual(code, 0, out)
        self.assertNotIn("locked", out)
        self.assertFalse(wt.exists(), out)
        self.assertNotIn("agent/D136-free", self.branches())

    def test_d136_a_log_conflict_with_a_locked_worktree_hints_the_unlock_first(self):
        wt = self.agent(path=LOG, text="agent log\n", env=dict(DAY, GW_SHARED_LOG="1"))
        self.p.write(LOG, "main log\n")
        self.p.commit("main edits", env=dict(DAY, GW_SHARED_LOG="1"))
        self.p.git("worktree", "lock", "--reason", "pid 7", str(wt))
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"git worktree unlock \S+ && git worktree remove \S+")

    def test_d136_a_log_conflict_with_a_free_worktree_does_not_hint_an_unlock(self):
        self.conflict(LOG)
        code, out = self.p.script("merge-branch.sh", "worktree-agent-1", "Merge agent 1")
        self.assertEqual(code, 1, out)
        self.assertIn("git worktree remove", out)
        self.assertNotIn("git worktree unlock", out)


class RedWithoutFix(Base):
    def setUp(self):
        super().setUp()
        self.p.write("fix.txt", "bad\n")
        self.p.commit("the bug", env=DAY)
        self.p.write("fix.txt", "good\n")  # the fix, uncommitted

    def stashes(self):
        return self.p.git("stash", "list").stdout.strip()

    def test_test_that_fails_without_the_fix_passes_the_check_and_restores_it(self):
        code, out = self.p.script("red-without-fix.sh", "grep -q good fix.txt", "fix.txt")
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")
        self.assertEqual(self.stashes(), "")

    def test_test_that_passes_without_the_fix_is_detected(self):
        code, out = self.p.script("red-without-fix.sh", "test -f fix.txt", "fix.txt")
        self.assertEqual(code, 1, out)
        self.assertIn("also passes WITHOUT the fix", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")
        self.assertEqual(self.stashes(), "")

    def test_test_that_fails_with_the_fix_too(self):
        code, out = self.p.script("red-without-fix.sh", "grep -q never fix.txt", "fix.txt")
        self.assertEqual(code, 1, out)
        self.assertIn("does not pass with the fix", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")

    def test_fix_file_without_changes_refused(self):
        code, out = self.p.script("red-without-fix.sh", "true", "docs/notes.md")
        self.assertEqual(code, 2, out)
        self.assertIn("no uncommitted changes", out)

    def test_untracked_new_fix_file(self):
        self.p.write("new.txt", "x\n")
        code, out = self.p.script("red-without-fix.sh", "test -f new.txt", "new.txt")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.p.work / "new.txt").is_file())
        self.assertEqual(self.stashes(), "")

    def test_fails_with_checks_the_reason(self):
        cmd = "echo boom; grep -q good fix.txt"
        self.assertEqual(self.p.script("red-without-fix.sh", "--fails-with", "boom", cmd, "fix.txt")[0], 0)
        code, out = self.p.script("red-without-fix.sh", "--fails-with", "other reason", cmd, "fix.txt")
        self.assertEqual(code, 1, out)
        self.assertIn("another reason", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")

    def test_ran_one_requires_exactly_one_matching_line(self):
        one = "echo 'ok 1 - a'; grep -q good fix.txt"
        self.assertEqual(self.p.script("red-without-fix.sh", "--ran-one", "^ok ", one, "fix.txt")[0], 0)
        two = "echo 'ok 1 - a'; echo 'ok 2 - b'; grep -q good fix.txt"
        code, out = self.p.script("red-without-fix.sh", "--ran-one", "^ok ", two, "fix.txt")
        self.assertEqual(code, 1, out)
        self.assertIn("2 lines match /^ok /", out)
        code, out = self.p.script("red-without-fix.sh", "--ran-one", "^ok ", "grep -q good fix.txt", "fix.txt")
        self.assertEqual(code, 1, out)
        self.assertIn("0 lines match /^ok /", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")
        self.assertEqual(self.stashes(), "")

    def test_options_combine_and_need_a_value(self):
        cmd = "echo boom; echo 'ok 1'; grep -q good fix.txt"
        code, out = self.p.script("red-without-fix.sh", "--fails-with", "boom", "--ran-one", "^ok ", cmd, "fix.txt")
        self.assertEqual(code, 0, out)
        code, out = self.p.script("red-without-fix.sh", "--ran-one")
        self.assertEqual(code, 2, out)
        self.assertIn("--ran-one needs a regex", out)


    def test_test_in_the_same_file_as_the_fix_is_refused(self):
        """INS P2: stashing the fix would take an uncommitted test with it, and the check would lie about the cause."""
        self.p.write("m.py", "def f(x):\n    return x\n\n\ndef test_f():\n    assert f(1) == 1\n")
        self.p.commit("old test", env=DAY)
        self.p.write("m.py", "def f(x):\n    return x + 1\n\n\ndef test_f():\n    assert f(1) == 2\n")
        cmd = "python3 -c 'import m; m.test_f()'"
        code, out = self.p.script("red-without-fix.sh", cmd, "m.py")
        self.assertEqual(code, 2, out)
        self.assertIn("m.py has uncommitted changes that touch test code", out)
        self.assertIn("def test_f", out)  # the line that gave it away
        self.assertIn("Put the test in its own file or commit it first", out)
        self.assertNotIn("also passes WITHOUT the fix", out)
        self.assertNotIn("OK, the test fails", out)
        self.assertEqual(self.stashes(), "")  # refused before stashing anything
        self.assertIn("return x + 1", (self.p.work / "m.py").read_text())

    def test_edit_deep_inside_an_indented_test_method_is_refused(self):
        """The changed line is far from `def test_`, inside a class: the hunk header names only the class."""
        body = "".join(f"        x{i} = {i}\n" for i in range(8))
        self.p.write("t.py", "from base import Base\n\n\nclass T(Base):\n    def test_f(self):\n" + body
                     + "        self.assertEqual(1, 1)\n")
        self.p.commit("old test", env=DAY)
        self.p.write("t.py", (self.p.work / "t.py").read_text().replace("assertEqual(1, 1)", "assertEqual(2, 2)"))
        code, out = self.p.script("red-without-fix.sh", "true", "t.py")
        self.assertEqual(code, 2, out)
        self.assertIn("t.py has uncommitted changes that touch test code", out)
        self.assertEqual(self.stashes(), "")

    def test_new_fix_file_with_a_test_is_refused_too(self):
        self.p.write("added.js", "it('works', () => {})\n")
        code, out = self.p.script("red-without-fix.sh", "true", "added.js")
        self.assertEqual(code, 2, out)
        self.assertIn("added.js has uncommitted changes that touch test code", out)
        self.assertEqual(self.stashes(), "")

    def test_test_committed_apart_from_the_fix_is_accepted(self):
        """The same file holds an old committed test, but the uncommitted change only touches the code: no refusal."""
        self.p.write("m.py", "def f(x):\n    return x\n\n\ndef test_f():\n    assert f(1) == 2\n")
        self.p.commit("test first", env=DAY)
        self.p.write("m.py", "def f(x):\n    return x + 1\n\n\ndef test_f():\n    assert f(1) == 2\n")
        code, out = self.p.script("red-without-fix.sh", "python3 -c 'import m; m.test_f()'", "m.py")
        self.assertEqual(code, 0, out)
        self.assertIn("OK", out)
        self.assertIn("return x + 1", (self.p.work / "m.py").read_text())

    def test_an_invalid_regex_fails_closed_before_touching_the_fix(self):
        cmd = "echo 'ok 1'; grep -q good fix.txt"
        for option in ("--ran-one", "--fails-with"):
            code, out = self.p.script("red-without-fix.sh", option, "ok[", cmd, "fix.txt")
            self.assertEqual(code, 2, out)
            self.assertIn("/ok[/ is not a valid extended regex", out)
            self.assertNotIn("OK, the test fails", out)
        self.assertEqual((self.p.work / "fix.txt").read_text(), "good\n")
        self.assertEqual(self.stashes(), "")


class RelatedTests(Base):
    def run_with(self, related, changed=("src/a.py",), files=(), wrapper=None):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        if related is not None:
            cfg["relatedTests"] = related
        if wrapper is not None:
            cfg["checkWrapper"] = wrapper
        (self.p.work / ".claude" / "gw.json").write_text(json.dumps(cfg))
        for f in ("src/a.py", "name with space.txt", *files):
            self.p.write(f, "x\n")
        listing = self.tmp / "changed"
        listing.write_text("".join(f + "\n" for f in changed))
        (self.p.work / "out.log").write_text("")
        self.p.git("add", "-A"); self.p.git("commit", "-q", "--no-verify", "--allow-empty", "-m", "related setup")
        code, out = self.p.script("related-tests.sh", str(listing), stdin="refs/heads/x 1 refs/heads/x 2\n")
        return code, out, (self.p.work / "out.log").read_text().splitlines()

    def test_paths_limits_an_entry_to_the_files_that_match(self):
        py = {"command": "for f in {files}; do echo \"py:$f\" >> out.log; done", "paths": "\\.py$"}
        md = {"command": "echo md-ran >> out.log", "paths": "\\.md$"}
        md_files = {"command": "echo \"md:{files}\" >> out.log", "paths": "\\.md$"}
        code, out, lines = self.run_with({"fast": [py, md, md_files], "slow": [dict(py, command="echo slow-py >> out.log")]},
                                         ("src/a.py", "name with space.txt"))
        self.assertEqual(code, 0, out)
        self.assertEqual(lines, ["py:src/a.py", "slow-py"])

    def test_cwd_runs_there_with_files_relative_to_it(self):
        entry = {"command": "for f in {files}; do echo \"$(basename \"$PWD\"):$f\" >> ../out.log; done", "cwd": "app"}
        code, out, lines = self.run_with({"fast": [entry]}, ("src/a.py", "app/src/x.ts", "app/my file.ts"),
                                         files=("app/src/x.ts", "app/my file.ts"))
        self.assertEqual(code, 0, out)
        self.assertEqual(lines, ["app:src/x.ts", "app:my file.ts"])

    def test_cwd_skips_an_entry_with_no_file_inside_it(self):
        fast = {"command": "echo fast-ran >> ../out.log", "cwd": "app", "paths": "\\.ts$"}
        slow = {"command": "echo slow-ran >> ../out.log", "cwd": "app"}
        code, out, lines = self.run_with({"fast": [fast], "slow": [slow]}, ("src/a.py",), files=("app/x.ts",))
        self.assertEqual((code, lines), (0, []), out)
        code, out, lines = self.run_with({"fast": [fast], "slow": [slow]}, ("app/x.ts",), files=("app/x.ts",))
        self.assertEqual((code, lines), (0, ["fast-ran", "slow-ran"]), out)

    def test_cwd_alone_still_runs_a_fast_command_without_files(self):
        entry = {"command": "echo ran-in-$(basename \"$PWD\") >> ../out.log", "cwd": "app"}
        code, out, lines = self.run_with({"fast": [entry]}, (), files=("app/x.ts",))
        self.assertEqual((code, lines), (0, ["ran-in-app"]), out)

    def test_string_and_object_entries_mix(self):
        code, out, lines = self.run_with({"fast": ["echo plain >> out.log", {"command": "echo obj >> out.log"}]})
        self.assertEqual((code, lines), (0, ["plain", "obj"]), out)

    def test_wrapper_prefixes_every_command_and_runs_from_the_root_with_cwd(self):
        self.p.write("wrap.sh", 'echo "wrap:$(basename "$PWD"):$1" >> out.log; "$@"\n')
        slow = {"command": "echo \"in-$(basename \"$PWD\")\" >> ../out.log", "cwd": "app"}
        code, out, lines = self.run_with({"fast": ["echo plain >> out.log"], "slow": [slow]}, ("app/x.ts",),
                                         files=("app/x.ts",), wrapper="bash wrap.sh")
        self.assertEqual(code, 0, out)
        self.assertIn("related tests (fast): bash wrap.sh bash -c 'echo plain >> out.log'", out)
        self.assertEqual(lines, ["wrap:work:bash", "plain", "wrap:work:bash", "in-app"])

    def test_invalid_entries_fail_closed_with_the_reason(self):
        for bad, reason in (({"paths": "x"}, "missing required key 'command'"),
                            ({"command": "x", "paths": "("}, "is not a valid regex"),
                            ({"command": "x", "cwd": "../up"}, "does not match"),
                            ({"command": "x", "cwd": "/abs"}, "does not match"),
                            ({"command": "x", "other": 1}, "unknown key 'other'")):
            code, out, _ = self.run_with({"fast": [bad]})
            self.assertEqual(code, 1, out)
            self.assertIn("config is invalid", out)
            self.assertIn(reason, out)

    def test_fast_then_slow_with_quoted_existing_files(self):
        fast = "for f in {files}; do echo \"fast:$f\" >> out.log; done"
        slow = "for f in {files}; do echo \"slow:$f\" >> out.log; done"
        code, out, lines = self.run_with({"fast": [fast], "slow": [slow]},
                                         ("src/a.py", "gone.py", "name with space.txt"))
        self.assertEqual(code, 0, out)
        self.assertEqual(lines, ["fast:src/a.py", "fast:name with space.txt", "slow:src/a.py", "slow:name with space.txt"])

    def test_no_changed_files_runs_only_fast_commands_without_files(self):
        related = {"fast": ["echo always >> out.log", "echo withfiles {files} >> out.log"],
                   "slow": ["echo slow >> out.log"]}
        code, out, lines = self.run_with(related, ())
        self.assertEqual(code, 0, out)
        self.assertEqual(lines, ["always"])

    def test_failure_stops_and_names_the_command(self):
        code, out, lines = self.run_with({"fast": ["exit 3"], "slow": ["echo slow >> out.log"]})
        self.assertEqual(code, 1, out)
        self.assertIn("failed (fast): exit 3", out)
        self.assertEqual(lines, [])

    def test_slow_failure(self):
        code, out, _ = self.run_with({"slow": ["false {files}"]})
        self.assertEqual(code, 1, out)
        self.assertIn("(slow)", out)

    def test_noop_when_absent_or_empty(self):
        for related in (None, {}, {"fast": [], "slow": []}):
            code, out, lines = self.run_with(related)
            self.assertEqual((code, out, lines), (0, "", []), related)

    def test_invalid_config_fails_closed(self):
        code, out, _ = self.run_with({"fast": "not a list"})
        self.assertEqual(code, 1, out)
        self.assertIn("config is invalid", out)

    def test_pre_push_runs_it_on_the_changed_files(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": ["echo {files} > related.log"]}
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.branch("feat-a")
        self.p.write("src/b.py", "b\n")
        self.p.commit("add b", env=DAY)
        code, out = self.p.push("origin", "feat-a")
        self.assertEqual(code, 0, out)
        self.assertIn("src/b.py", (self.p.work / "related.log").read_text())

    def test_pre_push_runs_them_on_the_pushed_commit(self):
        p = self.p
        out_log = self.tmp / "related.log"
        cfg = json.loads((p.work / ".claude" / "gw.json").read_text())
        cfg["relatedTests"] = {"fast": [f"echo {{files}} > {out_log}; cat src/b.py >> {out_log}"]}
        p.write(".claude/gw.json", json.dumps(cfg))
        p.branch("feat-a")
        p.write("src/b.py", "committed-b\n"); p.write("src/gone.py", "g\n")
        p.commit("add b", env=DAY)
        p.git("rm", "-q", "src/gone.py"); p.git("commit", "-q", "--no-verify", "-m", "drop gone")
        (p.work / "src" / "b.py").unlink()            # dirty working tree: the file is only in the commit
        p.write("src/gone.py", "untracked again\n")   # and this one only on disk
        code, out = p.push("origin", "feat-a")
        self.assertEqual(code, 0, out)
        text = out_log.read_text()
        self.assertIn("src/b.py", text)
        self.assertNotIn("src/gone.py", text)
        self.assertIn("committed-b", text)


class MdLinks(Base):
    config = {"staleRefs": ["fase 3\\.5", "INS-\\d{2}"]}

    def run_it(self, *args):
        self.p.git("add", "-A")
        return self.p.script("md-links.py", *args)

    def test_clean_docs_pass(self):
        self.p.write("README.md", "[notes](docs/notes.md) [web](https://example.com/x) [mail](mailto:a@b.c)\n")
        code, out = self.run_it()
        self.assertEqual(code, 0, out)

    def test_broken_link_and_anchor_listed_with_line(self):
        self.p.write("docs/a.md", "# Title\n\n[gone](missing.md)\n[ok](#title) [bad](#nope) [other](notes.md#x)\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/a.md:3: no such file missing.md", out)
        self.assertIn("docs/a.md:4: (this file) has no heading with the anchor #nope", out)
        self.assertIn("docs/a.md:4: notes.md has no heading with the anchor #x", out)
        self.assertNotIn("#title", out)
        self.assertIn("rerun: python3", out)
        code, out = self.run_it("--files-only")
        self.assertIn("no such file missing.md", out)
        self.assertNotIn("anchor", out)

    def test_links_in_code_are_ignored(self):
        self.p.write("docs/a.md", "```\n[x](nope.md)\n```\nand `[y](nope2.md)`\n")
        self.assertEqual(self.run_it()[0], 0)

    def test_stale_reference_hit_case_insensitive(self):
        self.p.write("docs/a.md", "ok\nSee FASE 3.5 and INS-12 here\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/a.md:2: stale reference /fase 3\\.5/ matches 'FASE 3.5'", out)
        self.assertIn("INS-12", out)
        self.p.write("README.es.md", "fase 3.5\n")
        self.assertIn("README.es.md:1", self.run_it()[1])

    def test_log_claude_and_other_folders_are_skipped(self):
        for rel in (LOG, ".claude/notes.md", "notes/other.md", "src/readme.txt"):
            self.p.write(rel, "fase 3.5 and INS-12\n")
        code, out = self.run_it()
        self.assertEqual(code, 0, out)

    def test_invalid_regex_fails_closed(self):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, {"staleRefs": ["("]})
        code, out = self.run_it()
        self.assertEqual(code, 2, out)
        self.assertIn("not a valid regex", out)


class MdLinksSkipAndRoots(Base):
    """`staleRefs.skip` (globs the stale-reference check does not read) and `linkRoots` (folders that link from the
    repo root)."""

    def project(self, config):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        self.p = Utils(self.tmp, config)

    def run_it(self, *args):
        self.p.git("add", "-A")
        return self.p.script("md-links.py", *args)

    def stale(self, **skip):
        return {"staleRefs": dict({"patterns": ["fase 3\\.5"]}, **skip)}

    def test_old_list_form_still_works_and_skips_nothing_extra(self):
        self.project({"staleRefs": ["fase 3\\.5"]})
        self.p.write("docs/registros/retro-1.md", "fase 3.5\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/registros/retro-1.md:1: stale reference", out)

    def test_skip_globs_hide_matching_files_only(self):
        self.project(self.stale(skip=["docs/registros/retro-*.md", "docs/historia/", "docs/**/old.md"]))
        for rel in ("docs/registros/retro-1.md", "docs/historia/a.md", "docs/historia/sub/b.md", "docs/x/y/old.md",
                    "docs/old.md"):
            self.p.write(rel, "fase 3.5\n")
        self.p.write("docs/registros/other.md", "fase 3.5\n")           # not matched by the glob
        self.p.write("docs/registros/sub/retro-2.md", "fase 3.5\n")     # `*` does not cross folders
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        hits = sorted(l.split(":")[0] for l in out.splitlines() if "stale reference" in l)
        self.assertEqual(hits, ["docs/registros/other.md", "docs/registros/sub/retro-2.md"])

    def test_stale_refs_paths_chooses_the_scanned_files_and_defaults_to_docs_and_readme(self):
        self.project(dict(self.stale(), staleRefsPaths=["notes/", "CHANGELOG*", "**/*.txt"]))
        for rel in ("docs/a.md", "README.md", "src/readme.md"):
            self.p.write(rel, "fase 3.5\n")          # the defaults no longer scan these
        for rel in ("notes/n.md", "Changelog.md", "src/deep/x.txt"):
            self.p.write(rel, "fase 3.5\n")          # case-insensitive, `**` crosses folders
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        hits = sorted(l.split(":")[0] for l in out.splitlines() if "stale reference" in l)
        self.assertEqual(hits, ["Changelog.md", "notes/n.md", "src/deep/x.txt"])
        self.project(self.stale())  # not set: docs/ and README*, as before
        for rel in ("docs/a.md", "README.md", "notes/n.md", "sub/README.md"):
            self.p.write(rel, "fase 3.5\n")
        hits = sorted(l.split(":")[0] for l in self.run_it()[1].splitlines() if "stale reference" in l)
        self.assertEqual(hits, ["README.md", "docs/a.md"])

    def test_stale_refs_paths_docs_folder_is_case_sensitive_and_readme_is_not(self):
        self.project(self.stale())
        probe = self.p.work / "CaseProbe"
        probe.mkdir()
        if (self.p.work / "caseprobe").exists():  # macOS: `Docs/` and `docs/` are one folder on disk
            self.skipTest("case-insensitive file system")
        probe.rmdir()
        for rel in ("Docs/a.md", "docs/b.md", "readme.md", "README.es.md"):
            self.p.write(rel, "fase 3.5\n")
        hits = sorted(l.split(":")[0] for l in self.run_it()[1].splitlines() if "stale reference" in l)
        self.assertEqual(hits, ["README.es.md", "docs/b.md", "readme.md"])

    def test_stale_refs_paths_validates_in_the_config(self):
        for bad in ([], ["/abs"], ["../up"], [""], "docs/"):
            with self.subTest(bad=bad):
                self.project(dict(self.stale(), staleRefsPaths=bad))
                code, out = self.run_it()
                self.assertEqual(code, 2, out)
                self.assertIn("staleRefsPaths", out)

    def test_empty_skip_and_a_glob_matching_nothing_hide_nothing(self):
        for skip in ([], ["nothing/here/*.md"]):
            with self.subTest(skip=skip):
                self.project(self.stale(skip=skip))
                self.p.write("docs/a.md", "fase 3.5\n")
                code, out = self.run_it()
                self.assertEqual(code, 1, out)
                self.assertIn("docs/a.md:1: stale reference", out)

    def test_missing_patterns_or_an_empty_object_check_nothing(self):
        for config in ({"staleRefs": {"skip": ["docs/"]}}, {"staleRefs": {}}):
            with self.subTest(config=config):
                self.project(config)
                self.p.write("docs/a.md", "fase 3.5\n")
                code, out = self.run_it()
                self.assertEqual(code, 0, out)

    def test_skip_does_not_hide_broken_links(self):
        self.project(self.stale(skip=["docs/"]))
        self.p.write("docs/a.md", "[x](gone.md)\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/a.md:1: no such file gone.md", out)

    def test_bad_skip_glob_fails_closed_with_the_fix(self):
        for bad in ("/abs/path", "../up", ""):
            with self.subTest(glob=bad):
                self.project(self.stale(skip=[bad]))
                code, out = self.run_it()
                self.assertEqual(code, 2, out)
                self.assertIn("staleRefs.skip[0]", out)
                self.assertIn("config.py", out)

    def test_staleRefs_object_with_an_unknown_key_fails_closed(self):
        self.project({"staleRefs": {"patterns": [], "skips": ["docs/"]}})
        code, out = self.run_it()
        self.assertEqual(code, 2, out)
        self.assertIn("matches none of the allowed forms", out)

    def test_link_roots_resolve_from_the_repo_root(self):
        self.project({"linkRoots": ["docs/prs"]})
        self.p.write("docs/notes.md", "# Notes\n")
        self.p.write("docs/prs/pr-1.md", "[ok](docs/notes.md#notes) [gone](docs/nope.md)\n")
        self.p.write("docs/prs/sub/pr-2.md", "[ok](docs/notes.md)\n")
        self.p.write("docs/other.md", "[own](notes.md) [rootish](docs/notes.md)\n")   # outside linkRoots: own folder
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/prs/pr-1.md:1: no such file docs/nope.md", out)
        self.assertNotIn("docs/prs/pr-1.md:1: no such file docs/notes.md", out)
        self.assertNotIn("anchor", out)
        self.assertIn("docs/other.md:1: no such file docs/notes.md", out)
        self.assertNotIn("docs/prs/sub/pr-2.md", out)

    def test_link_roots_slash_links_resolve_from_the_repo_root_and_never_leave_it(self):
        self.project({"linkRoots": ["docs/prs"]})
        self.p.write("docs/notes.md", "# Notes\n")
        self.p.write("docs/prs/a.md", "[ok](/docs/notes.md#notes) [gone](/docs/nope.md)\n")
        self.p.write("docs/other.md", "[abs](/docs/notes.md)\n")           # outside linkRoots: `/` is still the repo root
        self.p.write("docs/prs/out.md", "[up](../../../../../../etc/hostname) [etc](/etc/hostname) [dots](../../../x.md)\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/prs/a.md:1: no such file /docs/nope.md", out)
        self.assertNotIn("docs/prs/a.md:1: no such file /docs/notes.md", out)
        self.assertNotIn("docs/other.md", out)
        self.assertIn("docs/prs/out.md:1: link ../../../../../../etc/hostname leaves the repo; point it inside the repo", out)
        self.assertIn("docs/prs/out.md:1: no such file /etc/hostname", out)
        self.assertIn("link ../../../x.md leaves the repo", out)

    def test_without_link_roots_the_own_folder_rule_is_unchanged(self):
        for config in (None, {"linkRoots": []}):
            with self.subTest(config=config):
                self.project(config)
                self.p.write("docs/notes.md", "# Notes\n")
                self.p.write("docs/prs/pr-1.md", "[from root](docs/notes.md)\n")
                code, out = self.run_it()
                self.assertEqual(code, 1, out)
                self.assertIn("docs/prs/pr-1.md:1: no such file docs/notes.md", out)

    def test_link_roots_with_slashes_dot_and_prefix_lookalikes(self):
        self.project({"linkRoots": ["./docs/prs/"]})
        self.p.write("docs/notes.md", "x\n")
        self.p.write("docs/prs/a.md", "[ok](docs/notes.md)\n")
        self.p.write("docs/prs-old/b.md", "[ok](docs/notes.md)\n")         # `docs/prs-old` is not under docs/prs
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertIn("docs/prs-old/b.md:1: no such file", out)
        self.assertNotIn("docs/prs/a.md", out)
        self.project({"linkRoots": ["."]})
        self.p.write("docs/notes.md", "x\n")
        self.p.write("docs/prs/a.md", "[ok](docs/notes.md)\n")
        self.assertEqual(self.run_it()[0], 0)

    def test_link_roots_must_stay_inside_the_repo(self):
        for bad in ("/abs", "../up"):
            with self.subTest(root=bad):
                self.project({"linkRoots": [bad]})
                code, out = self.run_it()
                self.assertEqual(code, 2, out)
                self.assertIn("linkRoots[0]", out)


class RepoItself(unittest.TestCase):
    def test_scripts_are_executable_and_versioned(self):
        for name in SCRIPTS:
            path = ROOT / "scripts" / name
            with self.subTest(script=name):
                self.assertTrue(path.stat().st_mode & 0o111, f"{name} must be executable: chmod +x scripts/{name}")
                head = path.read_text(encoding="utf-8").splitlines()[:3]
                self.assertIn(f"# galivelop-workflow v{VERSION}", head)
                self.assertTrue(head[0].startswith("#!"))

    def test_python_scripts_do_not_write_bytecode(self):
        for name in (n for n in SCRIPTS if n.endswith(".py")):
            self.assertIn("sys.dont_write_bytecode = True", (ROOT / "scripts" / name).read_text(encoding="utf-8"))

    def test_gw_json_of_this_repo_is_valid(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "config.py"), "validate"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads((ROOT / ".claude" / "gw.json").read_text())["version"], VERSION)


class HandoffArchive(Base):
    """`archive` (D65) moves the Pending items of published versions, and `check` warns above `logSize`."""
    config = {"logRows": False}
    ARCHIVE = "docs/records/handoff-archive.md"

    def setUp(self):
        super().setUp()
        self.p.write(".claude-plugin/plugin.json", json.dumps({"version": "0.5.1"}))

    def log(self, pending, heading="Pendiente", name="docs/h.md", newline=None):
        text = f"# Log\n\n## Estado actual\n\n| Campo | Valor |\n|---|---|\n| **Siguiente paso** | x |\n\n## {heading}\n\n"
        text += pending + "\n\n## Otra\n\nfin\n"
        self.p.write(name, text)
        return self.p.work / name

    def archive(self, path, *flags):
        return self.p.script("handoff.py", "archive", str(path), "--date", "2026-11-09", *flags)

    def section(self, path, heading="Pendiente"):
        return path.read_text().split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]

    def test_moves_only_items_whose_versions_are_all_published(self):
        path = self.log("- old `0.5.1` thing\n- the 0.4 note\n- bare 0.4.2 and `0.3`\n- mixed `0.5` and `0.6.0`\n"
                        "- future `0.5.2`\n- no version here\n- `0.2.0` no archivar this one\n- `0.1` Do Not Archive\n")
        code, out = self.archive(path)
        self.assertEqual(code, 0, out)
        kept = self.section(path)
        for text in ("mixed `0.5` and `0.6.0`", "future `0.5.2`", "no version here", "no archivar this one", "Do Not Archive"):
            self.assertIn(text, kept)
        for text in ("old `0.5.1` thing", "the 0.4 note", "bare 0.4.2"):
            self.assertNotIn(text, kept)
            self.assertIn(text, (self.p.work / self.ARCHIVE).read_text())
        self.assertIn("archived 3 item(s)", out)
        self.assertIn("(cap 20000)", out)

    def test_two_part_version_counts_as_x_y_0(self):
        path = self.log("- `0.5` is published\n- `0.6` is not\n")
        self.assertEqual(self.archive(path)[0], 0)
        self.assertIn("`0.6` is not", self.section(path))
        self.assertNotIn("`0.5` is published", self.section(path))

    def test_continuation_lines_travel_with_the_item(self):
        path = self.log("- first `0.4.0` item\n  indented detail\nlazy line\n- kept item `0.9`\n  its detail\n")
        self.assertEqual(self.archive(path)[0], 0)
        self.assertNotIn("indented detail", self.section(path))
        self.assertNotIn("lazy line", self.section(path))
        self.assertIn("its detail", self.section(path))
        self.assertIn("- first `0.4.0` item\n  indented detail\nlazy line\n", (self.p.work / self.ARCHIVE).read_text())

    def test_archive_file_is_created_with_a_title_and_appended_on_a_second_run(self):
        path = self.log("- one `0.4.0`\n")
        self.archive(path)
        archive = self.p.work / self.ARCHIVE
        text = archive.read_text()
        self.assertTrue(text.startswith("# Hand-off archive\n"))
        self.assertIn("not read at session start", text)
        self.assertIn("## 2026-11-09 — from ", text)
        self.assertIn("- one `0.4.0`", text)
        self.log("- one `0.4.0`\n- two `0.3.0`\n")
        self.p.script("handoff.py", "archive", str(path), "--date", "2026-11-10")
        text = archive.read_text()
        self.assertEqual(text.count("# Hand-off archive"), 1)
        self.assertIn("## 2026-11-10 — from ", text)
        self.assertLess(text.index("- one `0.4.0`"), text.index("- two `0.3.0`"))

    def test_one_summary_line_is_inserted_in_place_and_updated_on_a_second_run(self):
        path = self.log("- keep `0.9`\n- a `0.4.0`\n- keep too\n- b `0.4.1`\n")
        self.archive(path)
        want = ("- **Archivado (2026-11-09):** 2 elemento(s) de versiones ya publicadas (≤ 0.5.1) en "
                "[handoff-archive.md](records/handoff-archive.md)")
        self.assertEqual(self.section(path).strip().split("\n"), ["- keep `0.9`", want, "- keep too"])
        self.log(self.section(path).strip() + "\n- c `0.2.0`\n")
        code, out = self.p.script("handoff.py", "archive", str(path), "--date", "2026-11-12")
        self.assertEqual(code, 0, out)
        lines = self.section(path).strip().split("\n")
        self.assertEqual(len(lines), 3, lines)
        self.assertEqual(lines[1], want.replace("2026-11-09", "2026-11-12").replace(" 2 elemento", " 3 elemento"))

    def test_english_pending_uses_english_wording(self):
        path = self.log("- a `0.4.0`\n", heading="Pending")
        self.assertEqual(self.archive(path)[0], 0)
        self.assertIn("- **Archived (2026-11-09):** 1 item(s) of versions already published (≤ 0.5.1) in "
                      "[handoff-archive.md](records/handoff-archive.md)", self.section(path, "Pending"))

    def test_dry_run_changes_nothing_and_truncates(self):
        path = self.log("- `0.4.0` " + "long " * 40 + "\n- keep\n")
        before = path.read_bytes()
        code, out = self.archive(path, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("would archive 1 item(s)", out)
        self.assertIn("nothing was written", out)
        self.assertIn("…", out)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.p.work / self.ARCHIVE).exists())

    def test_nothing_to_archive_exits_0_and_writes_nothing(self):
        path = self.log("- no version\n- `0.9` future\n")
        before = path.read_bytes()
        code, out = self.archive(path)
        self.assertEqual(code, 0, out)
        self.assertIn("nothing to archive", out)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.p.work / self.ARCHIVE).exists())

    def test_missing_plugin_json_missing_section_and_bad_date_say_the_fix(self):
        path = self.log("- a `0.4.0`\n")
        (self.p.work / ".claude-plugin" / "plugin.json").unlink()
        code, out = self.archive(path)
        self.assertEqual(code, 2)
        self.assertIn("no vX.Y.Z tag in the repo and no", out)
        self.assertIn("archive needs the published version", out)
        self.assertIn("handoff.py archive", out)
        self.p.write(".claude-plugin/plugin.json", json.dumps({"version": "0.5.1"}))
        self.p.write("docs/none.md", "# Log\n\n## Hecho\n\n1. x\n")
        code, out = self.archive(self.p.work / "docs" / "none.md")
        self.assertEqual(code, 1)
        self.assertIn("has no \"## Pendiente\" / \"## Pending\" section", out)
        code, out = self.p.script("handoff.py", "archive", str(path), "--date", "soon")
        self.assertEqual(code, 2)
        self.assertIn("--date must be YYYY-MM-DD", out)
        code, out = self.archive(self.tmp / "missing.md")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", out)

    def test_without_plugin_json_the_highest_version_tag_is_the_published_one(self):
        (self.p.work / ".claude-plugin" / "plugin.json").unlink()
        for tag in ("v0.4.2", "v0.10.0", "v0.9.9", "vnext"):
            subprocess.run(["git", "-C", str(self.p.work), "tag", tag], check=True, capture_output=True)
        path = self.log("- old `0.9.1`\n- future `0.10.1`\n")
        code, out = self.archive(path)
        self.assertEqual(code, 0, out)
        section = self.section(path)
        self.assertIn("(≤ 0.10.0)", section)
        self.assertIn("future `0.10.1`", section)
        self.assertNotIn("old `0.9.1`", section)

    def test_release_tag_pattern_picks_the_tags(self):  # E30 (A8)
        (self.p.work / ".claude-plugin" / "plugin.json").unlink()
        set_config(self.p, releaseTagPattern="rel-*")
        for tag in ("rel-0.4.2", "rel-0.10.0", "v9.9.9"):
            subprocess.run(["git", "-C", str(self.p.work), "tag", tag], check=True, capture_output=True)
        path = self.log("- old `0.9.1`\n- future `0.10.1`\n")
        code, out = self.archive(path)
        self.assertEqual(code, 0, out)
        section = self.section(path)
        self.assertIn("(≤ 0.10.0)", section)  # v9.9.9 does not match the pattern
        self.assertIn("future `0.10.1`", section)

    def test_a_version_tag_beats_a_plugin_json_bumped_before_the_release(self):
        # D89: plugin.json already says 0.5.1 (unpublished); the highest tag, v0.5.0, is the published one.
        for tag in ("v0.4.2", "v0.5.0"):
            subprocess.run(["git", "-C", str(self.p.work), "tag", tag], check=True, capture_output=True)
        path = self.log("- old `0.5.0`\n- unpublished `0.5.1`\n")
        code, out = self.archive(path)
        self.assertEqual(code, 0, out)
        section = self.section(path)
        self.assertIn("(≤ 0.5.0)", section)
        self.assertIn("unpublished `0.5.1`", section)
        self.assertNotIn("old `0.5.0`", section)

    def test_check_warns_above_log_size_with_the_command_and_still_exits_0(self):
        path = self.log("- filler " + "x" * 300 + "\n")
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, logSize=200)))
        for flags in ((), ("--strict",)):
            code, out = self.p.script("handoff.py", "check", str(path), *flags)
            self.assertEqual(code, 0, out)
            self.assertRegex(out, r"WARNING: handoff: the log has \d+ characters \(cap logSize = 200\); archive the items of "
                                  r"published versions: python3 \S+handoff\.py archive")

    def test_check_still_fails_for_its_real_failures_next_to_the_size_warning(self):
        path = self.log("- filler " + "x" * 300 + "\n")
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, logSize=200)))
        text = path.read_text().replace("| x |", "| " + "y" * 801 + " |")
        path.write_text(text)
        code, out = self.p.script("handoff.py", "check", str(path), "--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("cap logSize = 200", out)
        self.assertIn("a cell of the state table", out)

    def test_log_size_zero_never_warns_and_the_default_is_20000(self):
        path = self.log("- filler " + "x" * 300 + "\n")
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, logSize=0)))
        code, out = self.p.script("handoff.py", "check", str(path))
        self.assertEqual((code, out.strip()), (0, ""))
        self.p.write(".claude/gw.json", json.dumps(BASE_CONFIG))
        self.assertNotIn("logSize", self.p.script("handoff.py", "check", str(path))[1])  # 20000 by default
        self.p.write("docs/big.md", path.read_text() + "z" * 20000)
        self.assertIn("cap logSize = 20000", self.p.script("handoff.py", "check", str(self.p.work / "docs" / "big.md"))[1])


class HandoffPendingFile(Base):
    """`pendingFile` (D104): Pending lives in its own file; the log keeps a pointer to it, with no count (B38)."""
    config = {"logRows": False}
    ARCHIVE = HandoffArchive.ARCHIVE
    PENDING = "docs/records/pending.md"
    log, section = HandoffArchive.log, HandoffArchive.section
    POINTER = "Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.\n"

    def setUp(self):
        super().setUp()
        self.p.write(".claude-plugin/plugin.json", json.dumps({"version": "0.5.1"}))
        shutil.copy2(ROOT / "scripts" / "roadmap.py", self.p.scripts / "roadmap.py")  # D177 reads the roadmap rows

    def use(self, value):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, log="docs/h.md", pendingFile=value)))

    def check(self, path, *more):
        return self.p.script("handoff.py", "check", str(path), "--strict", *more)

    def test_unset_or_empty_key_keeps_the_old_behaviour(self):
        path = self.log("- an item kept in the log\n")
        for value in (None, ""):
            config = dict(BASE_CONFIG) if value is None else dict(BASE_CONFIG, pendingFile=value)
            self.p.write(".claude/gw.json", json.dumps(config))
            self.assertEqual(self.check(path), (0, ""))
        code, out = self.p.script("handoff.py", "move-pending", str(path))
        self.assertEqual(code, 2, out)
        self.assertIn("pendingFile is not set", out)

    def test_strict_check_fails_while_the_log_holds_items_and_names_the_fix(self):
        self.use(self.PENDING)
        path = self.log("- first item\n  its detail\n- second item\n")
        code, out = self.check(path)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"the log holds 2 pending item\(s\) under \"## Pendiente\", but they live in "
                              r"docs/records/pending\.md \(pendingFile\); move them there: python3 \S+handoff\.py move-pending")
        self.assertEqual(self.p.script("handoff.py", "check", str(path))[0], 0)  # without --strict only a warning

    def test_move_pending_creates_the_file_and_leaves_the_pointer(self):
        self.use(self.PENDING)
        path = self.log("- first item\n  its detail\n- second item\n")
        code, out = self.p.script("handoff.py", "move-pending", str(path))
        self.assertEqual(code, 0, out)
        self.assertIn("moved 2 item(s) to docs/records/pending.md (2 in all)", out)
        moved = (self.p.work / self.PENDING).read_text()
        self.assertIn("## Pendiente\n\n- first item\n  its detail\n- second item\n", moved)
        self.assertEqual(self.section(path), "\n" + self.POINTER)
        self.assertIn("## Otra\n\nfin\n", path.read_text())
        self.assertEqual(self.check(path), (0, ""))
        code, out = self.p.script("handoff.py", "move-pending", str(path))  # a second run moves nothing
        self.assertEqual((code, (self.p.work / self.PENDING).read_text()), (0, moved), out)
        self.assertEqual([p.name for p in (self.p.work / "docs" / "records").iterdir()], ["pending.md"])  # no temp file

    def test_items_are_appended_to_an_existing_file_and_a_stale_file_does_not_fail(self):
        self.use(self.PENDING)
        self.p.write(self.PENDING, "# Pending\n\n## Pending\n\n- old one\n\n## Later\n\nx\n")
        path = self.log("- new one\n", heading="Pending")
        self.assertEqual(self.p.script("handoff.py", "move-pending", str(path))[0], 0)
        self.assertIn("## Pending\n\n- old one\n- new one\n\n## Later\n", (self.p.work / self.PENDING).read_text())
        self.assertEqual(self.section(path, "Pending"), "\nPending items live in [`docs/records/pending.md`]"
                                                        "(records/pending.md); add and remove them there.\n")
        self.p.write(self.PENDING, "# Pending\n\n## Pending\n\n- old one\n")  # a commit that only touches the file
        self.assertEqual(self.check(path), (0, ""))

    def test_old_pointer_with_a_count_only_warns_and_move_pending_drops_it(self):
        self.use(self.PENDING)
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n\n- one\n")
        path = self.log("Lo pendiente está en [`docs/records/pending.md`](records/pending.md) (7 entradas); se añade "
                        "y se quita allí.\n")
        code, out = self.check(path)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"WARNING: handoff: the log's pending pointer still carries a count .*nothing keeps up to "
                              r"date; drop it: python3 \S+handoff\.py move-pending")
        self.assertEqual(self.p.script("handoff.py", "move-pending", str(path))[0], 0)
        self.assertEqual(self.section(path), "\n" + self.POINTER)
        self.assertEqual(self.check(path), (0, ""))

    def test_pointer_only_log_with_a_missing_file_or_section_only_warns(self):
        self.use(self.PENDING)
        path = self.log("Lo pendiente está en otro archivo.\n")
        code, out = self.check(path)
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING: handoff: the pending file docs/records/pending.md (pendingFile) does not exist; create "
                      "it: python3", out)
        self.p.write(self.PENDING, "# Pendiente\n\n- one\n")  # no "## Pendiente": `archive` would refuse it
        code, out = self.check(path)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"the pending file docs/records/pending\.md \(pendingFile\) has no \"## Pendiente\" / "
                              r"\"## Pending\" section, which `archive` needs; add it: python3 \S+handoff\.py move-pending")

    def closed_id_setup(self, pending, **extra):  # D177
        self.p.write(".claude/gw.json", json.dumps(dict(
            BASE_CONFIG, log="docs/h.md", pendingFile=self.PENDING, taskId="[A-H]\\d+",
            roadmapFiles=[{"path": "docs/roadmap.md", "done": "done", "open": ["pending"]}], **extra)))
        self.p.write("docs/roadmap.md", "| id | task | status |\n|---|---|---|\n| E84 | a | done (2026-11-01) |\n"
                                        "| E85 | b | pending |\n")
        self.p.write(self.PENDING, "# Pending\n\n## Pending\n\n" + pending)
        return self.log(self.POINTER)

    def test_open_pending_entry_citing_a_closed_id_is_warned(self):
        path = self.closed_id_setup("- [ ] **P1:** finish what E84 left\n- [ ] P2: E85 is still open\n- [x] P3: E84 done\n")
        code, out = self.p.script("handoff.py", "check", str(path))
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"WARNING: handoff: the open pending entry \"- \[ \] \*\*P1:\*\*.*cites E84, whose roadmap row is closed")
        self.assertNotIn("P2", out)
        self.assertNotIn("P3", out)
        code, out = self.check(path)  # --strict makes it an error
        self.assertEqual(code, 1, out)
        self.assertIn("cites E84", out)

    def test_closed_id_in_a_continuation_line_counts_and_exceptions_are_kept(self):
        for entry in ("- [ ] P1: x\n  and E84 in the next line\n", "- [ ] P1 (E85): x\n  but E84 here\n"):
            self.assertIn("cites E84", self.p.script("handoff.py", "check", str(self.closed_id_setup(entry)))[1])
        for entry in ("- [ ] Related: E84, a new requirement\n", "- [ ] **Related:** E84\n", "- [ ] P1: ver E84\n",
                      "- [ ] P1: see E84\n", "- [ ] P1: see also `E84`\n", "- [ ] P1: Related: E84\n",
                      "- [ ] **Revisión E84 n.º 3** (leve): x\n", "- [ ] P1 (E84, E85): x\n", "- [ ] P1: Review `E84`\n"):
            with self.subTest(entry=entry):
                self.assertEqual(self.p.script("handoff.py", "check", str(self.closed_id_setup(entry)), "--strict"), (0, ""))

    def test_closed_id_review_fixes_d178(self):
        # a row of a table whose last column is not a status is not closed
        path = self.closed_id_setup("- [ ] P1: B8 needs work\n")
        self.p.write("docs/roadmap.md", "| id | task | needs |\n|---|---|---|\n| B8 | a | the user |\n")
        self.assertEqual(self.p.script("handoff.py", "check", str(path), "--strict"), (0, ""))
        for entry in ("- [ ] `0.10` · Related: E84, E85 x\n", "- [ ] **see** E84\n", "- [ ] **ver** E84\n",
                      "- [ ] P1 (see the\n  note, E84)\n"):
            with self.subTest(entry=entry):
                self.assertEqual(self.p.script("handoff.py", "check", str(self.closed_id_setup(entry)), "--strict"), (0, ""))

    def test_closed_id_check_off_or_without_roadmap_gives_nothing(self):
        path = self.closed_id_setup("- [ ] P1: E84 again\n", pendingClosedIdCheck=False)
        self.assertEqual(self.check(path), (0, ""))
        path = self.closed_id_setup("- [ ] P1: E84 again\n")
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, log="docs/h.md", pendingFile=self.PENDING, taskId="[A-H]\\d+")))
        self.assertEqual(self.check(path), (0, ""))

    def test_check_reads_the_pending_file_from_the_given_path(self):
        self.use(self.PENDING)
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n\n- one\n")  # the working copy is fine
        path = self.log(self.POINTER)
        pushed = self.p.work / "pushed.md"
        pushed.write_text("# Pendiente\n\n- one\n")
        self.assertIn("has no \"## Pendiente\"", self.check(path, "--pending", str(pushed))[1])
        self.assertIn("does not exist", self.check(path, "--pending", str(self.p.work / "absent.md"))[1])
        self.assertEqual(self.check(path), (0, ""))

    def test_strict_check_fails_closed_without_pointer_or_section(self):
        self.use(self.PENDING)
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n\n- one\n")
        cases = {"\n": "section has no pointer line to docs/records/pending.md (pendingFile); write it",
                 "* starred item\n1. numbered item\n": "the log holds 2 pending item(s)"}
        for body, reason in cases.items():
            code, out = self.check(self.log(body))
            self.assertEqual(code, 1, out)
            self.assertIn(reason, out)
            self.assertRegex(out, r"python3 \S+handoff\.py move-pending")
        code, out = self.check(self.log(self.POINTER, heading="Por hacer"))
        self.assertEqual(code, 1, out)
        self.assertIn("the log has no \"## Pendiente\" / \"## Pending\" section to point to docs/records/pending.md", out)

    def test_archive_reads_the_pending_file_and_leaves_the_log_alone(self):
        self.use(self.PENDING)
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n\n- **Archivado (2026-11-01):** 1 elemento(s) de "
                     "versiones ya publicadas (≤ 0.5.0) en [a](a.md)\n- old `0.4.0` thing\n- future `0.9`\n")
        path = self.log(self.POINTER)
        before = path.read_text()
        code, out = self.p.script("handoff.py", "archive", "--date", "2026-11-09")
        self.assertEqual(code, 0, out)
        self.assertIn("docs/records/pending.md now", out)
        self.assertIn("(cap none)", out)  # logSize caps the log, not the pending file
        self.assertNotIn("old `0.4.0`", (self.p.work / self.PENDING).read_text())
        self.assertIn("old `0.4.0` thing", (self.p.work / self.ARCHIVE).read_text())
        self.assertEqual(path.read_text(), before)
        self.assertEqual(self.check(path), (0, ""))

    def test_archive_names_the_pending_file_when_it_is_missing_or_has_no_section(self):
        self.use(self.PENDING)
        self.log(self.POINTER)
        code, out = self.p.script("handoff.py", "archive", "--date", "2026-11-09")
        self.assertEqual(code, 2, out)
        self.assertRegex(out, r"create the pending file \(python3 \S+handoff\.py move-pending\), fix `pendingFile`")
        self.assertNotIn("create the log", out)
        self.p.write(self.PENDING, "# Pendiente\n\n- old `0.4.0` thing\n")
        code, out = self.p.script("handoff.py", "archive", "--date", "2026-11-09")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"pending\.md has no \"## Pendiente\" / \"## Pending\" section; add the line \"## Pending\" "
                              r"to it \(or run python3 \S+handoff\.py move-pending, which adds it\) and rerun")

    def test_size_warning_with_pending_file_does_not_send_to_archive(self):
        self.use(self.PENDING)
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, log="docs/h.md", pendingFile=self.PENDING, logSize=200)))
        path = self.log(self.POINTER + "x" * 300 + "\n")
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n")
        code, out = self.check(path)
        self.assertEqual(code, 0, out)
        self.assertIn("cap logSize = 200); shorten it by hand", out)
        self.assertIn("`archive` does not touch the log", out)
        self.assertNotIn("archive the items of published versions", out)

    def test_move_pending_moves_every_item_even_one_that_looks_like_a_pointer(self):
        self.use(self.PENDING)
        body = ("- Lo pendiente está en [`docs/records/pending.md`](records/pending.md) (3 entradas)\n"
                "- item with detail\n  sigue (4 entradas) aquí\n- second\n")
        path = self.log(body)
        code, out = self.p.script("handoff.py", "move-pending", str(path))
        self.assertEqual(code, 0, out)
        moved = (self.p.work / self.PENDING).read_text()
        self.assertIn(body, moved)  # B38: a list item always moves, never dropped
        self.assertEqual(self.section(path), "\n" + self.POINTER)

    def test_move_pending_replaces_the_template_pointer(self):
        self.use(self.PENDING)
        path = self.log("Lo pendiente está en el archivo de `pendingFile` (`.claude/gw.json`) (0 entradas).\n- uno\n")
        self.assertEqual(self.p.script("handoff.py", "move-pending", str(path))[0], 0)
        self.assertEqual(self.section(path), "\n" + self.POINTER)
        self.assertNotIn("el archivo de `pendingFile`", (self.p.work / self.PENDING).read_text())

    def test_move_pending_moves_prose_that_names_the_file_without_being_the_pointer(self):
        self.use(self.PENDING)
        prose = "Lo de la 0.6 se archivó desde pending.md, ver docs/records/pending.md.\n"
        path = self.log(self.POINTER + prose + "- uno\n")
        self.assertEqual(self.p.script("handoff.py", "move-pending", str(path))[0], 0)
        moved = (self.p.work / self.PENDING).read_text()
        self.assertIn(prose, moved)  # only the pointer's own wording is dropped, never a note
        self.assertNotIn("se añade y se quita allí", moved)
        self.assertEqual(self.section(path), "\n" + self.POINTER)

@__import__("contextlib").contextmanager
def mock_env_no_git():
    """`git` missing from PATH (its lookup raises FileNotFoundError)."""
    old = os.environ.get("PATH")
    os.environ["PATH"] = "/nonexistent"
    try:
        yield
    finally:
        os.environ["PATH"] = old


class HandoffAdd(Base):
    """`add-pending` and `add-decision` (D95): add to the log or to its side files without reading them."""
    config = {"logRows": False}
    PENDING = "docs/records/pending.md"
    LOG = "# Bitácora\n\n## Hecho (5 últimas)\n\n1. uno\n\n## Pendiente\n\n- viejo\n\n## Comprobar\n\nx\n"
    LOG_EN = "# Log\n\n## Done (last 5)\n\n1. one\n\n## Pending\n\n- old\n\n## Check\n\nx\n"

    def use(self, **keys):
        self.p.write(".claude/gw.json", json.dumps(dict(BASE_CONFIG, log="docs/h.md", **keys)))

    def log(self, text, raw=False):
        path = self.p.work / "docs" / "h.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def add(self, *args):
        return self.p.script("handoff.py", *args)

    def read(self, rel):
        return (self.p.work / rel).read_bytes().decode("utf-8")

    def test_add_pending_to_the_log_when_pending_file_is_unset(self):
        self.use()
        self.log(self.LOG)
        code, out = self.add("add-pending", "nuevo")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), "handoff: added 1 item to docs/h.md (2 in all)")
        self.assertEqual(self.read("docs/h.md"), self.LOG.replace("- viejo\n", "- viejo\n- nuevo\n"))

    def test_add_pending_to_the_pending_file_and_output_is_one_line(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "# Pendiente\n\n## Pendiente\n\n- a\n- b\n\n## Otra\n\n- c\n")
        code, out = self.add("add-pending", "nuevo")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.strip(), f"handoff: added 1 item to {self.PENDING} (4 in all)")
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertNotIn("# Pendiente", out)
        self.assertEqual(self.read(self.PENDING), "# Pendiente\n\n## Pendiente\n\n- a\n- b\n- nuevo\n\n## Otra\n\n- c\n")

    def test_add_pending_creates_the_missing_file_with_the_move_pending_skeleton(self):
        self.use(pendingFile=self.PENDING)
        self.log(self.LOG)
        self.assertEqual(self.add("add-pending", "- [ ] ya con marca")[0], 0)
        first = self.read(self.PENDING)
        self.assertEqual(first, "# Pendiente\n\nLo que queda abierto; la bitácora solo apunta aquí. Se añade y se quita "
                                "en este archivo.\n\n## Pendiente\n\n- [ ] ya con marca\n")
        self.p.write(self.PENDING, "")
        os.remove(self.p.work / self.PENDING)
        self.log(self.LOG_EN)
        self.assertEqual(self.add("add-pending", "- plain")[0], 0)
        self.assertIn("# Pending\n\nWhat is still open;", self.read(self.PENDING))
        self.assertTrue(self.read(self.PENDING).endswith("## Pending\n\n- plain\n"))

    def test_add_pending_creates_the_pending_section_of_an_existing_file(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "# Notas\n")
        self.assertEqual(self.add("add-pending", "x")[0], 0)
        self.assertEqual(self.read(self.PENDING), "# Notas\n\n## Pendiente\n\n- x\n")

    def test_add_pending_without_section_in_the_log_fails_with_the_fix(self):
        self.use()
        self.log("# Bitácora\n")
        code, out = self.add("add-pending", "x")
        self.assertEqual(code, 2)
        self.assertRegex(out, r"has no \"## Pendiente\" / \"## Pending\" section; add the line .* rerun: python3 \S+handoff\.py add-pending")
        self.assertEqual(self.read("docs/h.md"), "# Bitácora\n")

    def test_add_pending_section_is_a_subsection_of_pending(self):
        self.use(pendingFile=self.PENDING)
        base = "# P\n\n## Pendiente\n\n- a\n\n### Leves\n\n- l1\n\n### Otros\n\n- o1\n\n## Final\n\n- f\n"
        self.p.write(self.PENDING, base)
        self.assertEqual(self.add("add-pending", "l2", "--section", " ## leves ")[0], 0)  # case, edges and # ignored
        self.assertEqual(self.add("add-pending", "n1", "--section", "Nueva")[0], 0)
        self.assertEqual(self.add("add-pending", "f2", "--section", "Final")[0], 0)  # a ## is not a target: new ###
        self.assertEqual(self.read(self.PENDING), "# P\n\n## Pendiente\n\n- a\n\n### Leves\n\n- l1\n- l2\n\n### Otros\n\n- o1\n\n"
                                                  "### Nueva\n\n- n1\n\n### Final\n\n- f2\n\n## Final\n\n- f\n")
        self.assertEqual(self.add("add-pending", "n2", "--section", "Nueva")[0], 0)
        self.assertIn("### Nueva\n\n- n1\n- n2\n\n### Final", self.read(self.PENDING))
        self.assertEqual(self.add("add-pending", "x", "--section", "Lev")[0], 0)  # exact title, not a prefix
        self.assertIn("### Lev\n\n- x\n", self.read(self.PENDING))

    def test_add_pending_section_in_the_log_stays_inside_pending(self):
        self.use()
        self.log(self.LOG)
        self.assertEqual(self.add("add-pending", "x", "--section", "Hecho")[0], 0)  # never writes into another ##
        self.assertEqual(self.read("docs/h.md"), self.LOG.replace("- viejo\n", "- viejo\n\n### Hecho\n\n- x\n"))
        code, out = self.add("add-pending", "x", "--section", " # ")
        self.assertEqual(code, 2)
        self.assertRegex(out, r"--section is empty; give a title: python3 \S+handoff\.py add-pending")

    def test_headings_inside_code_fences_are_ignored(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "## Pendiente\n\n- a\n\n```\n## Otra\n```\n\n- b\n\n## Fin\n")
        self.assertEqual(self.add("add-pending", "c")[0], 0)
        self.assertEqual(self.read(self.PENDING), "## Pendiente\n\n- a\n\n```\n## Otra\n```\n\n- b\n- c\n\n## Fin\n")
        self.use()
        self.log("# B\n\n~~~\n## Decisiones\n~~~\n\n## Pendiente\n\n- p\n")
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        self.assertEqual(self.read("docs/h.md"), "# B\n\n~~~\n## Decisiones\n~~~\n\n## Decisiones\n\n- 2026-02-03 — d\n\n## Pendiente\n\n- p\n")

    def test_item_markers_are_normalized_and_blank_lines_dropped(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "## Pendiente\n")
        for text in ("* uno", "2. dos", "+ tres", "- [ ] cuatro", "cinco\n\nseis"):
            self.assertEqual(self.add("add-pending", text)[0], 0)
        self.assertEqual(self.read(self.PENDING), "## Pendiente\n\n- uno\n- dos\n- tres\n- [ ] cuatro\n- cinco\n  seis\n")

    def test_add_decision_does_not_repeat_a_date_in_the_text(self):
        self.use()
        self.log(self.LOG)
        for text in ("2026-11-16 — usar X", "2026-11-16 - usar X"):
            self.assertEqual(self.add("add-decision", text, "--date", "2026-02-03")[0], 0)
        self.assertEqual(self.read("docs/h.md").count("- 2026-02-03 — usar X\n"), 2)
        self.assertNotIn("2026-11-16", self.read("docs/h.md"))

    def test_add_decision_with_only_a_date_is_a_usage_error(self):
        self.use()
        self.log(self.LOG)
        code, out = self.add("add-decision", "2026-01-01 — ")
        self.assertEqual(code, 2)
        self.assertRegex(out, r"the text is empty \(only a date was given\); give it: python3 \S+handoff\.py add-decision")
        self.assertEqual(self.read("docs/h.md"), self.LOG)

    def test_decisions_file_naming_the_log_by_another_path_is_the_log(self):
        self.use(decisionsFile="./docs/h.md")
        self.log(self.LOG)
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        self.assertIn("## Decisiones\n\n- 2026-02-03 — d\n\n## Pendiente", self.read("docs/h.md"))
        os.remove(self.p.work / "docs" / "h.md")
        code, out = self.add("add-decision", "d")
        self.assertEqual(code, 2)
        self.assertRegex(out, r"does not exist; fix `log` in \.claude/gw\.json and rerun: python3 \S+handoff\.py add-decision")

    def test_add_pending_multiline_text_is_indented(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "## Pendiente\n\n- a\n")
        self.assertEqual(self.add("add-pending", "primera\nsegunda\n\ntercera")[0], 0)
        self.assertEqual(self.read(self.PENDING), "## Pendiente\n\n- a\n- primera\n  segunda\n  tercera\n")

    def test_add_pending_keeps_crlf(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "")
        (self.p.work / self.PENDING).write_bytes(b"# P\r\n\r\n## Pendiente\r\n\r\n- a\r\n\r\n## Otra\r\n")
        self.assertEqual(self.add("add-pending", "x\ny")[0], 0)
        self.assertEqual((self.p.work / self.PENDING).read_bytes(),
                         b"# P\r\n\r\n## Pendiente\r\n\r\n- a\r\n- x\r\n  y\r\n\r\n## Otra\r\n")

    def test_empty_text_is_a_usage_error_with_the_fixing_command(self):
        self.use()
        self.log(self.LOG)
        for cmd, fix in (("add-pending", "the item"), ("add-decision", "the decision")):
            code, out = self.add(cmd, "  ")
            self.assertEqual(code, 2)
            self.assertRegex(out, rf"the text is empty; give it: python3 \S+handoff\.py {cmd} \"{fix}\"")
        self.assertEqual(self.read("docs/h.md"), self.LOG)

    def test_add_decision_into_an_existing_section_of_the_log(self):
        self.use()
        self.log("# B\n\n## Decisiones\n\n- 2026-01-01 — a\n\n## Pendiente\n\n- p\n")
        code, out = self.add("add-decision", "b", "--date", "2026-02-03")
        self.assertEqual((code, out.strip()), (0, "handoff: added 1 decision to docs/h.md"))
        self.assertEqual(self.read("docs/h.md"), "# B\n\n## Decisiones\n\n- 2026-01-01 — a\n- 2026-02-03 — b\n\n## Pendiente\n\n- p\n")

    def test_add_decision_creates_the_section_before_pending_or_at_the_end(self):
        self.use()
        self.log(self.LOG)
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        self.assertEqual(self.read("docs/h.md"), self.LOG.replace(
            "## Pendiente", "## Decisiones\n\n- 2026-02-03 — d\n\n## Pendiente"))
        self.log("# B\n\ntexto\n")
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        self.assertEqual(self.read("docs/h.md"), "# B\n\ntexto\n\n## Decisiones\n\n- 2026-02-03 — d\n")

    def test_add_decision_default_date_is_today(self):
        self.use()
        self.log(self.LOG)
        self.assertEqual(self.add("add-decision", "d")[0], 0)
        self.assertIn(f"- {datetime.date.today().isoformat()} — d\n", self.read("docs/h.md"))
        code, out = self.add("add-decision", "d", "--date", "2026-13-01")
        self.assertEqual(code, 2)
        self.assertIn("--date must be YYYY-MM-DD", out)

    def test_add_decision_into_a_new_separate_file(self):
        self.use(decisionsFile="docs/records/decisions.md")
        self.log(self.LOG)
        code, out = self.add("add-decision", "d", "--date", "2026-02-03")
        self.assertEqual((code, out.strip()), (0, "handoff: added 1 decision to docs/records/decisions.md"))
        self.assertEqual(self.read("docs/records/decisions.md"), "# Decisiones\n\n## Decisiones\n\n- 2026-02-03 — d\n")
        self.assertEqual(self.read("docs/h.md"), self.LOG)

    def test_english_log_gets_english_titles(self):
        self.use(decisionsFile="docs/records/decisions.md")
        self.log(self.LOG_EN)
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        self.assertEqual(self.read("docs/records/decisions.md"), "# Decisions\n\n## Decisions\n\n- 2026-02-03 — d\n")
        self.use()
        self.assertEqual(self.add("add-decision", "e", "--date", "2026-02-04")[0], 0)
        self.assertIn("## Decisions\n\n- 2026-02-04 — e\n\n## Pending", self.read("docs/h.md"))

    def test_add_decision_keeps_crlf_in_the_log(self):
        self.use()
        self.log(self.LOG.replace("\n", "\r\n"))
        self.assertEqual(self.add("add-decision", "d", "--date", "2026-02-03")[0], 0)
        raw = (self.p.work / "docs" / "h.md").read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertIn(b"## Decisiones\r\n\r\n- 2026-02-03 \xe2\x80\x94 d\r\n\r\n## Pendiente", raw)

    def test_add_pending_keeps_the_ending_of_each_line_in_a_mixed_file(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "")
        path = self.p.work / self.PENDING
        path.write_bytes(b"# P\n\n## Pendiente\r\n\r\n- a\r\n\n## Otra\n")
        self.assertEqual(self.add("add-pending", "x")[0], 0)
        self.assertEqual(path.read_bytes(), b"# P\n\n## Pendiente\r\n\r\n- a\r\n- x\r\n\n## Otra\n")

    def test_add_pending_keeps_the_blank_lines_at_the_end(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "")
        path = self.p.work / self.PENDING
        path.write_bytes(b"## Pendiente\r\n\r\n- a\r\n\r\n\r\n")
        self.assertEqual(self.add("add-pending", "x")[0], 0)
        self.assertEqual(path.read_bytes(), b"## Pendiente\r\n\r\n- a\r\n- x\r\n\r\n\r\n")

    def test_add_pending_to_a_file_without_a_final_newline(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "")
        path = self.p.work / self.PENDING
        path.write_bytes(b"## Pendiente\r\n\r\n- a")
        self.assertEqual(self.add("add-pending", "x")[0], 0)
        self.assertEqual(path.read_bytes(), b"## Pendiente\r\n\r\n- a\r\n- x\r\n")

    def lock_file(self, rel=None):
        common = self.p.git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
        return Path(common) / "gw" / "handoff.lock"

    def test_concurrent_add_pending_lose_no_item(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "## Pendiente\n\n- a\n")
        cmd = ["python3", str(self.p.scripts / "handoff.py"), "add-pending"]
        procs = [subprocess.Popen(cmd + [f"item{i}"], cwd=self.p.work, env=self.p.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True) for i in range(12)]
        outs = [(q.wait(), q.stdout.read()) for q in procs]
        self.assertEqual([c for c, _ in outs], [0] * 12, outs)
        text = self.read(self.PENDING)
        for i in range(12):
            self.assertEqual(text.count(f"- item{i}\n"), 1, text)

    def test_an_orphan_lock_file_does_not_block(self):
        self.use(pendingFile=self.PENDING)
        self.p.write(self.PENDING, "## Pendiente\n\n- a\n")
        lock = self.lock_file(self.PENDING)
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("12345\n")  # left by a run that died: nobody holds it
        code, out = self.add("add-pending", "x")
        self.assertEqual(code, 0, out)
        self.assertIn("- x\n", self.read(self.PENDING))

    def test_a_held_lock_fails_every_writing_command_after_lock_wait_naming_the_fix(self):
        import fcntl
        self.use(pendingFile=self.PENDING, handoff={"lockWait": 0})
        self.p.write(self.PENDING, "## Pendiente\n\n- a\n")
        self.log(self.LOG.replace("- viejo", "- [ ] `0.8` viejo"))
        before = (self.read(self.PENDING), self.read("docs/h.md"))
        lock = self.lock_file()
        lock.parent.mkdir(parents=True, exist_ok=True)
        with open(lock, "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            for cmd in (("add-pending", "x"), ("add-decision", "d"), ("move-pending",), ("done", "x"),
                        ("archive",)):
                with self.subTest(cmd=cmd[0]):
                    code, out = self.add(*cmd)
                    self.assertEqual(code, 2, out)
                    self.assertIn("another handoff.py holds the lock", out)
                    self.assertIn(f"raise handoff.lockWait in .claude/gw.json, and rerun: python3", out)
                    self.assertIn(f"handoff.py {cmd[0]}", out)
        self.assertEqual((self.read(self.PENDING), self.read("docs/h.md")), before)
        self.assertEqual(self.add("add-pending", "x")[0], 0)  # released: it goes through

    def load_handoff(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("handoff_under_test", ROOT / "scripts" / "handoff.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def fake_ctx(self, mod, **config):
        from types import SimpleNamespace
        return SimpleNamespace(root=self.p.work, log="docs/h.md", config=dict(BASE_CONFIG, **config))

    def test_a_file_system_without_flock_goes_without_lock_and_says_so(self):
        import errno
        import fcntl
        import io
        from contextlib import redirect_stderr
        from unittest import mock
        mod, err = self.load_handoff(), io.StringIO()
        ctx = self.fake_ctx(mod, handoff={"lockWait": 30})
        with mock.patch.object(fcntl, "flock", side_effect=OSError(errno.ENOLCK, "No locks available")):
            started = __import__("time").monotonic()
            with redirect_stderr(err), mod.write_lock(ctx, "add-pending"):
                ran = True
        self.assertTrue(ran)
        self.assertLess(__import__("time").monotonic() - started, 5)  # it did not wait lockWait for a held lock
        self.assertIn("cannot lock", err.getvalue())
        self.assertIn("add-pending runs without a lock", err.getvalue())
        self.assertNotIn("holds the lock", err.getvalue())

    def test_without_git_there_is_no_lock_and_no_traceback(self):
        import io
        from contextlib import redirect_stderr
        from types import SimpleNamespace
        mod, err = self.load_handoff(), io.StringIO()
        plain = Path(tempfile.mkdtemp(dir=self.p.work.parent)) / "nogit"
        plain.mkdir()
        ctx = SimpleNamespace(root=plain, log="h.md", config=dict(BASE_CONFIG))
        with mock_env_no_git(), redirect_stderr(err), mod.write_lock(ctx, "add-pending"):
            pass
        self.assertIn("is not in a git repository, so add-pending runs without a lock", err.getvalue())
        self.assertEqual(list(plain.iterdir()), [])  # nothing left beside the file

    def test_log_is_read_once_to_tell_the_language(self):
        from unittest import mock
        mod = self.load_handoff()
        self.use()
        self.log(self.LOG_EN)
        ctx = self.fake_ctx(mod)
        real, reads = Path.read_text, []

        def counting(path, *a, **kw):
            reads.append(path.name)
            return real(path, *a, **kw)

        with mock.patch.object(Path, "read_text", counting):
            self.assertTrue(mod.log_is_english(ctx))
            self.assertTrue(mod.log_is_english(ctx))
            self.assertTrue(mod.log_is_english(ctx))
        self.assertEqual(reads, ["h.md"])

    def test_preflight_strict_is_one_pass_with_the_check_strict(self):
        self.use(handoff={"doneItems": 1})
        self.log(self.LOG.replace("1. uno\n", "1. uno\n2. dos\n"))
        code, out = self.add("preflight")
        self.assertEqual(code, 0, out)
        self.assertIn("WARNING", out)
        code, out = self.add("preflight", "--strict")
        self.assertEqual(code, 1, out)
        self.assertNotIn("WARNING", out)

    def test_missing_log_fails_with_the_fix(self):
        self.use()
        code, out = self.add("add-decision", "d")
        self.assertEqual(code, 2)
        self.assertRegex(out, r"does not exist; fix `log` in \.claude/gw\.json and rerun: python3 \S+handoff\.py add-decision")


class HandoffPreflight(PlanRepo):
    """D61: `handoff.py preflight` runs, without pushing, the log checks of the pre-push."""

    def preflight(self, *args):
        return self.p.script("handoff.py", "--plan", self.PLAN, "preflight", *args)

    def test_passes_on_a_committed_log_dated_like_its_last_commit(self):
        self.assertEqual(self.preflight(), (0, ""))

    def test_old_updated_fails_against_today_when_the_log_is_edited(self):
        self.p.write(LOG, log_text(updated="2026-10-01"))
        code, out = self.preflight()
        today = datetime.date.today().isoformat()
        self.assertEqual(code, 1, out)
        self.assertIn(f"\"Updated\" says 2026-10-01 and the commit is from {today}", out)
        self.assertEqual(self.preflight("--date", "2026-10-01")[0], 0)

    def test_old_updated_fails_against_the_day_of_the_last_commit_that_changed_the_log(self):
        self.p.write(LOG, log_text().replace("| green |", "| red |"))  # a shared row: any branch may write it
        self.p.commit("log", env={"GIT_AUTHOR_DATE": "2026-10-23T12:00:00+0000",
                                  "GIT_COMMITTER_DATE": "2026-10-23T12:00:00+0000"})
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("\"Updated\" says 2026-10-21 and the commit is from 2026-10-23", out)

    def test_a_committed_log_asks_for_a_new_commit_not_to_rerun_the_commit(self):
        self.p.write(LOG, log_text().replace("| green |", "| " + "x" * 1601 + " |"))
        self.p.commit("a long Tests cell", env=dict(DAY, GW_SHARED_LOG="1"))
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("over the hard cap", out)
        self.assertIn(f"handoff: fix: edit {LOG} and make a new commit with the fix: git add {LOG} && git commit", out)
        self.assertNotIn("repeat the same commit", out)
        self.p.write(LOG, log_text(updated="2026-10-01"))  # being edited: the commit is still to come
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("repeat the same commit: git commit -m", out)
        self.assertNotIn("COMMIT_EDITMSG", out)

    def test_a_merge_does_not_move_the_day_of_the_log(self):
        self.p.branch("side", self.base)  # both sides change the log: the merge's log differs from each parent
        self.p.write(LOG, log_text().replace("1. nothing yet", "1. 2026-10-21 — side work"))
        self.p.commit("side log", env=dict(DAY, GW_SHARED_LOG="1"))
        self.p.git("checkout", "-q", "main")
        self.p.write(LOG, log_text().replace("| green |", "| red |"))
        self.p.commit("log", env=DAY)
        later = {"GIT_AUTHOR_DATE": "2026-10-25T12:00:00+0000", "GIT_COMMITTER_DATE": "2026-10-25T12:00:00+0000"}
        self.p.git("merge", "-q", "--no-ff", "--no-verify", "-m", "merge side", "side", env=later)
        self.assertEqual(self.preflight(), (0, ""))  # dated by the log's own commit (2026-10-21), not the merge

    def test_without_logrows_git_is_not_asked_for_the_date(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["logRows"] = False
        self.p.write(".claude/gw.json", json.dumps(cfg))
        real = shutil.which("git")
        fake = self.tmp / "fakebin"
        fake.mkdir()
        (fake / "git").write_text("#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in log|status) echo 'fake git: no' >&2; "
                                  f"exit 128 ;; esac; done\nexec {real} \"$@\"\n")
        (fake / "git").chmod(0o755)
        env = {"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"}
        self.assertEqual(self.p.script("handoff.py", "--plan", self.PLAN, "preflight", env=env), (0, ""))
        cfg["logRows"] = True  # with logRows the same git fails closed, naming --date
        self.p.write(".claude/gw.json", json.dumps(cfg))
        code, out = self.p.script("handoff.py", "--plan", self.PLAN, "preflight", env=env)
        self.assertEqual(code, 2, out)
        self.assertIn("git cannot read the state of docs/log.md (fake git: no)", out)
        self.assertIn("preflight --date YYYY-MM-DD", out)

    def test_an_id_the_protected_branch_took_for_another_task_fails(self):
        self.plan(self.START + "- [ ] **INS-3** the export\n", "main opens INS-3")
        self.p.git("push", "-q", "--no-verify", "origin", "main")
        self.p.branch("feat-a", self.base)
        self.plan(self.START + "- [ ] **INS-3** the form\n", "A opens INS-3")
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn('INS-3 is a new task on this branch ("the form") and on refs/remotes/origin/main ("the export")', out)
        self.assertIn("fix: renumber the task", out)

    def test_without_origin_main_the_clash_is_skipped_with_a_note(self):
        self.p.branch("feat-a", self.base)
        self.plan(self.START + "- [ ] **INS-3** the form\n", "A opens INS-3")
        self.p.git("update-ref", "-d", "refs/remotes/origin/main")
        code, out = self.preflight()
        self.assertEqual(code, 0, out)
        self.assertIn("no refs/remotes/origin/main here, so the task-id clash check is skipped", out)
        self.assertIn("git fetch origin main", out)
        self.p.write(LOG, log_text(updated="2026-10-01"))  # the log check still runs
        self.assertEqual(self.preflight()[0], 1)

    def test_without_logrows_only_the_log_size_rules_run(self):
        cfg = json.loads((self.p.work / ".claude" / "gw.json").read_text())
        cfg["logRows"] = False
        self.p.write(".claude/gw.json", json.dumps(cfg))
        self.p.git("update-ref", "-d", "refs/remotes/origin/main")
        self.p.write(LOG, log_text(updated="2026-10-01"))
        self.assertEqual(self.preflight(), (0, ""))
        self.p.write(LOG, log_text().replace("| green |", "| " + "x" * 1601 + " |"))
        code, out = self.preflight()
        self.assertEqual(code, 1, out)
        self.assertIn("over the hard cap (handoff.cellHardLimit = 1600;", out)


if __name__ == "__main__":
    unittest.main()
