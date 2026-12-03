"""scripts/harvest.py against a temporary project repository."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "harvest.py"


def setUpModule():
    # E29: harvest.py fails closed without a local list; these tests are about the report, so they have an empty one
    # (the Anonymized tests of the fail-closed path remove it).
    global _saved
    _saved = os.environ.get("GW_LOCAL_JSON")
    os.environ["GW_LOCAL_JSON"] = "{}"


def tearDownModule():
    if _saved is None:
        os.environ.pop("GW_LOCAL_JSON", None)
    else:
        os.environ["GW_LOCAL_JSON"] = _saved


def run(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True).stdout


def git(repo, *args):
    return run("git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args)


class Harvest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "proj"
        self.state = self.tmp / "state.json"
        (self.repo / ".claude" / "skills").mkdir(parents=True)
        git(self.tmp, "init", "-q", str(self.repo))
        # A copy of a workflow skill with an extra line, and a skill born in the project.
        ours = (ROOT / "skills" / "grilling" / "SKILL.md").read_text()
        (self.repo / ".claude/skills/grilling").mkdir()
        (self.repo / ".claude/skills/grilling/SKILL.md").write_text(ours + "\nA local improvement.\n")
        (self.repo / ".claude/skills/local-skill").mkdir()
        (self.repo / ".claude/skills/local-skill/SKILL.md").write_text(
            "---\nname: local-skill\ndescription: Born here.\n---\nBody\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "one")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def harvest(self):
        out = run("python3", str(SCRIPT), "--json", "--state", str(self.state), str(self.repo))
        return json.loads(out)[0]

    def test_first_harvest_reports_changed_and_new_skills(self):
        r = self.harvest()
        self.assertEqual([s["skill"] for s in r["skills_changed"]], ["grilling"])
        self.assertEqual(r["skills_changed"][0]["added"], 2)
        self.assertEqual([s["skill"] for s in r["skills_new"]], ["local-skill"])
        self.assertIn("retro", r["skills_missing"])

    def test_default_state_file_follows_proposals_dir_and_its_old_fallback(self):
        # --state is not given: the state file lives in the config's proposalsDir (here a project with its gw.json)
        proj = self.tmp / "work"
        (proj / ".claude").mkdir(parents=True)
        for rel in ("scripts", "schema", "skills", "templates", ".claude-plugin"):
            shutil.copytree(ROOT / rel, proj / rel, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        git(self.tmp, "init", "-q", str(proj))
        gw = proj / ".claude" / "gw.json"
        base = json.loads((ROOT / "templates" / "gw.json").read_text())
        for key in ("recordsDir", "proposalsDir"):
            base.pop(key, None)
        for keys, folder, expect in (({}, None, "docs/proposals"), ({}, "docs/propuestas", "docs/propuestas"),
                                     ({"proposalsDir": "x/ideas"}, "docs/propuestas", "x/ideas")):
            gw.write_text(json.dumps({**base, **keys}))
            if folder:
                (proj / folder).mkdir(parents=True, exist_ok=True)
                (proj / folder / "a.md").write_text("x\n")
            git(proj, "add", "-A")
            r = subprocess.run(["python3", str(proj / "scripts" / "harvest.py"), "--update-state", str(self.repo)],
                               capture_output=True, text=True, cwd=proj)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((proj / expect / "state.json").is_file(), (expect, r.stdout, r.stderr))
            shutil.rmtree(proj / "docs", ignore_errors=True)
            shutil.rmtree(proj / "x", ignore_errors=True)

    def test_the_old_estado_json_is_read_with_a_warning_and_renamed_on_update(self):
        proj = self.tmp / "work-old"
        (proj / ".claude").mkdir(parents=True)
        for rel in ("scripts", "schema", "skills", "templates", ".claude-plugin"):
            shutil.copytree(ROOT / rel, proj / rel, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        git(self.tmp, "init", "-q", str(proj))
        (proj / ".claude" / "gw.json").write_text((ROOT / "templates" / "gw.json").read_text())
        old = proj / "docs" / "proposals" / "estado.json"
        old.parent.mkdir(parents=True)
        old.write_text("{}\n")
        git(proj, "add", "-A")
        script = str(proj / "scripts" / "harvest.py")
        r = subprocess.run(["python3", script, "--json", str(self.repo)], capture_output=True, text=True, cwd=proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("estado.json is the old name of the state file", r.stderr)
        self.assertTrue(old.is_file())
        r = subprocess.run(["python3", script, "--update-state", str(self.repo)], capture_output=True, text=True,
                           cwd=proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("estado.json is the old name of the state file", r.stderr)
        self.assertFalse(old.exists())
        self.assertTrue((proj / "docs" / "proposals" / "state.json").is_file())
        status = git(proj, "status", "--short")  # the old name left the index too
        self.assertIn("docs/proposals/state.json", status)
        self.assertNotIn("estado.json", status)

    def test_after_update_state_only_new_work_is_reported(self):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.assertEqual(self.harvest()["history"], "nothing new since the last harvest")
        retro = self.repo / "docs" / "retro-2026-01-01-x.md"
        retro.parent.mkdir()
        retro.write_text("# Retro\n\n## For Galivelop-workflow\n\nCheck shallow clones.\n\n## Other\n\nlocal\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "two")
        r = self.harvest()
        self.assertEqual(len(r["commits"]), 1)
        self.assertEqual(r["skills_changed"], [], "unchanged files since the last harvest are not reported")
        self.assertEqual(r["retros"], ["retro-2026-01-01-1"])
        self.assertEqual(r["ideas"][0]["text"], "Check shallow clones.")

    def test_retro_file_pattern_of_the_project_names_its_retros(self):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs" / "look-back-1.md").write_text("# Look back\n")
        (self.repo / "docs" / "retro-2026-01-01-x.md").write_text("# Retro\n")
        (self.repo / ".claude").mkdir(exist_ok=True)
        cfg = json.loads((ROOT / "templates" / "gw.json").read_text())
        cfg["retro"] = {"filePattern": "(^|/)look-back-[^/]*\\.md$"}
        (self.repo / ".claude" / "gw.json").write_text(json.dumps(cfg))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "two")
        day = git(self.repo, "log", "-1", "--format=%cs", "--", "docs/look-back-1.md").strip()
        self.assertEqual(self.harvest()["retros"], [f"retro-{day}-1"])

    def commit_retros(self, *names):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        for n in names:
            f = self.repo / n
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("# Retro\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "retros")

    def test_retros_are_published_as_alias_not_by_file_name(self):
        self.commit_retros("docs/retro-2026-02-03-secret-topic.md", "docs/retro-2026-02-03-other.md",
                           "docs/retros/retro-2026-03-04-sub.md", "docs/retro-notes.md")
        day = git(self.repo, "log", "-1", "--format=%cs", "--", "docs/retro-notes.md").strip()
        r = self.harvest()
        self.assertEqual(sorted(r["retros"]), sorted(["retro-2026-02-03-1", "retro-2026-02-03-2", "retro-2026-03-04-1",
                                                      f"retro-{day}-1"]))
        self.assertNotIn("secret-topic", json.dumps(r))
        md = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertIn("`retro-2026-02-03-2`", md)
        self.assertNotIn("secret-topic", md)

    def test_retro_numbers_follow_the_sorted_real_paths(self):
        self.commit_retros("docs/retro-2026-02-03-b.md", "docs/retro-2026-02-03-a.md")
        self.assertEqual(self.harvest()["retros"], ["retro-2026-02-03-1", "retro-2026-02-03-2"])

    def test_no_retros_gives_an_empty_list(self):
        self.commit_retros("docs/notes.md")
        self.assertEqual(self.harvest()["retros"], [])

    def test_retro_alias_is_a_config_key_on_by_default(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import config
        self.assertEqual(config.harvest({})["retroAlias"], 1)
        self.assertEqual(config.harvest({"harvest": {"retroAlias": 0}})["retroAlias"], 0)

    def test_ideas_come_from_any_changed_md_not_only_retros(self):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        note = self.repo / "docs" / "registros" / "piloto.md"
        note.parent.mkdir(parents=True)
        note.write_text("# Piloto\n\n## For Galivelop-workflow\n\nF21: markers in base..local.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "pilot notes")
        r = self.harvest()
        self.assertEqual(r["retros"], [])
        self.assertEqual(r["ideas"], [{"path": "docs/registros/piloto.md", "text": "F21: markers in base..local."}])

    def test_ideas_come_from_workflow_proposal_lines_in_a_hand_off_log(self):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        log = self.repo / "docs" / "traspaso.md"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("# Traspaso\n\n## Pendiente\n\n- Arreglar el login.\n"
                       "- **Propuesta para el flujo:** que apply.py respete\n  los pasos propios del CI.\n"
                       "- Otra cosa local.\n\nProposal for the workflow: wait longer for the transcript.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "hand-off")
        r = self.harvest()
        self.assertEqual(r["ideas"], [
            {"path": "docs/traspaso.md",
             "text": "- **Propuesta para el flujo:** que apply.py respete\n  los pasos propios del CI."},
            {"path": "docs/traspaso.md", "text": "Proposal for the workflow: wait longer for the transcript."}])

    def commit_log(self, text, msg):
        log = self.repo / "docs" / "traspaso.md"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", msg)

    def harvest_after(self, first_text, second_text):
        """Commit first_text, record it as harvested, commit second_text and harvest again."""
        self.commit_log(first_text, "log one")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log(second_text, "log two")
        return self.harvest()

    def test_ideas_already_harvested_are_not_reported_again(self):
        old = ("# Traspaso\n\nEstado: uno\n\n- **Propuesta para el flujo:** vieja idea\n  con su continuacion.\n\n"
               "## Para Galivelop-workflow\n\nIdea de seccion antigua.\n")
        r = self.harvest_after(old, old.replace("Estado: uno", "Estado: dos"))
        self.assertEqual(r["ideas"], [], "the log changed, but neither idea did")

    OLD = "# T\n\nEstado: uno\n\n- Propuesta para el flujo: vieja idea\n  con continuacion.\n\nFin.\n"

    def harvest_moved(self, src, dst, new_text=None):
        """Commit OLD at src, record it, move it to dst (git mv, new_text if given) and harvest again."""
        f = self.repo / src
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(self.OLD)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "log one")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / dst).parent.mkdir(parents=True, exist_ok=True)
        git(self.repo, "mv", src, dst)
        if new_text is not None:
            (self.repo / dst).write_text(new_text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "move")
        return self.harvest()

    def test_a_pure_rename_does_not_repeat_its_ideas(self):
        r = self.harvest_moved("docs/traspaso.md", "docs/handoff.md")
        self.assertEqual(r["ideas"], [], "the idea was harvested under the old name")

    def test_a_rename_with_changes_reports_only_the_new_idea(self):
        new = self.OLD.replace("Estado: uno", "Estado: dos") + "\nProposal for the workflow: a new one.\n"
        r = self.harvest_moved("docs/traspaso.md", "docs/handoff.md", new)
        self.assertEqual(r["ideas"], [{"path": "docs/handoff.md", "text": "Proposal for the workflow: a new one."}])

    def test_a_move_to_another_folder_does_not_repeat_its_ideas(self):
        r = self.harvest_moved("docs/traspaso.md", "docs/archive/2026/traspaso.md")
        self.assertEqual(r["ideas"], [])

    def test_paths_with_spaces_are_followed_through_a_rename(self):
        r = self.harvest_moved("docs/mi traspaso.md", "docs/otro sitio/su traspaso.md")
        self.assertEqual(r["ideas"], [])
        new = self.OLD + "\nProposal for the workflow: spaced.\n"
        (self.repo / "docs/otro sitio/su traspaso.md").write_text(new)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "more")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.assertEqual(self.harvest()["ideas"], [], "recorded, nothing new")

    def test_a_rewritten_file_that_git_does_not_see_as_moved_counts_all_its_ideas(self):
        new = "# Otro\n\nProposal for the workflow: entirely different.\n"
        r = self.harvest_moved("docs/traspaso.md", "docs/handoff.md", new)
        self.assertEqual(r["ideas"], [{"path": "docs/handoff.md", "text": "Proposal for the workflow: entirely different."}])

    def test_an_idea_cut_by_the_length_limit_says_so(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("harvest_mod", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.sizes(), {"ideaChars": 2000, "commitsShown": 30, "retroAlias": 1}, "the defaults are today's literals")
        exact = "x" * 2000
        self.assertEqual(mod.clip(exact), exact, "exactly at the limit is not cut")
        cut = mod.clip(exact + "y")
        self.assertEqual(len(cut), 2000)
        self.assertTrue(cut.endswith("\u2026 (truncated)"), cut[-30:])

    def test_the_harvest_key_sets_the_idea_length_and_the_commits_listed(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("harvest_mod2", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.sizes = lambda: {"ideaChars": 100, "commitsShown": 2}
        cut = mod.clip("y" * 101)
        self.assertEqual(len(cut), 100)
        self.assertTrue(cut.endswith("\u2026 (truncated)"), cut[-30:])
        report = {"repo": "r", "path": "/p", "head": "h" * 12, "last": None, "uses_gw_json": True, "history": "ok",
                  "upstream": "origin/main", "behind": None, "commits": ["a1", "b2", "c3"]}
        text = mod.markdown(dict(report, ideas=[], skills_changed=[], skills_older=[], skills_new=[], scripts_changed=[],
                                 scripts_older=[], retros=[], skills_missing=[]))
        self.assertIn("  - b2", text)
        self.assertNotIn("  - c3", text)

    def test_a_long_idea_in_a_report_ends_in_truncated(self):
        r = self.harvest_after("# T\n", "# T\n\nProposal for the workflow: " + "z" * 2500 + "\n")
        self.assertEqual(len(r["ideas"][0]["text"]), 2000)
        self.assertTrue(r["ideas"][0]["text"].endswith("\u2026 (truncated)"))

    def test_only_the_idea_lines_added_since_the_last_harvest_are_reported(self):
        old = "# Traspaso\n\n- **Propuesta para el flujo:** vieja idea\n\nEstado: uno\n"
        new = old + "\nProposal for the workflow: a new one.\n"
        r = self.harvest_after(old, new)
        self.assertEqual(r["ideas"], [{"path": "docs/traspaso.md", "text": "Proposal for the workflow: a new one."}])

    def test_an_edited_continuation_line_reports_its_whole_proposal(self):
        old = "# T\n\n- Propuesta para el flujo: que haga X\n  y luego Y.\n\nOtra cosa.\n"
        r = self.harvest_after(old, old.replace("y luego Y.", "y luego Z."))
        self.assertEqual(r["ideas"], [{"path": "docs/traspaso.md",
                                       "text": "- Propuesta para el flujo: que haga X\n  y luego Z."}])

    def test_an_edited_section_is_reported_once_and_its_proposal_line_is_not_repeated(self):
        old = ("# T\n\n## Para Galivelop-workflow\n\n- Propuesta para el flujo: A\n\nTexto.\n\n## Otra\n\nlocal\n")
        r = self.harvest_after(old, old.replace("Texto.", "Texto cambiado."))
        self.assertEqual(len(r["ideas"]), 1, r["ideas"])
        self.assertIn("Propuesta para el flujo: A", r["ideas"][0]["text"])
        self.assertIn("Texto cambiado.", r["ideas"][0]["text"])
        self.assertNotIn("local", r["ideas"][0]["text"])

    def test_a_proposal_line_inside_a_section_is_reported_once_on_the_first_harvest(self):
        self.commit_log("# T\n\n## For Galivelop-workflow\n\nProposal for the workflow: only once.\n", "log")
        r = self.harvest()
        self.assertEqual(r["ideas"], [{"path": "docs/traspaso.md",
                                       "text": "Proposal for the workflow: only once."}])

    def test_an_entry_moved_to_an_archive_file_does_not_repeat_its_ideas(self):
        old = self.OLD + "\n## Old entry\n\n- Propuesta para el flujo: archivada\n"
        self.commit_log(old, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / "docs/archive.md").write_text("# Archive\n\n- Propuesta para el flujo: archivada\n")
        self.commit_log(old.replace("- Propuesta para el flujo: archivada\n", ""), "archive")
        self.assertEqual(self.harvest()["ideas"], [], "moved text is not new; the new file counts only new lines")

    def test_a_git_grep_line_number_config_does_not_defeat_the_filter(self):
        old = self.OLD + "\n## Old entry\n\n- Propuesta para el flujo: archivada\n"
        self.commit_log(old, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        git(self.repo, "config", "grep.lineNumber", "true")
        git(self.repo, "config", "grep.column", "true")
        (self.repo / "docs/archive.md").write_text("- Propuesta para el flujo: archivada\n")
        self.commit_log(old.replace("- Propuesta para el flujo: archivada\n", ""), "archive")
        self.assertEqual(self.harvest()["ideas"], [])

    def test_crlf_in_the_old_file_still_matches(self):
        old = "# T\r\n\r\n- Propuesta para el flujo: archivada\r\n"
        self.commit_log(old, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / "docs/archive.md").write_text("- Propuesta para el flujo: archivada\n")
        self.commit_log("# T\n", "archive")
        self.assertEqual(self.harvest()["ideas"], [])

    def test_a_failed_git_grep_adds_a_warning_to_the_report(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import harvest as h
        self.commit_log(self.OLD, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log(self.OLD + "\n- Propuesta para el flujo: otra\n", "more")
        last = json.loads(self.state.read_text())
        orig, h.old_lines = h.old_lines, lambda repo, base: None
        try:
            report = h.harvest(self.repo, last)
        finally:
            h.old_lines = orig
        self.assertIn("git grep failed", report["history"])
        self.assertEqual(len(report["ideas"]), 1)

    def test_a_truncated_idea_is_never_dropped_as_old(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import harvest as h
        self.assertEqual(len(h.not_old([{"path": "a", "text": "x " + h.TRUNCATED}], {"x \u2026 (truncated)": {"b"}, "x": {"b"}})), 1)

    def test_an_idea_that_is_new_in_an_archive_file_is_reported(self):
        self.commit_log(self.OLD, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / "docs/archive.md").write_text("# A\n\n- Propuesta para el flujo: de verdad nueva\n")
        self.commit_log(self.OLD, "archive")
        self.assertEqual(len(self.harvest()["ideas"]), 1)

    def test_a_heading_added_over_lines_of_the_same_file_is_a_new_idea(self):
        old = "# T\n\n- usar menos tokens en las retros\n"
        self.commit_log(old, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log("# T\n\n## For Galivelop-workflow\n\n- usar menos tokens en las retros\n", "heading")
        self.assertEqual(len(self.harvest()["ideas"]), 1, "its lines were in its own file, not moved from another")

    def test_a_base_without_markdown_gives_no_grep_warning(self):
        (self.repo / "a.txt").write_text("x\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "txt")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log("# T\n\n- Propuesta para el flujo: nueva\n", "log")
        (self.repo / "docs/otro.md").write_text("- Propuesta para el flujo: otra\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "otro")
        report = self.harvest()
        self.assertEqual(len(report["ideas"]), 2)
        self.assertNotIn("git grep failed", report["history"])

    def test_old_lines_runs_once_when_git_grep_fails(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import harvest as h
        self.commit_log(self.OLD, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        (self.repo / "docs/otro.md").write_text("- Propuesta para el flujo: otra\n")
        self.commit_log(self.OLD + "\n- Propuesta para el flujo: mas\n", "more")
        calls = []
        orig, h.old_lines = h.old_lines, lambda repo, base: calls.append(base)
        try:
            report = h.harvest(self.repo, json.loads(self.state.read_text()))
        finally:
            h.old_lines = orig
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["history"].count("git grep failed"), 1)

    def test_a_line_only_deleted_reports_nothing(self):
        self.commit_log(self.OLD, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log("# T\n\nFin.\n", "cut")
        self.assertEqual(self.harvest()["ideas"], [])

    def test_an_empty_range_reports_no_ideas(self):
        self.commit_log(self.OLD, "log")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.assertEqual(self.harvest()["ideas"], [])

    def test_a_new_file_reports_all_its_ideas(self):
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        self.commit_log("# T\n\n- Propuesta para el flujo: nueva\n", "log")
        self.assertEqual(len(self.harvest()["ideas"]), 1)

    def test_tab_indented_continuation_lines_are_kept(self):
        self.commit_log("# T\n\n\t- Propuesta para el flujo: que haga X\n\t\ty luego Y.\n\t\totra linea.\n\n\tFuera.\n", "log")
        self.assertEqual(self.harvest()["ideas"], [{
            "path": "docs/traspaso.md",
            "text": "- Propuesta para el flujo: que haga X\n\t\ty luego Y.\n\t\totra linea."}])

    def test_a_log_that_is_not_utf8_does_not_break_the_harvest(self):
        log = self.repo / "docs" / "traspaso.md"
        log.parent.mkdir(parents=True)
        log.write_bytes("# Traspaso\n\nEstado: café\n".encode("latin-1"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "log one")
        run("python3", str(SCRIPT), "--update-state", "--state", str(self.state), str(self.repo))
        log.write_bytes("# Traspaso\n\nEstado: café dos\n\n- Propuesta para el flujo: nueva\n".encode("latin-1"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "log two")
        self.assertEqual(self.harvest()["ideas"], [{"path": "docs/traspaso.md",
                                                    "text": "- Propuesta para el flujo: nueva"}])

    def test_a_colored_diff_config_does_not_hide_new_ideas(self):
        git(self.repo, "config", "color.diff", "always")
        r = self.harvest_after("# T\n\nEstado: uno\n", "# T\n\nEstado: uno\n\n- Propuesta para el flujo: nueva\n")
        self.assertEqual(r["ideas"], [{"path": "docs/traspaso.md", "text": "- Propuesta para el flujo: nueva"}])

    def test_a_diff_without_hunks_counts_the_whole_file(self):
        (self.repo / ".gitattributes").write_text("*.md binary\n")
        r = self.harvest_after("# T\n\nEstado: uno\n", "# T\n\nEstado: dos\n\n- Propuesta para el flujo: nueva\n")
        self.assertEqual(r["ideas"], [{"path": "docs/traspaso.md", "text": "- Propuesta para el flujo: nueva"}])

    def track_origin(self):
        """Give the project a remote with main as its upstream; return a second clone that can push to it."""
        origin = self.tmp / "origin.git"
        git(self.tmp, "init", "-q", "--bare", str(origin))
        git(self.repo, "remote", "add", "origin", str(origin))
        git(self.repo, "push", "-q", "-u", "origin", "HEAD:refs/heads/main")
        git(self.repo, "branch", "-q", "--set-upstream-to=origin/main")
        other = self.tmp / "other"
        git(self.tmp, "clone", "-q", "-b", "main", str(origin), str(other))
        return other

    def push_newer(self, other):
        (other / "new.txt").write_text("x\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", "newer")
        git(other, "push", "-q", "origin", "HEAD:main")
        git(self.repo, "fetch", "-q", "origin")

    def test_a_clone_behind_its_upstream_is_flagged(self):
        self.push_newer(self.track_origin())
        r = self.harvest()
        self.assertEqual(r["behind"], {"ref": "origin/main", "commits": 1, "diverged": False})
        out = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertIn("behind `origin/main`: 1 commit(s) behind it", out)
        self.assertIn("merge --ff-only @{upstream}`, only if it has no local work) or harvest a fresh clone", out)

    def test_a_diverged_clone_is_flagged(self):
        self.push_newer(self.track_origin())
        (self.repo / "local.txt").write_text("y\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "local")
        r = self.harvest()
        self.assertEqual(r["behind"], {"ref": "origin/main", "commits": 1, "diverged": True})
        out = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertIn("diverged from `origin/main`", out)

    def test_no_upstream_is_reported(self):
        origin = self.tmp / "origin.git"
        git(self.tmp, "init", "-q", "--bare", str(origin))
        git(self.repo, "remote", "add", "origin", str(origin))
        git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/main")
        git(self.repo, "remote", "set-head", "origin", "main")
        r = self.harvest()
        self.assertIsNone(r["upstream"])
        self.assertIsNone(r["behind"])
        out = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertIn("no upstream: cannot tell whether the clone is up to date", out)

    def test_up_to_date_clone_is_not_flagged(self):
        self.track_origin()
        r = self.harvest()
        self.assertEqual(r["upstream"], "origin/main")
        self.assertIsNone(r["behind"])
        out = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertNotIn("WARNING", out)

    def test_unknown_last_commit_falls_back_to_full_scan(self):
        self.state.write_text(json.dumps({"proj": "0" * 40}))
        r = self.harvest()
        self.assertIn("not in this clone", r["history"])
        self.assertTrue(r["skills_changed"])

    def test_an_older_workflow_copy_is_not_a_project_change(self):
        # A workflow repo of its own (CI clones are shallow): grilling and reviewed.sh with two commits each.
        wf = self.tmp / "wf"
        shutil.copytree(ROOT / "scripts", wf / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "schema", wf / "schema")  # config.py reads the defaults (retro.filePattern) from it
        (wf / "skills" / "grilling").mkdir(parents=True)
        skill = (ROOT / "skills" / "grilling" / "SKILL.md").read_text()
        git(self.tmp, "init", "-q", str(wf))
        (wf / "skills/grilling/SKILL.md").write_text(skill + "\nOld line.\n")
        (wf / "scripts/reviewed.sh").write_text("echo old\n")
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "old")
        (wf / "skills/grilling/SKILL.md").write_text(skill)
        (wf / "scripts/reviewed.sh").write_text("echo new\n")
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "new")
        old_sha = git(wf, "rev-parse", "--short=7", "HEAD~1").strip()
        # The project: grilling as the old commit had it (frontmatter aside), and the old reviewed.sh.
        (self.repo / ".claude/skills/grilling/SKILL.md").write_text(skill + "\nOld line.\n")
        (self.repo / "reviewed.sh").write_text("echo old\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "older copies")
        out = run("python3", str(wf / "scripts" / "harvest.py"), "--json", "--state", str(self.state), str(self.repo))
        r = json.loads(out)[0]
        self.assertEqual(r["skills_changed"], [])
        self.assertEqual([(s["skill"], s["matches"]) for s in r["skills_older"]], [("grilling", old_sha)])
        self.assertEqual(r["scripts_changed"], [])
        self.assertEqual([(s["script"], s["matches"]) for s in r["scripts_older"]], [("reviewed.sh", old_sha)])
        out = run("python3", str(wf / "scripts" / "harvest.py"), "--state", str(self.state), str(self.repo))
        self.assertIn("Older workflow copies (not project changes)", out)

    def install_skill(self, name, body_suffix="", source=None):
        """A project copy of workflow skill `source` (default: the same name) under .claude/skills/<name>."""
        text = (ROOT / "skills" / (source or name) / "SKILL.md").read_text()
        (self.repo / ".claude/skills" / name).mkdir(parents=True, exist_ok=True)
        (self.repo / ".claude/skills" / name / "SKILL.md").write_text(text + body_suffix)

    def test_every_pre_a8_skill_name_is_the_current_skill_not_a_new_one(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        from apply import OLD_SKILLS
        self.assertTrue(OLD_SKILLS)
        for old, new in OLD_SKILLS.items():
            with self.subTest(old=old):
                self.install_skill(old, source=new)  # same body: nothing to report
                git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", f"old {old}")
                r = self.harvest()
                self.assertNotIn(old, [s["skill"] for s in r["skills_new"]])
                self.assertNotIn(old, [s["skill"] for s in r["skills_changed"]])
                self.assertNotIn(new, r["skills_missing"])
                self.install_skill(old, "\nA local line.\n", source=new)  # a real edit still shows, as a change
                git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", f"edit {old}")
                r = self.harvest()
                self.assertIn(old, [s["skill"] for s in r["skills_changed"]])
                self.assertNotIn(old, [s["skill"] for s in r["skills_new"]])

    def test_an_unknown_skill_name_is_still_born_in_the_project(self):
        self.install_skill("selectorx", source="gw-selector")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "unknown")
        r = self.harvest()
        self.assertIn("selectorx", [s["skill"] for s in r["skills_new"]])
        self.assertIn("local-skill", [s["skill"] for s in r["skills_new"]])

    def test_a_pre_a8_script_name_is_compared_only_under_the_flow_scripts_folder(self):
        gw = self.repo / ".claude/gw/scripts"
        gw.mkdir(parents=True)
        (gw / "recuperar.py").write_text("print('mine')\n")
        (gw / "recoger.py").write_text("x\n")  # old name of harvest.py: harvest never compares itself
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "bitacora.py").write_text("own script\n")  # the project's own file, same Spanish name
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "scripts")
        r = self.harvest()
        names = [(s["script"], s["path"]) for s in r["scripts_changed"]]
        self.assertIn(("recover.py", ".claude/gw/scripts/recuperar.py"), names)
        self.assertNotIn("harvest.py", [n for n, _ in names])
        self.assertNotIn("handoff.py", [n for n, _ in names])

    def side_workflow(self, ref_cmd):
        """A workflow repo whose main lacks the project's "Side." text; it lives on a side branch given by ref_cmd."""
        wf = self.tmp / "wf"
        shutil.copytree(ROOT / "scripts", wf / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "schema", wf / "schema")  # config.py reads the defaults (retro.filePattern) from it
        (wf / "skills" / "grilling").mkdir(parents=True)
        skill = (ROOT / "skills" / "grilling" / "SKILL.md").read_text()
        git(self.tmp, "init", "-q", "-b", "main", str(wf))
        (wf / "skills/grilling/SKILL.md").write_text(skill + "\nBase.\n")
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "base")
        git(wf, "checkout", "-qb", "agent/side")
        (wf / "skills/grilling/SKILL.md").write_text(skill + "\nSide.\n")
        git(wf, "commit", "-qam", "side")
        sha = git(wf, "rev-parse", "--short=7", "HEAD").strip()
        ref_cmd(wf)
        git(wf, "checkout", "-q", "main")
        (wf / "skills/grilling/SKILL.md").write_text(skill)
        git(wf, "commit", "-qam", "main")
        (self.repo / ".claude/skills/grilling/SKILL.md").write_text(skill + "\nSide.\n")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "side copy")
        r = json.loads(run("python3", str(wf / "scripts" / "harvest.py"), "--json", "--state", str(self.state),
                           str(self.repo)))[0]
        return r, sha

    def test_a_copy_from_a_tagged_commit_outside_the_current_line_is_an_older_copy(self):
        r, sha = self.side_workflow(lambda wf: git(wf, "tag", "v9.9.9"))
        self.assertEqual(r["skills_changed"], [])
        self.assertEqual([(s["skill"], s["matches"]) for s in r["skills_older"]], [("grilling", sha)])

    def test_a_commit_only_on_an_unpublished_agent_branch_does_not_hide_a_project_edit(self):
        r, _ = self.side_workflow(lambda wf: None)
        self.assertEqual([s["skill"] for s in r["skills_changed"]], ["grilling"])
        self.assertEqual(r["skills_older"], [])

    def test_a_shallow_workflow_clone_stops_with_the_command_that_fixes_it(self):
        wf = self.tmp / "wf"
        shutil.copytree(ROOT / "scripts", wf / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "schema", wf / "schema")  # config.py reads the defaults (retro.filePattern) from it
        git(self.tmp, "init", "-q", "-b", "main", str(wf))
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "one")
        (wf / "extra.txt").write_text("x\n")
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "two")
        shallow = self.tmp / "shallow"
        git(self.tmp, "clone", "-q", "--depth", "1", f"file://{wf}", str(shallow))
        p = subprocess.run(["python3", str(shallow / "scripts" / "harvest.py"), "--state", str(self.state),
                            str(self.repo)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("is a shallow clone", p.stderr)
        self.assertIn("git -C", p.stderr)
        self.assertIn("fetch --unshallow origin", p.stderr)

    def test_an_old_name_copy_beside_the_new_one_is_still_compared(self):
        self.install_skill("gw-selector")
        self.install_skill("selector", "\nMy own edit.\n", source="gw-selector")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "both")
        r = self.harvest()
        item = [s for s in r["skills_changed"] if s["skill"] == "selector"]
        self.assertEqual(len(item), 1)
        self.assertIn("beside", item[0]["note"])
        self.assertNotIn("selector", [s["skill"] for s in r["skills_new"]])

    def test_an_old_name_copy_is_matched_against_the_history_under_the_old_name(self):
        wf = self.tmp / "wf"
        shutil.copytree(ROOT / "scripts", wf / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "schema", wf / "schema")  # config.py reads the defaults (retro.filePattern) from it
        skill = (ROOT / "skills" / "gw-selector" / "SKILL.md").read_text()
        git(self.tmp, "init", "-q", "-b", "main", str(wf))
        (wf / "skills/selector").mkdir(parents=True)
        (wf / "skills/selector/SKILL.md").write_text(skill + "\nOld wording.\n")
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "old")
        sha = git(wf, "rev-parse", "--short=7", "HEAD").strip()
        git(wf, "rm", "-rq", "skills/selector")
        (wf / "skills/gw-selector").mkdir(parents=True)
        (wf / "skills/gw-selector/SKILL.md").write_text(skill)
        git(wf, "add", "-A"); git(wf, "commit", "-qm", "renamed")
        self.install_skill("selector", "\nOld wording.\n", source="gw-selector")
        git(self.repo, "add", "-A"); git(self.repo, "commit", "-qm", "old copy")
        r = json.loads(run("python3", str(wf / "scripts" / "harvest.py"), "--json", "--state", str(self.state),
                           str(self.repo)))[0]
        self.assertEqual([s for s in r["skills_changed"] if s["skill"] == "selector"], [])
        self.assertEqual([(s["skill"], s["matches"]) for s in r["skills_older"] if s["skill"] == "selector"],
                         [("selector", sha)])

    def test_diff_accepts_the_pre_a8_skill_name(self):
        self.install_skill("selector", "\nMy own edit.\n", source="gw-selector")
        out = run("python3", str(SCRIPT), "--diff", "selector", str(self.repo))
        self.assertIn("skills/gw-selector/SKILL.md", out)
        self.assertIn("+My own edit.", out)

    def test_project_edits_say_how_to_see_them(self):
        out = run("python3", str(SCRIPT), "--state", str(self.state), str(self.repo))
        self.assertIn("matches no earlier workflow copy, so local edits", out)
        self.assertIn("harvest.py --diff grilling", out)


