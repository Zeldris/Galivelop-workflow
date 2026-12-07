"""scripts/context_guard.py (B21): startup-context and compaction-loop guard, and its wiring in recover.py --state.

Temporary repos with a JSONL transcript written by each test; HOME points to a temp folder so no real ~/.claude
skills are counted.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
import config  # noqa: E402
import context_guard as cg  # noqa: E402

MODEL = "claude-sonnet-5-5"
BASE_CONFIG = {"version": "0.5.1", "schemaVersion": 1, "language": "en", "log": "docs/log.md",
               "protectedBranch": "main", "pushToProtected": "direct", "check": ["true"],
               "reviewMark": "docs/reviewed.txt", "content": ["^docs/"]}


def turn(tokens, model=MODEL, **extra):
    """An assistant line whose usage sums to `tokens` (split over the three counted keys)."""
    usage = {"input_tokens": 10, "cache_creation_input_tokens": tokens - 10 - 100, "cache_read_input_tokens": 100,
             "output_tokens": 999}
    return dict({"type": "assistant", "message": {"model": model, "usage": usage}}, **extra)


BOUNDARY = {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-11-09T10:00:00Z"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw-guard-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "repo"
        (self.root / ".claude").mkdir(parents=True)
        (self.root / "docs").mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()
        old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        env = mock.patch.dict(os.environ)  # E154: a cloud host sets CLAUDE_CODE_REMOTE; the cases choose it themselves
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CLAUDE_CODE_REMOTE", None)
        self.addCleanup(lambda: os.environ.__setitem__("HOME", old_home) if old_home else os.environ.pop("HOME", None))
        subprocess.run(["git", "init", "-q", str(self.root)], check=True,
                       env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))
        self.write_config({})

    def write_config(self, extra):
        (self.root / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, **extra)))

    def cfg(self):
        return config.load(self.root)

    def transcript(self, lines, name="s.jsonl"):
        path = self.tmp / name
        path.write_text("".join((l if isinstance(l, str) else json.dumps(l)) + "\n" for l in lines))
        return path


class UsageOf(Base):
    def test_sums_the_three_input_counters_and_ignores_output(self):
        self.assertEqual(cg.usage_of(turn(5000)), 5000)

    def test_missing_keys_count_as_zero(self):
        entry = {"type": "assistant", "message": {"model": MODEL, "usage": {"input_tokens": 7}}}
        self.assertEqual(cg.usage_of(entry), 7)

    def test_synthetic_model_and_sidechain_and_other_types_are_skipped(self):
        self.assertIsNone(cg.usage_of(turn(5000, model="<synthetic>")))
        self.assertIsNone(cg.usage_of(turn(5000, isSidechain=True)))
        self.assertIsNone(cg.usage_of({"type": "user", "message": {"usage": {"input_tokens": 1}}}))
        self.assertIsNone(cg.usage_of({"type": "assistant", "message": {"model": MODEL}}))


class Startups(Base):
    def test_no_boundary_is_one_segment(self):
        segs = cg.startups(self.transcript([{"type": "user"}, turn(1000), turn(2000)]))
        self.assertEqual(segs, [{"start": "", "first_usage": 1000, "model": MODEL, "carried": 0}])

    def test_each_boundary_form_opens_a_segment(self):
        lines = [turn(1000), BOUNDARY, {"type": "compact_boundary", "timestamp": "t2"}, turn(3000),
                 {"type": "user", "isCompactSummary": True, "timestamp": "t3"}, "not json", turn(4000)]
        segs = cg.startups(self.transcript(lines))
        self.assertEqual([s["first_usage"] for s in segs], [1000, None, 3000, 4000])
        self.assertEqual(segs[1]["start"], "2026-11-09T10:00:00Z")

    def test_a_segment_without_a_measured_turn_has_none(self):
        segs = cg.startups(self.transcript([turn(1000), BOUNDARY, turn(900, isSidechain=True)]))
        self.assertIsNone(segs[1]["first_usage"])


class Cutoff(Base):
    def test_explicit_cutoff_wins(self):
        self.assertEqual(cg.cutoff_for(MODEL, {"contextGuard": {"cutoff": 140000}}), 140000)

    def test_default_is_window_times_share(self):
        self.assertEqual(cg.cutoff_for(MODEL, {}), 160000)
        self.assertEqual(cg.cutoff_for(MODEL, {"contextGuard": {"window": 100000, "autocompactShare": 0.5}}), 50000)

    def test_one_million_model(self):
        self.assertEqual(cg.cutoff_for("claude-opus-4-7[1m]", {}), 800000)

    def test_big_window_key_changes_it(self):
        self.assertEqual(cg.cutoff_for("claude-opus-4-7[1m]", {"contextGuard": {"bigWindow": 500000}}), 400000)
        self.assertEqual(cg.cutoff_for("claude-opus-4-7-1m", {}), 800000)

    def test_chars_per_token_key_changes_the_estimate(self):
        self.assertEqual(cg.estimate_tokens("x" * 400, cg.chars_per_token({"contextGuard": {"charsPerToken": 4}})), 100)
        self.assertEqual(cg.chars_per_token({}), 3.5)
        self.assertEqual(cg.chars_per_token(None), 3.5)

    def test_the_log_default_comes_from_the_config_schema(self):
        self.assertEqual(cg.config.schema_default("log"), "docs/handoff.md")

    def test_estimate_uses_3_5_characters_per_token(self):
        self.assertEqual(cg.estimate_tokens("x" * 350), 100)


class Breakdown(Base):
    def test_labels_order_and_sources(self):
        (self.root / "docs" / "log.md").write_text("l" * 3500)
        (self.root / "AGENTS.md").write_text("a" * 700 + "\n" + "@extra.md\n")
        (self.root / "CLAUDE.md").write_text("c" * 350)
        (self.root / "extra.md").write_text("e" * 350)
        skill = self.root / ".claude" / "skills" / "s1"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: s1\ndescription: " + "d" * 70 + "\n---\n" + "body" * 5000)
        parts = cg.breakdown(self.root, self.cfg(), hook_chars=350)
        self.assertEqual([p[0] for p in parts], ["log", "AGENTS.md/CLAUDE.md", "hook output", "skills"])
        by = {p[0]: p for p in parts}
        self.assertEqual(by["log"][1], 1000)
        self.assertGreaterEqual(by["AGENTS.md/CLAUDE.md"][1], 400)  # includes extra.md
        self.assertEqual(by["hook output"][1], 100)
        self.assertLess(by["skills"][1], 60)  # frontmatter only, not the body
        self.assertIn("handoff.py archive", by["log"][2])
        self.assertIn("doctor.py", by["AGENTS.md/CLAUDE.md"][2])

    def test_log_fix_names_the_archive_command_and_the_cap_when_over_it(self):
        (self.root / "docs" / "log.md").write_text("l" * 500)
        self.write_config({"logSize": 400})
        fix = {p[0]: p[2] for p in cg.breakdown(self.root, self.cfg())}["log"]
        self.assertRegex(fix, r"over logSize \(500 > 400 chars\): python3 \S+handoff\.py archive$")
        self.write_config({"logSize": 0})  # no cap: the general advice, with the real command
        fix = {p[0]: p[2] for p in cg.breakdown(self.root, self.cfg())}["log"]
        self.assertNotIn("over logSize", fix)
        self.assertRegex(fix, r"python3 \S+handoff\.py archive\)")
        self.assertNotIn("D65", fix)

    def test_log_fix_with_pending_file_does_not_name_archive(self):
        (self.root / "docs" / "log.md").write_text("l" * 500)
        self.write_config({"logSize": 400, "pendingFile": "docs/pending.md"})
        fix = {p[0]: p[2] for p in cg.breakdown(self.root, self.cfg())}["log"]
        self.assertIn("over logSize (500 > 400 chars): shorten the log by hand", fix)
        self.assertNotIn("handoff.py archive", fix)

    def test_missing_files_estimate_zero(self):
        parts = cg.breakdown(self.root, self.cfg())
        self.assertEqual([p[1] for p in parts], [0, 0, 0, 0])


class Report(Base):
    def report(self, lines, source="clear", **kw):
        return cg.report(self.root, self.cfg(), self.transcript(lines), source, **kw)

    def test_no_measured_turn(self):
        out = self.report([{"type": "user"}])
        self.assertEqual(len(out), 1)
        self.assertIn("unknown (no measured turn yet", out[0])

    def test_below_warn_is_one_line(self):
        out = self.report([turn(16000)])
        self.assertEqual(len(out), 1)
        self.assertIn("16,000 tokens = 10 % of the compaction cutoff 160,000 (model claude-sonnet-5-5)", out[0])

    def test_between_warn_and_alarm_names_the_culprit(self):
        (self.root / "docs" / "log.md").write_text("l" * 70000)  # 20,000 tokens
        self.write_config({"contextGuard": {"systemAdvice": False}})
        out = self.report([turn(60000)], hook_chars=3500)
        self.assertIn("= 38 % of", out[0])
        self.assertTrue(any(l.startswith("- Warning: startup context above 25 %") for l in out), out)
        self.assertFalse(any("ALARM" in l for l in out), out)
        rows = [l for l in out if l.startswith("  ")]
        self.assertTrue(rows[0].startswith("  rest of the system"), rows)  # 60,000 - 21,000 is the largest
        self.assertTrue(any(l.startswith("  log: ~20,000 tokens (33 %) — fix: over logSize (70000 > 20000 chars): python3 ") for l in rows), rows)
        sizes = [int(l.split("~")[1].split(" ")[0].replace(",", "")) for l in rows]
        self.assertEqual(sizes, sorted(sizes, reverse=True))

    def test_above_alarm(self):
        self.write_config({"contextGuard": {"systemAdvice": False}})  # D156: with the advice on, the system is not counted
        out = self.report([turn(100000)])
        self.assertTrue(any(l.startswith("- ALARM: startup context above 50 %") for l in out), out)
        self.assertFalse(any("compaction loop" in l for l in out), out)

    def test_system_only_startup_is_a_note_not_a_warning(self):  # D156
        out = self.report([turn(100000)])  # 62 % of the cutoff, all of it the system
        self.assertIn("= 62 % of", out[0])
        self.assertFalse(any("Warning" in l or "ALARM" in l for l in out), out)
        note = [l for l in out if l.startswith("- Note: startup context is 62 %")]
        self.assertEqual(len(note), 1, out)
        self.assertIn("part you control is 0 %", note[0])
        self.assertIn("nothing to trim here", note[0])

    def test_controllable_part_over_warn_still_warns(self):  # D156
        (self.root / "docs" / "log.md").write_text("l" * 140000)  # 40,000 tokens = 25 % of 160,000
        out = self.report([turn(100000)])  # the system is the rest: 60,000
        self.assertTrue(any(l.startswith("- Warning: startup context above 25 %") for l in out), out)
        self.assertFalse(any(l.startswith("- Note") for l in out), out)

    def test_controllable_part_over_alarm_alarms(self):  # D156
        (self.root / "docs" / "log.md").write_text("l" * 300000)  # 85,714 tokens: over 50 %, the largest culprit
        out = self.report([turn(100000)])
        self.assertTrue(any(l.startswith("- ALARM: startup context above 50 %") for l in out), out)

    def test_system_advice_off_counts_the_system(self):  # D156
        self.write_config({"contextGuard": {"systemAdvice": False}})
        out = self.report([turn(100000)])
        self.assertTrue(any(l.startswith("- Warning: startup context above 25 %") for l in out), out)

    def test_loop_on_compact_source(self):
        (self.root / "docs" / "log.md").write_text("l" * 350000)  # the log is the largest culprit
        out = self.report([turn(100000), BOUNDARY], source="compact")
        loop = [l for l in out if "compaction loop" in l]
        self.assertEqual(len(loop), 1, out)
        self.assertIn("ask the user for /clear", loop[0])

    def big_system_loop(self, **env):
        """200,000 tokens (125 %): the system is the largest culprit (110,000) and the log the rest (90,000: 56 %)."""
        (self.root / "docs" / "log.md").write_text("l" * 315000)
        with mock.patch.dict(os.environ, env):
            return self.report([turn(200000), BOUNDARY], source="compact")

    def test_loop_with_the_system_largest_does_not_ask_for_clear(self):  # D122
        out = self.big_system_loop(CLAUDE_CODE_REMOTE="")
        loop = [l for l in out if "compaction loop" in l]
        self.assertEqual(len(loop), 1, out)
        self.assertNotIn("ask the user for /clear", loop[0])
        self.assertIn("/clear does not shrink", loop[0])
        self.assertIn("disable the connectors/MCP servers you do not use", loop[0])

    def test_system_only_startup_is_not_a_loop(self):  # E154 (P13): only the controllable part counts
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": ""}):
            out = self.report([turn(100000), BOUNDARY], source="compact")  # 62 %, all of it the system
        self.assertFalse(any("compaction loop" in l or "ALARM" in l for l in out), out)
        self.assertTrue(any(l.startswith("- Note: startup context is 62 %") for l in out), out)

    def test_cloud_session_does_not_advise_disconnecting(self):  # E154 (P13)
        out = self.big_system_loop(CLAUDE_CODE_REMOTE="true")
        loop = [l for l in out if "compaction loop" in l]
        self.assertEqual(len(loop), 1, out)
        self.assertIn("fixed cost", loop[0])
        self.assertNotIn("disable the connectors", loop[0])

    def test_cloud_note_does_not_advise_disconnecting(self):  # E154 (P13)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_REMOTE": "true"}):
            out = self.report([turn(100000)])
        note = [l for l in out if l.startswith("- Note")]
        self.assertEqual(len(note), 1, out)
        self.assertIn("fixed cost", note[0])
        self.assertNotIn("disable the connectors", note[0])

    def test_remote_system_advice_true_advises_in_the_cloud(self):  # E154 (P13)
        self.write_config({"contextGuard": {"remoteSystemAdvice": True}})
        out = self.big_system_loop(CLAUDE_CODE_REMOTE="true")
        loop = [l for l in out if "compaction loop" in l]
        self.assertIn("disable the connectors/MCP servers you do not use", loop[0])

    def test_loop_with_the_summary_largest_asks_for_clear(self):  # D122: the summary is not the system
        summary = {"type": "user", "isCompactSummary": True, "message": {"content": "s" * 245000}}
        out = self.report([BOUNDARY, summary, turn(100000), BOUNDARY], source="compact")
        loop = [l for l in out if "compaction loop" in l]
        self.assertEqual(len(loop), 1, out)
        self.assertIn("ask the user for /clear", loop[0])

    def test_no_loop_on_compact_when_the_startup_was_small(self):
        out = self.report([turn(20000), BOUNDARY], source="compact")
        self.assertFalse(any("ALARM" in l for l in out), out)

    def test_loop_on_two_consecutive_segments_whatever_the_source(self):
        self.write_config({"contextGuard": {"systemAdvice": False}})  # E154: the system part counts only when asked
        out = self.report([turn(100000), BOUNDARY, turn(110000)], source="startup")
        self.assertTrue(any("compaction loop" in l for l in out), out)
        out = self.report([turn(100000), BOUNDARY, turn(20000)], source="startup")
        self.assertFalse(any("compaction loop" in l for l in out), out)

    def test_loop_subtracts_the_system_from_both_stretches(self):  # review 7
        self.write_config({"contextGuard": {"alarm": 25}})
        with mock.patch.object(cg, "culprits", return_value=[(cg.SYSTEM, 48000, "x")]):  # 30 % of 160,000
            out = self.report([turn(64000), BOUNDARY, turn(96000)], source="startup")  # 40 %, then 60 %
            self.assertFalse(any("compaction loop" in l for l in out), out)  # previous: 10 % controllable
            out = self.report([turn(96000), BOUNDARY, turn(96000)], source="startup")
        loop = [l for l in out if "compaction loop" in l]
        self.assertEqual(len(loop), 1, out)
        self.assertIn("previous stretch already started at 30 % of", loop[0])

    def test_own_thresholds_and_cutoff(self):
        self.write_config({"contextGuard": {"cutoff": 140000, "warn": 10, "alarm": 20, "systemAdvice": False}})
        out = self.report([turn(30000)])
        self.assertIn("= 21 % of the compaction cutoff 140,000", out[0])
        self.assertTrue(any("above 20 %" in l for l in out), out)

    def test_missing_transcript_fails_open(self):
        out = cg.report(self.root, self.cfg(), str(self.tmp / "nope.jsonl"), "compact")
        self.assertEqual(len(out), 1)
        self.assertIn("Startup context: unknown", out[0])
        self.assertIn("unknown", cg.report(self.root, self.cfg(), None, "clear")[0])


class SystemIsLargest(Base):  # D122
    def test_true_when_the_rest_of_the_system_weighs_most(self):
        self.assertTrue(cg.system_is_largest(self.root, self.cfg(), self.transcript([turn(100000)])))

    def test_false_when_the_log_weighs_most(self):
        (self.root / "docs" / "log.md").write_text("l" * 350000)
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), self.transcript([turn(100000)])))

    def test_hook_output_counts_against_the_system(self):
        path = self.transcript([turn(60000)])
        self.assertTrue(cg.system_is_largest(self.root, self.cfg(), path))
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), path, hook_chars=150000))

    def test_false_when_the_startup_is_small(self):  # a /clear helps when the conversation made the compactions
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), self.transcript([turn(20000)])))

    def test_the_compaction_summary_is_not_the_system(self):  # a /clear drops it
        summary = {"type": "user", "isCompactSummary": True, "message": {"content": "s" * 245000}}  # 70,000 tokens
        path = self.transcript([turn(100000), BOUNDARY, summary, turn(100000)])
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), path))
        rows = cg.culprit_lines(self.root, self.cfg(), 100000, 0, cg.last_startup(path)["carried"])
        self.assertTrue(rows[0].startswith("  conversation carried over (compaction summary, first prompt): ~70,000"),
                        rows)

    def test_the_first_prompt_counts_as_carried(self):
        prompt = {"type": "user", "message": {"content": [{"type": "text", "text": "p" * 35000}]}}
        self.assertEqual(cg.last_startup(self.transcript([prompt, turn(60000)]))["carried"], 35000)

    def test_system_advice_off(self):
        self.write_config({"contextGuard": {"systemAdvice": False}})
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), self.transcript([turn(100000)])))

    def test_unknown_is_false(self):
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), self.transcript([{"type": "user"}])))
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), None))
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), str(self.tmp / "nope.jsonl")))


class NearCutoff(Base):  # B31: warn before the next compaction, once the task's compaction budget is spent
    """Window written in the config (window_known), cutoff 160,000 (200,000 x 0.8), nearRatio 0.8: from 128,000."""

    def setUp(self):
        super().setUp()
        self.write_config({"contextGuard": {"window": 200000}})

    def near(self, lines, spent=(2, 2), once=None):
        import recover
        from unittest import mock
        path = lines if isinstance(lines, (str, Path)) or lines is None else self.transcript(lines)
        with mock.patch.object(recover, "budget_count", return_value=spent) as counted:
            if once:
                got = cg.near_cutoff_once(self.root, self.cfg(), "b", path, str(once))
            else:
                got = cg.near_cutoff(self.root, self.cfg(), "b", path)
        self.counted = counted
        return got

    def big_log(self):  # the log weighs most in the startup, not the system: /clear helps
        (self.root / "docs" / "log.md").write_text("l" * 350000)

    def test_budget_not_spent_is_silent(self):
        self.assertIsNone(self.near([turn(150000)], spent=(1, 2)))

    def test_no_budget_in_the_log_is_silent(self):
        self.assertIsNone(self.near([turn(150000)], spent=None))

    def test_spent_but_below_the_ratio_is_silent_without_reading_the_budget(self):
        self.assertIsNone(self.near([turn(127000)]))
        self.counted.assert_not_called()  # the cheap check comes first

    def test_spent_and_above_the_ratio_proposes_closing_the_step(self):
        self.big_log()
        stretch, message = self.near([turn(150000)], spent=(2, 2))
        self.assertEqual(message, "Context at 94 % of the compaction cutoff (150,000 of 160,000 tokens) and the task's "
                                  "compaction budget is already spent (2 of 2): the next compaction passes it; close "
                                  "the step now: update the log, commit and push, then recommend /clear to the user.")
        self.assertTrue(stretch.endswith("|2"), stretch)

    def test_budget_already_passed_says_so(self):
        self.big_log()
        _, message = self.near([turn(150000)], spent=(3, 1))
        self.assertIn("and the task's compaction budget is already passed (3 compactions, budget 1); close the step "
                      "now:", message)
        self.assertNotIn("the next compaction passes it", message)

    def test_the_current_context_is_the_last_turn_of_the_stretch(self):
        self.big_log()
        self.assertIsNotNone(self.near([turn(20000), turn(140000)]))
        self.assertIsNone(self.near([turn(140000), turn(20000)]))
        self.assertIsNone(self.near([turn(140000), BOUNDARY]))  # nothing measured since the compaction yet

    def test_only_the_tail_is_read(self):
        self.big_log()
        self.write_config({"contextGuard": {"window": 200000}, "stopTranscriptBytes": 300})
        filler = {"type": "user", "message": {"content": "x" * 400}}
        self.assertIsNone(self.near([turn(150000), filler]))  # the turn is outside the last 300 bytes
        self.assertIsNotNone(self.near([filler, turn(150000)]))
        self.write_config({"contextGuard": {"window": 200000}, "stopTranscriptBytes": 0})
        self.assertIsNone(self.near([turn(150000)]))

    def test_unknown_window_is_silent(self):  # the transcript's model id lacks [1m] even in a 1M session
        self.big_log()
        self.write_config({})
        self.assertIsNone(self.near([turn(150000, model="claude-opus-5-5")]))
        self.counted.assert_not_called()
        self.write_config({"contextGuard": {"cutoff": 140000}})
        self.assertIn("(150,000 of 140,000 tokens)", self.near([turn(150000, model="claude-opus-5-5")])[1])

    def test_a_1m_model_id_is_a_known_window(self):
        self.big_log()
        self.write_config({})
        self.assertIsNone(self.near([turn(150000, model="claude-opus-5-5[1m]")]))  # 150,000 of 800,000
        self.assertIn("(700,000 of 800,000 tokens)", self.near([turn(700000, model="claude-opus-5-5[1m]")])[1])

    def test_system_as_main_culprit_says_clear_will_not_lower_it(self):  # D122
        _, message = self.near([turn(150000)])
        self.assertIn("close the step now (update the log, commit and push); the largest part of the startup is the "
                      "system (system prompt, tools, MCP), which /clear does not shrink", message)
        self.assertNotIn("recommend /clear", message)

    def test_missing_or_unreadable_transcript_is_silent(self):
        self.assertIsNone(self.near(None))
        self.assertIsNone(self.near(str(self.tmp / "nope.jsonl")))
        self.assertIsNone(self.near(["not json", "{broken"]))
        bad = self.tmp / "bad.jsonl"
        bad.write_bytes(b"\xff\xfe" + json.dumps(turn(150000)).encode()[:20])
        self.assertIsNone(self.near(str(bad)))
        self.assertIsNone(self.near(str(self.tmp)))  # a folder

    def test_key_off_is_silent_and_reads_nothing(self):
        self.write_config({"contextGuard": {"window": 200000, "nearRatio": 0}})
        self.assertIsNone(self.near([turn(159000)]))
        self.counted.assert_not_called()

    def test_own_ratio(self):
        self.write_config({"contextGuard": {"window": 200000, "nearRatio": 0.5}})
        self.assertIsNotNone(self.near([turn(81000)]))
        self.assertIsNone(self.near([turn(79000)]))

    def test_once_per_stretch(self):
        self.big_log()
        state = self.tmp / "warned"
        lines = [turn(150000)]
        self.assertIn("recommend /clear to the user", self.near(lines, once=state))
        self.assertIsNone(self.near(lines, once=state))  # warned already this stretch
        self.assertIsNone(self.near(lines + [turn(155000)], once=state))  # same stretch, more turns
        self.assertIn("already passed (3 compactions, budget 2)",
                      self.near(lines + [BOUNDARY, turn(150000)], spent=(3, 2), once=state))  # a new stretch

    def test_two_sessions_sharing_the_state_do_not_overwrite_each_other(self):
        self.big_log()
        state = self.tmp / "warned"
        a = self.transcript([turn(150000)], name="a.jsonl")
        b = self.transcript([turn(150000)], name="b.jsonl")
        self.assertIsNotNone(self.near(a, once=state))
        self.assertIsNotNone(self.near(b, once=state))
        self.assertIsNone(self.near(a, once=state))  # B did not erase A's stretch
        self.assertIsNone(self.near(b, once=state))
        self.assertEqual(cg.read_warned(str(state)), {str(a): 2, str(b): 2})
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir() if ".tmp" in p.name), [])  # atomic: no leftovers
        self.assertIsNotNone(self.near(a, spent=(3, 2), once=state))  # A's new stretch warns, B's is kept
        self.assertEqual(list(cg.read_warned(str(state)).items()), [(str(b), 2), (str(a), 3)])

    def test_state_old_one_line_format_is_a_bad_line(self):
        self.big_log()
        a = self.transcript([turn(150000)], name="a.jsonl")
        state = self.tmp / "warned"
        state.write_text(f"{a}|2\n")  # the previous version's format: not read, that stretch warns once more
        self.assertEqual(cg.read_warned(str(state)), {})
        self.assertIsNotNone(self.near(a, once=state))
        self.assertIsNone(self.near(a, once=state))
        self.assertEqual(cg.read_warned(str(state)), {str(a): 2})

    def test_state_skips_bad_lines_and_keeps_the_rest(self):
        state = self.tmp / "warned"
        state.write_text("garbage\n\n{\"transcript\": 1, \"counted\": 2}\n{\"counted\": 2}\nx|y\n/x|\u00b2\n/y|\u0663\n"
                         "{\"transcript\": \"/t\", \"counted\": true}\n{\"transcript\": \"/f\", \"counted\": 1.5}\n"
                         "{\"transcript\": \"/u\", \"counted\": \"\u00b2\"}\n[1]\n\"s\"\n7\nnull\n\xff\n"
                         "{\"transcript\": \"/ok\", \"counted\": 4}\n", encoding="utf-8")
        self.assertEqual(cg.read_warned(str(state)), {"/ok": 4})
        self.assertEqual(cg.read_warned(str(self.tmp / "missing")), {})
        self.assertEqual(cg.read_warned(str(self.tmp)), {})  # a directory: unreadable, nothing remembered

    def test_state_with_an_odd_line_still_says_it_once(self):  # review B31 n.1: a bad line never silences the rest
        self.big_log()
        a = self.transcript([turn(150000)], name="a.jsonl")
        state = self.tmp / "warned"
        state.write_bytes("/x|\u00b2\n".encode("utf-8") + b"\xff\xfe|1\n")
        self.assertIsNotNone(self.near(a, once=state))
        self.assertIsNone(self.near(a, once=state))

    def test_state_keeps_only_the_newest_transcripts(self):
        state = str(self.tmp / "warned")
        default = config.context_guard({})["warnedMax"]
        self.assertEqual(default, 32)
        for i in range(default + 3):
            cg.write_warned(state, f"/t{i}", i, default)
        warned = cg.read_warned(state)
        self.assertEqual(len(warned), default)
        self.assertEqual(list(warned)[0], "/t3")
        self.assertEqual(list(warned)[-1], f"/t{default + 2}")

    def test_state_keeps_contextguard_warnedmax_sessions(self):
        self.big_log()
        self.write_config({"contextGuard": {"window": 200000, "warnedMax": 1}})
        state = self.tmp / "warned"
        a = self.transcript([turn(150000)], name="a.jsonl")
        b = self.transcript([turn(150000)], name="b.jsonl")
        self.assertIsNotNone(self.near(a, once=state))
        self.assertIsNotNone(self.near(b, once=state))
        self.assertEqual(cg.read_warned(str(state)), {str(b): 2})  # one session kept: A was dropped
        self.assertIsNotNone(self.near(a, once=state))  # and warns once more

    def tmp_files(self):
        return [p.name for p in self.tmp.iterdir() if p.name.endswith(".tmp")]

    def test_state_unwritable_leaves_no_temporary_file(self):
        state = self.tmp / "dir"
        state.mkdir()  # os.replace onto a directory fails
        cg.write_warned(str(state), "/t", 1, 32)
        self.assertTrue(state.is_dir())
        self.assertEqual(self.tmp_files(), [])

    def test_state_any_failure_removes_the_temporary_file(self):  # review B31 n.3: finally, not only on OSError
        from unittest import mock
        state = self.tmp / "warned"
        cg.write_warned(str(state), "/a", 1, 32)
        with mock.patch.object(cg.os, "replace", side_effect=RuntimeError("boom")):
            cg.write_warned(str(state), "/b", 1, 32)  # never raises
        self.assertEqual(self.tmp_files(), [])
        self.assertEqual(cg.read_warned(str(state)), {"/a": 1})

    def test_state_writers_wait_for_the_lock(self):  # review B31 n.2
        import fcntl
        import threading
        from unittest import mock
        state = str(self.tmp / "warned")
        cg.write_warned(state, "/a", 1, 32)
        fd = os.open(state + ".lock", os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with mock.patch.object(cg, "WARNED_LOCK_TRIES", 200), mock.patch.object(cg, "WARNED_LOCK_WAIT", 0.01):
            writer = threading.Thread(target=cg.write_warned, args=(state, "/b", 1, 32))
            writer.start()
            writer.join(0.3)
            self.assertTrue(writer.is_alive())  # waiting on the lock
            self.assertEqual(cg.read_warned(state), {"/a": 1})
            os.close(fd)  # releases it
            writer.join(5)
        self.assertFalse(writer.is_alive())
        self.assertEqual(cg.read_warned(state), {"/a": 1, "/b": 1})

    def test_state_busy_lock_never_hangs(self):
        import fcntl
        import time
        from unittest import mock
        state = str(self.tmp / "warned")
        fd = os.open(state + ".lock", os.O_RDWR | os.O_CREAT)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with mock.patch.object(cg, "WARNED_LOCK_TRIES", 3), mock.patch.object(cg, "WARNED_LOCK_WAIT", 0.01):
                started = time.monotonic()
                cg.write_warned(state, "/a", 1, 32)  # gives up on the lock and writes as before
                self.assertLess(time.monotonic() - started, 2)
        finally:
            os.close(fd)
        self.assertEqual(cg.read_warned(state), {"/a": 1})

    def test_state_unopenable_lock_still_writes(self):
        state = self.tmp / "warned"
        (self.tmp / "warned.lock").mkdir()  # the lock file cannot be opened
        cg.write_warned(str(state), "/a", 1, 32)
        self.assertEqual(cg.read_warned(str(state)), {"/a": 1})

    def test_state_concurrent_writers_keep_every_session(self):  # smoke: no crash, no leftovers (lock: the test above)
        state = str(self.tmp / "warned")
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import context_guard as cg\n"
                "for i in range(40): cg.write_warned(sys.argv[2], sys.argv[3], i, 32)\n")
        procs = [subprocess.Popen([sys.executable, "-B", "-c", code, str(ROOT / "scripts"), state, f"/s{n}"])
                 for n in range(6)]
        for proc in procs:
            self.assertEqual(proc.wait(60), 0)
        self.assertEqual(cg.read_warned(state), {f"/s{n}": 39 for n in range(6)})
        self.assertEqual(self.tmp_files(), [])

    def test_once_with_an_unwritable_state_still_warns(self):
        self.big_log()
        self.assertIsNotNone(self.near([turn(150000)], once=self.tmp / "no" / "dir" / "warned"))

    def test_budget_count_with_a_real_log_budget(self):
        import recover
        (self.root / "docs" / "log.md").write_text("Compaction budget: 0\n")
        path = self.transcript([turn(150000)])
        self.assertEqual(recover.budget_count(self.root, "main", str(path)), (0, 0))
        self.assertIsNone(recover.budget_overrun(self.root, "main", str(path)))
        self.assertIn("(0 of 0)", cg.near_cutoff(self.root, self.cfg(), "main", path)[1])


class MeasureOnce(Base):  # B41: one --state reads the transcript and computes the culprits once
    def counting(self):
        calls = {"startups": 0, "breakdown": 0}
        real_startups, real_breakdown = cg.startups, cg.breakdown

        def startups(path):
            calls["startups"] += 1
            return real_startups(path)

        def breakdown(*a, **kw):
            calls["breakdown"] += 1
            return real_breakdown(*a, **kw)

        cg.startups, cg.breakdown = startups, breakdown
        self.addCleanup(setattr, cg, "startups", real_startups)
        self.addCleanup(setattr, cg, "breakdown", real_breakdown)
        return calls

    def test_report_and_system_check_share_one_measure(self):
        (self.root / "docs" / "log.md").write_text("l" * 315000)  # E154: 56 % controllable, the system still largest
        path = self.transcript([turn(200000), BOUNDARY])
        calls = self.counting()
        m = cg.Measure(self.root, self.cfg(), path, 500)
        self.assertTrue(cg.system_is_largest(None, None, None, measure=m))
        out = cg.report(None, None, None, "compact", measure=m)
        self.assertIn("ALARM: compaction loop", "\n".join(out))
        self.assertIn(cg.SYSTEM_ADVICE, "\n".join(out))  # the culprit list and the loop alarm, from the same parts
        self.assertEqual(calls, {"startups": 1, "breakdown": 1})

    def test_measure_matches_the_path_form(self):
        path = self.transcript([turn(100000), BOUNDARY])
        m = cg.Measure(self.root, self.cfg(), path, 500)
        self.assertEqual(cg.report(None, None, None, "compact", measure=m),
                         cg.report(self.root, self.cfg(), path, "compact", hook_chars=500))

    def test_small_startup_computes_no_culprit_in_the_report(self):
        path = self.transcript([turn(20000)])
        calls = self.counting()
        cg.report(self.root, self.cfg(), path, "clear")
        self.assertEqual(calls, {"startups": 1, "breakdown": 0})

    def test_small_startup_or_advice_off_computes_no_culprit_in_the_system_check(self):
        calls = self.counting()
        self.assertFalse(cg.system_is_largest(self.root, self.cfg(), self.transcript([turn(20000)]), 500))
        cfg = dict(self.cfg(), contextGuard={"systemAdvice": False})
        self.assertFalse(cg.system_is_largest(self.root, cfg, self.transcript([turn(100000), BOUNDARY]), 500))
        self.assertEqual(calls["breakdown"], 0)


class Cli(Base):
    def run_cli(self, script, *args):
        env = dict(os.environ, HOME=str(self.home))
        env.pop("CLAUDE_PROJECT_DIR", None)
        return subprocess.run(["python3", "-B", str(ROOT / "scripts" / script), *args], capture_output=True,
                              text=True, env=env, stdin=subprocess.DEVNULL)

    def test_cli_prints_the_report(self):
        self.write_config({"contextGuard": {"systemAdvice": False}})
        path = self.transcript([turn(100000), BOUNDARY])
        r = self.run_cli("context_guard.py", "--root", str(self.root), "--session", str(path), "--source", "compact")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALARM: compaction loop", r.stdout)

    def test_cli_without_transcript_says_unknown_and_exits_0(self):
        r = self.run_cli("context_guard.py", "--root", str(self.root), "--session", str(self.tmp / "nope.jsonl"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Startup context: unknown", r.stdout)

    def test_cli_config_error_exits_2_with_the_message(self):
        (self.root / ".claude" / "gw.json").write_text(json.dumps(dict(BASE_CONFIG, contextGuard={"warn": 0})))
        r = self.run_cli("context_guard.py", "--root", str(self.root))
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.contextGuard.warn: must be at least 1", r.stderr)

    def test_recover_state_smoke(self):
        self.write_config({"contextGuard": {"systemAdvice": False}})
        path = self.transcript([turn(100000), BOUNDARY])
        r = self.run_cli("recover.py", "--state", "--session", str(path), "--source", "compact", "--root", str(self.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("- Startup context of the last stretch: 100,000 tokens = 62 %", r.stdout)
        self.assertIn("- Warning: startup context above 25 %", r.stdout)
        self.assertIn("- ALARM: compaction loop", r.stdout)


class ClearAfterTask(Base):  # E66: a task closed in the stretch with a long conversation asks for /clear
    ROADMAP = "## `0.9`\n\n| Id | Task | Status |\n|---|---|---|\n| E1 | one | {e1} |\n| E2 | two | {e2} |\n"

    def setUp(self):
        super().setUp()
        self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                           "contextGuard": {"cutoff": 100000}, "measure": {"minCalls": 2}})
        self.roadmap("open", "open", "start")

    def roadmap(self, e1, e2, message, extra=""):
        (self.root / "docs" / "roadmap.md").write_text(self.ROADMAP.format(e1=e1, e2=e2) + extra)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"],
                       check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", message], check=True, env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))

    def session(self, last=40000, first=10000):
        return self.transcript([turn(first, timestamp="2000-01-01T00:00:00Z"), turn(last)])

    def test_closed_tasks_lists_rows_turned_done_oldest_first(self):
        self.roadmap("done (2026-11-19)", "open", "close E1")
        self.roadmap("done", "done", "close E2")
        self.assertEqual(cg.closed_tasks(self.root, self.cfg(), ""), ["E1", "E2"])

    def test_e30_closed_tasks_gives_git_the_time_limit_of_contextGuard_gitTimeout(self):
        from unittest import mock
        self.roadmap("done", "open", "close E1")
        real = subprocess.run
        for value, expected in ((None, 10), (77, 77)):
            self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                               "contextGuard": {"cutoff": 100000} if value is None
                               else {"cutoff": 100000, "gitTimeout": value}})
            seen = []

            def spy(*a, **kw):
                if a[0][3] in ("log", "show"):  # the git calls of closed_tasks (the config loader's carry no limit)
                    seen.append(kw.get("timeout"))
                return real(*a, **kw)
            with mock.patch.object(subprocess, "run", spy):
                self.assertEqual(cg.closed_tasks(self.root, self.cfg(), ""), ["E1"])
            self.assertTrue(seen and set(seen) == {expected}, (value, seen))

    def test_a_row_born_done_or_reopened_does_not_count(self):
        self.roadmap("open", "open", "new row already done", "| E3 | x | done |\n")
        self.roadmap("open", "open", "E3 reopened", "| E3 | x | open |\n")
        self.assertEqual(cg.closed_tasks(self.root, self.cfg(), ""), [])

    def test_commits_before_the_stretch_do_not_count(self):
        self.roadmap("done", "open", "close E1")
        self.assertEqual(cg.closed_tasks(self.root, self.cfg(), "2999-01-01T00:00:00Z"), [])

    def test_warns_with_the_closed_task_and_the_growth(self):
        self.roadmap("done", "open", "close E1")
        tasks, message, start = cg.clear_after_task(self.root, self.cfg(), self.session())
        self.assertEqual(tasks, ["E1"])
        self.assertEqual(start, "2000-01-01T00:00:00Z")
        self.assertEqual(message, "Task E1 closed in this stretch and the conversation since its start weighs 30,000 "
                         "tokens (30 % of the compaction cutoff 100,000; contextGuard.clearAfterTask 0.25): with the "
                         "log up to date and everything pushed, do not chain the next task; ask the user for /clear in "
                         "one line (a long context is almost all the spend; the log is enough to resume), and answer a "
                         "\"next\" after a close the same way.")

    def test_e151_silent_while_the_session_is_below_measure_minCalls(self):
        self.roadmap("done", "open", "close E1")
        self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                           "contextGuard": {"cutoff": 100000}, "measure": {"minCalls": 3}})
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), self.session()))  # 2 calls < 3

    def test_e151_speaks_at_minCalls_and_when_minCalls_is_off(self):
        self.roadmap("done", "open", "close E1")
        for given in (2, 0):
            self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                               "contextGuard": {"cutoff": 100000}, "measure": {"minCalls": given}})
            self.assertEqual(cg.clear_after_task(self.root, self.cfg(), self.session())[0], ["E1"], given)

    def test_e151_calls_count_only_after_the_last_boundary(self):
        self.roadmap("done", "open", "close E1")
        path = self.transcript([turn(10000, timestamp="2000-01-01T00:00:00Z"), turn(20000), BOUNDARY,
                                turn(10000, timestamp="2000-01-02T00:00:00Z"), turn(40000)])
        self.assertEqual(cg.stretch_calls(path), 2)
        self.assertEqual(cg.stretch_calls(self.tmp / "missing.jsonl"), 0)

    def test_review7_calls_count_responses_not_lines(self):
        def block(i):
            e = turn(10000)
            e["message"]["id"] = f"msg_{i}"
            return e
        path = self.transcript([block(1), block(1), block(1), block(2), block(2), block(2)])
        self.assertEqual(cg.stretch_calls(path), 2)
        self.roadmap("done", "open", "close E1")
        self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                           "contextGuard": {"cutoff": 100000}, "measure": {"minCalls": 5}})
        t = self.transcript([dict(block(1), timestamp="2000-01-01T00:00:00Z"), block(1), block(1), block(2), block(2),
                             dict(turn(40000), message=dict(turn(40000)["message"], id="msg_2"))])
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), t))  # 2 calls < 5, not 6 lines

    def test_review8_reviewed_points_without_since_is_empty(self):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)
        git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t"]
        remote = self.tmp / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=env)
        subprocess.run(git + ["remote", "add", "origin", str(remote)], check=True, env=env)
        (self.root / "f.txt").write_text("x")
        subprocess.run(git + ["add", "-A"], check=True, env=env)
        subprocess.run(git + ["commit", "-q", "-m", "fix(E1): review\n\nFindings: 2"], check=True, env=env)
        subprocess.run(git + ["push", "-q", "-u", "origin", "HEAD"], check=True, env=env)
        self.assertEqual(cg.reviewed_points(self.root, self.cfg(), ""), [])
        self.assertEqual(len(cg.reviewed_points(self.root, self.cfg(), "2000-01-01T00:00:00Z")), 1)

    def test_review4_each_kind_of_warning_has_its_own_count(self):
        state, path = self.tmp / "warn", self.session()
        with mock.patch.object(cg, "clear_after_task",
                               return_value=(["a", "b"], "Review a, b (Findings:) pushed", "s")):
            self.assertIn("Review", cg.clear_after_task_once(self.root, self.cfg(), path, state))
            self.assertIsNone(cg.clear_after_task_once(self.root, self.cfg(), path, state))
        with mock.patch.object(cg, "clear_after_task", return_value=(["E1"], "Task E1 closed", "s")):
            self.assertEqual(cg.clear_after_task_once(self.root, self.cfg(), path, state), "Task E1 closed")

    def test_e151_a_pushed_stretch_with_findings_asks_for_clear(self):
        remote = self.tmp / "remote.git"
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)
        git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True, env=env)
        subprocess.run(git + ["remote", "add", "origin", str(remote)], check=True, env=env)
        (self.root / "f.txt").write_text("x")
        subprocess.run(git + ["add", "-A"], check=True, env=env)
        subprocess.run(git + ["commit", "-q", "-m", "fix(E1): review\n\nFindings: 2"], check=True, env=env)
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), self.session()))  # not pushed yet
        subprocess.run(git + ["push", "-q", "-u", "origin", "HEAD"], check=True, env=env)
        tasks, message, _ = cg.clear_after_task(self.root, self.cfg(), self.session())
        self.assertEqual(len(tasks), 1)
        self.assertIn("(Findings:) pushed in this stretch", message)

    def test_silent_below_the_growth_even_with_a_big_startup(self):
        self.roadmap("done", "open", "close E1")
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), self.session(last=80000, first=60000)))

    def test_silent_without_a_closed_task(self):
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), self.session()))

    def test_zero_turns_it_off(self):
        self.roadmap("done", "open", "close E1")
        self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}],
                           "contextGuard": {"cutoff": 100000, "clearAfterTask": 0}})
        self.assertIsNone(cg.clear_after_task(self.root, self.cfg(), self.session()))

    def test_once_per_closed_task(self):
        self.roadmap("done", "open", "close E1")
        state, path = self.tmp / "warn", self.session()
        self.assertIn("Task E1 closed", cg.clear_after_task_once(self.root, self.cfg(), path, state))
        self.assertIsNone(cg.clear_after_task_once(self.root, self.cfg(), path, state))
        self.roadmap("done", "done", "close E2")
        self.assertIn("Task E1, E2 closed", cg.clear_after_task_once(self.root, self.cfg(), path, state))

    def test_a_new_stretch_warns_again_after_a_compaction(self):
        from unittest import mock
        self.roadmap("done", "open", "close E1")
        state = self.tmp / "warn"
        first = self.transcript([turn(10000), turn(40000)])
        self.assertIn("Task E1 closed", cg.clear_after_task_once(self.root, self.cfg(), first, state))
        self.assertIsNone(cg.clear_after_task_once(self.root, self.cfg(), first, state))
        # a compaction restarts the count: one task closed in the second stretch must warn, not be hidden by the 1
        second = self.transcript([turn(10000), turn(40000), BOUNDARY, turn(10000), turn(40000)])
        with mock.patch.object(cg, "closed_tasks", return_value=["E2"]):
            self.assertIn("Task E2 closed", cg.clear_after_task_once(self.root, self.cfg(), second, state))
            self.assertIsNone(cg.clear_after_task_once(self.root, self.cfg(), second, state))

    def test_silent_when_the_window_is_not_known(self):
        self.roadmap("done", "open", "close E1")
        cfg = self.cfg()  # cutoff given here, but not written in .claude/gw.json
        self.write_config({"roadmapFiles": [{"path": "docs/roadmap.md", "done": "done", "open": ["open"]}]})
        self.assertFalse(cg.window_known(self.root, MODEL))
        self.assertIsNone(cg.clear_after_task(self.root, cfg, self.session()))

    def test_recover_state_prints_the_warning(self):
        import recover
        self.roadmap("done", "open", "close E1")
        out = []
        recover.state(self.root, str(self.session()), out, [])
        self.assertIn("- Warning: Task E1 closed in this stretch", "\n".join(out))


if __name__ == "__main__":
    unittest.main()
