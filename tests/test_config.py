"""scripts/config.py: validation, defaults, CLI and failing closed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import config  # noqa: E402

SCRIPT = ROOT / "scripts" / "config.py"
VALID = {"version": "0.1.0", "language": "en", "log": "docs/log.md", "protectedBranch": "main",
         "pushToProtected": "pr", "check": ["make check", "make lint"], "reviewMark": "docs/reviewed.txt",
         "content": ["^docs/"]}


def cli(root, *args):
    return subprocess.run(["python3", str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True)


class Config(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        (self.tmp / ".claude").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, data):
        (self.tmp / ".claude" / "gw.json").write_text(json.dumps(data))

    def test_this_repo_config_is_valid(self):
        self.assertEqual(cli(ROOT, "validate").returncode, 0)

    def test_get_languages_fills_a_partial_block_and_a_schema_1_without_language(self):
        base = {k: v for k, v in VALID.items() if k != "language"}
        cases = (dict(base, schemaVersion=2, languages={"code": "en", "docs": {"others": []}}),
                 dict(base, schemaVersion=1, visibleLanguages=["es"]))
        for data in cases:
            with self.subTest(data=data):
                self.write(data)
                r = cli(self.tmp, "get", "languages.docs.primary")
                self.assertEqual((r.returncode, r.stdout.strip()), (0, "en"), r.stderr)

    def test_check_cache_ignore_follows_metrics_ledger_unless_given(self):  # B63
        cases = ((VALID, ["docs/metrics/ledger.jsonl"]),
                 (dict(VALID, metrics={"ledger": "var/tokens.jsonl"}), ["var/tokens.jsonl"]),
                 (dict(VALID, metrics={"ledger": "./var//tokens.jsonl"}), ["var/tokens.jsonl"]),
                 # an absolute ledger or one with a .. segment fails validate since E28 (B2): cache_ignore_e28 below
                 (dict(VALID, metrics={"ledger": "   "}), []),  # blank: no path
                 (dict(VALID, metrics={"ledger": "var\\tokens.jsonl"}), ["var/tokens.jsonl"]),  # git's separator
                 (dict(VALID, metrics={"ledger": "var/tokens.jsonl"}, checkCacheIgnore=["a.txt"]), ["a.txt"]),
                 (dict(VALID, metrics={"ledger": "var/tokens.jsonl"}, checkCacheIgnore=[]), []))
        for data, want in cases:
            with self.subTest(data=data):
                self.write(data)
                r = cli(self.tmp, "get", "checkCacheIgnore", "--json")
                self.assertEqual((r.returncode, json.loads(r.stdout or "null")), (0, want), r.stderr)

    def test_cache_ignore_e28_outside_ledger_gives_none(self):  # B63, called directly: validate refuses these now
        for ledger in ("/abs/tokens.jsonl", "../tokens.jsonl", "var/../../tokens.jsonl", "..", "..\\tokens.jsonl",
                       "var\\..\\..\\tokens.jsonl", "\\abs\\tokens.jsonl", "C:/abs/tokens.jsonl", "c:\\abs\\tokens.jsonl"):
            self.assertEqual(config.cache_ignore_default(dict(VALID, metrics={"ledger": ledger})), [], ledger)

    def test_ci_install_is_unset_until_given_and_an_empty_list_is_a_value(self):
        self.write(VALID)
        r = cli(self.tmp, "get", "ciInstall")
        self.assertEqual(r.returncode, 2)
        self.assertIn("key 'ciInstall' is not set and has no default", r.stderr)
        self.write(dict(VALID, ciInstall=[]))
        r = cli(self.tmp, "get", "ciInstall", "--json")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "[]"))
        self.write(dict(VALID, ciInstall=["npm ci"], setup=["make build"]))
        self.assertEqual(cli(self.tmp, "get", "ciInstall").stdout.splitlines(), ["npm ci"])
        self.assertEqual(cli(self.tmp, "get", "setup").stdout.splitlines(), ["make build"])

    def test_new_keys_default_to_empty_and_reject_bad_values(self):
        self.write(VALID)
        for key in ("setup", "linkRoots", "staleRefs"):
            self.assertEqual(cli(self.tmp, "get", key, "--json").stdout.strip(), "[]", key)
        for bad, needle in ((dict(VALID, setup="make"), "$.setup: expected array"),
                            (dict(VALID, ciInstall=[""]), "$.ciInstall[0]: must not be empty"),
                            (dict(VALID, linkRoots=["../x"]), "$.linkRoots[0]"),
                            (dict(VALID, staleRefs={"skip": ["/abs"]}), "matches none of the allowed forms")):
            self.write(bad)
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_author_deny_default_empty_bad_value_and_matching(self):
        # E41: empty by default; a bad value falls back to it; case-insensitive, email whole, name word whole.
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "authorDeny", "--json").stdout.strip(), "[]")
        self.assertEqual(config.author_deny({"authorDeny": [""]}), [])
        self.write(dict(VALID, authorDeny=[""]))
        self.assertIn("$.authorDeny[0]: must not be empty", cli(self.tmp, "validate").stderr)
        deny = ["Claude", "noreply@anthropic.com"]
        for name, email, hit in (("Claude", "x@y", "Claude"), ("CLAUDE", "x@y", "Claude"),
                                 ("claude[bot]", "x@y", "Claude"), ("Claude Code", "x@y", "Claude"),
                                 ("Zeldris", "NoReply@Anthropic.com", "noreply@anthropic.com"),
                                 ("Claudette", "x@y", None), ("Zeldris", "noreply@anthropic.com.evil", None),
                                 ("Zeldris", "", None), ("", "", None)):
            with self.subTest(name=name, email=email):
                self.assertEqual(config.author_denied(deny, name, email), hit)
        self.assertEqual(config.parse_ident("A B <a@b> 1700000000 +0100"), ("A B", "a@b"))
        self.assertIsNone(config.parse_ident("no email here"))

    def test_release_docs_defaults_to_empty_and_rejects_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "releaseDocs", "--json").stdout.strip(), "[]")
        self.write(dict(VALID, releaseDocs=["README.md", "docs/x.md"]))
        self.assertEqual(cli(self.tmp, "get", "releaseDocs").stdout.splitlines(), ["README.md", "docs/x.md"])
        for bad, needle in ((dict(VALID, releaseDocs="README.md"), "$.releaseDocs: expected array"),
                            (dict(VALID, releaseDocs=["/abs.md"]), "$.releaseDocs[0]"),
                            (dict(VALID, releaseDocs=["../x.md"]), "$.releaseDocs[0]")):
            self.write(bad)
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_ci_ignore_defaults_to_empty_and_rejects_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "ciIgnore", "--json").stdout.strip(), "[]")
        self.write(dict(VALID, ciIgnore=["Vercel", "deploy-*"]))
        self.assertEqual(cli(self.tmp, "get", "ciIgnore").stdout.splitlines(), ["Vercel", "deploy-*"])
        for bad, needle in ((dict(VALID, ciIgnore="Vercel"), "$.ciIgnore: expected array"),
                            (dict(VALID, ciIgnore=[""]), "$.ciIgnore[0]: must not be empty")):
            self.write(bad)
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_agent_map_defaults_and_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "agentMap", "--json").stdout.strip(), "{}")
        self.write(dict(VALID, agentMap={"path": "docs/m.md", "prefixes": {"b/": "backend/src/"}, "roots": ["backend"]}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        for bad, needle in ((dict(VALID, agentMap={"oops": 1}), "$.agentMap: unknown key 'oops'"),
                            (dict(VALID, agentMap={"path": "../m.md"}), "$.agentMap.path"),
                            (dict(VALID, agentMap={"prefixes": {"b/": "../x"}}), "$.agentMap.prefixes.b/"),
                            (dict(VALID, agentMap={"prefixes": {"b/": 3}}), "$.agentMap.prefixes.b/: expected string"),
                            (dict(VALID, agentMap={"prefixes": {"a/b/": "x"}}), "must be one folder-like name"),
                            (dict(VALID, agentMap={"roots": ["/abs"]}), "$.agentMap.roots[0]")):
            self.write(bad)
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_scout_dir_default_and_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "scoutDir").stdout.strip(), ".claude/gw/scout")
        self.write(dict(VALID, scoutDir="docs/scout"))
        self.assertEqual(cli(self.tmp, "get", "scoutDir").stdout.strip(), "docs/scout")
        for bad in ("../x", "/abs", ""):
            self.write(dict(VALID, scoutDir=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$.scoutDir", r.stderr)

    def test_instruction_lines_default_and_own_values(self):
        self.write(VALID)
        self.assertEqual(json.loads(cli(self.tmp, "get", "instructionLines").stdout), {"warn": 150, "fail": 250})
        self.assertEqual(config.instruction_lines({}), (150, 250))
        self.write(dict(VALID, instructionLines={"warn": 100, "fail": 150}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual(config.instruction_lines(config.load(self.tmp)), (100, 150))
        self.assertEqual(config.instruction_lines({"instructionLines": {"warn": 200}}), (200, 250))  # the rest by default
        self.write(dict(VALID, instructionLines={"warn": 250, "fail": 250}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)

    def test_review_trivial_lines_default_own_value_and_invalid(self):
        self.write(VALID)
        self.assertEqual(json.loads(cli(self.tmp, "get", "reviewTrivialLines").stdout), 30)
        self.assertEqual(config.review_trivial_lines({}), 30)
        self.assertEqual(config.review_trivial_lines({"reviewTrivialLines": 0}), 0)
        for bad in ("x", -1, True, None):  # an accessor never trusts a value: the default
            self.assertEqual(config.review_trivial_lines({"reviewTrivialLines": bad}), 30)
        self.write(dict(VALID, reviewTrivialLines=-1))
        self.assertEqual(cli(self.tmp, "validate").returncode, 2)

    def test_review_split_lines_default_own_value_invalid_schema_and_template(self):
        self.write(VALID)
        self.assertEqual(json.loads(cli(self.tmp, "get", "review.splitLines").stdout), 600)
        self.assertEqual(config.review_split_lines({}), 600)
        self.assertEqual(config.review_split_lines({"review": {"splitLines": 0}}), 0)
        self.assertEqual(config.review_split_lines({"review": {"splitLines": 90}}), 90)
        for bad in ("x", -1, True, None, 1.5, {}, []):  # an accessor never trusts a value: the default
            self.assertEqual(config.review_split_lines({"review": {"splitLines": bad}}), 600)
        for bad in ("x", [], None, 3):  # the block itself of the wrong type
            self.assertEqual(config.review_split_lines({"review": bad}), 600)
        self.write(dict(VALID, review={"splitLines": 250}))  # the CLI gives the project's own value
        self.assertEqual(json.loads(cli(self.tmp, "get", "review.splitLines").stdout), 250)
        self.assertEqual(config.review_split_lines(config.load(self.tmp)), 250)
        self.write(dict(VALID, review={"splitLines": -1}))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.review.splitLines", r.stderr)
        self.write(dict(VALID, review={"splitLines": "x"}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 2)
        self.write(dict(VALID, review={"splitLines": 0}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        tpl = json.loads((Path(__file__).resolve().parent.parent / "templates" / "gw.json").read_text())
        self.assertEqual(tpl["review"], {"splitLines": 600})

    def test_ci_local_pass_env_default_own_value_invalid_schema_and_template(self):  # E28 D4
        self.write(VALID)
        r = cli(self.tmp, "get", "ciLocalPassEnv")  # a list prints one item per line: none
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        self.assertEqual(config.ci_local_pass_env({}), [])
        self.assertEqual(config.ci_local_pass_env({"ciLocalPassEnv": ["GIT_CONFIG_GLOBAL", "_X1"]}),
                         ["GIT_CONFIG_GLOBAL", "_X1"])
        for bad in ("PATH", None, True, 3, {}, ["A B"], ["1A"], [""], ["A=1"], [3]):  # never the whole environment
            self.assertEqual(config.ci_local_pass_env({"ciLocalPassEnv": bad}), [], bad)
        self.write(dict(VALID, ciLocalPassEnv=["A B"]))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("ciLocalPassEnv", r.stderr)
        self.write(dict(VALID, ciLocalPassEnv=["TOOL_HOME\n"]))  # anchored like fullmatch: no trailing newline
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("ciLocalPassEnv", r.stderr)
        self.write(dict(VALID, ciLocalPassEnv=["TOOL_HOME"]))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual(config.ci_local_pass_env(config.load(self.tmp)), ["TOOL_HOME"])
        tpl = json.loads((Path(__file__).resolve().parent.parent / "templates" / "gw.json").read_text())
        self.assertEqual(tpl["ciLocalPassEnv"], [])

    def test_log_size_and_log_archive_defaults_and_own_values(self):
        self.write(VALID)
        self.assertEqual(json.loads(cli(self.tmp, "get", "logSize").stdout), 20000)
        self.assertEqual(cli(self.tmp, "get", "logArchive").stdout.strip(), "docs/records/handoff-archive.md")
        self.assertEqual((config.log_size({}), config.log_archive({})), (20000, "docs/records/handoff-archive.md"))
        self.write(dict(VALID, logSize=0, logArchive="notes/old.md"))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual((config.log_size(config.load(self.tmp)), config.log_archive(config.load(self.tmp))), (0, "notes/old.md"))
        for bad in ({"logSize": -1}, {"logArchive": "../x.md"}, {"logArchive": "/abs.md"}):
            self.write(dict(VALID, **bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$." + next(iter(bad)), r.stderr)

    def test_metrics_default_own_values_and_validation(self):
        self.write(VALID)
        default = config.metrics({})
        self.assertEqual(json.loads(cli(self.tmp, "get", "metrics").stdout), default)
        self.assertEqual({k: default[k] for k in ("ledger", "record", "reports")},
                         {"ledger": "docs/metrics/ledger.jsonl", "record": True, "reports": "docs/metrics"})
        self.assertEqual(default["prices"][0]["models"]["claude-opus-5-5"],
                         {"input": 4, "cacheWrite": 5, "cacheRead": 0.2, "output": 20})
        self.assertEqual(config.metrics({"metrics": {"record": False}}), dict(default, record=False))
        own = [{"since": "2027-01-01", "models": {"m": {"input": 1, "cacheWrite": 1, "cacheRead": 1, "output": 1}}}]
        self.assertEqual(config.metrics({"metrics": {"prices": own}})["prices"], own)
        self.write(dict(VALID, metrics={"prices": own}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        bad = [({"record": "yes"}, "$.metrics.record"), ({"reports": ""}, "$.metrics.reports"),
               ({"prices": [{"since": "2027-1-1", "models": {}}]}, "$.metrics.prices[0].since"),
               ({"prices": [{"since": "2027-01-01", "models": {"m": {"input": 1}}}]}, "$.metrics.prices[0].models.m"),
               ({"prices": [{"since": "2027-01-01", "models": {"m": dict(own[0]["models"]["m"], output=-1)}}]},
                "$.metrics.prices[0].models.m.output")]
        for value, where in bad:
            self.write(dict(VALID, metrics=value))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, value)
            self.assertIn(where, r.stderr)

    def test_models_agent_fields_and_check_levers(self):
        self.assertEqual(config.models({}), {"disabled": [], "agentFields": ["model", "effort"], "checkLevers": True,
                                            "sessionCheck": True, "sessionSearchBytes": 33554432})
        self.assertEqual(config.models({"models": {"agentFields": []}})["agentFields"], [])
        self.write(dict(VALID, models={"agentFields": ["effort"], "checkLevers": False}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        for value, where in (({"agentFields": ["speed"]}, "$.models.agentFields[0]"),
                             ({"agentFields": ["model", "model"]}, "$.models.agentFields"),
                             ({"checkLevers": "no"}, "$.models.checkLevers")):
            self.write(dict(VALID, models=value))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, value)
            self.assertIn(where, r.stderr)

    def test_selector_case_session_effort_is_validated(self):
        case = {"case": "Data migration", "skill": "none", "sessionModel": "large", "sessionEffort": "xhigh"}
        self.write(dict(VALID, selector={"cases": [case]}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.write(dict(VALID, selector={"cases": [dict(case, sessionEffort="huge")]}))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.selector.cases[0].sessionEffort", r.stderr)

    def test_metrics_quality_defaults_fill_key_by_key(self):
        default = {"findingsTrailer": "Findings", "retriesTrailer": "Retries", "reworkTypes": ["fix", "revert"],
                   "findingsWords": ["arreglos de la revisión", "review fixes"]}
        self.assertEqual(config.metrics({})["quality"], default)
        self.assertEqual(config.metrics({"metrics": {"quality": {"retriesTrailer": "Tries"}}})["quality"],
                         dict(default, retriesTrailer="Tries"))
        self.assertEqual(config.metrics({"metrics": {"quality": "x"}})["quality"], default)
        self.write(dict(VALID, metrics={"quality": {"reworkTypes": ["fix"]}}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        for value, where in (({"findingsTrailer": "1x"}, "$.metrics.quality.findingsTrailer"),
                             ({"retriesTrailer": "a b"}, "$.metrics.quality.retriesTrailer"),
                             ({"reworkTypes": [""]}, "$.metrics.quality.reworkTypes[0]"),
                             ({"findingsWords": [""]}, "$.metrics.quality.findingsWords[0]"),
                             ({"other": 1}, "$.metrics.quality")):
            self.write(dict(VALID, metrics={"quality": value}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, value)
            self.assertIn(where, r.stderr)

    def test_context_guard_default_and_own_values(self):
        self.write(VALID)
        default = {"cutoff": 0, "window": 200000, "autocompactShare": 0.8, "warn": 25, "alarm": 50,
                   "charsPerToken": 3.5, "bigWindow": 1000000, "systemAdvice": True, "remoteSystemAdvice": False, "nearRatio": 0.8,
                   "warnedMax": 32, "clearAfterTask": 0.25, "gitTimeout": 10}
        self.assertEqual(json.loads(cli(self.tmp, "get", "contextGuard").stdout), default)
        self.assertEqual(config.context_guard({}), default)
        self.assertEqual(config.context_guard({"contextGuard": {"cutoff": 140000}}), dict(default, cutoff=140000))
        self.write(dict(VALID, contextGuard={"cutoff": 140000, "autocompactShare": 1, "warn": 10}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)

    def test_e30_time_limit_keys_keep_their_defaults_and_fail_closed_on_bad_values(self):
        self.write(VALID)
        defaults = {"reviewGitTimeout": 120, "configGuard": {"gitTimeout": 10},
                    "doctor": {"timeoutSeconds": {"scout": 60, "imagemagick": 30, "gh": 10}},
                    "metrics": {"gitTimeout": 30}}
        for key, want in defaults.items():
            got = json.loads(cli(self.tmp, "get", key).stdout)
            self.assertEqual(got if key != "metrics" else {"gitTimeout": got["gitTimeout"]}, want, key)
        self.assertEqual(config.context_guard({})["gitTimeout"], 10)
        self.assertEqual(config.questions({}), {"path": "docs/questions.md", "isCodeTimeout": 30})
        self.assertEqual(config.task_record({})["gitTimeout"], 10)
        self.assertEqual(config.scope_guard({})["vendoredTimeout"], 30)
        self.assertEqual(config.doctor_timeouts({}), {"scout": 60, "imagemagick": 30, "gh": 10})
        self.assertEqual(config.doctor_timeouts({"doctor": {"timeoutSeconds": {"gh": 5, "scout": 0}}}),
                         {"scout": 60, "imagemagick": 30, "gh": 5})  # 0 is under the minimum: the default
        self.assertEqual(config.int_setting(self.tmp, "configGuard", "gitTimeout"), 10)
        self.write(dict(VALID, configGuard={"gitTimeout": 25}, reviewGitTimeout=0))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual(config.int_setting(self.tmp, "configGuard", "gitTimeout"), 25)
        self.assertEqual(config.int_setting(self.tmp, "reviewGitTimeout"), 0)
        for key, bad, where in (("reviewGitTimeout", -1, "$.reviewGitTimeout"), ("reviewGitTimeout", 3601, "$.reviewGitTimeout"),
                                ("configGuard", {"gitTimeout": 0}, "$.configGuard.gitTimeout"),
                                ("configGuard", {"gitTimeout": 601}, "$.configGuard.gitTimeout"),
                                ("doctor", {"timeoutSeconds": {"gh": 0}}, "$.doctor.timeoutSeconds.gh"),
                                ("doctor", {"timeoutSeconds": {"scout": "60"}}, "$.doctor.timeoutSeconds.scout"),
                                ("contextGuard", {"gitTimeout": 0}, "$.contextGuard.gitTimeout"),
                                ("questions", {"isCodeTimeout": 0}, "$.questions.isCodeTimeout"),
                                ("taskRecord", {"gitTimeout": 0}, "$.taskRecord.gitTimeout"),
                                ("scopeGuard", {"vendoredTimeout": 0}, "$.scopeGuard.vendoredTimeout")):
            self.write(dict(VALID, **{key: bad}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, (key, bad))
            self.assertIn(where, r.stderr)
            if key == "configGuard":  # a guard that cannot trust the value still runs, with the default
                self.assertEqual(config.int_setting(self.tmp, "configGuard", "gitTimeout"), 10)

    def test_context_guard_bad_values_fail_with_their_reason(self):
        cases = [({"warn": 0}, "$.contextGuard.warn: must be at least 1, got 0"),
                 ({"alarm": 101}, "$.contextGuard.alarm: must be at most 100, got 101"),
                 ({"window": 999}, "$.contextGuard.window: must be at least 1000, got 999"),
                 ({"autocompactShare": 0}, "$.contextGuard.autocompactShare: must be above 0, got 0"),
                 ({"nearRatio": 1.5}, "$.contextGuard.nearRatio: must be at most 1, got 1.5"),
                 ({"warnedMax": 0}, "$.contextGuard.warnedMax: must be at least 1, got 0"),
                 ({"warnedMax": 2.5}, "$.contextGuard.warnedMax"),
                 ({"autocompactShare": 1.5}, "$.contextGuard.autocompactShare: must be at most 1, got 1.5"),
                 ({"cutoff": -1}, "$.contextGuard.cutoff: must be at least 0, got -1"),
                 ({"charsPerToken": 0}, "$.contextGuard.charsPerToken: must be above 0, got 0"),
                 ({"charsPerToken": "3"}, "$.contextGuard.charsPerToken"),
                 ({"bigWindow": 999}, "$.contextGuard.bigWindow: must be at least 1000, got 999"),
                 ({"limit": 1}, "$.contextGuard: unknown key 'limit'")]
        for bad, message in cases:
            self.write(dict(VALID, contextGuard=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(message, r.stderr)

    def test_context_guard_new_keys_set_values(self):
        self.write(dict(VALID, contextGuard={"charsPerToken": 4, "bigWindow": 500000}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual(config.context_guard({"contextGuard": {"charsPerToken": 4}})["charsPerToken"], 4)
        self.assertEqual(config.context_guard({"contextGuard": {"bigWindow": 500000}})["bigWindow"], 500000)

    def test_subagent_keys_defaults_set_values_and_bad_values(self):
        default = {"subagentCap": 30, "subagentCapStep": 10, "subagentCounterStaleDays": 7,
                   "subagentTranscriptBytes": 524288, "subagentCapAction": "ask"}
        self.write(VALID)
        self.assertEqual(config.subagent_settings(self.tmp), default)
        for key, value in default.items():
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), str(value))
        own = {"subagentCap": 5, "subagentCapStep": 2, "subagentCounterStaleDays": 1,
               "subagentTranscriptBytes": 2048, "subagentCapAction": "deny"}
        self.write(dict(VALID, **own))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.assertEqual(config.subagent_settings(self.tmp), own)
        cases = [({"subagentCapStep": 0}, "$.subagentCapStep: must be at least 1, got 0"),
                 ({"subagentCounterStaleDays": -1}, "$.subagentCounterStaleDays: must be at least 1, got -1"),
                 ({"subagentTranscriptBytes": 10}, "$.subagentTranscriptBytes: must be at least 1024, got 10"),
                 ({"subagentTranscriptBytes": 67108865}, "$.subagentTranscriptBytes: must be at most 67108864"),
                 ({"subagentCapAction": "block"}, "$.subagentCapAction: must be one of ['ask', 'warn', 'deny'], got 'block'"),
                 ({"subagentCapStep": "3"}, "$.subagentCapStep")]
        for bad, message in cases:
            self.write(dict(VALID, **bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(message, r.stderr)
            self.assertEqual(config.subagent_settings(self.tmp), default, "an invalid config gives the defaults")

    def test_script_keys_of_c4_defaults_set_values_and_bad_values(self):
        defaults = {"commandTimeout": "900", "commandKillGrace": "5", "installLocal": "false",
                    "prepushClashBranches": "10", "reviewBeforeMainListFiles": "10", "checkTailLines": "40",
                    "mergeCleanup": "true", "privateCheck.maxHits": None}
        self.write(VALID)
        for key, value in defaults.items():
            if value is not None:
                self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), value, key)
        self.assertIn("package-lock.json", cli(self.tmp, "get", "installLockfiles").stdout.split("\n"))
        self.assertEqual(len(cli(self.tmp, "get", "installLockfiles").stdout.split()), 25)
        self.assertEqual(cli(self.tmp, "get", "wholeReadSkipExtensions").stdout.split(),
                         [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".pdf", ".ipynb"])
        self.assertEqual(cli(self.tmp, "get", "wholeReadPaths").stdout.strip(), ".claude/gw.json")
        self.assertEqual(cli(self.tmp, "get", "retro.decidedWords").stdout.strip().split("|")[:2],
                         ["aplicad[ao]s?", "rechazad[ao]s?"])
        self.assertEqual(cli(self.tmp, "get", "retro.filePattern").stdout.strip(), "(^|/)retro-[^/]*\\.md$")
        self.assertIn("SyntaxError", cli(self.tmp, "get", "redWithoutFix.compileRegex").stdout)
        self.assertIn("[[:space:]]", cli(self.tmp, "get", "redWithoutFix.testRegex").stdout)
        default = json.loads(cli(self.tmp, "default", "redWithoutFix").stdout)  # the whole object, as retro has it
        self.assertEqual(sorted(default), ["compileRegex", "inlineTestNote", "testPathRegex", "testRegex"])
        self.assertIn("SyntaxError", default["compileRegex"])
        self.assertIn("[[:space:]]", default["testRegex"])
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["redWithoutFix"], default)
        self.assertEqual(cli(self.tmp, "get", "branchPrefixes.agent").stdout.split(), ["worktree-agent-*", "agent/*"])
        self.assertEqual(cli(self.tmp, "get", "branchPrefixes.keep").stdout.split(), ["claude/*"])
        self.assertEqual(config.private_check({})["maxHits"], 10)
        self.assertEqual(config.private_check({"privateCheck": {"emails": False}})["maxHits"], 10)
        # `default KEY` needs no config at all (a script's fallback when the config cannot be read)
        (self.tmp / ".claude" / "gw.json").write_text("{not json")
        self.assertEqual(cli(self.tmp, "default", "checkLockWait").stdout.strip(), "0")
        self.assertEqual(cli(self.tmp, "default", "installLocal").stdout.strip(), "false")
        r = cli(self.tmp, "default", "noSuchKey")
        self.assertEqual(r.returncode, 2)
        self.assertIn("key 'noSuchKey' has no default in the schema", r.stderr)
        own = {"commandTimeout": 60, "commandKillGrace": 2, "installLockfiles": ["a.lock"], "installLocal": True,
               "prepushClashBranches": 3, "reviewBeforeMainListFiles": 4, "checkTailLines": 7,
               "retro": {"statusMarker": "(Decision)"}, "redWithoutFix": {"compileRegex": "boom"},
               "branchPrefixes": {"keep": ["wip/*"]}, "mergeCleanup": False, "wholeReadSkipExtensions": [".svg"],
               "wholeReadPaths": ["docs/notes/"], "privateCheck": {"maxHits": 2}}
        self.write(dict(VALID, **own))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        for key in ("commandTimeout", "commandKillGrace", "prepushClashBranches", "reviewBeforeMainListFiles",
                    "checkTailLines"):
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), str(own[key]))
        self.assertEqual(cli(self.tmp, "get", "installLocal").stdout.strip(), "true")
        self.assertEqual(cli(self.tmp, "get", "mergeCleanup").stdout.strip(), "false")
        self.assertEqual(cli(self.tmp, "get", "retro.statusMarker").stdout.strip(), "(Decision)")
        self.assertEqual(cli(self.tmp, "get", "retro.filePattern").stdout.strip(), "(^|/)retro-[^/]*\\.md$",
                         "an inner key not given keeps its default")
        self.assertEqual(cli(self.tmp, "get", "redWithoutFix.compileRegex").stdout.strip(), "boom")
        self.assertEqual(cli(self.tmp, "get", "branchPrefixes.keep").stdout.split(), ["wip/*"])
        self.assertEqual(cli(self.tmp, "get", "branchPrefixes.agent").stdout.split(), ["worktree-agent-*", "agent/*"])
        self.assertEqual(config.private_check(config.load(self.tmp))["maxHits"], 2)
        cases = [({"commandTimeout": 0}, "$.commandTimeout: must be at least 1, got 0"),
                 ({"commandKillGrace": 0}, "$.commandKillGrace: must be at least 1, got 0"),
                 ({"prepushClashBranches": 0}, "$.prepushClashBranches: must be at least 1, got 0"),
                 ({"reviewBeforeMainListFiles": -1}, "$.reviewBeforeMainListFiles: must be at least 1, got -1"),
                 ({"checkTailLines": 0}, "$.checkTailLines: must be at least 1, got 0"),
                 ({"installLocal": "yes"}, "$.installLocal: expected boolean, got str"),
                 ({"mergeCleanup": 1}, "$.mergeCleanup: expected boolean, got int"),
                 ({"installLockfiles": [""]}, "$.installLockfiles[0]: must not be empty"),
                 ({"wholeReadSkipExtensions": ["png"]}, "$.wholeReadSkipExtensions[0]"),
                 ({"branchPrefixes": {"other": []}}, "$.branchPrefixes: unknown key 'other'"),
                 ({"redWithoutFix": {"testRegex": ""}}, "$.redWithoutFix.testRegex: must not be empty"),
                 ({"retro": {"decidedWords": "\\bdone\\b"}}, "$.retro.decidedWords: '\\\\bdone\\\\b' uses '\\\\b'"),
                 ({"retro": {"filePattern": "(unclosed"}}, "$.retro.filePattern: '(unclosed' is not a valid regex"),
                 ({"privateCheck": {"maxHits": 0}}, "maxHits: must be at least 1, got 0")]
        for bad, message in cases:
            self.write(dict(VALID, **bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(message, r.stderr)

    def test_path_keys_must_stay_inside_the_repo(self):  # D181: "/" or "../" would match files outside the repo
        for key in ("wholeReadDenyPaths", "readPointers"):
            for bad in ("/", "../", "/etc/passwd", "~/notes.md", "docs/../../x", ".."):
                self.write(dict(VALID, **{key: {bad: "tool"}}))
                r = cli(self.tmp, "validate")
                self.assertEqual(r.returncode, 2, (key, bad))
                self.assertIn(f"$.{key} key: {bad!r} must be a repo-relative path", r.stderr)
                self.assertIn("e.g. docs/plan.md", r.stderr)
            for good in ("docs/plan.md", "docs/", "./docs/x.md", "a..b/c.md", "docs/..notes.md"):
                self.write(dict(VALID, **{key: {good: "tool"}}))
                r = cli(self.tmp, "validate")
                self.assertEqual(r.returncode, 0, (key, good, r.stderr))
        self.write(dict(VALID, wholeReadDenyPaths={"": "tool"}))
        r = cli(self.tmp, "validate")
        self.assertIn("$.wholeReadDenyPaths key: must not be empty", r.stderr)

    def test_e28_protected_branch_must_be_a_branch_name(self):  # A1: git would read "--upload-pack=..." as an option
        for bad in ("--upload-pack=touch x;", "-x", "a b", "a..b", "a~1", "a^", "a:b", "a?", "a*", "a[b", "a\\b",
                    "/main", "main/", "a@{1}", "main\n", "a\tb", "main.lock", "a.lock/b", ".x", "a/.b",
                    "a//b", "x.", "@"):
            self.write(dict(VALID, protectedBranch=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(f"$.protectedBranch: {bad!r} must be a git branch name", r.stderr)
        for good in ("main", "master", "release/1.0", "feat-x", "feature-x", "v1.2", "a.b_c", "a@b", "x.locked"):
            self.write(dict(VALID, protectedBranch=good))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 0, (good, r.stderr))

    def test_e28_metrics_ledger_must_stay_inside_the_repo(self):  # B2: "../../.bashrc" got JSON rows appended
        for bad in ("../../.bashrc", "/etc/passwd", "~/.bashrc", "docs/../../x", "..", "..\\..\\.bashrc",
                    "var\\..\\..\\x", "\\abs\\x", "C:/x", "c:\\x", "x.jsonl\n"):
            self.write(dict(VALID, metrics={"ledger": bad}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(f"$.metrics.ledger: {bad!r} must be a repo-relative path", r.stderr)
            self.assertIn("move the file into the repo and set metrics.ledger", r.stderr)
        for good in ("docs/metrics/ledger.jsonl", "ledger.jsonl", "./data/t.jsonl", "a..b/t.jsonl"):
            self.write(dict(VALID, metrics={"ledger": good}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 0, (good, r.stderr))

    def test_c4_keys_are_in_the_template_and_the_skip_list(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        for key in ("commandTimeout", "commandKillGrace", "installLockfiles", "installLocal", "prepushClashBranches",
                    "reviewBeforeMainListFiles", "checkTailLines", "retro", "redWithoutFix", "branchPrefixes",
                    "mergeCleanup", "wholeReadSkipExtensions", "wholeReadPaths", "releaseCheckBranches",
                    "wholeReadDenyPaths", "otherRepoReadWarn"):
            self.assertEqual(template[key], schema[key]["default"], key)
            self.assertIn(key, schema["fullCheckSkipKeys"]["default"], key)
            self.assertIn(key, template["fullCheckSkipKeys"], key)

    def test_the_template_gvsd_block_is_the_schema_default(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["gvsd"], schema["gvsd"]["default"])
        self.assertEqual(template["gvsd"]["fieldMaxChars"], 200)

    def test_the_template_fullCheckSkipKeys_is_the_schema_default(self):
        # E121: subagentProjectNote, wholeReadShortLines and review were missing from the template's list.
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["fullCheckSkipKeys"], schema["fullCheckSkipKeys"]["default"])
        for key in ("ciWaitNoneGrace", "ciWaitErrors"):
            self.assertEqual(template[key], schema[key]["default"], key)
            self.assertIn(key, template["fullCheckSkipKeys"], key)

    def test_roadmap_destination_words_default_custom_and_bad_value(self):  # E125
        default = ["para el parche", "para la", "for patch", "for the patch"]
        self.assertEqual(config.roadmap_destination_words({}), default)
        self.assertEqual(config.roadmap_destination_words({"roadmapDestinationWords": ["pour"]}), ["pour"])
        for bad in ([], "para", None, [""], [1], ["ok", 2]):
            self.assertEqual(config.roadmap_destination_words({"roadmapDestinationWords": bad}), default, bad)
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["roadmapDestinationWords"], default)
        self.assertIn("roadmapDestinationWords", template["fullCheckSkipKeys"])

    def test_roadmap_edit_guard_default_values_and_bad_value(self):  # E123
        self.assertEqual(config.roadmap_edit_guard({}), "deny")
        for mode in ("deny", "warn", "off"):
            self.assertEqual(config.roadmap_edit_guard({"roadmapEditGuard": mode}), mode)
        for bad in ("block", "", None, True, 1, ["off"]):
            self.assertEqual(config.roadmap_edit_guard({"roadmapEditGuard": bad}), "deny", bad)
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["roadmapEditGuard"], "deny")
        self.assertIn("roadmapEditGuard", template["fullCheckSkipKeys"])

    def test_test_unit_timeout_default_value_and_bad_value(self):  # B42
        self.assertEqual(config.test_unit_timeout({}), 1800)
        self.assertEqual(config.test_unit_timeout({"testUnitTimeout": 0}), 0)
        self.assertEqual(config.test_unit_timeout({"testUnitTimeout": 90}), 90)
        for bad in (-1, "60", True, 1.5):  # fails closed with its reason, as testJobs does (review B42 n.º 6)
            with self.assertRaises(config.ConfigError, msg=bad) as ctx:
                config.test_unit_timeout({"testUnitTimeout": bad})
            self.assertIn(f"testUnitTimeout must be an integer >= 0 (seconds; 0 = no limit), got {bad!r}",
                          str(ctx.exception))
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["testUnitTimeout"], 1800)
        self.assertIn("testUnitTimeout", template["fullCheckSkipKeys"])

    def test_c8_modes_default_and_skip_list(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(config.modes({}), {"careful": True, "questions": False,
                                              "carefulExempt": ["/tmp/", "/var/tmp/", "$TMPDIR/", "${TMPDIR}/"],
                                              "carefulWorktrees": [".claude/worktrees/"]})
        self.assertEqual(config.modes({"modes": {"careful": False}})["careful"], False)
        self.assertIn("modes", schema["fullCheckSkipKeys"]["default"])
        self.assertIn("modes", template["fullCheckSkipKeys"])

    def test_instruction_lines_bad_values_fail_with_their_reason(self):
        cases = [({"warn": 200, "fail": 100}, "$.instructionLines: warn (200) must not be above fail (100)"),
                 ({"warn": 300}, "warn (300) must not be above fail (250)"),
                 ({"fail": 100}, "warn (150) must not be above fail (100)"),
                 ({"warn": "x"}, "$.instructionLines.warn: expected integer, got str"),
                 ({"warn": 1.5}, "$.instructionLines.warn: expected integer, got float"),
                 ({"fail": True}, "$.instructionLines.fail: expected integer, got bool"),
                 ({"warn": -1}, "$.instructionLines.warn: must be at least 1, got -1"),
                 ({"fail": 0}, "$.instructionLines.fail: must be at least 1, got 0"),
                 ({"warning": 10}, "$.instructionLines: unknown key 'warning'"),
                 (5, "$.instructionLines: expected object, got int")]
        for bad, why in cases:
            self.write(dict(VALID, instructionLines=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(why, r.stderr)

    def test_subagent_cap_default_and_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "subagentCap").stdout.strip(), "30")
        self.write(dict(VALID, subagentCap=50))
        self.assertEqual(cli(self.tmp, "get", "subagentCap").stdout.strip(), "50")
        cases = {0: "must be at least 1, got 0", -3: "must be at least 1, got -3", "x": "expected integer, got str",
                 2.5: "expected integer, got float", True: "expected integer, got bool"}
        for bad, why in cases.items():
            self.write(dict(VALID, subagentCap=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$.subagentCap", r.stderr)
            self.assertIn(why, r.stderr)

    def test_whole_read_warn_bytes_default_and_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "wholeReadWarnBytes").stdout.strip(), "20000")
        self.write(dict(VALID, wholeReadWarnBytes=0))
        self.assertEqual(cli(self.tmp, "get", "wholeReadWarnBytes").stdout.strip(), "0")
        for bad, why in {-1: "must be at least 0, got -1", "x": "expected integer, got str"}.items():
            self.write(dict(VALID, wholeReadWarnBytes=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$.wholeReadWarnBytes", r.stderr)
            self.assertIn(why, r.stderr)

    def test_a13_stop_and_check_cache_keys_default_set_and_bad_values(self):
        self.write(VALID)
        defaults = {"stopPushMarkerMaxAge": "3600", "stopGitTimeout": "30", "hookStdinWait": "3",
                    "checkReuseTtl": "86400", "checkReuseKeep": "50", "stopSeverity.unpushed": "block",
                    "stopSeverity.logRequired": "block", "stopSeverity.ciPending": "block", "stopCiTimeout": "30"}
        for key, value in defaults.items():
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), value, key)
        self.write(dict(VALID, stopPushMarkerMaxAge=7200, stopGitTimeout=5, hookStdinWait=0.5, checkReuseTtl=0,
                        checkReuseKeep=7, stopCiTimeout=5, stopSeverity={"unpushed": "warn", "ciPending": "off"}))
        for key, value in {"stopPushMarkerMaxAge": "7200", "stopGitTimeout": "5", "hookStdinWait": "0.5",
                           "checkReuseTtl": "0", "checkReuseKeep": "7", "stopSeverity.unpushed": "warn",
                           "stopSeverity.logRequired": "block", "stopCiTimeout": "5", "stopSeverity.ciPending": "off"}.items():
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), value, key)
        bad = {"stopPushMarkerMaxAge": (0, "$.stopPushMarkerMaxAge: must be at least 1, got 0"),
               "stopCiTimeout": (0, "$.stopCiTimeout: must be at least 1, got 0"),
               "stopGitTimeout": (601, "$.stopGitTimeout: must be at most 600, got 601"),
               "hookStdinWait": (0, "$.hookStdinWait: must be at least 0.1, got 0"),
               "checkReuseTtl": ("x", "$.checkReuseTtl: expected integer, got str"),
               "checkReuseKeep": (0, "$.checkReuseKeep: must be at least 1, got 0"),
               "stopSeverity": ({"unpushed": "off"}, "$.stopSeverity.unpushed: must be one of ['block', 'warn'], got 'off'")}
        for key, (value, why) in bad.items():
            self.write(dict(VALID, **{key: value}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, key)
            self.assertIn(why, r.stderr)

    def test_a13_recover_and_handoff_keys_default_set_and_bad_values(self):
        self.write(VALID)
        defaults = {"recover.logLines": "25", "recover.statusLines": "15", "recover.worktrees": "10",
                    "recover.otherBranches": "10", "recover.branchRow": "120", "recover.worktreeRow": "200",
                    "recover.outputCap": "9500", "recover.gitWait": "5", "recover.searchMax": "10",
                    "recover.searchWidth": "300", "handoff.rowLimit": "600", "handoff.cellLimit": "800",
                    "handoff.doneItems": "5", "taskId": r"[A-Z]{2,5}-\d+[a-z]?"}
        for key, value in defaults.items():
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), value, key)
        self.write(dict(VALID, recover={"logLines": 40}, handoff={"doneItems": 8}, taskId="T\\d+"))
        for key, value in {"recover.logLines": "40", "recover.statusLines": "15", "handoff.doneItems": "8",
                           "handoff.rowLimit": "600", "taskId": "T\\d+"}.items():
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), value, key)
        bad = {"recover": ({"logLines": 4}, "$.recover.logLines: must be at least 5, got 4"),
               "handoff": ({"doneItems": 0}, "$.handoff.doneItems: must be at least 1, got 0")}
        for key, (value, why) in bad.items():
            self.write(dict(VALID, **{key: value}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, key)
            self.assertIn(why, r.stderr)
        for value, why in (({"outputCap": 9901}, "must be at most 9900"), ({"gitWait": 0}, "must be at least 1"),
                           ({"searchWidth": 39}, "must be at least 40"), ({"worktrees": "x"}, "expected integer")):
            self.write(dict(VALID, recover=value))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, value)
            self.assertIn(why, r.stderr)

    def test_a13_c6_getters_default_set_value_and_bad_value_gives_default(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        getters = {"commitTypes": config.commit_types, "patchCommitTypes": config.patch_commit_types,
                   "ciGreenConclusions": config.ci_green_conclusions, "ciSystemCommands": config.ci_system_commands,
                   "staleRefsPaths": config.stale_refs_paths, "ciStatusTimeout": config.ci_status_timeout,
                   "ciStepTimeout": config.ci_step_timeout, "doctorScanBytes": config.doctor_scan_bytes,
                   "applyDiffLines": config.apply_diff_lines, "commitWipPrefix": config.commit_wip_prefix}
        for key, getter in getters.items():
            self.assertEqual(getter({}), schema[key]["default"], key)
        self.assertEqual(config.harvest({}), schema["harvest"]["default"])
        self.assertEqual(config.patch_commit_types({}), ["fix", "hotfix", "perf"])
        self.assertEqual(config.ci_green_conclusions({}), ["success", "neutral", "skipped"])
        self.assertEqual((config.doctor_scan_bytes({}), config.apply_diff_lines({}), config.ci_status_timeout({})),
                         (500000, 80, schema["ciStatusTimeout"]["default"]))
        self.assertEqual(config.ci_step_timeout({}), 0)
        given = {"commitTypes": ["feat"], "patchCommitTypes": ["fix"], "ciGreenConclusions": ["success"],
                 "ciSystemCommands": [], "staleRefsPaths": ["x/"], "ciStatusTimeout": 7, "ciStepTimeout": 0.5,
                 "doctorScanBytes": 1000, "applyDiffLines": 5, "commitWipPrefix": "", "harvest": {"commitsShown": 3}}
        self.assertEqual(config.commit_types(given), ["feat"])
        self.assertEqual(config.patch_commit_types(given), ["fix"])
        self.assertEqual(config.ci_green_conclusions(given), ["success"])
        self.assertEqual(config.ci_system_commands(given), [])
        self.assertEqual(config.stale_refs_paths(given), ["x/"])
        self.assertEqual((config.ci_status_timeout(given), config.ci_step_timeout(given)), (7, 0.5))
        self.assertEqual((config.doctor_scan_bytes(given), config.apply_diff_lines(given)), (1000, 5))
        self.assertEqual(config.commit_wip_prefix(given), "")
        self.assertEqual(config.harvest(given)["commitsShown"], 3)
        self.assertEqual(config.harvest(given)["ideaChars"], schema["harvest"]["properties"]["ideaChars"]["default"])
        bad = {"commitTypes": "feat", "patchCommitTypes": [""], "ciGreenConclusions": [1], "ciSystemCommands": "sudo",
               "staleRefsPaths": [], "ciStatusTimeout": -1, "ciStepTimeout": -1, "doctorScanBytes": "x",
               "applyDiffLines": True, "commitWipPrefix": 3, "harvest": {"commitsShown": 0}}
        for key, getter in getters.items():
            self.assertEqual(getter({key: bad[key]}), getter({}), key)
        self.assertEqual(config.harvest(bad), config.harvest({}))
        # the loader rejects them with their reason
        for key, why in (("ciStatusTimeout", "ciStatusTimeout"), ("applyDiffLines", "applyDiffLines"),
                         ("staleRefsPaths", "staleRefsPaths"), ("commitTypes", "commitTypes")):
            self.write(dict(VALID, **{key: bad[key]}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, key)
            self.assertIn(why, r.stderr)
        self.write(dict(VALID, harvest={"commitsShown": 3}, applyDiffLines=9))
        self.assertEqual(cli(self.tmp, "get", "harvest.commitsShown").stdout.strip(), "3")
        self.assertEqual(cli(self.tmp, "get", "applyDiffLines").stdout.strip(), "9")

    def test_decisions_file(self):
        # D95: a string path; "" (the log) when absent or not a string.
        self.assertEqual(config.decisions_file({}), "")
        self.assertEqual(config.decisions_file({"decisionsFile": "docs/d.md"}), "docs/d.md")
        for bad in (3, None, ["a"]):
            self.assertEqual(config.decisions_file({"decisionsFile": bad}), "")

    def test_a13_c7_measure_media_content_and_test_scan_skip_dirs(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())["properties"]
        self.assertEqual(config.measure({}), schema["measure"]["default"])
        self.assertEqual(config.measure({}), {"minCalls": 5, "imageTokens": 1600, "mixedRatio": 1.5,
                                            "minOutput": 100, "coldMs": 100})
        self.assertEqual(config.media_content({}), {"maxSubjects": 20})
        self.assertEqual(config.test_scan_skip_dirs({}), [".git", "node_modules", ".venv", "venv", "__pycache__", ".tox"])
        self.assertEqual(config.test_scan_skip_dirs({"testScanSkipDirs": []}), [])
        self.assertEqual(config.test_scan_skip_dirs({"testScanSkipDirs": ["a"]}), ["a"])
        for bad in ("a", [""], [1]):
            self.assertEqual(config.test_scan_skip_dirs({"testScanSkipDirs": bad}), config.test_scan_skip_dirs({}))
        self.write(dict(VALID, measure={"imageTokens": 9, "coldMs": 2.5}, mediaContent={"maxSubjects": 3}))
        self.assertEqual(cli(self.tmp, "get", "measure.imageTokens").stdout.strip(), "9")
        self.assertEqual(cli(self.tmp, "get", "measure.coldMs").stdout.strip(), "2.5")
        self.assertEqual(cli(self.tmp, "get", "measure.minOutput").stdout.strip(), "100")
        self.assertEqual(cli(self.tmp, "get", "mediaContent.maxSubjects").stdout.strip(), "3")
        for key, value, why in (("measure", {"imageTokens": 0}, "$.measure.imageTokens: must be at least 1"),
                                ("measure", {"mixedRatio": 0.5}, "$.measure.mixedRatio: must be at least 1"),
                                ("measure", {"minOutput": "x"}, "$.measure.minOutput"),
                                ("measure", {"coldMs": 0}, "$.measure.coldMs: must be at least 1"),
                                ("mediaContent", {"maxSubjects": 0}, "$.mediaContent.maxSubjects: must be at least 1"),
                                ("modes", {"careful": "yes"}, "$.modes.careful"),
                                ("modes", {"questions": "yes"}, "$.modes.questions"),
                                ("modes", {"carefulExempt": [""]}, "$.modes.carefulExempt"),
                                ("modes", {"carefulWorktrees": [""]}, "$.modes.carefulWorktrees"),
                                ("modes", {"other": True}, "$.modes"),
                                ("testScanSkipDirs", [""], "testScanSkipDirs")):
            self.write(dict(VALID, **{key: value}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, key)
            self.assertIn(why, r.stderr)

    def test_a13_commit_message_keys_default_set_and_bad_values(self):
        self.write(VALID)
        types = "feat fix hotfix docs style refactor perf test build ci chore revert".split()
        self.assertEqual(cli(self.tmp, "get", "commitTypes").stdout.split(), types)
        self.assertEqual(cli(self.tmp, "get", "commitWipPrefix").stdout.rstrip("\n"), "WIP: ")
        for key in ("agentModelNames", "agentModelShapes", "agentSignaturePatterns"):
            self.assertEqual(cli(self.tmp, "get", key).stdout.strip(), "", key)
        self.assertEqual(cli(self.tmp, "get", "changeSize.severity").stdout.strip(), "warn")
        self.write(dict(VALID, commitTypes=["feat"], commitWipPrefix="RED: ", agentModelNames=["grok"],
                        agentModelShapes=["grok\\d+"], agentSignaturePatterns=["^sent from"], changeSize={"severity": "block"}))
        self.assertEqual(cli(self.tmp, "get", "commitTypes").stdout.split(), ["feat"])
        self.assertEqual(cli(self.tmp, "get", "commitWipPrefix").stdout.rstrip("\n"), "RED: ")
        self.assertEqual(cli(self.tmp, "get", "agentModelNames").stdout.split(), ["grok"])
        self.assertEqual(cli(self.tmp, "get", "changeSize.severity").stdout.strip(), "block")
        bad = {"commitTypes": ([], "$.commitTypes: needs at least 1 item"),
               "commitWipPrefix": (5, "$.commitWipPrefix: expected string, got int"),
               "agentModelNames": ([""], "$.agentModelNames[0]"),
               "agentModelShapes": (["("], "$.agentModelShapes[0]: '(' is not a valid regex"),
               "agentSignaturePatterns": (["["], "$.agentSignaturePatterns[0]: '[' is not a valid regex"),
               "changeSize": ({"severity": "off"}, "$.changeSize.severity: must be one of ['warn', 'block'], got 'off'")}
        for key, (value, why) in bad.items():
            self.write(dict(VALID, **{key: value}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, key)
            self.assertIn(why, r.stderr)
        self.write(dict(VALID, commitTypes=["a b"]))
        self.assertIn("$.commitTypes[0]", cli(self.tmp, "validate").stderr)

    def test_hook_stdin_wait_reads_the_key_and_falls_back_to_the_default(self):
        def wait():
            r = subprocess.run(["python3", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import config; "
                                "print(config.hook_stdin_wait(sys.argv[2]))", str(SCRIPT.parent), str(self.tmp)],
                               capture_output=True, text=True)
            return r.stdout.strip()
        self.write(VALID)
        self.assertEqual(wait(), "3.0")
        self.write(dict(VALID, hookStdinWait=1.5))
        self.assertEqual(wait(), "1.5")
        self.write(dict(VALID, hookStdinWait=-1))  # invalid config: the default, not an error
        self.assertEqual(wait(), "3.0")
        self.write(dict(VALID, hookStdinWait=0))  # below 0.1: no wait at all could miss the event
        self.assertEqual(wait(), "3.0")
        (self.tmp / ".claude" / "gw.json").unlink()
        self.assertEqual(wait(), "3.0")

    def test_measure_min_calls_default_and_bad_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "measure.minCalls").stdout.strip(), "5")
        self.write(dict(VALID, measure={}))
        self.assertEqual(cli(self.tmp, "get", "measure.minCalls").stdout.strip(), "5")
        self.write(dict(VALID, measure={"minCalls": 0}))
        self.assertEqual(cli(self.tmp, "get", "measure.minCalls").stdout.strip(), "0")
        for bad, why in {-1: "must be at least 0, got -1", "x": "expected integer, got str"}.items():
            self.write(dict(VALID, measure={"minCalls": bad}))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$.measure.minCalls", r.stderr)
            self.assertIn(why, r.stderr)

    def test_private_check_default_and_bad_values(self):
        self.write(VALID)
        r = cli(self.tmp, "get", "privateCheck")
        got = json.loads(r.stdout)
        self.assertEqual([p["name"] for p in got.pop("patterns")], ["session link", "home path", "private IP"])
        self.assertEqual(len(got.pop("allowPatterns")), 1)
        self.assertEqual(got.pop("allowDomains"), ["example.com", "example.org", "example.net"])  # E30
        self.assertEqual(got, {"emails": True, "allowEmails": [], "maxHits": 10, "keyFormats": [], "secretNames": [],
                               "localEnv": "GW_LOCAL_JSON", "requireNames": "protected"})
        self.write(dict(VALID, privateCheck={"keyFormats": ["(unclosed"]}))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.privateCheck.keyFormats[0]: '(unclosed' is not a valid regex", r.stderr)
        self.write(VALID)
        self.assertEqual(len(config.private_check({})["patterns"]), 3)
        self.assertEqual(config.private_check({"privateCheck": {"patterns": [], "allowPatterns": ["a"]}})["patterns"], [])
        self.assertEqual(config.private_check({"privateCheck": {"allowPatterns": ["a"]}})["allowPatterns"], ["a"])
        self.assertEqual(config.private_check({})["requireNames"], "protected")
        self.assertEqual(config.private_check({"privateCheck": {"localEnv": "X_Y"}})["localEnv"], "X_Y")
        for good in (False, True, {"emails": False}, {"allowEmails": ["me@example.com"]}, {"requireNames": "never"},
                     {"requireNames": "always", "localEnv": "MY_NAMES"}):
            self.write(dict(VALID, privateCheck=good))
            self.assertEqual(cli(self.tmp, "validate").returncode, 0, good)
        cases = {"x": "expected", json.dumps({"mails": True}): "mails",
                 json.dumps({"requireNames": "sometimes"}): "requireNames",
                 json.dumps({"localEnv": "not a name"}): "localEnv",
                 json.dumps({"localEnv": ""}): "localEnv",
                 json.dumps({"allowEmails": ["not-an-address"]}): "does not match",
                 json.dumps({"allowEmails": "me@example.com"}): "expected", json.dumps({"emails": "yes"}): "expected",
                 json.dumps({"patterns": [{"name": "x"}]}): "regex",
                 json.dumps({"patterns": [{"name": "x", "regex": "["}]}): "$.privateCheck.patterns[0].regex: '[' is not a valid regex",
                 json.dumps({"allowPatterns": ["("]}): "$.privateCheck.allowPatterns[0]: '(' is not a valid regex"}
        for bad, why in cases.items():
            value = json.loads(bad) if bad.startswith("{") else bad
            self.write(dict(VALID, privateCheck=value))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("$.privateCheck", r.stderr)
            self.assertIn(why, r.stderr)

    def test_stale_refs_forms_and_globs(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import config
        self.assertEqual(config.stale_refs({}), ([], []))
        self.assertEqual(config.stale_refs({"staleRefs": ["a"]}), (["a"], []))
        self.assertEqual(config.stale_refs({"staleRefs": {"skip": ["d/"]}}), ([], ["d/"]))
        self.assertEqual(config.stale_refs({"staleRefs": {"patterns": ["a"], "skip": ["d/"]}}), (["a"], ["d/"]))
        for glob, path, hit in (("docs/*.md", "docs/a.md", True), ("docs/*.md", "docs/x/a.md", False),
                                ("docs/**/a.md", "docs/a.md", True), ("docs/**/a.md", "docs/x/y/a.md", True),
                                ("docs/x/", "docs/x/y/a.md", True), ("docs/x/", "docs/xy/a.md", False),
                                ("./docs/a.md", "docs/a.md", True), ("a?.md", "ab.md", True), ("a.md", "axmd", False),
                                ("docs/registros", "docs/registros", True), ("docs/registros", "docs/registros/a.md", True),
                                ("docs/registros/", "docs/registros", True), ("docs/registros", "docs/registros-old/a.md", False),
                                ("/docs/registros", "docs/registros/a/b.md", True), ("docs/a.md", "docs/a.md/x", True),
                                ("docs/**", "docs", True), ("docs/**", "docs/x/y.md", True), ("docs/**", "docsx", False),
                                ("docs/x*", "docs/xy/z.md", False)):
            self.assertEqual(bool(config.glob_regex(glob).match(path)), hit, (glob, path))

    def test_get_list_scalar_bool_and_default(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "check").stdout.splitlines(), ["make check", "make lint"])
        self.assertEqual(cli(self.tmp, "get", "log").stdout.strip(), "docs/log.md")
        self.assertEqual(cli(self.tmp, "get", "requireRetro").stdout.strip(), "false")
        self.assertEqual(cli(self.tmp, "get", "install", "--json").stdout.strip(), "[]")

    def test_selector_keys_by_get_d147(self):
        # D147: gw-selector reads only selector.cases and models.sessionCheck with `get`, never the whole gw.json
        for given in ({}, {"selector": {}}):
            with self.subTest(given=given):
                self.write(dict(VALID, **given))
                r = cli(self.tmp, "get", "selector.cases", "--json")
                self.assertEqual((r.returncode, r.stdout.strip()), (0, "[]"), r.stderr)
                self.assertEqual(cli(self.tmp, "get", "models.sessionCheck").stdout.strip(), "true")
        row = {"case": "Migration", "skill": "none", "sessionModel": "large"}
        self.write(dict(VALID, selector={"cases": [row]}, models={"sessionCheck": False}))
        self.assertEqual(json.loads(cli(self.tmp, "get", "selector.cases", "--json").stdout), [row])
        self.assertEqual(cli(self.tmp, "get", "models.sessionCheck").stdout.strip(), "false")

    def test_check_wrapper_and_worktree_links_defaults_and_values(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "checkWrapper").stdout, "\n")
        self.assertEqual(cli(self.tmp, "get", "worktreeLinks").stdout.splitlines(), ["node_modules", ".venv"])
        self.write(dict(VALID, checkWrapper="tools/qa/host.sh", worktreeLinks=["backend/node_modules", ".env"]))
        self.assertEqual(cli(self.tmp, "get", "checkWrapper").stdout.strip(), "tools/qa/host.sh")
        self.assertEqual(cli(self.tmp, "get", "worktreeLinks").stdout.splitlines(), ["backend/node_modules", ".env"])
        self.write(dict(VALID, worktreeLinks=[]))
        self.assertEqual(cli(self.tmp, "get", "worktreeLinks", "--json").stdout.strip(), "[]")

    def test_worktree_links_must_stay_inside_the_repo(self):
        for bad in ("/etc", "../x", "a/../b", "a/..", ".."):
            self.write(dict(VALID, worktreeLinks=[bad]))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("worktreeLinks[0]", r.stderr)
            self.assertIn("does not match", r.stderr)
        self.write(dict(VALID, worktreeLinks=["..hidden", "a..b/c"]))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)

    def test_check_cache_inputs_default_and_must_stay_inside_the_repo(self):
        self.write(dict(VALID))
        self.assertEqual(cli(self.tmp, "get", "checkCacheInputs").stdout.splitlines(), [".claude/gw.local.json"])
        self.write(dict(VALID, checkCacheInputs=[]))
        self.assertEqual(cli(self.tmp, "get", "checkCacheInputs", "--json").stdout.strip(), "[]")
        for bad in ("/etc", "../x", "a/../b", ".."):
            self.write(dict(VALID, checkCacheInputs=[bad]))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("checkCacheInputs[0]", r.stderr)

    def test_related_tests_entries_are_strings_or_objects(self):
        ok = {"fast": ["npx vitest", {"command": "npm test {files}", "paths": "^app/", "cwd": "app"}], "slow": []}
        self.write(dict(VALID, relatedTests=ok))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        self.write(dict(VALID, relatedTests={"fast": [5]}))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("relatedTests.fast[0]: matches none of the allowed forms", r.stderr)

    def test_push_scope_is_related_unless_the_environment_changes(self):  # D49
        def scope(data, files):
            self.write(data)
            r = subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), "push-scope"], input="\n".join(files),
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()
        rel = dict(VALID, relatedTests={"fast": ["make test"]})
        self.assertEqual(scope(rel, ["src/a.py"]), "related")
        self.assertEqual(scope(rel, []), "related")
        self.assertEqual(scope(rel, ["src/a.py", ".claude/gw.json"]), "full environment change: .claude/gw.json")
        self.assertEqual(scope(rel, [".githooks/pre-push"]), "full environment change: .githooks/pre-push")
        self.assertEqual(scope(rel, [".claude/settings.json"]), "full environment change: .claude/settings.json")
        self.assertEqual(scope(dict(rel, fullCheckPaths=["^tools/"]), [".githooks/pre-push"]), "related")
        self.assertEqual(scope(dict(rel, fullCheckPaths=["^tools/"]), ["tools/x"]), "full environment change: tools/x")
        self.assertEqual(scope(dict(rel, fullCheckPaths=[]), [".claude/gw.json"]),
                         "full environment change: .claude/gw.json")  # the config always counts
        self.assertEqual(scope(dict(rel, branchCheck="full"), ["src/a.py"]), "full branchCheck is full")
        self.assertEqual(scope(VALID, ["src/a.py"]), "full relatedTests has no command")
        self.assertEqual(scope(dict(VALID, relatedTests={"fast": [], "slow": []}), ["src/a.py"]),
                         "full relatedTests has no command")
        for bad, needle in ((dict(rel, branchCheck="none"), "$.branchCheck"),
                            (dict(rel, fullCheckPaths=["("]), "$.fullCheckPaths[0]: '(' is not a valid regex")):
            self.write(bad)
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_push_scope_counts_a_config_change_by_its_keys(self):  # E47
        def git(*args):
            return subprocess.run(["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                                  capture_output=True, text=True, check=True).stdout.strip()

        def commit(data):
            self.write(data)
            git("add", "-A")
            git("commit", "-q", "-m", "c")
            return git("rev-parse", "HEAD")

        def scope(commits, files=(".claude/gw.json",)):
            listing = Path(f"{self.tmp}-commits.txt")  # outside the repo: `git add -A` must not take it
            self.addCleanup(listing.unlink, missing_ok=True)
            listing.write_text("\n".join(commits) + "\n")
            r = subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), "--rev", commits[-1], "push-scope",
                                "--commits", str(listing)], input="\n".join(files), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()

        rel = dict(VALID, relatedTests={"fast": ["make test"]})
        commit(rel)
        a = commit(dict(rel, reviewTrivialLines=5, wholeReadWarnBytes=1000))
        self.assertEqual(scope([a]), "related")  # both in the default fullCheckSkipKeys
        b = commit(dict(rel, reviewTrivialLines=5, wholeReadWarnBytes=1000, check=["make all"]))
        self.assertEqual(scope([a, b]), "full environment change: .claude/gw.json (check)")
        self.assertEqual(scope([a], ["src/x.py", ".githooks/pre-push"]),
                         "full environment change: .githooks/pre-push")  # fullCheckPaths still count
        c = commit(dict(rel, fullCheckSkipKeys=["check"], check=["make all"]))
        self.assertEqual(scope([c]), "full environment change: .claude/gw.json (fullCheckSkipKeys, reviewTrivialLines, wholeReadWarnBytes)")
        d = commit(dict(rel, fullCheckSkipKeys=["check"], check=["make other"]))
        self.assertEqual(scope([d]), "related")  # the project's own list replaces the default one
        # A merge is compared with each parent; a broken or missing config on either side fails closed.
        git("checkout", "-q", "-b", "side", c)
        e = commit(dict(rel, fullCheckSkipKeys=["check"], check=["make all"], testJobs=2))
        git("checkout", "-q", "-")
        git("merge", "-q", "--no-ff", "-m", "m", "side", "-X", "ours")
        m = git("rev-parse", "HEAD")
        self.assertEqual(scope([e, m]), "full environment change: .claude/gw.json (testJobs)")
        (self.tmp / ".claude" / "gw.json").write_text("{")
        git("commit", "-q", "-am", "broken")
        broken = git("rev-parse", "HEAD")
        fixed = commit(dict(rel, fullCheckSkipKeys=["check"], check=["make other"]))
        self.assertEqual(scope([fixed]),
                         "full environment change: .claude/gw.json (cannot compare it with its parent)")
        self.assertEqual(scope([broken, fixed])[:4], "full")
        # Without --commits (an older pre-push), the config counts whole, as before.
        r = subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), "push-scope"], input=".claude/gw.json",
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "full environment change: .claude/gw.json")

    def test_agents_skills_dir_accessor_and_rejected_values(self):  # D7
        self.assertEqual(config.agents_skills_dir({}), ".agents/skills")
        self.assertEqual(config.agents_skills_dir({"agentsSkillsDir": ""}), "")
        self.assertEqual(config.semantic_errors({"agentsSkillsDir": ""}), [])
        self.assertEqual(config.semantic_errors({"agentsSkillsDir": "tools/skills"}), [])
        cases = {".claude/skills": "must not be .claude/skills", ".claude/skills/x": "must not be .claude/skills",
                 "./.claude/skills/": "must not be .claude/skills", ".git/skills": "nor inside .git or .claude/gw",
                 ".claude/gw/scripts": "nor inside .git or .claude/gw", "a\\b": "no backslash or drive letter",
                 "C:/x": "no backslash or drive letter", "C:x": "no backslash or drive letter"}
        for value, reason in cases.items():
            with self.subTest(value=value):
                errors = config.semantic_errors({"agentsSkillsDir": value})
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(reason, errors[0])

    def test_doctor_test_dirs_ignore_default_and_own_value(self):  # E43
        self.assertIn(".claude/worktrees", config.doctor_test_dirs_ignore({}))
        self.assertIn(".claude/skills", config.doctor_test_dirs_ignore({}))  # D102
        self.assertIn(".agents/skills", config.doctor_test_dirs_ignore({}))  # D7
        self.assertEqual(config.doctor_test_dirs_ignore({"doctorTestDirsIgnore": ["vendor"]}), ["vendor"])
        self.write(VALID)
        self.assertIn("node_modules", config.doctor_test_dirs_ignore(config.load(str(self.tmp))))
        self.write(dict(VALID, doctorTestDirsIgnore="vendor"))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.doctorTestDirsIgnore: expected array, got str", r.stderr)

    def test_owned_files_validation_and_helper(self):  # D53
        self.write(dict(VALID, ownedFiles=[".githooks/commit-msg", ".claude/skills/x/*"]))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        cfg = config.load(str(self.tmp))
        self.assertTrue(config.owned(cfg, ".githooks/commit-msg"))
        self.assertTrue(config.owned(cfg, ".claude/skills/x/SKILL.md"))
        self.assertFalse(config.owned(cfg, ".githooks/pre-push"))
        self.write(VALID)
        self.assertEqual(config.load(str(self.tmp))["ownedFiles"], [])
        for bad, needle in ((["/etc/hosts"], "$.ownedFiles[0]: '/etc/hosts' is an absolute path"),
                            ([".githooks/x", "a/../b"], "$.ownedFiles[1]: 'a/../b' has a '..' component"),
                            ([""], "$.ownedFiles[0]")):
            self.write(dict(VALID, ownedFiles=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(needle, r.stderr)

    def test_related_picks_the_commands_that_apply(self):
        entries = ["echo always", {"command": "run {files}", "paths": "\\.ts$", "cwd": "app"}]
        self.write(dict(VALID, relatedTests={"fast": entries}, checkWrapper="w.sh"))
        r = subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), "related", "--kind", "fast"],
                           input="app/a b.ts\nsrc/x.py\n", capture_output=True, text=True)
        self.assertEqual(r.stdout.split("\0")[:-1],
                         ["w.sh bash -c 'echo always'", "w.sh bash -c 'cd app && run '\"'\"'a b.ts'\"'\"''"])

    def test_missing_config_fails_closed(self):
        r = cli(self.tmp, "get", "check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not found", r.stderr)

    def test_invalid_config_names_every_problem(self):
        bad = dict(VALID, pushToProtected="sometimes", chek=["x"], check=[])
        del bad["language"]
        self.write(bad)
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        for fragment in ("pushToProtected", "unknown key 'chek'", "missing required key 'languages'", "at least 1"):
            self.assertIn(fragment, r.stderr)

    def test_broken_json_reports_the_line(self):
        (self.tmp / ".claude" / "gw.json").write_text('{\n "version": "0.1.0",\n}')
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertRegex(r.stderr, r"invalid JSON at line [23]")

    def test_unknown_key_in_get_fails(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "get", "nope").returncode, 2)

    def test_rev_reads_the_config_of_that_commit(self):
        git = ["git", "-C", str(self.tmp), "-c", "user.name=T", "-c", "user.email=t@example.com",
               "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "no config"], check=True)
        self.write(VALID)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "config"], check=True)
        self.write(dict(VALID, protectedBranch="trunk"))  # the working tree says otherwise
        self.assertEqual(cli(self.tmp, "get", "protectedBranch").stdout.strip(), "trunk")
        r = cli(self.tmp, "--rev", "HEAD", "get", "protectedBranch")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "main"), r.stderr)
        self.assertEqual(cli(self.tmp, "--rev", "HEAD", "get", "requireRetro").stdout.strip(), "false")
        r = cli(self.tmp, "--rev", "HEAD~1", "get", "protectedBranch")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not in commit HEAD~1", r.stderr)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        (self.tmp / ".claude" / "gw.json").write_text("{}")
        subprocess.run([*git, "commit", "-q", "-am", "broken"], check=True)
        self.assertEqual(cli(self.tmp, "--rev", "HEAD", "validate").returncode, 2)

    def test_not_a_git_repo_fails(self):
        plain = Path(tempfile.mkdtemp())
        try:
            self.assertEqual(cli(plain, "validate").returncode, 2)
        finally:
            shutil.rmtree(plain)


def load_field(root, field, rev=None):
    """config.load(root, rev)[field] printed by a fresh python3 (the CLI hides keys that start with `_`)."""
    code = ("import sys; sys.path.insert(0, %r); import config, pathlib; "
            "print(config.load(pathlib.Path(%r), %r)[%r])" % (str(ROOT / "scripts"), str(root), rev, field))
    return subprocess.run(["python3", "-c", code], capture_output=True, text=True)


# A12: VALID as schemaVersion 2 has it: the `languages` block instead of `language`
BLOCK = {"code": "en", "docs": {"primary": "en", "others": []}, "public": {"primary": "en", "others": []}, "ui": []}
VALID2 = {**{k: v for k, v in VALID.items() if k != "language"}, "languages": BLOCK}


class SchemaVersion(unittest.TestCase):
    """A9: gw.json carries a schemaVersion; an older one is migrated in memory, a newer one fails closed."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        (self.tmp / ".claude").mkdir()
        self.git = ["git", "-C", str(self.tmp), "-c", "user.name=T", "-c", "user.email=t@example.com",
                    "-c", "commit.gpgsign=false"]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, data):
        (self.tmp / ".claude" / "gw.json").write_text(json.dumps(data))

    def current(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("gw_config", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_absent_is_version_0_and_loads_migrated(self):
        self.write(VALID)
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        r = load_field(self.tmp, "_schemaFrom")
        self.assertEqual(r.stdout.strip(), "0", r.stderr)
        r = load_field(self.tmp, "schemaVersion")
        self.assertEqual(r.stdout.strip(), str(self.current().SCHEMA_VERSION), r.stderr)
        self.assertEqual(json.loads((self.tmp / ".claude" / "gw.json").read_text()), VALID)  # load() never writes
        r = cli(self.tmp, "get", "_schemaFrom")
        self.assertEqual(r.returncode, 2)
        self.assertIn("key '_schemaFrom' is not set", r.stderr)

    def test_current_version_loads_as_is(self):
        version = self.current().SCHEMA_VERSION
        self.write(dict(VALID2, schemaVersion=version))
        self.assertEqual(load_field(self.tmp, "_schemaFrom").stdout.strip(), str(version))
        self.assertEqual(cli(self.tmp, "get", "schemaVersion").stdout.strip(), str(version))

    def test_newer_version_fails_closed_naming_both_numbers_and_the_fix(self):
        version = self.current().SCHEMA_VERSION
        self.write(dict(VALID, schemaVersion=version + 1))
        r = cli(self.tmp, "get", "check")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"schemaVersion {version + 1} is newer than this copy of the workflow knows ({version})",
                      r.stderr)
        self.assertIn("/gw-update", r.stderr)
        self.assertIn("fetch origin tag vX.Y.Z", r.stderr)
        self.assertNotIn("pull --ff-only", r.stderr)

    def test_non_integer_or_negative_fails_closed(self):
        for bad in ("1", 1.5, True, None, -1):
            self.write(dict(VALID, schemaVersion=bad))
            r = cli(self.tmp, "validate")
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn(f"schemaVersion must be a non-negative integer, got {bad!r}", r.stderr)

    def test_rev_with_an_old_config_is_migrated(self):
        version = self.current().SCHEMA_VERSION
        self.write(VALID)  # as a protected branch written before 0.5 has it
        subprocess.run([*self.git, "add", "-A"], check=True)
        subprocess.run([*self.git, "commit", "-q", "-m", "old"], check=True)
        self.write(dict(VALID2, schemaVersion=version, protectedBranch="trunk"))
        r = cli(self.tmp, "--rev", "HEAD", "get", "protectedBranch")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "main"), r.stderr)
        self.assertEqual(load_field(self.tmp, "_schemaFrom", "HEAD").stdout.strip(), "0")
        self.assertEqual(load_field(self.tmp, "_schemaFrom").stdout.strip(), str(version))

    def test_rev_with_a_newer_config_fails_closed(self):
        version = self.current().SCHEMA_VERSION
        self.write(dict(VALID, schemaVersion=version + 1))
        subprocess.run([*self.git, "add", "-A"], check=True)
        subprocess.run([*self.git, "commit", "-q", "-m", "newer"], check=True)
        r = cli(self.tmp, "--rev", "HEAD", "get", "protectedBranch")
        self.assertEqual(r.returncode, 2)
        self.assertIn(f"HEAD:.claude/gw.json: schemaVersion {version + 1} is newer", r.stderr)

    def test_migrate_returns_a_copy_and_the_descriptions(self):
        config = self.current()
        raw = {"$schema": "x", "version": "0.4.3", "language": "en"}
        out, done = config.migrate(raw)
        self.assertEqual(raw, {"$schema": "x", "version": "0.4.3", "language": "en"})  # untouched
        self.assertEqual(out["languages"]["docs"]["primary"], "en")
        self.assertEqual(list(out), ["$schema", "version", "schemaVersion", "languages"])  # right after version
        self.assertEqual(out["schemaVersion"], config.SCHEMA_VERSION)
        self.assertEqual(len(done), config.SCHEMA_VERSION)
        self.assertEqual(config.migrate(out), (out, []))
        self.assertEqual([t for t, _d, _f in config.MIGRATIONS], list(range(1, config.SCHEMA_VERSION + 1)))

    def test_the_schema_knows_the_key(self):
        schema = json.loads((ROOT / "schema" / "gw.schema.json").read_text())
        self.assertEqual(schema["properties"]["schemaVersion"]["type"], "integer")
        self.assertNotIn("schemaVersion", schema["required"])  # optional during 0.x
        template = json.loads((ROOT / "templates" / "gw.json").read_text())
        self.assertEqual(template["schemaVersion"], self.current().SCHEMA_VERSION)