class AnonymizedProject(unittest.TestCase):
    """A workflow copy and a project whose name is private (no tests of its own)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # A workflow copy of its own: harvest.py reads the local file of the repo it lives in.
        self.wf = self.tmp / "wf"
        for rel in ("scripts", "schema", "skills"):
            shutil.copytree(ROOT / rel, self.wf / rel, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        (self.wf / ".claude").mkdir()
        self.script = str(self.wf / "scripts" / "harvest.py")
        self.state = self.tmp / "state.json"
        # The project: its folder, origin, a skill edit and a retro idea all carry the private name.
        self.repo = self.tmp / "Secret_App"
        (self.repo / ".claude/skills/grilling").mkdir(parents=True)
        git(self.tmp, "init", "-q", str(self.repo))
        git(self.repo, "remote", "add", "origin", "git@github.com:someone/secret-app.git")
        ours = (ROOT / "skills" / "grilling" / "SKILL.md").read_text()
        (self.repo / ".claude/skills/grilling/SKILL.md").write_text(ours + "\nTuned for SECRET APP.\n")
        (self.repo / "docs").mkdir()
        (self.repo / "docs/retro-x.md").write_text("# Retro\n\n## For Galivelop-workflow\n\nIn secret app, "
                                                    "check shallow clones.\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "secret-app: first")
        self.head = git(self.repo, "rev-parse", "HEAD").strip()

    def local(self, data):
        (self.wf / ".claude" / "gw.local.json").write_text(json.dumps(data))

    def harvest(self, *args, env=None):
        """`env` replaces the extra variables: {} = none, so no GW_LOCAL_JSON (the module sets an empty list)."""
        run_env = dict(os.environ)
        if env is not None:
            run_env.pop("GW_LOCAL_JSON", None)
            run_env.update(env)
        return subprocess.run(["python3", self.script, "--state", str(self.state), *args, str(self.repo)],
                              capture_output=True, text=True, env=run_env)


class Anonymized(AnonymizedProject):
    """E3: with `anonymize` in the workflow repo's .claude/gw.local.json, private projects come out as their alias.
    Made-up names only (secret-app, Jane Roe)."""

    def test_everything_printed_carries_the_alias(self):
        self.local({"anonymize": {"Secret App": "private-project-1"}})
        r = self.harvest("--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        report = json.loads(r.stdout)[0]
        self.assertEqual(report["repo"], "someone/private-project-1")
        self.assertTrue(report["path"].endswith("/private-project-1"), report["path"])
        self.assertIn("In private-project-1, check shallow clones.", report["ideas"][0]["text"])
        self.assertEqual(report["commits"], [])  # first harvest
        self.assertNotRegex(r.stdout, r"(?i)secret")
        r = self.harvest()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("## someone/private-project-1", r.stdout)
        self.assertNotRegex(r.stdout, r"(?i)secret")
        r = self.harvest("--diff", "grilling")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("+Tuned for private-project-1.", r.stdout)
        self.assertNotRegex(r.stdout, r"(?i)secret")

    def test_the_state_records_the_alias_and_finds_it(self):
        self.local({"anonymize": {"secret-app": "private-project-1"}})
        r = self.harvest("--update-state")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(self.state.read_text()), {"someone/private-project-1": self.head})
        report = json.loads(self.harvest("--json").stdout)[0]
        self.assertEqual(report["history"], "nothing new since the last harvest")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "Secret_App: second")
        report = json.loads(self.harvest("--json").stdout)[0]
        self.assertRegex(report["commits"][0], r"^[0-9a-f]+ private-project-1: second$")

    def test_an_old_real_id_in_the_state_is_found_and_migrated(self):
        self.local({"anonymize": {"secret-app": "private-project-1"}})
        self.state.write_text(json.dumps({"someone/secret-app": self.head, "other/x": "0" * 40}))
        report = json.loads(self.harvest("--json").stdout)[0]
        self.assertEqual(report["last"], self.head)
        self.assertEqual(report["history"], "nothing new since the last harvest")
        r = self.harvest("--update-state")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(self.state.read_text()),
                         {"someone/private-project-1": self.head, "other/x": "0" * 40})

    def test_a_private_name_with_no_alias_is_refused(self):
        # Jane Roe has no alias: the report naming her is not printed, nor the state written.
        (self.repo / "docs/retro-x.md").write_text("## For Galivelop-workflow\n\nAsk jane_roe.\n")
        git(self.repo, "commit", "-qam", "two")
        self.local({"privateNames": ["Jane Roe"], "anonymize": {"secret-app": "private-project-1"}})
        r = self.harvest("--json")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(json.loads(r.stdout), [])
        self.assertIn("mentions private names with no alias (jane_roe)", r.stderr)
        self.assertIn("add each to anonymize in .claude/gw.local.json", r.stderr)
        # The project id alone is clean, so the state can be recorded; a project id with no alias cannot.
        self.assertEqual(self.harvest("--update-state").returncode, 0)
        self.state.unlink()
        self.local({"privateNames": ["secret app"]})
        r = self.harvest("--update-state")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mentions private names with no alias (secret-app)", r.stderr)
        self.assertIn("state not updated", r.stderr)
        self.assertFalse(self.state.exists())

    def test_a_malformed_local_file_fails_closed(self):
        self.local({"anonymize": {"secret-app": "project-one"}})
        r = self.harvest("--json")
        self.assertEqual(r.returncode, 2)
        self.assertIn("'anonymize' must map non-empty names to aliases private-project-N", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_without_a_list_it_fails_closed_naming_both_fixes(self):
        r = self.harvest("--json", env={})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertIn("no local list", r.stderr)
        self.assertIn(".claude/gw.local.json", r.stderr)
        self.assertIn("GW_LOCAL_JSON", r.stderr)
        self.assertNotRegex(r.stderr, r"(?i)secret")
        r = self.harvest("--json", env={"GW_LOCAL_JSON": "  "})  # an empty variable is no list
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no local list", r.stderr)

    def test_the_environment_variable_anonymizes_and_the_file_wins(self):
        env = {"GW_LOCAL_JSON": json.dumps({"anonymize": {"Secret App": "private-project-1"}})}
        r = self.harvest("--json", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)[0]["repo"], "someone/private-project-1")
        self.local({"anonymize": {"Secret App": "private-project-7"}})
        r = self.harvest("--json", env=env)
        self.assertEqual(json.loads(r.stdout)[0]["repo"], "someone/private-project-7")

    def test_a_malformed_environment_variable_fails_closed(self):
        r = self.harvest("--json", env={"GW_LOCAL_JSON": "{nope"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("$GW_LOCAL_JSON: invalid JSON", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_require_names_never_prints_without_a_list(self):
        config = json.loads((ROOT / ".claude" / "gw.json").read_text())
        config["privateCheck"] = {"requireNames": "never"}
        git(self.tmp, "init", "-q", str(self.wf))  # config.py reads the config of a git root
        (self.wf / ".claude" / "gw.json").write_text(json.dumps(config))
        r = self.harvest("--json", env={})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)[0]["repo"], "someone/secret-app")

class PrivateOwner(AnonymizedProject):
    """E129: an aliased project of an account that is itself private is published as the alias alone. Made-up names."""

    NAMES = {"privateNames": ["jane-roe"], "anonymize": {"secret-app": "private-project-1"}}

    def setUp(self):
        super().setUp()
        git(self.repo, "remote", "set-url", "origin", "https://github.com/Jane-Roe/Secret-App.git")

    def update(self):
        r = self.harvest("--update-state")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(self.state.read_text())

    def found(self):
        r = self.harvest("--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotRegex(r.stdout, r"(?i)jane|secret")
        report = json.loads(r.stdout)[0]
        self.assertEqual(report["repo"], "private-project-1")
        return report

    def test_the_report_and_a_new_state_carry_the_alias_without_the_account(self):
        self.local(self.NAMES)
        self.assertIsNone(self.found()["last"])
        self.assertEqual(self.update(), {"private-project-1": self.head})
        self.assertEqual(self.found()["history"], "nothing new since the last harvest")

    def test_every_earlier_key_is_found_and_replaced(self):
        self.local(self.NAMES)
        for old in ("jane-roe/secret-app", "jane-roe/private-project-1", "private-project-1"):
            with self.subTest(old=old.count("/")):
                self.state.write_text(json.dumps({old: self.head, "other/x": "0" * 40}))
                self.assertEqual(self.found()["last"], self.head)
                self.assertEqual(self.update(), {"private-project-1": self.head, "other/x": "0" * 40})

    def test_with_several_keys_the_alias_alone_wins_and_the_others_go(self):
        self.local(self.NAMES)
        self.state.write_text(json.dumps({"jane-roe/secret-app": "1" * 40, "jane-roe/private-project-1": "2" * 40,
                                          "private-project-1": self.head}))
        self.assertEqual(self.found()["last"], self.head)
        self.assertEqual(self.update(), {"private-project-1": self.head})

    def test_a_list_without_the_account_does_not_bring_it_back(self):
        self.local({"anonymize": {"secret-app": "private-project-1"}})
        self.state.write_text(json.dumps({"private-project-1": self.head}))
        self.assertEqual(self.found()["last"], self.head)
        self.assertEqual(self.update(), {"private-project-1": self.head})

    def test_an_owner_with_its_own_alias_keeps_it(self):
        self.local({"anonymize": {"secret-app": "private-project-1", "jane-roe": "private-project-2"}})
        self.assertEqual(self.update(), {"private-project-2/private-project-1": self.head})

    def test_a_partly_aliased_repo_name_drops_the_account_too(self):
        git(self.repo, "remote", "set-url", "origin", "git@github.com:jane-roe/secret-app-docs.git")
        self.local(self.NAMES)
        self.assertEqual(self.update(), {"private-project-1-docs": self.head})

    def test_without_origin_the_folder_name_is_the_alias(self):
        git(self.repo, "remote", "remove", "origin")
        self.local(self.NAMES)
        self.assertEqual(self.update(), {"private-project-1": self.head})

    def test_a_private_account_with_a_repo_without_alias_is_still_refused(self):
        git(self.repo, "remote", "set-url", "origin", "git@github.com:jane-roe/open-tool.git")
        self.local(self.NAMES)
        r = self.harvest("--update-state")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mentions private names with no alias (jane-roe)", r.stderr)
        self.assertFalse(self.state.exists())


class SkillText(unittest.TestCase):
    def test_subagents_may_read_a_retro_by_path_but_name_only_its_alias(self):
        for base in ("skills", ".claude/skills", ".agents/skills"):
            text = (ROOT / base / "gw-harvest" / "SKILL.md").read_text()
            self.assertNotIn("nor look it up in the clone", text, base)
            self.assertIn("may read a retro by its\n  real path", text, base)
            self.assertIn("names only the alias", text, base)


if __name__ == "__main__":
    unittest.main()
