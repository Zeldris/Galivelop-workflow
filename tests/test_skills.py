"""Every skill in skills/ follows the Agent Skills specification plus the workflow's own rules.

Spec: https://github.com/agentskills/agentskills (docs/specification.mdx).
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True
import config  # noqa: E402
import doctor  # noqa: E402  (the invisible-character and size checks live there, for projects too)
SKILLS = ROOT / "skills"
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility",
                "disable-model-invocation"}  # closed list (anthropics/skills quick_validate.py)
TRIGGER = re.compile(r"\bUse (when|for|at|before|after|to)\b")
MAX_LINES = 200  # plan §5.1 (the spec allows 500; we keep skills shorter)


def description_problems(fm):
    """Why a skill's frontmatter fails the closed-keys, no-angle-brackets and trigger-clause rules ([] if fine)."""
    problems = [f"unknown frontmatter key '{k}' (allowed: {', '.join(sorted(ALLOWED_KEYS))})"
                for k in fm if k not in ALLOWED_KEYS]
    desc = fm.get("description", "")
    if "<" in desc or ">" in desc:
        problems.append("the description contains '<' or '>'")
    if not TRIGGER.search(desc):
        problems.append("the description has no trigger clause ('Use when ...', 'Use for', 'Use at', 'Use before', "
                        "'Use after' or 'Use to')")
    return problems


def frontmatter(text):
    """Parse the small YAML subset skills use: 'key: value' and one level of nested maps."""
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        return None
    data, parent = {}, None
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        value = value.strip().strip('"').strip("'")
        if indent == 0:
            data[key] = value if value else {}
            parent = key if not value else None
        elif indent == 2 and parent is not None:
            data[parent][key] = value
    return data