MIN = {"version": "0.1.0", "language": "en", "protectedBranch": "main", "pushToProtected": "pr",
       "check": ["make check"], "content": ["^docs/"]}
PATH_KEYS = {  # key: (new default, old Spanish path), A8
    "log": ("docs/handoff.md", "docs/traspaso.md"),
    "reviewMark": ("docs/records/reviewed.txt", "docs/registros/revisado.txt"),
    "ciLocalLog": ("docs/records/ci-local.md", "docs/registros/ci-local.md"),
    "recordsDir": ("docs/records", "docs/registros"),
    "proposalsDir": ("docs/proposals", "docs/propuestas"),
}


class ProjectPaths(unittest.TestCase):
    """A8: the paths the workflow creates in a project are English, configurable, with an old-name fallback."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        (self.tmp / ".claude").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, data):
        (self.tmp / ".claude" / "gw.json").write_text(json.dumps(data))

    def touch(self, rel):
        if rel in ("docs/records", "docs/registros", "docs/proposals", "docs/propuestas"):
            rel += "/a.md"  # a folder: put a file in it
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n")

    def get(self, key, *extra):
        r = cli(self.tmp, *extra, "get", key)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_neither_exists_gives_the_english_default(self):
        self.write(MIN)
        for key, (new, _old) in PATH_KEYS.items():
            self.assertEqual(self.get(key), new, key)

    def test_new_default_exists_wins_even_if_the_old_one_does_too(self):
        self.write(MIN)
        for new, old in PATH_KEYS.values():
            self.touch(new)
            self.touch(old)
        for key, (new, _old) in PATH_KEYS.items():
            self.assertEqual(self.get(key), new, key)

    def test_absent_key_falls_back_to_the_old_path_only_when_it_alone_exists(self):
        self.write(MIN)
        for _new, old in PATH_KEYS.values():
            self.touch(old)
        for key, (_new, old) in PATH_KEYS.items():
            self.assertEqual(self.get(key), old, key)
        
    def test_fallback_is_per_key(self):
        self.write(MIN)
        self.touch("docs/traspaso.md")
        self.assertEqual(self.get("log"), "docs/traspaso.md")
        self.assertEqual(self.get("recordsDir"), "docs/records")
        self.assertEqual(self.get("proposalsDir"), "docs/proposals")

    def test_explicit_value_always_wins(self):
        explicit = {key: "x/" + key for key in PATH_KEYS}
        explicit["ciLocalLog"] = "x/ci.md"
        self.write(dict(MIN, **explicit))
        for _new, old in PATH_KEYS.values():
            self.touch(old)
        for key, value in explicit.items():
            self.assertEqual(self.get(key), value, key)
        # an explicit value naming the new default is kept even when only the old path exists
        self.write(dict(MIN, log="docs/handoff.md"))
        self.assertEqual(self.get("log"), "docs/handoff.md")

    def test_fallback_reads_the_commit_with_rev(self):
        self.write(MIN)
        self.touch("docs/traspaso.md")
        git = ["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "x"], check=True)
        (self.tmp / "docs" / "traspaso.md").unlink()
        self.touch("docs/handoff.md")  # the working tree has the new name, the commit the old one
        self.assertEqual(self.get("log"), "docs/handoff.md")
        self.assertEqual(self.get("log", "--rev", "HEAD"), "docs/traspaso.md")

    def test_paths_at_decides_the_fallback_while_rev_gives_the_config(self):
        # A push judged by the remote tip's config (--rev) still resolves the paths of the commit it pushes.
        self.write(MIN)
        git = ["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "tip"], check=True)  # the tip: a config, no mark file yet
        self.touch("docs/registros/revisado.txt")
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "pushed"], check=True)
        self.assertEqual(self.get("reviewMark", "--rev", "HEAD~1"), "docs/records/reviewed.txt")
        self.assertEqual(self.get("reviewMark", "--rev", "HEAD~1", "--paths-at", "HEAD"), "docs/registros/revisado.txt")
        self.assertEqual(self.get("reviewMark", "--rev", "HEAD~1", "--paths-at", "HEAD~1"), "docs/records/reviewed.txt")

    def test_paths_at_follows_the_move_of_an_old_path_the_tip_names_explicitly(self):
        # The protected tip of a 0.4 project names the old paths; the pushed commit applied the A8 move (old file gone,
        # English default present). Without paths_at, or with keepLegacyPaths, the explicit value stays.
        git = ["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t"]
        for keep in (False, True):
            explicit = {key: old for key, (_new, old) in PATH_KEYS.items()}
            self.write(dict(MIN, keepLegacyPaths=True, **explicit) if keep else dict(MIN, **explicit))
            shutil.rmtree(self.tmp / "docs", ignore_errors=True)
            for _new, old in PATH_KEYS.values():
                self.touch(old)
            subprocess.run(git + ["add", "-A"], check=True)
            subprocess.run(git + ["commit", "-qm", "tip"], check=True)
            shutil.rmtree(self.tmp / "docs")
            for new, _old in PATH_KEYS.values():
                self.touch(new)
            subprocess.run(git + ["add", "-A"], check=True)
            subprocess.run(git + ["commit", "-qm", "moved"], check=True)
            for key, (new, old) in PATH_KEYS.items():
                self.assertEqual(self.get(key, "--rev", "HEAD~1", "--paths-at", "HEAD"), old if keep else new, key)
                self.assertEqual(self.get(key, "--rev", "HEAD~1", "--paths-at", "HEAD~1"), old, key)
                self.assertEqual(self.get(key, "--rev", "HEAD~1"), old, key)

    def test_a_commit_judged_by_its_own_config_keeps_its_explicit_old_path(self):
        # --paths-at equal to --rev (is-code.sh, a remote with no config yet): the config is that commit's own, so its
        # explicit value wins even when the old file is gone and the English one exists; another spelling of the old
        # path in a protected tip is followed like the canonical one
        git = ["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t"]
        self.write(dict(MIN, reviewMark="./docs/registros/revisado.txt"))
        self.touch("docs/records/reviewed.txt")
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "own"], check=True)
        self.assertEqual(self.get("reviewMark", "--rev", "HEAD", "--paths-at", "HEAD"), "./docs/registros/revisado.txt")
        self.touch("docs/notes.md")
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "pushed"], check=True)
        self.assertEqual(self.get("reviewMark", "--rev", "HEAD~1", "--paths-at", "HEAD"), "docs/records/reviewed.txt")

    def test_paths_at_with_a_missing_commit_fails_closed(self):
        self.write(MIN)
        git = ["git", "-C", str(self.tmp), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "tip"], check=True)
        r = cli(self.tmp, "--rev", "HEAD", "--paths-at", "nonexistent_rev", "get", "reviewMark")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("--paths-at nonexistent_rev is not a commit", r.stderr)
        self.assertEqual(r.stdout.strip(), "")

    def test_an_empty_folder_does_not_count_as_existing(self):
        self.write(MIN)
        (self.tmp / "docs" / "propuestas").mkdir(parents=True)  # git would not even version it
        self.assertEqual(self.get("proposalsDir"), "docs/proposals")

    def test_legacy_marker_is_hidden_from_get_and_lists_the_fallbacks(self):
        self.write(MIN)
        self.touch("docs/propuestas")
        r = cli(self.tmp, "get", "_legacy")
        self.assertEqual(r.returncode, 2)
        self.assertIn("key '_legacy' is not set and has no default", r.stderr)
        sys_path = str(ROOT / "scripts")
        code = ("import sys; sys.path.insert(0, %r); import config, pathlib; "
                "print(config.load(pathlib.Path(%r))['_legacy'])" % (sys_path, str(self.tmp)))
        out = subprocess.run(["python3", "-c", code], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "{'proposalsDir': 'docs/propuestas'}", out.stderr)

    def test_bad_values_are_rejected(self):
        for key in ("recordsDir", "proposalsDir"):
            for bad in ("/abs", "../x", "docs/x/", ""):
                self.write(dict(MIN, **{key: bad}))
                r = cli(self.tmp, "validate")
                self.assertEqual(r.returncode, 2, (key, bad))
                self.assertIn(f"$.{key}", r.stderr)


class LinkedWorktree(unittest.TestCase):
    """Inside a `git worktree add` checkout the scripts must find that worktree, not the main checkout (WMF P1).
    Git exports GIT_DIR (the worktree's git dir, no GIT_WORK_TREE) to hooks; with it set, `rev-parse --show-toplevel`
    answers the folder it is given, so the script's own repo looked like it had no .claude/gw.json."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.main = self.tmp / "main"
        self.wt = self.tmp / "wt"

        def git(*a, cwd=self.main):
            subprocess.run(["git", *a], cwd=str(cwd), check=True, capture_output=True)

        self.main.mkdir()
        git("init", "-q", "-b", "main")
        git("config", "user.email", "t@t")
        git("config", "user.name", "t")
        scripts = self.main / ".claude" / "gw" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("config.py", "red-without-fix.sh"):
            shutil.copy(ROOT / "scripts" / name, scripts / name)
        shutil.copytree(ROOT / "schema", self.main / ".claude" / "gw" / "schema")
        (self.main / ".claude" / "gw.json").write_text(json.dumps(dict(VALID, log="main-log.md")))
        git("add", "-A")
        git("commit", "-q", "-m", "init")
        git("worktree", "add", "-q", "-b", "side", str(self.wt))
        (self.wt / ".claude" / "gw.json").write_text(json.dumps(dict(VALID, log="wt-log.md")))
        (self.wt / "fix.txt").write_text("bad\n")
        git("add", "-A", cwd=self.wt)
        git("commit", "-q", "-m", "side config", cwd=self.wt)
        self.gitdir = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=str(self.wt), check=True,
                                     capture_output=True, text=True).stdout.strip()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_in_wt(self, *cmd, env=None):
        full = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        full.update({"CLAUDE_PROJECT_DIR": str(self.main), "GIT_DIR": self.gitdir})
        full.update(env or {})
        return subprocess.run(cmd, cwd=str(self.wt), capture_output=True, text=True, env=full)

    def test_config_py_resolves_the_worktree_with_git_dir_exported_by_a_hook(self):
        script = str(self.wt / ".claude" / "gw" / "scripts" / "config.py")
        r = self.run_in_wt("python3", script, "root")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, str(self.wt)), r.stderr)
        r = self.run_in_wt("python3", script, "get", "log")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "wt-log.md"), r.stderr)

    def plugin_config(self):
        """A copy like the plugin's scripts/ (no .claude/gw.json beside it): its root comes from the cwd and
        $CLAUDE_PROJECT_DIR, not from its own folder."""
        plugin = self.tmp / "plugin" / "scripts"
        plugin.mkdir(parents=True)
        shutil.copy(SCRIPT, plugin / "config.py")
        shutil.copytree(ROOT / "schema", plugin.parent / "schema")
        return str(plugin / "config.py")

    def run_at(self, cwd, *cmd, project=None):
        full = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "CLAUDE_PROJECT_DIR"}
        full["GIT_CEILING_DIRECTORIES"] = str(self.tmp)
        if project:
            full["CLAUDE_PROJECT_DIR"] = str(project)
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=full)

    def test_plugin_config_in_a_linked_worktree_prefers_it_over_claude_project_dir(self):
        # $CLAUDE_PROJECT_DIR names the main checkout (where Claude Code was opened); the worktree is the same repo.
        r = self.run_in_wt("python3", self.plugin_config(), "root")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, str(self.wt)), r.stderr)

    def test_plugin_config_from_a_sibling_repo_keeps_claude_project_dir(self):
        # A hook whose cwd is another repo (a sibling, a clone being read) must not take that repo's config.
        sibling = self.tmp / "sibling"
        sibling.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=str(sibling), check=True)
        r = self.run_at(sibling, "python3", self.plugin_config(), "root", project=self.main)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, str(self.main)), r.stderr)

    def test_plugin_config_outside_any_repo_uses_claude_project_dir_or_fails_closed(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        script = self.plugin_config()
        r = self.run_at(outside, "python3", script, "root", project=self.main)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, str(self.main)), r.stderr)
        r = self.run_at(outside, "python3", script, "root")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("not inside a git repository", r.stderr)

    def test_every_shell_script_root_line_finds_the_worktree_with_git_dir_exported(self):
        # The `root=` line of each script that finds its root from its own folder, run as is inside the worktree.
        here = self.wt / ".claude" / "gw" / "scripts"
        names = ("is-code.sh", "merge-branch.sh", "prepush-branches.sh", "reviewed.sh", "related-tests.sh",
                 "red-without-fix.sh", "check-green.sh", "check.sh")
        for name in names:
            with self.subTest(script=name):
                lines = [ln for ln in (ROOT / "scripts" / name).read_text().splitlines() if ln.startswith('root="$(')]
                self.assertEqual(len(lines), 1, lines)
                line = lines[0].split(" || ")[0]
                r = self.run_in_wt("bash", "-c", f'here="{here}"; {line} && printf "%s" "$root"')
                self.assertEqual((r.returncode, r.stdout), (0, str(self.wt)), r.stderr)

    def test_shell_script_finds_the_worktree_root_with_git_dir_exported(self):
        # red-without-fix.sh stashes the fix file at the root it found: a wrong root says "no uncommitted changes".
        (self.wt / "fix.txt").write_text("good\n")
        script = str(self.wt / ".claude" / "gw" / "scripts" / "red-without-fix.sh")
        r = self.run_in_wt("bash", script, "grep -q good fix.txt", "fix.txt")
        self.assertNotIn("has no uncommitted changes", r.stderr)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("without the fix: exit 1; with the fix: exit 0", r.stdout)