class Skills(unittest.TestCase):
    def setUp(self):
        self.version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]
        self.dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir())

    def test_there_are_skills(self):
        self.assertTrue(self.dirs, "skills/ is empty")

    def test_each_skill(self):
        for d in self.dirs:
            with self.subTest(skill=d.name):
                path = d / "SKILL.md"
                self.assertTrue(path.is_file(), f"{d.name}: missing SKILL.md")
                text = path.read_text(encoding="utf-8")
                fm = frontmatter(text)
                self.assertIsNotNone(fm, f"{d.name}: SKILL.md must start with a '---' frontmatter block")
                self.assertEqual(fm.get("name"), d.name, f"{d.name}: 'name' must equal the folder name")
                self.assertRegex(d.name, NAME, f"{d.name}: lowercase letters, digits and single hyphens only")
                self.assertLessEqual(len(d.name), 64)
                desc = fm.get("description", "")
                self.assertTrue(desc, f"{d.name}: 'description' is required (what it does and when to use it)")
                self.assertLessEqual(len(desc), 1024, f"{d.name}: 'description' over 1024 characters")
                self.assertTrue(fm.get("license"), f"{d.name}: add 'license'")
                meta = fm.get("metadata")
                self.assertIsInstance(meta, dict, f"{d.name}: add a 'metadata' map with 'version'")
                self.assertEqual(meta.get("version"), self.version,
                                 f"{d.name}: metadata.version must be {self.version} (plugin.json)")
                self.assertEqual(description_problems(fm), [], f"{d.name}: frontmatter rules")
                self.assertEqual(doctor.invisible_chars(text), [], f"{d.name}: invisible characters in SKILL.md")
                lines = len(text.splitlines())
                self.assertLessEqual(lines, MAX_LINES, f"{d.name}: SKILL.md has {lines} lines (max {MAX_LINES})")

    def test_every_skill_script_has_its_test(self):
        missing = [f"skills/{p.relative_to(SKILLS).as_posix()}" for p in doctor.skill_scripts_without_test(SKILLS)]
        self.assertEqual(missing, [], "skill scripts without a test_<name>.py next to them; write "
                         "scripts/test_<name>.py for each (the check keeps this repo as honest as doctor.py asks "
                         "projects to be)")

    def test_a_skill_script_without_its_test_is_caught(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "own" / "scripts"
            scripts.mkdir(parents=True)
            for name in ("a.py", "b.py", "test_a.py", "__init__.py"):
                (scripts / name).write_text("")
            (scripts / "sub").mkdir()
            (scripts / "sub" / "c.py").write_text("")
            self.assertEqual([p.name for p in doctor.skill_scripts_without_test(Path(tmp))], ["b.py"])
        self.assertEqual(doctor.skill_scripts_without_test(Path(tmp)), [])  # a folder that is gone

    def test_frontmatter_rules_catch_their_cases(self):
        good = {"name": "x", "description": "Does a thing. Use when asked.", "license": "MIT", "metadata": {}}
        self.assertEqual(description_problems(good), [])
        self.assertEqual(description_problems(dict(good, description="Use to pick; Use for more.")), [])
        self.assertIn("unknown frontmatter key 'version'", description_problems(dict(good, version="1"))[0])
        self.assertIn("contains '<' or '>'", description_problems(dict(good, description="Use when <x>."))[0])
        self.assertIn("no trigger clause", description_problems(dict(good, description="Use only when asked."))[0])
        self.assertIn("no trigger clause", description_problems(dict(good, description="Reuse it."))[0])

    def test_instruction_files_have_no_invisible_characters_and_stay_short(self):
        files = [ROOT / "AGENTS.md", ROOT / "CLAUDE.md"]
        for kind in ("AGENTS.md", "CLAUDE.md"):
            files += sorted((ROOT / "templates").glob(f"*/{kind}"))
        self.assertGreaterEqual(len(files), 6)
        warn_lines = config.instruction_lines(config.load(ROOT))[0]  # this repo's own limit, not a fixed one
        for path in files:
            with self.subTest(file=path.relative_to(ROOT).as_posix()):
                text = path.read_text(encoding="utf-8")
                self.assertEqual(doctor.invisible_chars(text), [], "invisible or bidi characters")
                self.assertLessEqual(len(text.splitlines()), warn_lines, "over doctor's warning size")

    def test_invisible_char_detection(self):
        self.assertEqual(doctor.invisible_chars("\ufeffok\nfine\n"), [])
        self.assertEqual(doctor.invisible_chars("a\u200bb\nc\u2067"), [(1, 2, "U+200B"), (2, 2, "U+2067")])
        self.assertEqual(doctor.invisible_chars("x\n\ufeffy"), [(2, 1, "U+FEFF")])
        self.assertEqual(doctor.invisible_chars("\u202a"), [(1, 1, "U+202A")])

    def test_zero_width_joiner_is_fine_only_inside_an_emoji_sequence(self):
        woman_technologist = "\U0001F469\u200d\U0001F4BB"
        for ok in ("\u2764\ufe0f\u200d\U0001F525", "\U0001F44D\U0001F3FD\u200d\u2640\ufe0f", "\U0001F3F3\ufe0f\u200d\U0001F308"):
            self.assertEqual(doctor.invisible_chars(ok), [], ok)
        self.assertEqual(doctor.invisible_chars(f"ok {woman_technologist} and \U0001F468\u200d\U0001F469\u200d\U0001F467\n"), [])
        for text, found in (("a\u200db", [(1, 2, "U+200D")]), ("\u200d" + woman_technologist, [(1, 1, "U+200D")]),
                            (woman_technologist + "\u200d", [(1, 4, "U+200D")]),
                            ("\U0001F469\u200d\u200d\U0001F4BB", [(1, 2, "U+200D"), (1, 3, "U+200D")]),
                            ("x\n\u200d\U0001F469", [(2, 1, "U+200D")]), ("\U0001F469\u200d\nx", [(1, 2, "U+200D")]),
                            ("\U0001F469\u200b\u200d\U0001F4BB", [(1, 2, "U+200B"), (1, 3, "U+200D")]),
                            # not between letters, accents or punctuation, even though both are non-ASCII
                            ("\u0438\u200d\u0433", [(1, 2, "U+200D")]), ("\u00e9\u200d\u00f1", [(1, 2, "U+200D")]),
                            ("\u00ab\u200d\u00bb", [(1, 2, "U+200D")]), ("\U0001F469\u200d\u0433", [(1, 2, "U+200D")]),
                            ("\u0438\u200d\U0001F4BB", [(1, 2, "U+200D")])):
            with self.subTest(text=text):
                self.assertEqual(doctor.invisible_chars(text), found)

    def test_trigger_queries_are_well_formed(self):
        # skills/<name>/evals/triggers.json: queries that should and should not fire the skill (run by hand).
        for d in self.dirs:
            path = d / "evals" / "triggers.json"
            if not path.is_file():
                continue
            with self.subTest(skill=d.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertIsInstance(data, list, f"{d.name}: triggers.json must be a list")
                for item in data:
                    self.assertEqual(sorted(item), ["query", "should_trigger"], f"{d.name}: bad entry {item!r}")
                    self.assertTrue(item["query"].strip(), f"{d.name}: empty query")
                    self.assertIsInstance(item["should_trigger"], bool, f"{d.name}: should_trigger must be true/false")
                flags = {item["should_trigger"] for item in data}
                self.assertEqual(flags, {True, False}, f"{d.name}: needs queries that fire it and queries that do not")

    def test_matt_pocock_is_credited_in_each_of_his_skills(self):
        for d in self.dirs:
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            if "mattpocock/skills@" in text:
                with self.subTest(skill=d.name):
                    self.assertIn("Original skill by Matt Pocock", text, f"{d.name}: keep the credit line to Matt Pocock")

    def test_upstream_licence_is_bundled(self):
        uses_upstream = [d.name for d in self.dirs if "mattpocock" in (d / "SKILL.md").read_text(encoding="utf-8")]
        if uses_upstream:
            self.assertTrue((ROOT / "LICENSE-mattpocock-skills").is_file(),
                            "skills from mattpocock/skills need LICENSE-mattpocock-skills at the root")

    def test_skills_the_flow_calls_on_its_own_are_model_invoked(self):
        # AGENTS.md (phase 2), gw-selector and reviewed.sh with requireRetro have the agent run these itself.
        for name in ("retro", "gw-opt-tokens", "gw-selector", "gw-orchestrate-dealer"):
            with self.subTest(skill=name):
                text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertNotIn("disable-model-invocation", text.split("\n---", 1)[0],
                                 f"{name}: the agent must be able to invoke it; drop disable-model-invocation")

    def test_applying_the_workflow_points_to_a_reading_subagent(self):
        # The pilot read the workflow whole in the main session: the gw-selector row existed and gw-init did not cite it.
        self.assertIn("| Apply or update the workflow (`gw-init`", (SKILLS / "gw-selector" / "SKILL.md").read_text())
        self.assertIn("`gw-orchestrate-dealer`", (SKILLS / "gw-init" / "SKILL.md").read_text())

    def test_grilling_saves_each_round_before_showing_it(self):
        # E75: a round only in the chat was lost when the session was cut before the answer (private-project-5 P3).
        text = (SKILLS / "grilling" / "SKILL.md").read_text(encoding="utf-8")
        section = text.split("## In a Galivelop-workflow project", 1)[1]
        self.assertIn("questions.py add --refs", section)
        self.assertIn("push", section)
        self.assertIn("only then present the round", section)
        self.assertIn("`Q-<n>`", section, "the round uses the ids of the questions file")
        self.assertIn('questions.py answer', section)

    def test_gw_update_fetches_the_latest_tag_not_pull(self):
        # A single-branch clone of an old branch has neither main nor the tags: pull never reaches the new version.
        text = (SKILLS / "gw-update" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("pull --ff-only", text)
        self.assertNotIn("ls-remote", text, "a stale tag in the clone must not win over origin's")
        self.assertIn("fetch origin --tags --prune --prune-tags --force", text)
        self.assertIn("tag --list 'v[0-9]*.[0-9]*.[0-9]*' --sort=-v:refname", text)
        self.assertIn("No tags", text, "say what to do when the clone lists no tags")

    def test_gw_update_deals_the_diffs_out_and_skips_identical_copies(self):
        # B19: in WMF the main session read every .gw-new diff itself and compacted twice in 12 minutes; the
        # identical workflow copies were 89% of the paths its /code-review read.
        text = (SKILLS / "gw-update" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("**Deal the reading out** (`gw-orchestrate-dealer`)", text)
        self.assertIn("| Drift (what the project changed locally) | Upstream (what the workflow changed) |", text)
        self.assertIn("from its subagent's table (step 3)", text)
        self.assertIn("A `/code-review` of the update branch leaves out the files that are identical copies", text)


    def test_retro_proposes_a_sweep_of_one_script_minors(self):
        # E57: pending.md grew from 66 to 73 entries in block 0.7; every review left minors and no task cleared them.
        text = (SKILLS / "retro" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("**When a block or version closes, propose a sweep.**", text)
        # D163: the id letter is the block's, and the id shape is the project's taskId pattern.
        self.assertIn("handoff.py next-id <letter>", text)
        self.assertIn("config.py get taskId", text)
        self.assertIn("the user picks which minors go in", text)

    def test_design_input_document_is_read_whole_once(self):
        text = (SKILLS / "gw-selector" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("**Input document of a design:**", text)
        self.assertIn("read it whole, once (not by", text)

    def test_retro_sweep_falls_back_to_a_hand_made_id_without_plan(self):
        text = (SKILLS / "retro" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("in a project without `plan`, `next-id` fails: propose the id by hand", text)

    def test_selector_review_row_asks_medium_for_a_trivial_diff(self):
        text = (SKILLS / "gw-selector" / "SKILL.md").read_text(encoding="utf-8")
        row = next(l for l in text.splitlines() if l.startswith("| Review before the protected branch"))
        self.assertIn("large; medium (Sonnet) when the diff is trivial | high; medium when the diff is trivial (`medium medium`)", row)

    def test_dealer_has_one_review_path(self):
        text = (SKILLS / "gw-orchestrate-dealer" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("**One review path (E141):**", text)
        self.assertIn("**base and branch** (`<base>..<branch>`)", text)
        self.assertNotIn("is not wrapped in a reviewer subagent", text)

    def test_dealer_brief_has_trailer_explore_and_resume_rules(self):
        text = (SKILLS / "gw-orchestrate-dealer" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("trailers together in the last paragraph", text)
        self.assertIn("`Explore` subagent is asked for at most 350 words", text)
        self.assertIn("past ~100k of context the writer is not resumed", text)

if __name__ == "__main__":
    unittest.main()