class NonCapturing(unittest.TestCase):
    def test_groups_become_non_capturing_and_the_rest_is_left_alone(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import config
        cases = {r"(INS|FLU)-\d+": r"(?:INS|FLU)-\d+", r"\(x\)(a|b)": r"\(x\)(?:a|b)", r"[(]a(b)": r"[(]a(?:b)",
                 r"(?:a)(?P<n>c)": r"(?:a)(?:c)", r"[^]()](z)": r"[^]()](?:z)", r"(?i)a(b)": r"(?i)a(?:b)",
                 r"[A-Z]{2,5}-\d+[a-z]?": r"[A-Z]{2,5}-\d+[a-z]?"}
        for src, want in cases.items():
            self.assertEqual(config.non_capturing(src), want)
        with self.assertRaises(config.ConfigError) as ctx:
            config.non_capturing(r"(a)\1")
        self.assertIn("back-reference", str(ctx.exception))



class PushCommand(unittest.TestCase):
    """D94: the push command the hooks suggest names the project's own push.sh, never the copy next to the hook (from
    the plugin cache that one would take the cache as its root), and is shell-quoted."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gw push cmd."))  # a space in the path, on purpose
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def touch(self, rel):
        path = self.tmp / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        return path

    def test_installed_copy_first_then_the_source_then_plain_git(self):
        import shlex
        self.assertEqual(config.push_command(self.tmp, "feat/x"), "git push -u origin feat/x")
        source = self.touch("scripts/push.sh")  # this repo: the source of the workflow
        self.assertEqual(config.push_command(self.tmp, "feat/x"), f"bash {shlex.quote(str(source))} feat/x")
        installed = self.touch(".claude/gw/scripts/push.sh")  # a project (and this repo's own installed copy)
        cmd = config.push_command(str(self.tmp), "feat/x")
        self.assertEqual(cmd, f"bash {shlex.quote(str(installed))} feat/x")
        self.assertEqual(shlex.split(cmd), ["bash", str(installed), "feat/x"])  # the space survives the shell
        self.assertEqual(shlex.split(config.push_command(self.tmp, "a b"))[-1], "a b")



class Languages(unittest.TestCase):
    """A12: the `languages` block replaces `language` and `visibleLanguages` (schemaVersion 2)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        (self.tmp / ".claude").mkdir()
        self.config = config

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, data):
        (self.tmp / ".claude" / "gw.json").write_text(json.dumps(data))

    def migrated(self, **over):
        raw = {k: v for k, v in VALID.items() if k != "language"}
        raw.update(over)
        return self.config.migrate(raw)[0]

    def test_old_keys_are_migrated(self):
        out = self.migrated(language="es", visibleLanguages=["es", "gl"], schemaVersion=1)
        self.assertEqual(out["languages"], {"code": "en", "docs": {"primary": "es", "others": []},
                                            "public": {"primary": "es", "others": []}, "ui": ["es", "gl"]})
        self.assertEqual(out["schemaVersion"], 2)
        self.assertNotIn("language", out)
        self.assertNotIn("visibleLanguages", out)

    def test_old_config_loads_migrated_and_the_old_views_are_gone(self):
        self.write(dict(VALID, language="es", visibleLanguages=["en"]))
        r = cli(self.tmp, "get", "languages.docs.primary")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "es"), r.stderr)
        self.assertIn("en", cli(self.tmp, "get", "languages.ui").stdout)
        for key in ("language", "visibleLanguages"):  # the in-memory views of chunk 1 are gone (A12 chunk 2b)
            self.assertNotEqual(cli(self.tmp, "get", key).returncode, 0, key)
        self.assertEqual(json.loads((self.tmp / ".claude" / "gw.json").read_text())["language"], "es")  # not written

    def test_absent_block_and_no_old_keys_fails_closed(self):
        self.write({k: v for k, v in VALID.items() if k != "language"})
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("missing required key 'languages'", r.stderr)

    def test_partial_block_gets_defaults(self):
        self.write(dict(VALID2, languages={"docs": {"primary": "es"}}))
        self.assertEqual(cli(self.tmp, "validate").returncode, 0)
        block = self.config.languages(self.config.load(self.tmp))
        self.assertEqual(block, {"code": "en", "docs": {"primary": "es", "others": []},
                                 "public": {"primary": "en", "others": []}, "ui": []})
        self.assertEqual(self.config.languages({}), BLOCK)

    def test_block_wins_over_old_keys(self):
        out = self.migrated(language="es", languages={"docs": {"primary": "gl"}}, schemaVersion=1)
        self.assertEqual(out["languages"]["docs"], {"primary": "gl", "others": []})
        self.assertEqual(out["languages"]["public"]["primary"], "es")  # filled from the old key
        self.assertEqual(list(out).count("languages"), 1)

    def test_schema_2_with_old_keys_is_refused(self):
        self.write(dict(VALID2, schemaVersion=2, language="es"))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown key 'language'", r.stderr)

    def test_schema_2_is_not_migrated_again(self):
        raw = dict(VALID2, schemaVersion=2)
        self.assertEqual(self.config.migrate(raw), (raw, []))

    def test_invalid_blocks_fail_with_their_reason(self):
        cases = [
            (dict(BLOCK, code="EN"), "$.languages.code: 'EN' does not match"),
            (dict(BLOCK, code="eng"), "$.languages.code: 'eng' does not match"),
            (dict(BLOCK, docs={"primary": "es", "others": "en"}), "$.languages.docs.others: expected array"),
            (dict(BLOCK, docs={"primary": "es", "others": ["es"]}),
             "$.languages.docs.others: 'es' is already languages.docs.primary"),
            (dict(BLOCK, public={"primary": "en", "others": ["es", "es"]}), "duplicate of an earlier item"),
            (dict(BLOCK, ui=["EN_us"]), "$.languages.ui[0]: 'EN_us' does not match"),
            (dict(BLOCK, extra=1), "unknown key 'extra'"),
            ("es", "$.languages: expected object"),
        ]
        for block, reason in cases:
            with self.subTest(reason=reason):
                self.write(dict(VALID2, languages=block))
                r = cli(self.tmp, "validate")
                self.assertEqual(r.returncode, 2)
                self.assertIn(reason, r.stderr)
                if "does not match" in reason:  # the pattern errors name the fix
                    self.assertIn("ISO 639-1", r.stderr)
                    self.assertIn("config.py", r.stderr)

    def test_ui_takes_bcp47_tags_and_old_visible_languages_still_load(self):
        self.write(dict(VALID, visibleLanguages=["pt-BR", "es-419", "zh-Hant"]))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.write(dict(VALID2, languages=dict(BLOCK, docs={"primary": "pt-BR", "others": []})))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.languages.docs.primary: 'pt-BR' does not match", r.stderr)

    def test_migration_keeps_the_old_keys_when_languages_is_not_an_object(self):
        out, _done = self.config.migrate({"schemaVersion": 1, "language": "es", "languages": "x"})
        self.assertEqual(out, {"schemaVersion": 2, "language": "es", "languages": "x"})

    def test_the_hint_is_only_for_pattern_errors_and_names_the_root(self):
        self.write(dict(VALID2, languages=dict(BLOCK, docs={"primary": "es", "others": ["es"]})))
        r = cli(self.tmp, "validate")
        self.assertIn("is already languages.docs.primary", r.stderr)
        self.assertNotIn("ISO 639-1", r.stderr)
        self.write(dict(VALID2, languages=dict(BLOCK, code="EN")))
        r = cli(self.tmp, "validate")
        self.assertIn("ISO 639-1", r.stderr)
        self.assertIn(f"config.py --root {self.tmp.resolve()} validate", r.stderr)

    def test_invalid_old_language_is_refused_after_migration(self):
        self.write(dict(VALID, language="Spanish"))
        r = cli(self.tmp, "validate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("$.languages.docs.primary: 'Spanish' does not match", r.stderr)

    def test_the_repo_config_and_the_template_carry_the_block(self):
        for path in (ROOT / ".claude" / "gw.json", ROOT / "templates" / "gw.json"):
            raw = json.loads(path.read_text())
            self.assertEqual(raw["schemaVersion"], 2, path)
            self.assertNotIn("language", raw)
            self.assertNotIn("visibleLanguages", raw)
            self.assertEqual(set(raw["languages"]), {"code", "docs", "public", "ui"})


class Profiles(unittest.TestCase):
    """E4: per-person and per-role profiles layered on top of the project config (default -> role -> own)."""

    ME = "Ana@Example.org"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)
        self.git("config", "user.email", f"  {self.ME} ")
        self.git("config", "user.name", "Ana")
        (self.tmp / ".claude" / "gw" / "profiles").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.tmp), *args], check=True, capture_output=True, text=True)

    def write(self, data):
        (self.tmp / ".claude" / "gw.json").write_text(json.dumps(data))

    def profile(self, name, data):
        (self.tmp / ".claude" / "gw" / "profiles" / f"{name}.json").write_text(json.dumps(data))

    def run_cli(self, *args, ci=False):
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")}
        if ci:
            env["CI"] = "true"
        return subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), *args], capture_output=True,
                              text=True, env=env)

    def get(self, key, ci=False):
        r = self.run_cli("get", key, ci=ci)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def assigned(self, roles=None, **person):
        return dict(VALID, profiles={"roles": roles or {}, "people": {config.email_hash(self.ME): person}})

    def test_email_hash_is_sha256_of_the_trimmed_lowercase_address(self):
        import hashlib
        self.assertEqual(config.email_hash("  Ana@Example.org\n"), hashlib.sha256(b"ana@example.org").hexdigest())

    def test_no_assignment_gives_the_project_default(self):
        self.write(dict(VALID, profiles={"roles": {"admin": "admin"}, "people": {"0" * 64: {"role": "admin"}}}))
        self.profile("admin", {"logSize": 5})
        self.assertEqual(self.get("logSize"), "20000")
        self.assertEqual(json.loads(self.run_cli("profile").stdout), {"layer": "default", "profile": None})

    def test_role_profile_then_own_profile_on_top(self):
        self.write(self.assigned(roles={"admin": "admin"}, role="admin"))
        self.profile("admin", {"logSize": 5, "commitRefs": False, "handoff": {"rowLimit": 70}})
        self.assertEqual(self.get("logSize"), "5")
        self.assertEqual(self.get("commitRefs"), "false")
        self.assertEqual(json.loads(self.run_cli("profile").stdout),
                         {"layer": "role", "profile": "admin", "role": "admin"})
        self.write(self.assigned(roles={"admin": "admin"}, role="admin", profile="ana"))
        self.profile("ana", {"logSize": 9, "handoff": {"cellLimit": 300}})
        self.assertEqual(self.get("logSize"), "9")  # the own profile wins
        self.assertEqual(self.get("commitRefs"), "false")  # the role's still shows through
        self.assertEqual(json.loads(self.get("handoff")), {**config.handoff(dict(VALID)), "rowLimit": 70, "cellLimit": 300})
        self.assertEqual(json.loads(self.run_cli("profile").stdout),
                         {"layer": "person", "profile": "ana", "role": "admin", "roleProfile": "admin"})

    def test_objects_merge_deep_and_lists_are_replaced(self):
        self.write(dict(self.assigned(profile="ana"), check=["a", "b"], handoff={"rowLimit": 60, "cellLimit": 200}))
        self.profile("ana", {"check": ["c"], "handoff": {"cellLimit": 400}})
        self.assertEqual(self.get("check"), "c")
        handoff = json.loads(self.get("handoff"))
        self.assertEqual((handoff["rowLimit"], handoff["cellLimit"]), (60, 400))

    def test_ci_always_runs_with_the_default(self):
        self.write(self.assigned(profile="ana"))
        self.profile("ana", {"logSize": 9})
        self.assertEqual(self.get("logSize", ci=True), "20000")
        self.assertEqual(json.loads(self.run_cli("profile", ci=True).stdout)["layer"], "default")

    def test_rev_reads_the_profiles_of_that_commit(self):
        self.write(self.assigned(profile="ana"))
        self.profile("ana", {"logSize": 9})
        self.git("add", "-A")
        self.git("commit", "-qm", "c")
        self.profile("ana", {"logSize": 11})
        self.assertEqual(self.run_cli("--rev", "HEAD", "get", "logSize").stdout.strip(), "9")
        self.assertEqual(self.get("logSize"), "11")

    def test_missing_profile_fails_closed_with_the_fix(self):
        for data in (self.assigned(profile="ghost"), self.assigned(roles={}, role="dev"),
                     self.assigned(roles={"dev": "ghost"}, role="dev")):
            with self.subTest(data=data["profiles"]):
                self.write(data)
                r = self.run_cli("get", "logSize")
                self.assertEqual(r.returncode, 2)
                self.assertIn("profile.py", r.stderr)
                self.assertTrue("ghost" in r.stderr or "role 'dev'" in r.stderr, r.stderr)

    def test_profile_shape_problems_is_the_shared_check(self):  # E4 review: doctor.py uses the same helper
        props = config._schema()["properties"]
        self.assertEqual(config.profile_shape_problems({"logSize": 1}, props), [])
        self.assertIn("must be a JSON object", config.profile_shape_problems([], props)[0])
        self.assertIn("unknown key 'nope'", config.profile_shape_problems({"nope": 1}, props)[0])
        self.assertIn("cannot change what is installed", config.profile_shape_problems({"profiles": {}}, props)[0])
        self.assertTrue(config.EMAIL_IN_TEXT.search("ana@example.org"))
        self.assertFalse(config.EMAIL_IN_TEXT.search("prettier@3.0.0 git@github.com:o/r"))
        self.assertFalse(config.EMAIL_ADDRESS.match("no-at-sign"))

    def test_unknown_or_install_key_or_invalid_value_in_a_profile_fails_closed(self):
        cases = (({"logSise": 1}, "unknown key 'logSise'"),
                 ({"agentsSkillsDir": "x"}, "cannot change what is installed"),
                 ({"profiles": {}}, "cannot change what is installed"),
                 ({"logSize": "big"}, "$.logSize: expected integer"),
                 ([1], "must be a JSON object"))
        self.write(self.assigned(profile="ana"))
        for data, reason in cases:
            with self.subTest(data=data):
                self.profile("ana", data)
                r = self.run_cli("get", "logSize")
                self.assertEqual(r.returncode, 2)
                self.assertIn(reason, r.stderr)
                self.assertIn("ana.json", r.stderr)

    def test_broken_profile_json_fails_closed(self):
        self.write(self.assigned(profile="ana"))
        (self.tmp / ".claude" / "gw" / "profiles" / "ana.json").write_text("{")
        r = self.run_cli("get", "logSize")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid JSON", r.stderr)

    def test_assignments_are_validated(self):
        cases = (({"people": {"ana@example.org": {"profile": "ana"}}}, "SHA-256"),
                 ({"people": {"0" * 64: {}}}, "needs a role or a profile"),
                 ({"roles": {"dev": "../x"}}, "does not match"),
                 ({"dir": "/abs"}, "$.profiles.dir: '/abs' does not match"),
                 ({"dir": "."}, "$.profiles.dir: '.' does not match"),  # the project root: every *.json a profile
                 ({"dir": "./"}, "$.profiles.dir: './' does not match"),
                 ({"dir": "././"}, "$.profiles.dir: '././' does not match"),
                 ({"dir": "a/.."}, "$.profiles.dir: 'a/..' does not match"))
        for profiles, reason in cases:
            with self.subTest(profiles=profiles):
                self.write(dict(VALID, profiles=profiles))
                r = self.run_cli("validate")
                self.assertEqual(r.returncode, 2)
                self.assertIn(reason, r.stderr)

    def test_dir_is_configurable(self):
        self.write(dict(self.assigned(profile="ana"), profiles=dict(self.assigned(profile="ana")["profiles"],
                                                                    dir="conf/p")))
        (self.tmp / "conf" / "p").mkdir(parents=True)
        (self.tmp / "conf" / "p" / "ana.json").write_text(json.dumps({"logSize": 3}))
        self.assertEqual(self.get("logSize"), "3")

    def test_no_email_configured_gives_the_default(self):
        self.write(self.assigned(profile="ana"))
        self.profile("ana", {"logSize": 9})
        self.git("config", "--unset", "user.email")
        env_home = self.tmp / "home"
        env_home.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")}
        env.update(HOME=str(env_home), XDG_CONFIG_HOME=str(env_home), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=str(env_home / "none"))
        r = subprocess.run(["python3", str(SCRIPT), "--root", str(self.tmp), "get", "logSize"], capture_output=True,
                           text=True, env=env)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "20000"), r.stderr)


class WorkflowClone(unittest.TestCase):  # B48
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_an_ssh_url_gives_owner_and_repo(self):
        for url in ("git@github.com:Zeldris/Galivelop-workflow.git", "https://github.com/Zeldris/Galivelop-workflow.git",
                    "ssh://git@github.com/Zeldris/Galivelop-workflow"):
            cfg = {"workflowRepository": url, "workflowClone": "x", "workflowCloneAlso": ["{owner}/{repo}"]}
            cands = config.workflow_clone_candidates(self.tmp, cfg)
            self.assertEqual(cands[-1], self.tmp / "Zeldris" / "Galivelop-workflow", url)

    def test_a_folder_of_another_account_is_skipped(self):
        (self.tmp / "o" / "r").mkdir(parents=True)
        cfg = {"workflowRepository": "https://h/o/r", "workflowClone": "x", "workflowCloneAlso": ["{owner}/{repo}"]}
        self.assertIn(self.tmp / "o" / "r", config.workflow_clone_candidates(self.tmp, cfg))
        real = os.getuid
        os.getuid = lambda: real() + 1
        try:
            self.assertNotIn(self.tmp / "o" / "r", config.workflow_clone_candidates(self.tmp, cfg))
        finally:
            os.getuid = real


if __name__ == "__main__":
    unittest.main()
