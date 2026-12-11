#!/usr/bin/env python3
# galivelop-workflow v0.10.2
"""Apply or update the workflow in a project: the deterministic core of /gw-init and /gw-update (plan §5.4).

  python3 <workflow>/scripts/apply.py [PROJECT] [--update] [--check] [--dry-run] [--summary] [--with SKILL ...]
          [--no-personal-notes] [--keep-paths]
  python3 <workflow>/scripts/apply.py [PROJECT] --vendored   # D82: list the unchanged copies, no writes
  python3 <workflow>/scripts/apply.py [PROJECT] --init --check-command CMD [--language es|en] [--log PATH]
          [--install CMD ...] [--protected-branch B] [--push-to-protected direct|pr] [--content REGEX ...]
          [--review-mark PATH] [--require-retro true|false] [--agent-signatures true|false]
          [--project-skill-prefix PREFIX]
          [--code-language LANG] [--docs-language LANG ...] [--public-language LANG ...]
          [--visible-language LANG ...] [--design-reference REF ...]

Runs FROM the workflow repo (this script's own repo is the source) ONTO a project: PROJECT, else the git top level
of the current directory. The project must have a valid .claude/gw.json (fails closed, exit 2), except with --init:
that writes .claude/gw.json from templates/gw.json plus the flags (only when it does not exist yet; --check-command
is required, the log defaults to docs/handoff.md), validates it and then
applies as usual.

What it copies (workflow -> project):
  scripts/*                     -> .claude/gw/scripts/   (not harvest.py, apply.py nor version.py: workflow-only), exec bits kept
  schema/gw.schema.json         -> .claude/gw/schema/
  skills/<name>/                -> .claude/skills/<name>/ (not the optional gw-opt-ai and gw-scout-updates unless --with
                                   or already installed; not the workflow-only gw-harvest; all of them when PROJECT
                                   is the workflow repo itself)
                                -> also a plain copy in `agentsSkillsDir` (default .agents/skills; "" = off)
  templates/githooks/*          -> .githooks/
  templates/claude/agents/*     -> .claude/agents/   (subagent types such as gw-worker; workflow-owned like the hooks)
  templates/claude/settings.json   merged into .claude/settings.json: missing env keys, other missing keys (worktree.baseRef)
                                   and hook entries are added; a value the project already set is kept
                                   (matched by event + matcher + command); a command the template registers under another matcher
                                   of the same event is removed from the project's entries with the other matcher (D128: a
                                   matcher change such as whole-read.py Read -> ^(Read|Bash)$ must not run the hook twice;
                                   an entry left without hooks goes too); project-own commands are never touched
  templates/<lang>/ (`languages.docs.primary` of the config; no folder for it: `en`), with {{key}} placeholders rendered from the config:
    AGENTS.md, CLAUDE.md        -> the project root; created when missing; an existing one without the
                                   galivelop-workflow marker, or with an older one, gets a .gw-new proposal to merge
                                   by hand (the project fills in its own rules there, so they are never overwritten)
    REVIEW.md, GLOSSARY.md      -> the project root  } created when missing and NEVER written again (the project
    log.md                      -> the config's `log` } fills them in); an older marker is reported as a template
    gw-opt-tokens.md (+ gw-opt-ai.md,  -> .claude/gw/       } update to review with /gw-update
      gw-scout-updates.md when that optional skill is installed)
  templates/github/check.yml -> .github/workflows/check.yml (workflow-owned, like the scripts)
In the workflow repo itself the root templates and the CI file are skipped: it has its own AGENTS.md, log and CI.
  .gitignore                    gets the line .claude/gw.local.json (the local, private list private-check.py reads)
                                appended when none of its lines names that file yet; nothing else in it is touched
                                (--init also writes the per-stack block, D127: see GITIGNORE_BEGIN)

  ~/.claude/gw/notas/*          -> .claude/gw/           PERSONAL NOTES of the person running this (folder overridable
                                   with the env var GW_PERSONAL_NOTES; absent folder = nothing happens). Only regular
                                   files directly in it, named [A-Za-z0-9][A-Za-z0-9._-]* (no subfolders, symlinks or
                                   dotfiles). Missing in the project -> created (with --check only reported: it is
                                   not drift); identical -> nothing; different -> NEVER overwritten and no .gw-new
                                   (the project may have adapted it): one line with `diff <source> <target>`, and
                                   --check does not fail for it. A name ending in .gw-new, one a workflow file may
                                   have there, or one whose target is not a regular file is skipped with a WARNING.
                                   Never applied to the workflow repo itself (nothing personal goes in it);
                                   --no-personal-notes skips them for one run.
and sets core.hooksPath to .githooks when it is unset and no other hook manager owns the hooks.

Migration from the names before A8 (0.x), in the same run and without duplicates:
  .github/workflows/comprobar.yml -> .github/workflows/check.yml (git mv when tracked), when it is the workflow's own
                                (a `galivelop-workflow` header); then it is updated like any workflow-owned file, and
                                one with local edits or newer than the workflow keeps them and gets the template as
                                check.yml.gw-new. Without the header it is the project's own CI: left alone, and
                                the template goes next to it as check.yml.gw-new. Both exist: nothing is touched
                                but a warning.
  --sin-notas-personales and GW_NOTAS_PERSONALES (now --no-personal-notes and GW_PERSONAL_NOTES) still work, with a
                                warning on stderr.
  .claude/skills/<old>/         removed when workflow-owned (selector, orchestrate-dealer, opt-tokens, opt-ai,
                                scout-updates): the gw- one replaces it; an installed old optional skill stays
                                installed under its new name; --with <old name> works, with a warning
  .claude/gw/<old>.md           -> .claude/gw/gw-<name>.md (git mv when tracked); both exist: the new one is kept,
                                the old one reported, nothing overwritten
  .claude/gw/scripts/<old>      removed only when git-clean (tracked, no edits, no untracked or ignored files) and no
                                hook, the CI or the config still runs it; otherwise kept with a warning; the
                                old script names in .claude/settings.json hook commands are renamed
  docs/traspaso.md, docs/registros/, docs/propuestas/, docs/registros/revisado.txt (what the config's log,
  recordsDir, proposalsDir and reviewMark hold, or lack, while only the old path exists) -> docs/handoff.md,
  docs/records/, docs/proposals/, docs/records/reviewed.txt, with git mv when tracked; keys that held the old
  path are dropped from .claude/gw.json. Fails closed (exit 2) when a target already exists. --keep-paths moves
  nothing and writes the old paths explicitly into .claude/gw.json with "keepLegacyPaths": true (setting that key
  by hand does the same), so later updates leave them alone.
  Uses of those old names (scripts, skill folders, notes, the old CI file and the old docs paths) in the project's own
  text files (git ls-files; not the files the workflow installs, not binaries) are listed as WARNINGS with file:line
  and the new name, never failing the run; "legacyNames": false turns it off, "legacyNamesMax" caps the lines.
  docs/difusion (gw-media-content's old default folder) -> docs/media, with git mv when tracked, only when the
                                project's .claude/gw/gw-media-content.md names no `Folder:` (one it names is never
                                touched); fails closed (exit 2) when docs/media exists; --keep-paths or
                                keepLegacyPaths moves nothing.
  .claude/gw.json with an older "schemaVersion" (absent = 0) -> rewritten migrated to the workflow's format (config.py
                                MIGRATIONS), in the same write as the path changes above; --check reports it as
                                pending. A newer schemaVersion fails closed (exit 2): update the workflow first.

For each file: identical -> skip; missing -> create; different -> overwritten only when the project's file is
workflow-owned (a `galivelop-workflow vX.Y.Z` header, or metadata.version in the skill's SKILL.md), not newer than
the workflow, and either older or --update is given. Otherwise the new content goes next to it as <file>.gw-new,
a proposal to review by hand (A8, 0.x: a loose <file>.gw-nuevo from before the rename is still recognized, with a
warning). Files the workflow no longer has are reported, never deleted. Never commits.
`ownedFiles` (config): a path matching one of its patterns that exists and differs is never overwritten and gets no
.gw-new; it is printed as `owned by the project (ownedFiles): <path>` and is not drift (--check exits 0). Missing ->
created; identical -> as usual; a leftover .gw-new for it is warned about, not pending; a file the workflow no longer
has is not an orphan.
In the workflow repo itself the copy is generated from scripts/ and skills/, so --update is implied there.

  --check     no writes; exit 1 if the copy differs from the workflow (anything to create, update, merge or chmod,
              a pending .gw-new proposal, or a file the workflow no longer has); core.hooksPath is reported but
              does not fail it (a local git setting: a fresh clone in CI has it unset). The drift test.
  --dry-run   print the plan, no writes, exit 0; the renames it would make (moved paths, hook commands) are
              shown in the plan as move, remove and merge lines.
  --allow-protected   let --update write while the current branch is protectedBranch (refused otherwise, E169).
  --summary   with --dry-run or --update: counts per action, what needs a decision (propose, merge), the renames, the
              warnings and the count of uses per old name (after legacyNamesSkip), instead of the per-file listing; the renames are listed as `rename  old -> new`.
  --keep-paths   keep the old Spanish project paths: write them explicitly in .claude/gw.json instead of moving them.
  --no-personal-notes   do not carry the personal notes (env GW_PERSONAL_NOTES, default ~/.claude/gw/notas/).
Exit 2 on a missing or invalid config or settings file. Python 3.8+ standard library only.
"""
import argparse
import copy
import difflib
import fnmatch
import json
import os
import posixpath
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ next to the scripts
HERE = Path(__file__).resolve().parent
WORKFLOW = HERE.parent
sys.path.insert(0, str(HERE))
import config  # noqa: E402
from handoff import POINTER_START  # noqa: E402  (the pointer line's wording, shared with move-pending)
from doctor import (  # noqa: E402  (one list each, shared with doctor.py)
    MEDIA_FOLDER, OLD_MEDIA_FOLDER, ignored_paths, old_media_folder, stale_flow_hooks)

WORKFLOW_ONLY_SCRIPTS = {"harvest.py", "apply.py", "version.py", "names-check.py", "generated-copy.py"}
WORKFLOW_ONLY_SKILLS = {"gw-harvest"}
CI_VALIDATE = "ci-local.py --validate"
CI_VALIDATE_CMD = "python3 .claude/gw/scripts/" + CI_VALIDATE
OPTIONAL_SKILLS = {"gw-opt-ai", "gw-scout-updates"}
IGNORED = {"__pycache__", ".DS_Store"}
PROPOSAL = ".gw-new"
OLD_PROPOSAL = ".gw-nuevo"  # A8 (0.x): the suffix before the rename; still recognized, with a warning
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
BLOCK_MARK = re.compile(r"^\s*<!--\s*(/?)if(?:\s+(!?)\s*(\w*))?\s*-->\s*$")  # a line of its own: <!-- if key --> ... <!-- /if -->
TEXT_KEYS = ("log", "protectedBranch", "reviewMark")
LIST_KEYS = ("check", "install")
DIFFED = ("REVIEW.md", "GLOSSARY.md")  # seeded files whose template diff is printed while unmarked or older
ROOT_TEMPLATES = (("AGENTS.md", "merged"), ("CLAUDE.md", "merged"), ("REVIEW.md", "seeded"),
                  ("GLOSSARY.md", "seeded"))
NOTES = (("gw-opt-tokens.md", None), ("gw-opt-ai.md", "gw-opt-ai"), ("gw-scout-updates.md", "gw-scout-updates"))
# A8 (0.x): names the workflow had before the rename; /gw-update migrates an installed project to the new ones.
OLD_SKILLS = {"selector": "gw-selector", "orchestrate-dealer": "gw-orchestrate-dealer", "opt-tokens": "gw-opt-tokens",
              "opt-ai": "gw-opt-ai", "scout-updates": "gw-scout-updates"}
OLD_SCRIPTS = {"antes-de-parar.py": "before-stop.py", "bitacora.py": "handoff.py", "check-verde.sh": "check-green.sh",
               "enlaces-md.py": "md-links.py", "es-codigo.sh": "is-code.sh", "fusionar.sh": "merge-branch.sh",
               "guardia-config.py": "config-guard.py", "mapa-agente.py": "agent-map.py",
               "prepush-ramas.sh": "prepush-branches.sh", "recoger.py": "harvest.py", "recuperar.py": "recover.py",
               "registro_sesion.py": "session_log.py", "revisado.sh": "reviewed.sh",
               "revision-antes-de-main.sh": "review-before-main.sh", "rojo-sin-arreglo.sh": "red-without-fix.sh",
               "tests-relacionados.sh": "related-tests.sh", "tope-subagentes.py": "subagent-cap.py",
               "aplicar.py": "apply.py"}
# Files and folders inside an installed skill that now have an English name (chunks 6b and 6c); a folder is removed whole.
OLD_SKILL_FILES = {"gw-media-content": {
    "catalogo.md": "catalog.md", "nota.md": "note.md", "reglas.json": "rules.json", "plantilla": "template",
    "scripts/cifras.py": "scripts/figures.py", "scripts/comprobar.py": "scripts/check.py",
    "scripts/test_cifras.py": "scripts/test_figures.py", "scripts/test_comprobar.py": "scripts/test_check.py"},
    "gw-opt-tokens": {"scripts/medir.py": "scripts/measure.py", "scripts/test_medir.py": "scripts/test_measure.py"},
    "gw-opt-ai": {"scripts/medir.py": "scripts/measure.py", "scripts/test_medir.py": "scripts/test_measure.py"}}
PATH_DIR_KEYS = ("recordsDir", "proposalsDir")  # moved before the file keys inside them
LOG_BY_LANGUAGE = {"es": "docs/handoff.md", "en": "docs/handoff.md"}  # A8: English paths in every language
NOTES_ENV = "GW_PERSONAL_NOTES"
OLD_NOTES_ENV = "GW_NOTAS_PERSONALES"  # A8 (0.x): read, with a warning, when the new one is unset
OLD_FLAGS = {"--sin-notas-personales": "--no-personal-notes"}
OLD_WORKFLOW = Path(".github/workflows/comprobar.yml")
NEW_WORKFLOW = Path(".github/workflows/check.yml")
CI_LEGACY = Path("templates/github/check.legacy-lines.txt")  # lines earlier CI templates had (D45), by version
LEGACY_DATA = "--- lines ---"   # in CI_LEGACY: what follows is data (`#` lines included)
LEGACY_GROUP = "--- "           # in the data: a group marker (the version that last had those lines)
# Old option spellings in the hook commands of a project's settings (recover.py's flags), renamed like the scripts
OLD_HOOK_FLAGS = {"--estado": "--state", "--buscar": "--search", "--sesion": "--session", "--ancho": "--width"}
NOTE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
HEADER = re.compile(r"galivelop-workflow v(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)")
SKILL_LICENSE = "LICENSE-mattpocock-skills"  # at the workflow's root; copied next to the skills that cite it
# Top-level settings.json keys that merge_settings adds when missing (and whose missing subkeys it fills in); any other
# template key is ignored. worktree.baseRef: docs/research/ref-aider-graphify-worktrees.md, checked 2026-11.
MERGED_SETTINGS_KEYS = ("worktree",)
SENSITIVE = (".claude/settings.json", ".claude/gw/scripts/", ".githooks/")


class ApplyError(Exception):
    pass


RERUN = []  # E28: the arguments main() was called with, so a refusal's fix repeats them (--update, --init...)


def rerun_command(root):
    """The command that reruns this run: the original arguments, else apply.py <root>."""
    return "python3 " + shlex.join([str(Path(__file__).resolve())] + (RERUN or [str(root)]))


def safe_target(root, rel, make_parent=False):
    """B1 (E28): root / rel for a write, chmod, move or delete, refused (ApplyError) when rel itself or a folder
    between root and it is a symbolic link, or when its folder's real path is outside root: a cloned repo may track
    `.githooks/pre-commit` or `.claude/gw` as a link to ~/.bashrc. A link is never moved either (a plan that moved it
    would then fail half-applied). make_parent creates the missing folders, after checking the existing ones."""
    root, rel = Path(root), Path(rel)
    if rel.is_absolute() or ".." in rel.parts:
        raise ApplyError(f"apply: {rel} is not a path inside {root}, so it is not written; report it, the plan "
                         f"should never hold it: {Path(__file__).resolve()}")
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            raise ApplyError(f"apply: {cur} is a symbolic link, so apply.py does not write, move, change or delete "
                             f"through it (it may point outside {root}); remove the link (rm {cur}) and rerun: "
                             f"{rerun_command(root)}")
    dest = root / rel
    if make_parent:
        dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.parent.exists():
        real, real_root = dest.parent.resolve(), root.resolve()
        if real != real_root and real_root not in real.parents:
            raise ApplyError(f"apply: the folder of {dest} is really {real}, outside {real_root}, so it is not "
                             f"written; make it a plain folder of the project and rerun: {rerun_command(root)}")
    return dest


def write_file(root, rel, data):
    """B1 (E28): write data to root / rel through safe_target, via a temporary file in the same folder and
    os.replace (never through a link; an existing file keeps its permissions)."""
    dest = safe_target(root, rel, make_parent=True)
    if dest.exists():
        mode = stat.S_IMODE(dest.stat().st_mode)
    else:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=TMP_SUFFIX)
    done = False
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, dest)
        done = True
    finally:
        if not done and os.path.lexists(tmp):  # a kill -9 can still leave one: the common .gitignore block ignores it
            os.unlink(tmp)
    return dest


TMP_SUFFIX = ".gw-tmp"


def check_links(plan):
    """B1 (E28): every path the plan writes, moves or deletes, checked before anything is written, so a link refuses
    the whole plan (also in --dry-run). A path under a move's destination is also checked at its source, where it
    is before the move."""
    moves = [(Path(old), Path(rel)) for kind, rel, old, _e, _d in plan.actions if kind == "move"]
    for kind, rel, old, _exec, _detail in plan.actions:
        rel = Path(rel)
        if kind == "move":
            safe_target(plan.root, old)
        safe_target(plan.root, rel)
        for src, dst in moves:
            if kind != "move" and (rel == dst or dst in rel.parents):
                safe_target(plan.root, src / rel.relative_to(dst))


def workflow_version():
    return json.loads((WORKFLOW / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]


def version_key(v):
    """'1.2.3-rc1' -> ((1, 2, 3), 0); a pre-release sorts before its release."""
    main, _, pre = v.partition("-")
    nums = tuple(int(x) if x.isdigit() else 0 for x in (main.split(".") + ["0", "0"])[:3])
    return nums, 0 if pre else 1


def header_version(data):
    head = "\n".join(data.decode("utf-8", errors="replace").splitlines()[:5])
    m = HEADER.search(head)
    return m.group(1) if m else None


def skill_version_span(text):
    """(start, end) of metadata.version's value inside a SKILL.md frontmatter, or None. LF or CRLF; the value runs up
    to whitespace, a quote or `#` (its quotes and a trailing comment are not part of it). The one parser of skill
    versions: version.py imports it."""
    fm = re.match(r"---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
    if not fm:
        return None
    pos, inside = fm.start(1), False
    for line in fm.group(1).splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if re.match(r"metadata:\s*(?:#.*)?$", bare):
            inside = True
        elif inside:
            sub = re.match(r"(\s+)([A-Za-z_-]+):\s*([\"']?)([^\"'\s#]*)", bare)
            if not sub:
                break
            if sub.group(2) == "version":
                return pos + sub.start(4), pos + sub.end(4)
        pos += len(line)
    return None


def skill_version(path):
    """metadata.version from a SKILL.md frontmatter, or None."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except OSError:
        return None
    span = skill_version_span(text)
    return text[span[0]:span[1]] or None if span else None


def files_under(folder):
    """Regular files under folder (relative paths, sorted), skipping caches and proposals."""
    out = []
    if not folder.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(str(folder)):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED)
        for name in sorted(filenames):
            if name in IGNORED or name.endswith(".pyc") or name.endswith((PROPOSAL, OLD_PROPOSAL)):
                continue
            p = Path(dirpath) / name
            if p.is_file() and not p.is_symlink():
                out.append(p.relative_to(folder))
    return out


def is_exec(path):
    return bool(path.stat().st_mode & stat.S_IXUSR)


def git(root, *args, timeout=None):
    """(exit code, stdout); with `timeout` seconds (None or 0 = no limit) a call that takes longer is stopped: (124, "")."""
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout or None)
    except subprocess.TimeoutExpired:
        return 124, ""
    return r.returncode, r.stdout.strip()


class Plan:
    def __init__(self, root, version, update):
        self.root = root
        self.version = version
        self.update = update
        self.ci_lines = None  # None: ciKeepSteps is off; else a CiLines of the CI template, current and earlier (D45)
        self.actions = []   # (kind, rel, data, exec, detail); kind: create | update | propose | chmod | merge
        self.notes = []     # reported, never acted on
        self.warnings = []  # the same, about the project's own files
        self.legacy_lines, self.legacy_counts = [], {}  # the old-name warnings among them, and uses per old name (D161)
        self.diffs = []     # (rel, project's bytes, template bytes): printed, never written
        self.personal = []  # info lines about personal notes the project has differently: never drift
        self.pending = []   # proposals already written and still current
        self.orphans = []   # files the workflow no longer has
        self.cfg = {}       # the project's config, for ownedFiles
        self.owned = []     # info lines about files the project made its own (ownedFiles): never drift
        self.identical = []  # repo-relative paths of workflow copies the project holds unchanged (D82, --vendored)
        self.renames = []   # 'old -> new' strings: moved paths, renamed hook commands, old-named scripts and skills
        self.moved_to = set()   # repo-relative targets of the planned moves: nothing is seeded there
        self.hooks_path = None  # None, or the hint line about core.hooksPath
        self.set_hooks_path = False

    # ------------------------------------------------------------- files

    def is_owned(self, rel):
        return config.owned(self.cfg, rel)

    def keep_owned(self, rel, current, data):
        """ownedFiles: True when `rel` is the project's own and differs from the workflow's: never written, no
        .gw-new, only an info line. A leftover .gw-new for it is warned about, not counted as pending."""
        if not self.is_owned(rel):
            return False
        for suffix in (PROPOSAL, OLD_PROPOSAL):
            if (self.root / (str(rel) + suffix)).is_file():
                self.warnings.append(f"{rel}{suffix} is a leftover proposal for a file the project owns "
                                     f"(ownedFiles); it is not used: delete it: rm {rel}{suffix}")
        if current == data:
            return False
        line = f"owned by the project (ownedFiles): {rel}"
        if line not in self.owned:
            self.owned.append(line)
        return True

    def file(self, src, rel, owner_version=None, owned=None, data=None, existing=None):
        """Plan one copy. owner_version/owned: for skill files, from the project's SKILL.md (read before writes).
        data: rendered content instead of src's bytes (a template; never executable). existing: the repo-relative
        file whose content stands for the one at `rel` (it is being moved there in the same run)."""
        want_exec = is_exec(src) if data is None else False
        rendered = data is not None  # a template: the project fills it in, so it is never a vendored copy
        data = src.read_bytes() if data is None else data
        dest = self.root / rel
        here = self.root / existing if existing else dest
        if not here.exists():
            self.actions.append(("create", rel, data, want_exec, ""))
            return
        current = here.read_bytes()
        if current == data:
            if existing is None and not rendered and not self.is_owned(rel):
                self.identical.append(str(rel))
            if want_exec and not is_exec(here):
                self.actions.append(("chmod", rel, None, True, "make it executable"))
            self.keep_owned(rel, current, data)  # only the leftover .gw-new warning
            return
        if self.keep_owned(rel, current, data):
            return
        if owned is None:
            found = header_version(current)
            owned, owner_version = found is not None, found
        newer = owned and owner_version and version_key(owner_version) > version_key(self.version)
        older = owned and owner_version and version_key(owner_version) < version_key(self.version)
        if owned and owner_version and not newer and rel == NEW_WORKFLOW and self.ci_lines is not None:
            own = self.ci_lines.own(current)
            if own and owner_version == self.version and self.ci_lines.complete(current):
                return  # merged by hand: the whole template plus the project's own lines
            if own:
                shown = "; ".join(own[:3]) + ("; ..." if len(own) > 3 else "")
                self.propose(rel, data, want_exec, (
                    f"it has the project's own lines ({shown}), which an update would delete; kept as it is. Merge "
                    f"the template into it by hand, keeping its header line from the proposal: diff {rel} "
                    f"{rel}{PROPOSAL}, then rm {rel}{PROPOSAL}. Only to replace the file and DELETE those lines: "
                    f"set \"ciKeepSteps\": false in .claude/gw.json and rerun apply.py --update"))
                return
        if owned and owner_version and not newer and (self.update or older):
            why = (f"v{owner_version} -> v{self.version}" if older
                   else f"v{owner_version}, local edits or an older copy of that version replaced (--update)")
            self.actions.append(("update", rel, data, want_exec, why))
            return
        if not owned:
            why = "not workflow-owned (no galivelop-workflow header or skill metadata.version)"
        elif newer:
            why = f"the project's copy is v{owner_version}, newer than the workflow's v{self.version}"
        else:
            why = (f"differs from the workflow's v{owner_version}: local edits or an older copy of that version; see it: "
                   f"diff {rel} {rel}{PROPOSAL} (rerun with --update to replace it)")
        self.propose(rel, data, want_exec, why, marker=owned and not newer)

    def only_whitespace(self, rel, data):
        """E113: True when the project's `rel` and the template `data` have the same words and differ only in how
        the lines and paragraphs are split (whitespace), so the .gw-new needs no merge of content."""
        try:
            mine = (self.root / rel).read_bytes().decode("utf-8").split()
            theirs = data.decode("utf-8").split()
        except (OSError, UnicodeDecodeError):
            return False
        return mine == theirs

    def only_marker(self, rel, data):
        """E169 (P3a): True when the project's `rel` and the template `data` differ only in the workflow version of
        the marker line, so there is nothing to merge: the .gw-new only moves the marker."""
        try:
            mine = (self.root / rel).read_bytes().decode("utf-8")
            theirs = data.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        line = re.compile(r"^(\s*)(<!--\s*|#\s*)galivelop-workflow v\d+\.\d+\.\d+(\s*-->)?\s*$")  # the marker line only
        norm = lambda t: [line.sub("MARKER", l) for l in t.splitlines()]
        return mine != theirs and norm(mine) == norm(theirs)

    def propose(self, rel, data, want_exec, why, marker=False):
        if marker and self.only_marker(rel, data):
            why = (f"only the version marker changes (nothing else differs, no diff to read); to take it: "
                   f"mv {rel}{PROPOSAL} {rel}")
        elif self.only_whitespace(rel, data):
            why += (f"; it only differs in line and paragraph breaks (same words): see it with diff -w {rel} "
                    f"{rel}{PROPOSAL}, and if you prefer the template's layout, mv {rel}{PROPOSAL} {rel}")
        proposal = Path(str(rel) + PROPOSAL)
        pdest = self.root / proposal
        old = self.root / (str(rel) + OLD_PROPOSAL)
        if old.is_file() and not old.is_symlink():
            self.warnings.append(f"{rel}{OLD_PROPOSAL} is a proposal with the old suffix (until 1.0 it is still "
                                 f"recognized); merge it by hand and delete it: rm {rel}{OLD_PROPOSAL}")
        if pdest.is_file() and pdest.read_bytes() == data:
            self.pending.append((rel, why, PROPOSAL))
        elif old.is_file() and old.read_bytes() == data:
            self.pending.append((rel, why, OLD_PROPOSAL))
        else:
            self.actions.append(("propose", proposal, data, want_exec, f"{rel} differs: {why}"))

    def moved_source(self, rel):
        """The old path (absolute) a planned move brings to `rel`, or None."""
        here = str(rel).replace("\\", "/")
        for action in self.actions:
            if action[0] != "move":
                continue
            new, old = str(action[1]).replace("\\", "/"), str(action[2]).replace("\\", "/")
            if here == new:
                return self.root / old
            if here.startswith(new + "/"):
                return self.root / (old + here[len(new):])
        return None

    def seeded_update(self, rel, current, data):
        """A seeded file the project has: a note when its marker is older, and for DIFFED files the diff, from the
        template at the installed version (vX, the workflow's git tag) to the current one (vY); without that tag
        (or for an unmarked file) the template against the project's file, with a warning."""
        found = header_version(current)
        older = found is not None and version_key(found) < version_key(self.version)
        if str(rel) in DIFFED and (found is None or older):
            old_tpl = self.template_at(rel, found) if older else None
            if old_tpl is not None:
                self.diffs.append((rel, old_tpl, data, f"{rel} (template v{found})", f"{rel} (template v{self.version})"))
            else:
                if older:
                    self.warnings.append(
                        f"cannot read the v{found} template of {rel} (no tag v{found} in {WORKFLOW}); showing the "
                        f"current template against the project's file instead; fetch the tags and rerun: "
                        f"git -C {WORKFLOW} fetch --tags")
                self.diffs.append((rel, current, data, f"{rel} (project)", f"{rel} (template)"))
        if older:
            self.notes.append(f"{rel} comes from the v{found} template and the template is now v{self.version}; "
                              f"the project's file is never overwritten: review the template change with "
                              f"/gw-update, then set its marker line to v{self.version}")

    def english_fallback(self, lang):
        """A12 (Q-15): say once per run that a docs language without templates/<lang>/ uses the English templates."""
        message = (f"languages.docs.primary is '{lang}' but the workflow has no templates/{lang}/ folder, so the "
                   f"English templates (en) are used")
        if message not in self.warnings:
            self.warnings.append(message)

    def fetch_tag(self, found):
        """E113: a shallow clone of the workflow (a cloud session's) has no tag for the installed version; fetch just
        that tag, once per version. A repository with its history, or a tag already there, is left alone."""
        tried = self.__dict__.setdefault("tags_fetched", set())
        if found in tried:
            return
        tried.add(found)
        if git(WORKFLOW, "rev-parse", "-q", "--verify", f"refs/tags/v{found}")[0] == 0:
            return
        if git(WORKFLOW, "rev-parse", "--is-shallow-repository")[1] != "true":
            return
        limit = config.apply_fetch_timeout(self.cfg)  # applyFetchTimeout (E121); the schema default for an empty cfg
        code = git(WORKFLOW, "fetch", "--depth", "1", "origin", "tag", f"v{found}", timeout=limit)[0]
        if code != 0:
            why = f"took over {limit}s (applyFetchTimeout in .claude/gw.json)" if code == 124 else f"failed (exit {code})"
            self.warnings.append(f"could not fetch the tag v{found} of the workflow clone ({why}), so the template diff "
                                 f"of that version is not shown; fetch it and run again: git -C {WORKFLOW} fetch --depth 1 "
                                 f"origin tag v{found}")

    def template_at(self, rel, found):
        """The rendered template of `rel` as it was at workflow version `found` (git tag v<found>), or None."""
        lang = docs_language(self.cfg)
        self.fetch_tag(found)
        code, text = git(WORKFLOW, "show", f"v{found}:templates/{lang}/{rel}")
        if code != 0 and lang != "en":  # A12 (Q-15): only a language with no folder at all in that tag used the English ones
            tree = git(WORKFLOW, "ls-tree", "--name-only", f"v{found}", f"templates/{lang}")
            if tree[0] == 0 and not tree[1].strip():
                self.english_fallback(lang)
                code, text = git(WORKFLOW, "show", f"v{found}:templates/en/{rel}")
        if code != 0:
            return None
        first, nl, rest = text.partition("\n")
        if header_version(first.encode("utf-8")) == found:  # the tag's own marker: compare the content, not the version
            text = first.replace(found, self.version) + nl + rest
        try:
            return render(text, self.cfg, self.root, self.version, f"{rel}@v{found}").encode("utf-8")
        except ApplyError:
            return None

    def arrives_by_folder_move(self, rel):
        """True when `rel` is inside a folder that a planned move brings in and the file exists at the source."""
        for action in self.actions:
            if action[0] != "move":
                continue
            new, old = str(action[1]).replace("\\", "/"), str(action[2]).replace("\\", "/")
            here = str(rel).replace("\\", "/")
            if here.startswith(new + "/") and os.path.lexists(self.root / (old + here[len(new):])):
                return True
        return False

    def template(self, rel, data, kind):
        """Plan one rendered template. kind: owned (like a script), merged (AGENTS.md/CLAUDE.md: the project adds its
        rules, so never overwritten; a proposal when unmarked or older) or seeded (created once, never written
        again; an older marker is only reported)."""
        if kind == "owned":
            self.file(None, rel, data=data)
            return
        if str(rel) in self.moved_to or self.arrives_by_folder_move(rel):
            # the project's own file is about to be moved there: a seeded one is compared at its old place, so the
            # template update still shows in the dry run (the old-names map applied)
            moved = self.moved_source(rel) if kind == "seeded" else None
            if moved is not None and moved.is_file():
                self.seeded_update(rel, moved.read_bytes(), data)
            return
        dest = self.root / rel
        if not dest.exists():
            self.actions.append(("create", rel, data, False, ""))
            return
        current = dest.read_bytes()
        if current == data:
            return
        if self.keep_owned(rel, current, data):
            return
        found = header_version(current)
        older = found is not None and version_key(found) < version_key(self.version)
        if kind == "seeded":
            self.seeded_update(rel, current, data)
            return
        if found is not None and not older:
            return  # the project's own edits at this version (or a newer copy)
        why = (f"v{found}, the template is now v{self.version}" if found is not None
               else "not workflow-owned (no galivelop-workflow marker)")
        self.propose(rel, data, False, why + "; merge this block by hand or with the agent, keeping the marker line "
                     "at the top", marker=True)

    def tree(self, src_dir, dest_rel, owner_version=None, owned=None, only=None):
        names = only if only is not None else files_under(src_dir)
        for name in names:
            self.file(src_dir / name, dest_rel / name, owner_version, owned)
        mine = set(names)
        for name in files_under(self.root / dest_rel):
            if name not in mine:
                self.orphans.append(dest_rel / name)

    # ------------------------------------------------------------- settings

    def settings(self, template):
        rel = Path(".claude") / "settings.json"
        path = self.root / rel
        tmpl = json.loads(template.read_text(encoding="utf-8"))
        if path.exists():
            try:
                current = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise ApplyError(f"apply: {path}: invalid JSON at line {exc.lineno}: {exc.msg}; fix it and rerun: "
                                 f"python3 -m json.tool {path}")
            if not isinstance(current, dict):
                raise ApplyError(f"apply: {path} is not a JSON object; fix it and rerun: python3 -m json.tool {path}")
        else:
            current = {}
        renamed = rename_hook_scripts(current)
        merged, added = merge_settings(current, tmpl, self.warnings)
        if renamed:
            self.renames.extend(sorted(renamed))
            added.insert(0, f"hook commands renamed: {', '.join(sorted(renamed))}")
        hooks = merged.get("hooks") if isinstance(merged.get("hooks"), dict) else {}
        for event, command in stale_flow_hooks(hooks, self.root):
            self.warnings.append(f".claude/settings.json {event} also runs '{command}', a workflow script from "
                                 f"outside .claude/gw/scripts/ (an older copy?); delete that entry if so, or it runs twice")
        if not path.exists():
            self.actions.append(("create", rel, dump(merged), False, ""))
        elif added:
            self.actions.append(("merge", rel, dump(merged), False, ", ".join(added)))
        local = Path(".claude") / "settings.local.json"  # the person's own hooks: only the old script names change
        try:
            mine = json.loads((self.root / local).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mine = None
        if isinstance(mine, dict):
            renamed = rename_hook_scripts(mine)
            if renamed:
                self.renames.extend(sorted(renamed))
                self.actions.append(("merge", local, dump(mine), False,
                                     f"hook commands renamed: {', '.join(sorted(renamed))}"))


def dump(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def matcher_alternatives(matcher):
    """The set of alternatives of a hook matcher (`^(Read|Bash)$` -> {Read, Bash}); None for an empty or `*` matcher."""
    if not isinstance(matcher, str) or matcher.strip() in ("", "*"):
        return None
    return {a.strip("^$() ") for a in matcher.split("|")}


def matcher_contains(matcher, tools):
    """E170: does the hook matcher (a regex) select every tool name in `tools`? An old matcher that lists literal names
    (`mcp__github__create_pull_request|Bash`) is inside a template matcher such as `^mcp__.*github.*__|^Bash$`."""
    if not isinstance(matcher, str) or matcher.strip() in ("", "*"):
        return False
    alts = matcher_alternatives(matcher) or set()
    if tools <= alts:
        return True
    if re.fullmatch(r"[A-Za-z0-9_|]+", matcher.strip()):
        return False  # a literal matcher is compared as exact names: `Bash` does not select `BashOutput`
    try:
        return all(re.search(matcher, t) for t in tools)
    except re.error:
        return False


def merge_settings(current, template, warnings=None):
    """Add the template's missing env keys, hook commands and the keys of MERGED_SETTINGS_KEYS (only those: other
    top-level template keys are not merged) to a copy of current; project values are kept. Returns (merged, [what added])."""
    merged = json.loads(json.dumps(current))
    added = []
    warnings = warnings if warnings is not None else []
    tenv = template.get("env") or {}
    if tenv:
        env = merged.setdefault("env", {})
        if not isinstance(env, dict):
            raise ApplyError("apply: .claude/settings.json: 'env' is not an object; fix it and rerun: "
                             "python3 -m json.tool .claude/settings.json")
        for key, value in tenv.items():
            if key not in env:
                env[key] = value
                added.append(f"env {key}")
    for key in MERGED_SETTINGS_KEYS:
        value = template.get(key)
        if value is None:
            continue
        if key not in merged:
            merged[key] = copy.deepcopy(value)
            added.append(key)
        elif not isinstance(merged[key], dict):
            raise ApplyError(f"apply: .claude/settings.json: '{key}' is not an object; fix it and rerun: "
                             "python3 -m json.tool .claude/settings.json")
        else:
            for sub, subvalue in value.items():
                if sub not in merged[key]:
                    merged[key][sub] = copy.deepcopy(subvalue)
                    added.append(f"{key}.{sub}")
    thooks = template.get("hooks") or {}
    if thooks:
        hooks = merged.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise ApplyError("apply: .claude/settings.json: 'hooks' is not an object; fix it and rerun: "
                             "python3 -m json.tool .claude/settings.json")
    for event, entries in thooks.items():
        have = hooks.setdefault(event, [])
        if not isinstance(have, list):
            raise ApplyError(f"apply: .claude/settings.json: hooks.{event} is not a list; fix it and rerun: "
                             f"python3 -m json.tool .claude/settings.json")
        wanted = {}  # command -> the matchers the template registers it under in this event
        for entry in entries:
            for h in entry.get("hooks") or []:
                wanted.setdefault(h.get("command"), set()).add(entry.get("matcher"))
        for e in list(have):
            if not isinstance(e, dict) or not isinstance(e.get("hooks"), list):
                continue
            stale, wider = [], []
            for h in e["hooks"]:
                if not isinstance(h, dict) or h.get("command") not in wanted or e.get("matcher") in wanted[h.get("command")]:
                    continue
                # D128: only the template's own old matcher goes (its alternatives all inside a matcher the template
                # uses for that command); a wider project matcher is the project's choice and stays, with a warning.
                mine = matcher_alternatives(e.get("matcher"))
                if mine is not None and any(matcher_contains(m, mine) for m in wanted[h.get("command")]):
                    stale.append(h)
                else:
                    wider.append(h)
            if wider:
                uses = ", ".join(repr(m or "") for m in sorted(wanted[wider[0].get("command")], key=str))
                warnings.append(f".claude/settings.json {event} registers a workflow command under the matcher "
                                f"'{e.get('matcher') or ''}', which the template does not use (it uses {uses}); kept, as it is "
                                f"wider than the template's; if it makes the hook run twice, delete that command from that "
                                f"entry in .claude/settings.json")
            if not stale:
                continue
            e["hooks"] = [h for h in e["hooks"] if not any(h is x for x in stale)]
            if not e["hooks"]:
                have.remove(e)
            added.append(f"{event} hook{'s' if len(stale) > 1 else ''} removed from matcher "
                         f"({e.get('matcher') or 'no matcher'}): the template registers it under another")
        for entry in entries:
            matcher = entry.get("matcher")
            same = [e for e in have if isinstance(e, dict) and e.get("matcher") == matcher]
            commands = {h.get("command") for e in same for h in (e.get("hooks") or []) if isinstance(h, dict)}
            missing = [h for h in entry.get("hooks") or [] if h.get("command") not in commands]
            if not missing:
                continue
            if same and isinstance(same[0].get("hooks"), list):
                same[0]["hooks"].extend(missing)
            else:
                new = {k: v for k, v in entry.items() if k != "hooks"}
                new["hooks"] = missing
                have.append(new)
            added.append(f"{event} hook{'s' if len(missing) > 1 else ''} ({matcher or 'no matcher'})")
    return merged, added


def rename_hook_scripts(settings):
    """Rewrite, in place, the old script names (and recover.py's old option names) in the commands of settings['hooks'] that run a copy under
    .claude/gw/scripts/. Returns the set of 'old -> new' renamed."""
    done = set()
    hooks = settings.get("hooks")
    for entries in (hooks.values() if isinstance(hooks, dict) else []):
        for entry in entries if isinstance(entries, list) else []:
            for h in (entry.get("hooks") or []) if isinstance(entry, dict) and isinstance(entry.get("hooks"), list) else []:
                command = h.get("command") if isinstance(h, dict) else None
                if not isinstance(command, str) or ".claude/gw/scripts/" not in command:
                    continue
                for old, new in OLD_SCRIPTS.items():
                    fixed = re.sub(stale_pattern(old), new, command)  # E95 (D83 n.º 9): one regex for an old name
                    if fixed != command:
                        done.add(f"{old} -> {new}")
                        command = fixed
                if re.search(r"recover\.py", command):
                    for old, new in OLD_HOOK_FLAGS.items():
                        fixed = re.sub(rf"(?<![\w-]){re.escape(old)}(?![\w-])", new, command)
                        if fixed != command:
                            done.add(f"recover.py {old} -> {new}")
                            command = fixed
                h["command"] = command
    return done


# ----------------------------------------------------------------- planning

def chain_hint(hooks_dir):
    return (f"add as the last line of {hooks_dir}/pre-push, {hooks_dir}/pre-commit and {hooks_dir}/commit-msg (with <hook> = the file's "
            f"name): \"$(git rev-parse --show-toplevel)/.githooks/<hook>\" \"$@\" || exit 1")


def plan_hooks_path(plan):
    root = plan.root
    code, current = git(root, "config", "--get", "core.hooksPath")
    if code == 0 and current:
        if os.path.isabs(current) and Path(current).name == ".githooks":
            plan.hooks_path = (f"core.hooksPath is the absolute path '{current}', so every worktree runs the hooks of "
                               f"that checkout (another branch's hooks) instead of its own; fix: "
                               f"git config core.hooksPath .githooks")
        elif current != ".githooks":
            plan.hooks_path = (f"core.hooksPath is '{current}' (another hook manager), left as is; the workflow's "
                               f"hooks run only if chained: {chain_hint(current)}")
        return
    _, hooks_dir = git(root, "rev-parse", "--git-path", "hooks")
    hooks_dir = Path(hooks_dir) if os.path.isabs(hooks_dir) else root / hooks_dir
    foreign = [h for h in ("pre-commit", "pre-push", "commit-msg")
               if (hooks_dir / h).is_file() and os.access(str(hooks_dir / h), os.X_OK)]
    if foreign:
        plan.hooks_path = (f"another hook manager installed {', '.join(foreign)} in {hooks_dir}; core.hooksPath "
                           f"left unset so they keep running; {chain_hint(hooks_dir)}")
        return
    plan.set_hooks_path = True


LOCAL_IGNORE = config.LOCAL_REL.as_posix()  # .claude/gw.local.json: private, never committed
LOCAL_IGNORE_LINES = {LOCAL_IGNORE, "/" + LOCAL_IGNORE, "gw.local.json", "/**/gw.local.json", "**/gw.local.json"}


GITIGNORE_BEGIN_PREFIX = "# galivelop-workflow:gitignore begin"  # a line starting so opens the block, whatever follows
GITIGNORE_BEGIN = GITIGNORE_BEGIN_PREFIX + " (managed block; rerun apply.py --init to refresh it)"
GITIGNORE_END = "# galivelop-workflow:gitignore end"
VERSION_MARKER_LINE = re.compile(r"#\s*galivelop-workflow v\d+\.\d+\.\d+\b")  # the fragment's own marker, not copied


def detect_stacks(root, cfg):
    """D127: the stacks whose .gitignore fragment (templates/gitignore/<stack>.gitignore) the block gets: the config's
    `gitignoreStacks` when not empty, else those with a marker file (`gitignoreStackMarkers`, E30) in the project's root."""
    try:
        given = config.gitignore_stacks(cfg)
    except config.ConfigError as exc:
        raise ApplyError(f"apply: {exc}")
    if given:
        return given
    try:
        markers = config.gitignore_stack_markers(cfg)
    except config.ConfigError as exc:
        raise ApplyError(f"apply: {exc}")
    return [s for s, marks in markers.items() if any((root / m).is_file() for m in marks)]


GITIGNORE_COMMON = "common"  # E28 (C4): templates/gitignore/common.gitignore, first in every block (secrets, local settings)


def gitignore_block(stacks):
    """The marked block, with a final newline: begin line, one `# <stack>` heading and fragment per stack (the
    common fragment is the stack GITIGNORE_COMMON, first when gitignoreCommon is on), end line."""
    out = [GITIGNORE_BEGIN]
    for stack in list(stacks):
        src = WORKFLOW / "templates" / "gitignore" / f"{stack}.gitignore"
        try:
            text = src.read_text(encoding="utf-8")
        except OSError:
            raise ApplyError(f"apply: no .gitignore template for the stack {stack!r} ({src}); fix gitignoreStacks in "
                             f"{config.CONFIG_REL} (stacks: {', '.join(config._schema()['properties']['gitignoreStacks']['items']['enum'])})")
        lines = [x for x in text.rstrip("\n").split("\n") if not VERSION_MARKER_LINE.match(x)]
        out += [f"# {stack}"] + lines
    out.append(GITIGNORE_END)
    return "\n".join(out) + "\n"


def dedup_block(block):
    """E169 (P3c): `block` without the pattern lines it already wrote above (common and a stack share `__pycache__/`).
    Lines the user keeps outside the block stay in it on purpose (a test pins it). Comments, blanks and `!` lines
    stay: a negation depends on order."""
    seen, out = set(), []
    for line in block.splitlines(keepends=True):
        key = line.strip()
        if key and not key.startswith(("#", "!")):
            if key in seen:
                continue
            seen.add(key)
        out.append(line)
    return "".join(out)


def with_gitignore_block(current, block):
    """`current` (text) with the marked block: replaced in place when its markers are there, else appended. Only the
    lines between the markers change. A begin line without its end fails closed."""
    lines = current.splitlines(keepends=True)
    starts = [i for i, l in enumerate(lines) if l.strip().startswith(GITIGNORE_BEGIN_PREFIX)]
    if not starts:
        sep = "" if not current or current.endswith("\n") else "\n"
        return current + sep + dedup_block(block)
    ends = [i for i, l in enumerate(lines) if i > starts[0] and l.strip() == GITIGNORE_END]
    if not ends:
        raise ApplyError(f"apply: .gitignore has the line {GITIGNORE_BEGIN_PREFIX!r} but not its end line {GITIGNORE_END!r}; "
                         f"add the end line (or delete the block) and rerun: python3 {Path(__file__).resolve()} "
                         f"{{root}} --init")
    return "".join(lines[:starts[0]]) + dedup_block(block) + "".join(lines[ends[0] + 1:])


def plan_gitignore(plan, init=False):
    """The project's .gitignore ignores .claude/gw.local.json (private names and addresses, read by
    private-check.py): the line is appended when no line of .gitignore already names it. Only the file is read, not
    git's global excludes, so --check says the same on every machine."""
    path = plan.root / ".gitignore"
    current = path.read_bytes() if path.is_file() else b""
    start, notes = current, []
    # E95 (D127): --update (no --init) refreshes a block already there; it never adds one, that is --init's choice
    has_block = any(line.strip().startswith(GITIGNORE_BEGIN_PREFIX.encode()) for line in current.splitlines())
    managed = init or has_block
    stacks = detect_stacks(plan.root, plan.cfg) if managed else []
    if managed and config.gitignore_common(plan.cfg):  # E28 (C4): .env, settings.local.json, even with no stack
        stacks = [GITIGNORE_COMMON] + stacks
    if stacks or has_block:  # E95 (D83 n.º 5): with no stack left the block goes
        try:
            try:
                existing = current.decode("utf-8")
            except UnicodeDecodeError:
                if not init:  # --update warns and goes on; --init stays strict
                    plan.warnings.append(f"{path} is not UTF-8, so the .gitignore block is not refreshed; convert it "
                                         f"(e.g. iconv -f cp1252 -t utf-8 {path}) and rerun: python3 "
                                         f"{Path(__file__).resolve()} {plan.root} --init")
                    return
                raise ApplyError(f"apply: {path} is not UTF-8, so the .gitignore block is not written (it would "
                                 f"change the bytes of your patterns); convert it (e.g. iconv -f cp1252 -t utf-8 "
                                 f"{path}) and rerun: python3 {Path(__file__).resolve()} {plan.root} --init")
            text = with_gitignore_block(existing, gitignore_block(stacks) if stacks else "")
        except ApplyError as exc:
            message = str(exc).replace("{root}", str(plan.root))
            if not init:  # --update warns and goes on without the block
                plan.warnings.append(message.removeprefix("apply: "))
                return
            raise ApplyError(message)
        if text.encode() != current:
            current = text.encode()
            notes.append(f".gitignore block for {', '.join(stacks)}" if stacks else ".gitignore block removed (no stack)")
    lines = {line.strip() for line in current.decode("utf-8", "replace").splitlines()}
    if not lines & LOCAL_IGNORE_LINES:
        sep = b"" if not current or current.endswith(b"\n") else b"\n"
        current += sep + f"# galivelop-workflow: private, never committed\n{LOCAL_IGNORE}\n".encode()
        notes.insert(0, f"ignore {LOCAL_IGNORE}, the local list of private names")
    if current != start:
        plan.actions.append(("update" if start else "create", Path(".gitignore"), current, False, "; ".join(notes)))


def gitattributes_line(ledger):
    """The `.gitattributes` line (B32) that merges the ledger by keeping both sides' lines: a path with a space, quote or
    backslash goes in git's C-style quotes."""
    rel = ledger.strip("/")
    if any(c in rel for c in ' \t"\\'):
        rel = '"' + rel.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t") + '"'
    return f"{rel} merge=union"


def plan_gitattributes(plan, cfg):
    """B32: the project's .gitattributes merges the token ledger (`metrics.ledger`) with `merge=union`, so two branches
    that append spend do not conflict; a ledger outside the project (absolute or `../`) gets no line, only a warning.
    The line is appended (the file created if missing) unless a line already gives
    that path `merge=union`; the user's other lines are kept, a missing final newline is added first."""
    ledger = posixpath.normpath(config.metrics(cfg)["ledger"])
    if ledger.startswith("/") or ledger == ".." or ledger.startswith("../"):
        plan.warnings.append(f"metrics.ledger '{ledger}' is outside the project, so .gitattributes gets no merge=union "
                             f"line for it; to merge it by union, set a repo-relative path: python3 "
                             f"{HERE / 'config.py'} --root {plan.root} get metrics")
        return
    line = gitattributes_line(ledger)
    pattern = line.rsplit(" ", 1)[0]
    path = plan.root / ".gitattributes"
    current = path.read_bytes() if path.is_file() else b""
    for given in current.decode("utf-8", "replace").splitlines():
        parts = given.split()
        if parts and parts[0].lstrip("/") == pattern.lstrip("/") and "merge=union" in parts[1:]:
            return
    sep = b"" if not current or current.endswith(b"\n") else b"\n"
    data = current + sep + f"# galivelop-workflow: the token ledger only grows, branches merge by keeping both\n{line}\n".encode()
    plan.actions.append(("update" if current else "create", Path(".gitattributes"), data, False,
                         f"merge the token ledger by keeping both sides: {line}"))


def inline_list(items):
    return ", ".join(f"`{i}`" for i in items) if items else "—"


def conditional_blocks(text, cfg, name):
    """Resolve `<!-- if key -->` ... `<!-- /if -->` (marker lines of their own, boolean config key, no nesting): a true
    key drops only the marker lines, a false or absent one the whole block. `<!-- if !key -->` is the reverse: kept
    only when the key is explicitly false (E49: the "no signatures" rule of CLAUDE.md with `agentSignatures: false`)."""
    out, key, keep, dropped = [], None, True, False
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        m = BLOCK_MARK.match(line)
        if not m:
            if keep:
                # the line after a removed block: not a second blank line in a row
                if not (dropped and not line.strip() and out and not out[-1].strip()):
                    out.append(line)
                dropped = False
            continue
        where = f"template {name}, line {n}"
        fix = f"fix the template in {WORKFLOW / 'templates'}"
        if m.group(1):
            if key is None:
                raise ApplyError(f"apply: {where}: <!-- /if --> without an open <!-- if KEY -->; {fix}")
            dropped, key, keep = not keep, None, True
        else:
            if not m.group(3):  # E95 (D87 n.º 6): `<!-- if -->` and `<!-- if ! -->` alike
                raise ApplyError(f"apply: {where}: <!-- if{' ' + m.group(2) if m.group(2) else ''} --> needs a config "
                                 f"key (<!-- if KEY --> or <!-- if !KEY -->); {fix}")
            if key is not None:
                raise ApplyError(f"apply: {where}: <!-- if {m.group(2)}{m.group(3)} --> inside <!-- if {key} -->, "
                                 f"blocks do not nest; {fix}")
            key = m.group(2) + m.group(3)  # `! key` (with a space) is `!key`
            keep = cfg.get(key[1:]) is False if key.startswith("!") else cfg.get(key) is True
    if key is not None:
        raise ApplyError(f"apply: template {name}: <!-- if {key} --> is never closed with <!-- /if -->; "
                         f"{'fix the template in ' + str(WORKFLOW / 'templates')}")
    return "".join(out)


def docs_language(cfg):
    """A12: the primary language of the project's docs (`languages.docs.primary`), the one the templates, the log and
    the generated texts follow (Q-16)."""
    return config.languages(cfg)["docs"]["primary"]


def ci_ledger_path(ledger):
    """D162: `metrics.ledger` as the literal path `paths-ignore` matches. A leading `./` and doubled or trailing slashes
    are normalized away; a glob character (`*`, `?`, `[`), a `+`, a leading `!` or a `\\` would make the filter match
    something else (GitHub treats them apart), so it fails closed. A path outside the repo (absolute or `../`) is left as is: no push touches it, the filter just never
    matches and CI runs (as documented in config.md)."""
    if any(c in ledger for c in "*?[+\\") or ledger.startswith("!"):
        raise ApplyError(f"apply: metrics.ledger '{ledger}' has a glob character (*, ?, [, +, \\ or a leading !), so the CI paths-ignore "
                         f"would not match that file; use a literal path: edit metrics.ledger in {config.CONFIG_REL} "
                         f"(current value: python3 scripts/config.py get metrics.ledger)")
    if ledger.startswith("/"):
        return ledger
    return posixpath.normpath(ledger)


def render(text, cfg, root, version, name):
    """Replace {{key}}: config keys (lists as an inline code list), {{version}} (the workflow's), {{project}},
    {{branchCheck}} (`full`, else `related`), {{ciPushIgnore}} (protectedBranch, or '**' with `ciOnPush: false`), {{ciLedgerPath}} (`metrics.ledger`, quoted).
    First the `<!-- if key -->` blocks (conditional_blocks)."""
    text = conditional_blocks(text, cfg, name)
    def value(m):
        key = m.group(1)
        if key in TEXT_KEYS:
            return str(cfg[key])
        if key in LIST_KEYS:
            return inline_list(cfg.get(key) or [])
        if key == "ciPushIgnore":  # D54: the branches a push does not run CI on; '**' is every branch
            return str(cfg["protectedBranch"]) if cfg.get("ciOnPush", True) else "'**'"
        if key == "ciLedgerPath":  # D162: a push that only changes the metrics ledger does not run CI
            return json.dumps(ci_ledger_path(config.metrics(cfg)["ledger"]))
        if key == "branchCheck":  # E138: what the pre-push runs on a branch; config.py push_scope reads anything but "full" as related
            return config.push_scope(cfg, [])[0]  # E147: the pre-push's own answer (full too when relatedTests has no command)
        if key == "version":
            return version
        if key == "project":
            return root.name
        raise ApplyError(f"apply: template {name} has an unknown placeholder {{{{{key}}}}}; fix the template in "
                         f"{WORKFLOW / 'templates'}")
    return PLACEHOLDER.sub(value, text)


def migrated_config(plan, cfg):
    """D130: `cfg` with the text, list and boolean keys of the gw.json the plan already migrates (the `merge` of
    .claude/gw.json; E95: not only `check` and `install`), so the templates (AGENTS.md.gw-new) show the config the
    project will have, not the old one. Without such a merge, or when its content is not a JSON object, `cfg` as is."""
    for action in reversed(plan.actions):
        if action[0] == "merge" and Path(action[1]) == config.CONFIG_REL:
            try:
                merged = json.loads(action[2].decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return cfg
            if not isinstance(merged, dict):
                return cfg
            return dict(cfg, **{k: v for k, v in merged.items() if isinstance(v, (str, list, bool))})
    return cfg


def plan_templates(plan, cfg, self_apply, wanted_skills):
    cfg = migrated_config(plan, cfg)
    lang_dir = WORKFLOW / "templates" / docs_language(cfg)
    if not lang_dir.is_dir():  # A12 (Q-15): a language without templates uses the English ones
        lang_dir = WORKFLOW / "templates" / "en"
        plan.english_fallback(docs_language(cfg))

    def rendered(src):
        return render(src.read_text(encoding="utf-8"), cfg, plan.root, plan.version,
                      str(src.relative_to(WORKFLOW))).encode("utf-8")

    if not self_apply:
        for name, kind in ROOT_TEMPLATES:
            plan.template(Path(name), rendered(lang_dir / name), kind)
        plan.template(Path(cfg["log"]), rendered(lang_dir / "log.md"), "seeded")
        ci_template = WORKFLOW / "templates" / "github" / "check.yml"
        if cfg["ciKeepSteps"]:
            plan.ci_lines = CiLines(ci_template.read_text(encoding="utf-8"),
                                    (WORKFLOW / CI_LEGACY).read_text(encoding="utf-8"))
        plan_workflow(plan, rendered(ci_template))
    for name, skill in NOTES:
        if skill is None or skill in wanted_skills:
            plan.template(Path(".claude/gw") / name, rendered(lang_dir / name), "seeded")


def line_matcher(raw):
    """A stripped template line as a regex: each {{placeholder}} matches any text, so a value rendered from an older
    config (protectedBranch...) is still the template's line."""
    parts, pos = [], 0
    for m in PLACEHOLDER.finditer(raw):
        parts += [re.escape(raw[pos:m.start()]), ".*"]
        pos = m.end()
    return re.compile("".join(parts) + re.escape(raw[pos:]))


class CiLines:
    """The lines of the CI template, current and earlier (CI_LEGACY), to tell the project's own lines in its
    check.yml (D45). Line sets: a project line equal to a known template line, or a template line it deleted, is not
    seen (docs/es/apply.md, «CI existente»)."""

    def __init__(self, template, legacy):
        self.template = [line_matcher(line) for line in self.lines(template.splitlines())]
        rows = legacy.splitlines()
        data = rows[rows.index(LEGACY_DATA) + 1:] if LEGACY_DATA in rows else []
        self.known = self.template + [line_matcher(line) for line in self.lines(data)
                                      if not line.startswith(LEGACY_GROUP)]

    @staticmethod
    def lines(rows):
        return [line.strip() for line in rows if line.strip() and not HEADER.search(line)]

    def own(self, current):
        """Stripped lines of the project's copy that no template line has: its own steps and values."""
        own = []
        for line in self.lines(current.decode("utf-8", "replace").splitlines()):
            if line not in own and not any(m.fullmatch(line) for m in self.known):
                own.append(line)
        return own

    def complete(self, current):
        """True when every line of the current template is in the project's copy (it only adds lines)."""
        mine = self.lines(current.decode("utf-8", "replace").splitlines())
        return all(any(m.fullmatch(line) for line in mine) for m in self.template)


def plan_workflow(plan, data):
    """The CI file: .github/workflows/check.yml, migrating the workflow's own comprobar.yml (A8) to it. With
    `ciKeepSteps` (default) a copy with the project's own lines is never replaced, only proposed (D45)."""
    old = plan.root / OLD_WORKFLOW
    if not old.is_file() and not old.is_symlink():
        plan.template(NEW_WORKFLOW, data, "owned")
        return
    if os.path.lexists(plan.root / NEW_WORKFLOW):
        plan.template(NEW_WORKFLOW, data, "owned")
        plan.warnings.append(f"{OLD_WORKFLOW} and {NEW_WORKFLOW} both exist; nothing is moved or deleted: keep the "
                             f"one you want and remove the other ({NEW_WORKFLOW} is the workflow's CI), or two CI "
                             f"runs start on every push")
        return
    if old.is_symlink() or header_version(old.read_bytes()) is None:
        plan.propose(NEW_WORKFLOW, data, False,
                     f"{OLD_WORKFLOW} is not workflow-owned (no galivelop-workflow header), so it is left as it is")
        plan.warnings.append(f"{OLD_WORKFLOW} looks like the project's own CI and stays; the workflow's CI is "
                             f"proposed as {NEW_WORKFLOW}{PROPOSAL}: merge it by hand, or if {OLD_WORKFLOW} is an "
                             f"old copy of the workflow's, delete it and copy the proposal over {NEW_WORKFLOW}")
        return
    plan_move(plan, OLD_WORKFLOW, NEW_WORKFLOW, "the workflow's CI file has an English name")
    plan.file(None, NEW_WORKFLOW, data=data, existing=OLD_WORKFLOW)


def personal_notes_dir():
    """The folder of the person's own notes: env GW_PERSONAL_NOTES (made absolute), else ~/.claude/gw/notas."""
    custom = config.legacy_env(NOTES_ENV, OLD_NOTES_ENV, "apply")
    if custom:
        return Path(os.path.abspath(os.path.expanduser(custom)))
    return Path(os.path.expanduser("~")) / ".claude" / "gw" / "notas"


def is_workflow_repo(root):
    """True when root is this workflow's repo (same folder as this script's repo, or a plugin.json with its name).
    Fails closed: when the workflow's own plugin.json cannot be read it cannot be told apart, so it counts as the
    workflow repo (nothing personal goes in)."""
    if root.resolve() == WORKFLOW.resolve():
        return True
    try:
        mine = json.loads((WORKFLOW / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"]
    except (OSError, ValueError, KeyError, TypeError):
        return True
    try:
        theirs = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        return False
    return theirs == mine


def workflow_gw_names(plan):
    """Lower-cased names the workflow may write directly in .claude/gw/, installed now or not: every note (optional
    ones too), its proposal, the config files, the folders, and whatever the plan already writes there."""
    names = {name for name, _skill in NOTES} | {"scripts", "schema", "gw.json", "gw.schema.json"}
    names |= {name + suffix for name in names for suffix in (PROPOSAL, OLD_PROPOSAL)}
    for action in plan.actions:
        parts = Path(action[1]).parts
        if parts[:2] == (".claude", "gw") and len(parts) > 2:
            names.add(parts[2])
    return {name.lower() for name in names}


def plan_personal_notes(plan, check=False):
    """Carry the person's own notes into the project's .claude/gw/: create the missing ones (with check: only say
    so, it is not drift), report (never touch) the ones that differ. Nothing happens when the folder is absent."""
    folder = personal_notes_dir()
    try:
        sources = sorted(p for p in folder.iterdir()
                         if not p.is_symlink() and p.is_file() and NOTE_NAME.fullmatch(p.name))
    except FileNotFoundError:
        return  # absent folder: nothing to carry, nothing to say
    except NotADirectoryError:
        plan.warnings.append(f"personal notes path {folder} is not a folder; point {NOTES_ENV} to a folder or remove "
                             f"the file")
        return
    except OSError as exc:
        plan.warnings.append(f"personal notes folder {folder} cannot be read ({exc.strerror}); fix its permissions "
                             f"and rerun: chmod u+rx {folder}")
        return
    reserved = workflow_gw_names(plan)
    for src in sources:
        rel = Path(".claude/gw") / src.name
        dest = plan.root / rel
        if src.name.lower().endswith((PROPOSAL, OLD_PROPOSAL)):
            plan.warnings.append(f"personal note {src.name} ends in {PROPOSAL} (or the old {OLD_PROPOSAL}), which "
                                 f"doctor.py treats as a pending "
                                 f"proposal; rename it in {folder} to carry it")
            continue
        if src.name.lower() in reserved:
            plan.warnings.append(f"personal note {src.name} has the name of a workflow file ({rel}); rename it in "
                                 f"{folder} to carry it")
            continue
        try:
            data = src.read_bytes()
        except OSError as exc:
            plan.warnings.append(f"personal note {src} cannot be read ({exc.strerror}); fix its permissions and "
                                 f"rerun: chmod u+r {src}")
            continue
        try:
            if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                plan.warnings.append(f"personal note {src.name}: {rel} is not a regular file; left as is")
            elif not dest.exists():
                if check:
                    plan.personal.append(f"would create personal note {src.name} as {rel}; run python3 "
                                         f"{Path(__file__).resolve()} {plan.root} without --check to create it")
                else:
                    plan.actions.append(("create", rel, data, False, "personal note"))
            elif dest.read_bytes() != data:
                plan.personal.append(f"personal note {src.name} differs from the project's {rel}, which is kept (it "
                                     f"may be adapted on purpose); see it: diff {src} {dest}")
        except OSError as exc:
            plan.warnings.append(f"personal note {src.name}: {dest} cannot be read ({exc.strerror}); fix its "
                                 f"permissions and rerun: chmod u+r {dest}")


def is_tracked(root, rel):
    code, out = git(root, "ls-files", "--", str(rel))
    return code == 0 and bool(out)


def plan_move(plan, old, new, why):
    """Plan moving old -> new (repo-relative; git mv when tracked). Fails closed when new exists."""
    old, new = Path(old), Path(new)
    if os.path.lexists(plan.root / new) or str(new) in plan.moved_to:
        raise ApplyError(f"apply: cannot move {old} to {new}: {new} already exists; merge them by hand and remove "
                         f"the old one (git mv/git rm), or keep the old paths: python3 {Path(__file__).resolve()} "
                         f"{plan.root} --keep-paths")
    plan.actions.append(("move", new, old, False, f"from {old}; {why}"))
    plan.moved_to.add(str(new))
    plan.renames.append(f"{old} -> {new}")


def rewrite_under(value, old, new):
    """`value` (JSON) with every string equal to `old` or under `old/` moved under `new`. Returns (value, changed)."""
    if isinstance(value, str):
        if value == old or value.startswith(old + "/"):
            return new + value[len(old):], True
        return value, False
    changed = False
    if isinstance(value, list):
        out = []
        for item in value:
            item, c = rewrite_under(item, old, new)
            out.append(item)
            changed = changed or c
        return out, changed
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            item, c = rewrite_under(item, old, new)
            out[key] = item
            changed = changed or c
        return out, changed
    return value, False


def plan_paths(plan, cfg, keep):
    """The project paths still at their old Spanish names (a key absent and filled from the old path by config.py,
    or written explicitly as the old path) move to the English ones; with keep, the old paths are written
    explicitly instead, plus `keepLegacyPaths: true`, which later runs respect. Either way the config stops relying
    on the silent fallback. Changes cfg to match."""
    cfg_path = plan.root / config.CONFIG_REL
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    keep = keep or raw.get("keepLegacyPaths") is True  # set by hand it means the same as --keep-paths
    schema = json.loads((WORKFLOW / "schema" / "gw.schema.json").read_text(encoding="utf-8"))
    exists = config.path_exists_fn(plan.root)
    note = "gw.json is rewritten with 2-space indent"
    found = {}  # key -> (old, new, explicit)
    repaired = []  # explicit old paths whose folder or file was already moved (by hand, or by an interrupted run)
    manual_dirs = []  # (old, new) folders already moved by hand or by an interrupted run
    for dkey in PATH_DIR_KEYS:
        dold, dnew = config.LEGACY_PATHS[dkey], schema["properties"][dkey]["default"]
        if not keep and not exists(dold) and exists(dnew):
            manual_dirs.append((dold, dnew))
    manual_files = []  # (key, where the file is now, new path): its folder moved, the file kept its old name
    for key, old in config.LEGACY_PATHS.items():
        new = schema["properties"][key]["default"]
        if key not in raw:
            if (cfg.get("_legacy") or {}).get(key) == old:
                found[key] = (old, new, False)
        elif raw[key] == old:
            now = old
            for dold, dnew in manual_dirs:
                if old.startswith(dold + "/"):
                    now = dnew + old[len(dold):]
            if not exists(new) and exists(old):
                found[key] = (old, new, True)
            elif exists(new) and not exists(old):
                repaired.append(key)
            elif now != old and now != new and exists(now) and not exists(new):
                manual_files.append((key, now, new))
    if keep:
        if not found:
            return
        written = {key: old for key, (old, _new, explicit) in found.items() if not explicit}
        for key, old in config.LEGACY_PATHS.items():  # keys that live inside a kept folder
            if key not in raw and key not in written and any(
                    old.startswith(d[0] + "/") for k, d in found.items() if k in PATH_DIR_KEYS):
                written[key] = old
        if not written and raw.get("keepLegacyPaths") is True:
            return  # nothing implicit left to write
        raw.update(written)
        raw["keepLegacyPaths"] = True
        plan.actions.append(("merge", config.CONFIG_REL, dump(raw), False,
                             f"--keep-paths: {', '.join(f'{k}={v}' for k, v in written.items())} and "
                             f"keepLegacyPaths written, so the old paths stop depending on the fallback; {note}"))
        return
    changed = bool(repaired or manual_files)
    for key in repaired:
        raw.pop(key)
        cfg[key] = schema["properties"][key]["default"]
    for key, now, new in manual_files:
        plan_move(plan, now, new, f"{key}: its folder was already moved; the file gets the English name")
        raw.pop(key)
        cfg[key] = new
    moved_dirs = list(manual_dirs)
    for key in sorted(found, key=lambda k: (k not in PATH_DIR_KEYS, k)):
        old, new, explicit = found[key]
        source = old
        for dold, dnew in moved_dirs:
            if old.startswith(dold + "/"):
                source = dnew + old[len(dold):]
        if source != new:
            plan_move(plan, source, new, f"{key}: old name, moved to the English one")
        if key in PATH_DIR_KEYS:
            moved_dirs.append((old, new))
        cfg[key] = new
        if explicit:
            raw.pop(key)  # the default is the new path
            changed = True
    for dold, dnew in moved_dirs:  # other values that point inside a moved folder follow it
        raw, moved = rewrite_under(raw, dold, dnew)
        if moved:
            changed = True
            for key in list(cfg):
                if key != "_root" and key in raw:
                    cfg[key] = raw[key]
    cfg.pop("_legacy", None)
    if changed:
        plan.actions.append(("merge", config.CONFIG_REL, dump(raw), False,
                             f"keys with the old paths dropped (the defaults are the new paths) or moved with their "
                             f"folder; {note}"))


def plan_schema(plan):
    """gw.json with an older `schemaVersion` (absent = 0) is written migrated to config.SCHEMA_VERSION. A `merge` of
    gw.json already planned (plan_paths) gets the migration on top, so the file has one write. A newer or invalid
    schemaVersion never gets here: config.load() fails closed first."""
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    found = config.schema_version(raw)
    if found >= config.SCHEMA_VERSION:
        return
    old = raw.get("version")
    if isinstance(old, str) and version_key(old) > version_key(plan.version):
        return  # a project newer than this workflow is raised, never lowered (like `newer` for the owned files)
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = dict(raw), []
    if mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    migrated, done = config.migrate(base)
    details.append(f"schemaVersion {found} → {config.SCHEMA_VERSION}: {'; '.join(done)}")
    plan.actions.append(("merge", config.CONFIG_REL, dump(migrated), False, "; ".join(details)))


def stale_pattern(old):
    """D83: a staleRefs regex for an old name: it, escaped, not inside a longer name or path."""
    return r"(?<![\w.-])" + re.escape(old) + r"(?![\w-])"


def plan_stale_refs(plan):
    """D83 (extends D46): the names the migration renames (plan.renames: moved paths, old scripts and skills, hook
    commands) are added to the project's `staleRefs`, so md-links.py keeps flagging them. Only with --update and never
    in the workflow repo. Both forms of the key (a list, or {"patterns": [...], "skip": [...]}) keep their form and
    their entries; an entry already there (the same regex, or the escaped name) is not repeated. Joins a `merge` of
    gw.json already planned (one write), whose detail lists the added names.""" 
    if not plan.update or plan.root.resolve() == WORKFLOW.resolve() or not plan.renames:
        return
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = dict(raw), []
    if mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
    value = base.get("staleRefs")
    if value is None:
        value = []
    if not isinstance(value, (dict, list)) or (isinstance(value, dict)
                                              and not isinstance(value.get("patterns") or [], list)):
        return  # a malformed key is left to config.py's own error
    patterns = config.stale_refs({"staleRefs": value})[0]  # E95 (D83 n.º 9): one reader of both forms
    known = {p for p in patterns if isinstance(p, str)}
    added = []
    for rename in plan.renames:
        old = rename.partition(" -> ")[0].strip()
        pattern = stale_pattern(old)
        if not old or pattern in known or re.escape(old) in known or old in known:
            continue
        known.add(pattern)
        patterns = patterns + [pattern]
        added.append(old)
    if not added:
        return
    # The history that apply.py's own old-name rewriting leaves alone (records, proposals, legacyNamesSkip, roadmaps)
    # may quote the old names: md-links.py skips only the log and .claude/, so the form becomes {patterns, skip}.
    skip = list(value.get("skip") or []) if isinstance(value, dict) else []
    cfg = plan.cfg
    history = [f"{cfg[k].rstrip('/')}/" for k in ("recordsDir", "proposalsDir") if cfg.get(k)]
    history += [str(g) for g in cfg.get("legacyNamesSkip", ["CHANGELOG*"])]
    history += [re.sub(r"^\./", "", str(e["path"]).replace("\\", "/")) for e in config.roadmap_files(cfg)
                if isinstance(e, dict) and e.get("path")]
    skip += [g for g in dict.fromkeys(history) if g not in skip]
    base["staleRefs"] = {**(value if isinstance(value, dict) else {}), "patterns": patterns, "skip": skip}
    if mine:
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    details.append(f"staleRefs gets the renamed names ({', '.join(added)}), D83")
    plan.actions.append(("merge", config.CONFIG_REL, dump(base), False, "; ".join(details)))


def plan_pending_file(plan):
    """D129: with --update, a project whose log already points to the pending file (the template's `pendingFile`
    pointer line) but whose gw.json has no `pendingFile` gets the template's value written (`handoff.py move-pending`
    aborts with "pendingFile is not set" otherwise). A key already present (any value, even "") is the project's choice
    and is never touched; a log without the pointer needs no migration. When gw.json cannot be read or written the key
    and the command that sets it are warned instead. Joins a `merge` of gw.json already planned (one write); never in
    the workflow repo."""
    if not plan.update or plan.root.resolve() == WORKFLOW.resolve():
        return
    logrel = str(plan.cfg.get("log") or "")
    for a in plan.actions:  # plan_paths already switched cfg to the new path: read the file where it still is
        if a[0] == "move":
            new, old = str(a[1]), str(a[2])
            if logrel == new or logrel.startswith(new + "/"):
                logrel = old + logrel[len(new):]
                break
    log = plan.root / logrel
    try:
        points = log.is_file() and any(POINTER_START.match(l) and "pendingFile" in l
                                       for l in log.read_text(encoding="utf-8").splitlines())
    except (OSError, ValueError):
        return
    if not points:
        return
    path = plan.root / config.CONFIG_REL
    default = json.loads((WORKFLOW / "templates" / "gw.json").read_text(encoding="utf-8"))["pendingFile"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = None
    if isinstance(raw, dict) and "pendingFile" in raw:
        return
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = raw, []
    if isinstance(raw, dict) and mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
        if "pendingFile" in base:
            return
    if not isinstance(base, dict) or not os.access(path, os.W_OK):
        plan.warnings.append(
            f"the log points to the pending file but {config.CONFIG_REL} cannot be read or written, so `pendingFile` "
            f"is not set; add it by hand (\"pendingFile\": \"{default}\") and validate: "
            f"python3 {HERE / 'config.py'} --root {plan.root} validate; then python3 {HERE / 'handoff.py'} "
            f"move-pending")
        return
    if mine:
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    base["pendingFile"] = default
    details.append(f"pendingFile set to {default} (D129: the log points to it)")
    plan.actions.append(("merge", config.CONFIG_REL, dump(base), False, "; ".join(details)))


def plan_version(plan):
    """B34: the project's gw.json top-level `version` is set to the workflow's (the only writer of that file, so
    `version.py <X.Y.Z>` here leaves it to this). Joins a `merge` of gw.json already planned (one write); every other
    key stays."""
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    old = raw.get("version")
    if isinstance(old, str) and version_key(old) > version_key(plan.version):
        return  # a project newer than this workflow is raised, never lowered (like `newer` for the owned files)
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = dict(raw), []
    if mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
    if base.get("version") == plan.version:
        return
    if mine:
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    base["version"] = plan.version
    details.append(f"version {old} -> {plan.version}")
    plan.actions.append(("merge", config.CONFIG_REL, dump(base), False, "; ".join(details)))


def plan_ci_validate(plan):
    """E54: an installed project's `check` list gets `ci-local.py --validate` (E51) when no entry runs it yet. Only with
    --update, never in the workflow repo (its tests/check.sh runs it), never with `ciYamlCheck` false, never twice (any
    string entry containing `ci-local.py --validate` counts). The entry goes before `tests-after-main.py` (as in
    templates/gw.json), else last; the other entries keep their order. A `check` that is not a list is left alone
    (config.py rejects it before this). Joins a `merge` of gw.json already planned (one write); the merge line (with
    its detail) is what --check, --dry-run and --dry-run --summary show and count."""
    if not plan.update or plan.root.resolve() == WORKFLOW.resolve():
        return
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict) or raw.get("ciYamlCheck", True) is False or not isinstance(raw.get("check"), list):
        return
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = dict(raw), []
    if mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
    entries = base.get("check")
    if not isinstance(entries, list) or base.get("ciYamlCheck", True) is False:
        return
    if any(isinstance(e, str) and CI_VALIDATE in e for e in entries):
        return
    at = next((i for i, e in enumerate(entries) if isinstance(e, str) and "tests-after-main.py" in e), len(entries))
    if mine:
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    base["check"] = entries[:at] + [CI_VALIDATE_CMD] + entries[at:]
    details.append(f"WARNING check lacks `{CI_VALIDATE}` (E51, workflow YAML validation): added "
                   f"(set ciYamlCheck false to opt out)")
    plan.actions.append(("merge", config.CONFIG_REL, dump(base), False, "; ".join(details)))


OLD_EMPTY_DEFAULTS = (("wholeReadPaths", []), ("readPointers", {}))


def plan_empty_defaults(plan):
    """With --update, a gw.json written by an earlier --init holds `wholeReadPaths: []` and `readPointers: {}`, which
    hide the schema defaults that now carry values. Those keys are dropped while they hold exactly the old empty
    value; a customised value is never touched. Joins a `merge` of gw.json already planned (one write)."""
    if not plan.update:
        return
    path = plan.root / config.CONFIG_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    mine = [i for i, a in enumerate(plan.actions) if a[0] == "merge" and Path(a[1]) == config.CONFIG_REL]
    base, details = raw, []
    if mine:
        base = json.loads(plan.actions[mine[-1]][2].decode("utf-8"))
        details = [plan.actions[i][4] for i in mine]
    dropped = [k for k, old in OLD_EMPTY_DEFAULTS if k in base and base[k] == old and type(base[k]) is type(old)]
    if not dropped:
        return
    if mine:
        plan.actions = [a for i, a in enumerate(plan.actions) if i not in mine]
    base = {k: v for k, v in base.items() if k not in dropped}
    details.append("dropped the old empty " + ", ".join(dropped) + " (the schema defaults apply)")
    plan.actions.append(("merge", config.CONFIG_REL, dump(base), False, "; ".join(details)))


def plan_media_folder(plan, keep):
    """A8 (0.x): docs/difusion, the old default folder of gw-media-content, moves to docs/media when the project's note
    does not name a folder (a folder the note names is never touched). keep (--keep-paths, or keepLegacyPaths in the
    config) moves nothing. Fails closed when docs/media exists."""
    if old_media_folder(plan.root) is None:
        return
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if keep or (isinstance(raw, dict) and raw.get("keepLegacyPaths") is True):
        plan.notes.append(f"{OLD_MEDIA_FOLDER} is kept (--keep-paths); write `Folder: {OLD_MEDIA_FOLDER}` in "
                          f".claude/gw/gw-media-content.md so doctor.py stops warning about it")
        return
    plan_move(plan, OLD_MEDIA_FOLDER, MEDIA_FOLDER, "gw-media-content: old default folder, moved to the English one")


def plan_notes(plan):
    """.claude/gw/<old skill>.md -> .claude/gw/gw-<name>.md; when both exist the new one is kept and the old reported."""
    gw = Path(".claude/gw")
    for old, new in OLD_SKILLS.items():
        src, dest = gw / f"{old}.md", gw / f"{new}.md"
        if not (plan.root / src).is_file() or (plan.root / src).is_symlink():
            continue
        if os.path.lexists(plan.root / dest):
            plan.warnings.append(f"{src} and {dest} both exist; {dest} is kept untouched and nothing is overwritten: "
                                 f"bring what you need from the old note by hand, then remove it: "
                                 f"git rm {src} (or rm {src} when untracked)")
        else:
            plan_move(plan, src, dest, "skill note renamed with the gw- prefix")


def clean_in_git(root, rel):
    """True when git tracks something under rel and nothing there is modified or untracked."""
    if not is_tracked(root, rel):
        return False
    code, out = git(root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", str(rel))
    return code == 0 and not out


def keep_message(root, rel):
    remove = f"git rm -r {rel}" if is_tracked(root, rel) else f"rm -r {rel}"
    return (f"{rel} is the old name of a workflow copy, but it is not in git or has uncommitted changes or untracked "
            f"or ignored files, so it is kept; commit or discard them and rerun, or delete it yourself: {remove}")


def plan_old_skills(plan, wanted_skills, bases=(Path(".claude/skills"),)):
    """Remove the old skill folders (generated copies) of the skills that now have their gw- name, in every skills
    folder the workflow fills (E95, D7: also the agentsSkillsDir copy)."""
    for base, (old, new) in [(b, o) for b in bases for o in OLD_SKILLS.items()]:
        folder = plan.root / base / old
        if new not in wanted_skills or not folder.is_dir() or folder.is_symlink():
            continue
        rel = Path(base) / old
        if skill_version(folder / "SKILL.md") is None:
            plan.warnings.append(f"{rel} is not a workflow skill (no metadata.version in its SKILL.md), so it is kept "
                                 f"beside {new}; remove it if it is an old copy: git rm -r {rel}")
            continue
        if not clean_in_git(plan.root, rel):
            plan.warnings.append(keep_message(plan.root, rel))
            continue
        plan.actions.append(("remove", rel, None, False, f"replaced by {Path(base) / new}"))
        plan.renames.append(f"{rel} -> {Path(base) / new}")


def plan_old_skill_files(plan, wanted_skills):
    """Remove the old-named files of an installed workflow skill (generated copies) once the new ones are planned."""
    for skill, names in OLD_SKILL_FILES.items():
        folder = Path(".claude/skills") / skill
        if skill not in wanted_skills or skill_version(plan.root / folder / "SKILL.md") is None:
            continue
        for old, new in names.items():
            rel = folder / old
            if not os.path.lexists(plan.root / rel) or (plan.root / rel).is_symlink():
                continue
            plan.orphans = [o for o in plan.orphans if o != rel and rel not in o.parents]  # reported here, not as orphans
            if clean_in_git(plan.root, rel):
                plan.actions.append(("remove", rel, None, False, f"old name of {folder / new}"))
                plan.renames.append(f"{rel} -> {folder / new}")
            else:
                plan.warnings.append(keep_message(plan.root, rel))


def mentions_script(data, old):
    """True when `data` (bytes) may run the installed script `old`. Errs toward keeping the script: any mention of
    the name counts (`bash old`, `./old`, `"$here"/old`, `$(dirname "$0")/old`) unless a literal path segment precedes
    it (`tools/qa/old`), in which case only `.claude/gw/scripts/old` counts."""
    text = data.decode("utf-8", "replace").replace("\\", "/")
    for match in re.finditer(stale_pattern(old), text):
        before = text[:match.start()]
        if not before.endswith("/"):
            return True
        if before.endswith(".claude/gw/scripts/"):
            return True
        segment = re.search(r"(\$\{?)?[\w.-]+$", before[:-1])
        if segment is None or segment.group(1) or segment.group(0) in (".", ".."):
            return True  # a quote, brace, parenthesis or backtick before the slash, a variable, or ./
    return False


def plan_old_scripts(plan):
    """Remove the Spanish-named script copies once nothing in the project runs them (hooks, CI, config)."""
    folder = plan.root / ".claude" / "gw" / "scripts"
    old_copies = [(old, folder / old) for old in OLD_SCRIPTS
                  if (folder / old).is_file() and not (folder / old).is_symlink()]  # E28: a link is left as is
    if not old_copies:
        return
    planned = {str(a[1]): a[2] for a in plan.actions if a[2] is not None and isinstance(a[2], bytes)}
    texts = []
    for sub in (".githooks", ".github/workflows", ".claude/settings.json", ".claude/settings.local.json",
                ".claude/gw.json"):
        base = plan.root / sub
        for path in ([base] if base.is_file() else [p for p in sorted(base.rglob("*")) if p.is_file()]
                     if base.is_dir() else []):
            rel = str(path.relative_to(plan.root))
            texts.append((rel, planned[rel] if rel in planned else path.read_bytes()))
    for rel in planned:  # created files the project did not have
        if rel not in {t[0] for t in texts} and rel.startswith((".githooks/", ".github/workflows/")):
            texts.append((rel, planned[rel]))
    for old, path in old_copies:
        rel = path.relative_to(plan.root)
        if header_version(path.read_bytes()) is None:
            continue  # not generated by the workflow: left to the orphan report
        users = [name for name, data in texts if mentions_script(data, old)]
        if users:
            plan.orphans = [o for o in plan.orphans if o != rel]  # reported below, not as deletable
            plan.warnings.append(f"{rel} is the old name of {OLD_SCRIPTS[old]} and is still run by "
                                 f"{', '.join(users)}, so it is kept; update those files (rerun with --update, or merge "
                                 f"their .gw-new) and rerun apply.py to remove it")
        elif not clean_in_git(plan.root, rel):
            plan.orphans = [o for o in plan.orphans if o != rel]  # reported below, not as deletable
            plan.warnings.append(keep_message(plan.root, rel))
        else:
            plan.orphans = [o for o in plan.orphans if o != rel]
            plan.actions.append(("remove", rel, None, False, f"old name of {OLD_SCRIPTS[old]}"))
            plan.renames.append(f"{rel} -> {rel.parent / OLD_SCRIPTS[old]}")


def legacy_names(root, keep):
    """old name -> new name for the uses worth listing in a project's own files (D46): the A8 maps above plus
    config.LEGACY_PATHS (their new value is the schema default) and the media folder. With keep, the old paths are the
    project's choice. `estado`/`listo` (web.md keys) are not names of a path, so they are not listed."""
    pairs = dict(OLD_SCRIPTS)
    for old, new in OLD_SKILLS.items():
        pairs[f".claude/skills/{old}"] = f".claude/skills/{new}"
        pairs[f".claude/gw/{old}.md"] = f".claude/gw/{new}.md"
    pairs[OLD_WORKFLOW.name] = NEW_WORKFLOW.name
    if not keep:
        schema = json.loads((WORKFLOW / "schema" / "gw.schema.json").read_text(encoding="utf-8"))
        for key, old in config.LEGACY_PATHS.items():
            pairs[old] = schema["properties"][key]["default"]
        if old_media_folder(root) is not None or not (root / OLD_MEDIA_FOLDER).exists():
            pairs[OLD_MEDIA_FOLDER] = MEDIA_FOLDER
    return pairs


def after_plan(plan, rel):
    """Where the file `rel` is once the plan runs: None when it is removed, the target when it (or a folder above it)
    is moved."""
    for kind, target, old, _exec, _detail in plan.actions:
        if kind not in ("remove", "move"):
            continue  # for the others the third field is the file's data, not a path
        target, old = Path(str(target)).as_posix(), Path(str(old)).as_posix()
        if kind == "remove" and (rel == target or rel.startswith(f"{target}/")):
            return None
        if kind == "move" and (rel == old or rel.startswith(f"{old}/")):
            rel = target + rel[len(old):]
    return rel


def project_paths(plan):
    """Every path of the project (tracked and untracked, not ignored) plus the targets the plan creates (D100);
    None when git cannot list them (fail closed: every name then counts as existing)."""
    r = subprocess.run(["git", "-C", str(plan.root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                       capture_output=True)
    if r.returncode != 0:
        return None
    found = {p.decode("utf-8", "replace") for p in r.stdout.split(b"\0") if p}
    found.update(Path(str(a[1])).as_posix() for a in plan.actions if a[0] != "remove")
    return {"/" + p for p in found}  # with a leading slash, so a name matches only whole path components


def name_exists(paths, new, root=None):
    """True when `new` (a file, a folder or a bare script name) is one of `paths`, a folder above one, or ends one,
    or is already on disk (an ignored `.claude/gw/` is not in git's list). paths None: unknown, so it exists."""
    if paths is None:
        return True
    new = new.rstrip("/")
    if root is not None and (root / new).exists():
        return True
    return any(p.endswith(f"/{new}") or f"/{new}/" in p for p in paths)


def norm_dir(path):
    """A repo-relative folder as the plan and git name it: `./.agents/skills/` -> `.agents/skills`; "" stays ""."""
    path = str(path or "").replace("\\", "/").strip()
    return posixpath.normpath(path).strip("/") if path.strip("/") else ""


def plan_legacy_names(plan, cfg, wanted_skills, keep):
    """D46: warn, with file:line, about uses of the pre-A8 names in the project's own text files. Never fails the run.
    git grep finds them (so ignored files, .git and binaries are out); then skipped: what the plan removes, the files
    the workflow installs (`.claude/gw/scripts/`, its skills, hooks, files with its header except the merged
    AGENTS.md and CLAUDE.md), gw.json and settings.json (migrated above), the log, recordsDir, proposalsDir and
    what `legacyNamesSkip` matches. A file the plan moves is judged at its destination. An old name inside a longer
    word or path is not a use."""
    if not cfg.get("legacyNames", True):
        return
    pairs = legacy_names(plan.root, keep or cfg.get("keepLegacyPaths") is True)
    # the user's git config (colors, columns) must not change the output we parse
    cmd = ["git", "-c", "color.grep=never", "-c", "color.ui=never", "-c", "grep.column=false",
           "-c", "grep.lineNumber=false", "-c", "grep.fullName=false", "-C", str(plan.root),
           "grep", "-n", "-I", "-z", "--untracked", "-F"]
    for old in pairs:
        cmd += ["-e", old]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode > 1:
        plan.warnings.append(f"the old-name listing could not run (git grep exit {r.returncode}); check it by hand: "
                             f"git -C {plan.root} grep -n -I --untracked -F -e <old name>")
        return
    regex = re.compile(r"(?<![\w.-])(" + "|".join(re.escape(o) for o in sorted(pairs, key=len, reverse=True))
                       + r")(?![\w-])")
    skill_roots = [".claude/skills"] + ([norm_dir(config.agents_skills_dir(cfg))] if norm_dir(config.agents_skills_dir(cfg)) else [])
    own = (".claude/gw/scripts/", ".claude/gw/schema/", ".githooks/") + tuple(
        f"{d}/{n}/" for d in skill_roots for n in sorted(wanted_skills))
    merged = {name for name, mode in ROOT_TEMPLATES if mode == "merged"}
    skip = {str(config.CONFIG_REL), ".claude/settings.json"}
    skip_dirs = tuple(f"{cfg[k].rstrip('/')}/" for k in ("recordsDir", "proposalsDir") if cfg.get(k))
    skip_globs = list(cfg.get("legacyNamesSkip", ["CHANGELOG*"]))
    skip_roadmaps = {re.sub(r"^\./", "", str(e["path"]).replace("\\", "/")) for e in config.roadmap_files(cfg)
                     if isinstance(e, dict) and e.get("path")}  # closed tasks quote old names as history (D100)
    known, exists = None, {}
    limit = int(cfg.get("legacyNamesMax", 50))
    hits, total, owned, counts = [], 0, {}, {}
    fields = r.stdout.split(b"\0")  # git grep -n -z: path NUL line NUL text NL path NUL line NUL text NL...
    found, rel = [], fields[0].decode("utf-8", "replace") if fields else ""
    for i in range(1, len(fields) - 1, 2):
        text, _nl, nxt = fields[i + 1].decode("utf-8", "replace").partition("\n")
        found.append((rel, fields[i].decode(), text))
        rel = nxt
    for rel, number, text in found:
        shown = after_plan(plan, rel)
        if (shown is None or rel in skip or shown in skip or rel.startswith(own) or shown == cfg.get("log")
                or shown.startswith(skip_dirs) or rel.endswith((PROPOSAL, OLD_PROPOSAL))
                or shown in skip_roadmaps or rel in skip_roadmaps
                or any(fnmatch.fnmatch(shown, g) for g in skip_globs)):
            continue
        if rel not in owned:
            try:
                owned[rel] = header_version((plan.root / rel).read_bytes()) is not None and rel not in merged
            except OSError:
                owned[rel] = True
        if owned[rel]:
            continue
        for m in regex.finditer(text):
            if known is None and not exists:
                known = project_paths(plan)
            new = pairs[m.group(1)]
            if new not in exists:
                exists[new] = name_exists(known, new, plan.root)
            if not exists[new]:
                continue  # the new name is not in this project: renaming would break the text (D100)
            total += 1
            if len(hits) < limit:
                where = f"{rel}:{number}" + (f" (moved to {shown})" if shown != rel else "")
                hits.append(f"{where} uses the old name {m.group(1)}; replace it with {pairs[m.group(1)]} "
                            f"(find them all, files in legacyNamesSkip included, so the number may be higher: "
                            f"git grep -n -F '{m.group(1)}'; if it quotes another repo's text, "
                            f"add the file to legacyNamesSkip in {config.CONFIG_REL})")
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    plan.warnings.extend(hits)
    plan.legacy_lines = list(hits)
    if total > len(hits):
        more = (f"{total - len(hits)} more use(s) of old names not listed; raise legacyNamesMax in "
                f"{config.CONFIG_REL} or list them with git grep -n -F '<old name>'")
        plan.warnings.append(more)
        plan.legacy_lines.append(more)
    plan.legacy_counts = counts  # D161: --dry-run --summary prints these instead of the per-use lines


def build(root, version, update, extra_skills, cfg, personal=True, check=False, keep_paths=False, init=False):
    self_apply = root.resolve() == WORKFLOW.resolve()
    plan = Plan(root, version, update or self_apply)
    plan.cfg = cfg
    if not self_apply:  # this repo renames its own files in a later chunk of A8
        plan_paths(plan, cfg, keep_paths)
        plan_media_folder(plan, keep_paths)
        plan_notes(plan)
    plan_schema(plan)
    plan_version(plan)
    plan_ci_validate(plan)
    plan_pending_file(plan)
    plan_empty_defaults(plan)
    renamed = [e for e in extra_skills if e in OLD_SKILLS]
    for old in renamed:
        plan.warnings.append(f"--with {old} is the old name; use --with {OLD_SKILLS[old]}")
    extra_skills = [OLD_SKILLS.get(e, e) for e in extra_skills]
    scripts = [Path(p.name) for p in sorted((WORKFLOW / "scripts").iterdir())
               if p.is_file() and p.name not in WORKFLOW_ONLY_SCRIPTS and p.name not in IGNORED
               and not p.name.endswith(".pyc")]
    plan.tree(WORKFLOW / "scripts", Path(".claude/gw/scripts"), only=scripts)
    plan.tree(WORKFLOW / "schema", Path(".claude/gw/schema"), only=[Path("gw.schema.json")])

    available = sorted(p.name for p in (WORKFLOW / "skills").iterdir() if (p / "SKILL.md").is_file())
    unknown = sorted(set(extra_skills) - set(available))
    if unknown:
        raise ApplyError(f"apply: unknown skill(s) for --with: {', '.join(unknown)}; available: "
                         f"{', '.join(available)}")
    installed = root / ".claude" / "skills"
    agents_dir = config.agents_skills_dir(cfg)
    skill_dirs = [Path(".claude/skills")] + ([Path(agents_dir)] if agents_dir else [])
    old_name = {new: old for old, new in OLD_SKILLS.items()}
    wanted_skills = set()
    for name in available:
        was = old_name.get(name)  # installed under the name it had before the rename (workflow-owned copy)
        wanted = (self_apply or name in extra_skills or (installed / name / "SKILL.md").is_file()
                  or (was is not None and skill_version(installed / was / "SKILL.md") is not None)
                  or name not in OPTIONAL_SKILLS | WORKFLOW_ONLY_SKILLS)
        if not wanted:
            continue
        wanted_skills.add(name)
        for base in skill_dirs:  # .claude/skills, and the agentsSkillsDir copy for opencode and Codex (D7)
            dest = base / name
            owner = skill_version(root / dest / "SKILL.md")
            plan.tree(WORKFLOW / "skills" / name, dest, owner_version=owner, owned=owner is not None)
    for base in skill_dirs:  # a workflow skill no longer wanted (its .claude/skills copy removed): its copy is an orphan
        for name in available:
            if name not in wanted_skills and skill_version(root / base / name / "SKILL.md") is not None:
                plan.orphans.extend(base / name / f for f in files_under(root / base / name))
    # E95 (D7): agentsSkillsDir changed or turned off: the workflow skills left in the default folder are orphans
    default_agents = config.agents_skills_dir({})
    if default_agents and Path(default_agents) not in skill_dirs:
        for name in available:
            if skill_version(root / default_agents / name / "SKILL.md") is not None:
                plan.orphans.extend(Path(default_agents) / name / f for f in files_under(root / default_agents / name))
    # Skills adapted from Matt Pocock's say "license: MIT (see LICENSE-mattpocock-skills)": the file goes with them.
    if not self_apply:
        plan_old_skills(plan, wanted_skills, skill_dirs + ([Path(default_agents)] if default_agents
                                                           and Path(default_agents) not in skill_dirs else []))
        plan_old_skill_files(plan, wanted_skills)
    if default_agents and Path(default_agents) not in skill_dirs and (root / default_agents / SKILL_LICENSE).is_file():
        plan.orphans.append(Path(default_agents) / SKILL_LICENSE)  # its skills are orphans above; so is their license
    if any(SKILL_LICENSE in (WORKFLOW / "skills" / n / "SKILL.md").read_text(encoding="utf-8") for n in wanted_skills):
        for base in skill_dirs:
            plan.file(WORKFLOW / SKILL_LICENSE, base / SKILL_LICENSE)

    hooks_src = WORKFLOW / "templates" / "githooks"
    names = files_under(hooks_src)
    for name in names:
        plan.file(hooks_src / name, Path(".githooks") / name)
    for name in files_under(root / ".githooks"):
        if name not in names and header_version((root / ".githooks" / name).read_bytes()):
            plan.orphans.append(Path(".githooks") / name)

    agents_src = WORKFLOW / "templates" / "claude" / "agents"
    for name in files_under(agents_src):
        plan.file(agents_src / name, Path(".claude/agents") / name)
    plan.settings(WORKFLOW / "templates" / "claude" / "settings.json")
    plan_templates(plan, cfg, self_apply, wanted_skills)
    plan_gitignore(plan, init)
    plan_gitattributes(plan, cfg)
    if personal and not is_workflow_repo(root):
        plan_personal_notes(plan, check)  # before the old names: a note it creates is a new name that exists
    if not self_apply:
        plan_old_scripts(plan)
        plan_legacy_names(plan, cfg, wanted_skills, keep_paths)
        plan_stale_refs(plan)
    plan_hooks_path(plan)
    for o in [o for o in plan.orphans if plan.is_owned(o)]:  # a file the workflow dropped but the project owns
        plan.orphans.remove(o)
        plan.owned.append(f"owned by the project (ownedFiles): {o} (no longer in the workflow)")
    return plan


# ----------------------------------------------------------------- output
def sensitive(rel):
    s = str(rel).replace(os.sep, "/")
    return any(s == p or s.startswith(p) for p in SENSITIVE)


def describe(plan):
    lines = []
    for kind, rel, _data, _exec, detail in plan.actions:
        lines.append(f"  {kind:<8}{rel}" + (f"  ({detail})" if detail else ""))
    if plan.set_hooks_path:
        lines.append("  git     config core.hooksPath .githooks")
    return lines


def summarize(plan):
    counts = {}
    for kind, *_rest in plan.actions:
        counts[kind] = counts.get(kind, 0) + 1
    lines = ["  " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))] if counts else []
    for kind, rel, _d, _e, detail in plan.actions:
        if kind in ("propose", "merge"):
            lines.append(f"  {kind:<8}{rel}" + (f"  ({detail})" if detail else ""))
    for rel, _why, suffix in plan.pending:
        lines.append(f"  pending {rel}{suffix}  (a proposal to merge by hand)")
    for rel in plan.orphans:
        lines.append(f"  orphan  {rel}  (no longer in the workflow, kept)")
    for rel, _cur, _data, _la, _lb in plan.diffs:
        lines.append(f"  differs {rel}  (never written; its diff is in the full dry run)")
    if plan.notes:
        lines.append(f"  {len(plan.notes)} template update note(s); see the full dry run")
    if plan.set_hooks_path:
        lines.append("  git     config core.hooksPath .githooks")
    for rename in plan.renames:
        lines.append(f"  rename  {rename}")
    return lines


# E67: keys whose default creates files outside .claude/ -> (folder it names, the value that turns it off). When the
# project's gw.json does not write the key, the files the plan creates there are a decision nobody took yet.
OUTSIDE_KEYS = (("agentsSkillsDir", config.agents_skills_dir, '""'),)


def decisions(plan):
    """E67: one `decide` line per OUTSIDE_KEYS key absent from the project's .claude/gw.json (unreadable counts as
    absent) whose folder gets `create` actions: how many files, and the value that turns it off. Shown by --dry-run
    and --dry-run --summary, before the user runs --update; never in the workflow repo."""
    if plan.root.resolve() == WORKFLOW.resolve():
        return []
    try:
        raw = json.loads((plan.root / config.CONFIG_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    out = []
    for key, folder_of, off in OUTSIDE_KEYS:
        if isinstance(raw, dict) and key in raw:
            continue
        folder = norm_dir(folder_of(plan.cfg))
        if not folder:
            continue
        n = sum(1 for kind, rel, *_r in plan.actions
                if kind == "create" and str(rel).replace(os.sep, "/").startswith(folder + "/"))
        if n:
            out.append(f"  decide  {key}: creates {n} file(s) under {folder}/ (the default; the key is not in "
                       f"{config.CONFIG_REL}); to turn it off: \"{key}\": {off}")
    return out


def report(plan):
    for rel, why, suffix in plan.pending:
        print(f"apply: pending proposal {rel}{suffix} ({rel} differs: {why}); merge it by hand and delete it: "
              f"rm {rel}{suffix}")
    for rel in plan.orphans:
        print(f"apply: {rel} is no longer in the workflow (kept); delete it if nothing uses it: git rm {rel}")
    for note in plan.notes:
        print(f"apply: template update: {note}")
    for rel, current, data, label_a, label_b in plan.diffs:
        what = (f"what the template changed ({label_a.split('(', 1)[1][:-1]} -> v{plan.version})"
                if "(template v" in label_a else f"what differs from the v{plan.version} template")
        print(f"apply: {rel} exists and is never written; {what} (bring the "
              f"missing rules by hand, then set its first line to <!-- galivelop-workflow v{plan.version} -->):")
        diff = list(difflib.unified_diff(current.decode("utf-8", "replace").splitlines(),
                                         data.decode("utf-8", "replace").splitlines(),
                                         label_a, label_b, lineterm=""))
        shown = config.apply_diff_lines(plan.cfg)  # applyDiffLines (A13); the schema default for an empty cfg
        if not diff and "(template v" in label_a:
            print("  (the template did not change between those versions; only set the marker line)")
        for line in diff[:shown]:
            print(f"  {line}")
        if len(diff) > shown:
            print(f"  … {len(diff) - shown} more line(s)")
    for line in plan.personal + plan.owned:
        print(f"apply: {line}")
    for warning in plan.warnings:
        print(f"apply: WARNING: {warning}")
    if plan.hooks_path:
        print(f"apply: {plan.hooks_path}")


def move(root, old, new):
    """old -> new under root: git mv when git tracks something there (a folder moves whole, tracked or not)."""
    safe_target(root, old)
    safe_target(root, new, make_parent=True)
    if is_tracked(root, old):
        code, out = git(root, "mv", str(old), str(new))
        if code != 0:
            raise ApplyError(f"apply: git mv {old} {new} failed ({out}); do it by hand and rerun: "
                             f"git mv {old} {new}")
    else:
        os.rename(root / old, root / new)


def apply(plan):
    if any(sensitive(a[1]) for a in plan.actions):
        print("apply: note: Claude Code's auto mode may ask for permission to edit .claude/settings.json, "
              ".claude/gw/scripts/ and .githooks/; approve it, or run this script yourself: "
              f"python3 {Path(__file__).resolve()} {plan.root}")
    check_links(plan)  # B1 (E28): one link refuses the whole plan, before any write
    for kind, rel, old, _exec, _detail in plan.actions:
        if kind == "move":
            move(plan.root, old, rel)
    for kind, rel, data, want_exec, _detail in plan.actions:
        if kind == "move":
            continue
        dest = safe_target(plan.root, rel)  # B1 (E28): never through a symbolic link
        if kind == "remove":
            if dest.is_dir():
                shutil.rmtree(dest)
            else:
                dest.unlink()
            continue
        if kind != "chmod":
            write_file(plan.root, rel, data)
        if want_exec:
            dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if plan.set_hooks_path:
        code, _ = git(plan.root, "config", "core.hooksPath", ".githooks")
        if code != 0:
            print("apply: could not set core.hooksPath; set it by hand: git config core.hooksPath .githooks")


ROADMAP_ID = re.compile(r"^\s*([-*]|\|)\s*(?:\[[ xX]\]\s*)?(?:~~)?\s*(?:\*\*)?`?([A-Z]{1,5})(-?)(\d+)[a-z]?\b", re.M)


def derive_task_id(text):
    """The `taskId` regex for the ids that open the rows or list items of a roadmap (`| D12 |`, `- [ ] AB-3`), or None
    when it has none. One prefix: `D\\d+[a-z]?`; several: `(?:A|B)\\d+[a-z]?`; the hyphen only when every id has it."""
    # E121: a table row (`| X |`) may open with any prefix; a list item only with an id-shaped one (`AB-3`, `D12`), so
    # `- HTTP2 support` is no prefix.
    found = [f[1:] for f in ROADMAP_ID.findall(text) if f[0] == "|" or f[2] == "-" or len(f[1]) == 1]
    if not found:
        return None
    prefixes = sorted({f[0] for f in found})
    hyphens = {f[1] for f in found}
    body = prefixes[0] if len(prefixes) == 1 else "(?:" + "|".join(prefixes) + ")"
    sep = "-" if hyphens == {"-"} else ("-?" if len(hyphens) > 1 else "")
    return body + sep + r"\d+[a-z]?"


def init_config(args, version, root=None):
    """The new .claude/gw.json: templates/gw.json with the flags on top. Raises ApplyError when invalid."""
    if not args.check_commands:
        raise ApplyError("apply: --init needs the project's check, at least one --check-command \"<command>\" "
                         "(e.g. --check-command \"npm test\"); rerun with it")
    new = json.loads((WORKFLOW / "templates" / "gw.json").read_text(encoding="utf-8"))
    new["version"] = version
    new["schemaVersion"] = config.SCHEMA_VERSION
    block = new["languages"]
    if args.language:  # A12: the single language of before fills both primaries; the new flags refine it
        block["docs"]["primary"] = block["public"]["primary"] = args.language
    if args.code_languages:
        block["code"] = args.code_languages[0]
    for part, given in (("docs", args.docs_languages), ("public", args.public_languages)):
        if given:  # repeatable: the first is the primary one, the rest the others
            block[part]["primary"], block[part]["others"] = given[0], given[1:]
    if args.visible_languages:
        block["ui"] = args.visible_languages
    new["log"] = args.log or LOG_BY_LANGUAGE.get(block["docs"]["primary"], new["log"])
    new["check"] = args.check_commands
    new["install"] = args.install
    pointers = new.get("readPointers")
    if isinstance(pointers, dict) and "docs/handoff.md" in pointers:  # the log pointer follows `log`
        new["readPointers"] = {(new["log"] if k == "docs/handoff.md" else k): v for k, v in pointers.items()}
    for key, flag in (("protectedBranch", args.protected_branch), ("pushToProtected", args.push_to_protected),
                      ("reviewMark", args.review_mark), ("content", args.content or None),
                      ("designReferences", args.design_references or None),
                      ("gitignoreStacks", args.stacks or None)):
        if flag:
            new[key] = flag
    if args.require_retro is not None:
        new["requireRetro"] = args.require_retro == "true"
    if args.agent_signatures is not None:
        new["agentSignatures"] = args.agent_signatures == "true"
    if args.project_skill_prefix is not None:
        new["projectSkillPrefix"] = args.project_skill_prefix
    if args.task_id_from and not args.task_id:  # --task-id wins: a missing roadmap then aborts nothing
        src = Path(args.task_id_from)
        if root is not None and not src.is_absolute():
            src = root / src
        try:
            derived = derive_task_id(src.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ApplyError(f"apply: --task-id-from {src}: {exc}; give the project's roadmap file")
        if derived is None:
            raise ApplyError(f"apply: --task-id-from {src} has no task ids (rows like `| D12 |` or items like "
                             "`- AB-3`); give --task-id <regex> by hand")
        new["taskId"] = derived
    if args.task_id:
        new["taskId"] = args.task_id
    schema = json.loads((WORKFLOW / "schema" / "gw.schema.json").read_text(encoding="utf-8"))
    errors = config.validate(new, schema) or config.semantic_errors(new)
    if errors:
        raise ApplyError("apply: the config --init would write is invalid:\n  " + "\n  ".join(errors)
                         + "\napply: fix the flags and rerun")
    return new, schema


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", nargs="?", help="the project (default: git top level of the current directory)")
    parser.add_argument("--update", action="store_true", help="replace local edits in workflow-owned files")
    parser.add_argument("--check", action="store_true", help="no writes; exit 1 if the copy differs")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, no writes")
    parser.add_argument("--allow-protected", action="store_true",
                        help="let --update write while the current branch is protectedBranch (refused otherwise)")
    parser.add_argument("--summary", action="store_true",
                        help="with --dry-run: counts per action, decisions, renames and warnings only")
    parser.add_argument("--vendored", action="store_true",
                        help="no writes; print, one per line, the files the project holds as unchanged copies of "
                             "the workflow (the ones review-scope.py leaves out of the phase 1 review, D82)")
    parser.add_argument("--no-personal-notes", dest="no_personal", action="store_true",
                        help=f"do not carry the personal notes (env {NOTES_ENV}, default ~/.claude/gw/notas/)")
    parser.add_argument("--with", dest="extra", action="append", default=[], metavar="SKILL",
                        help="also install an optional skill (repeatable)")
    parser.add_argument("--keep-paths", action="store_true",
                        help="a project still on the old Spanish paths (docs/traspaso.md, docs/registros/...) keeps "
                             "them: they are written explicitly in .claude/gw.json instead of being moved")
    init = parser.add_argument_group("--init (write .claude/gw.json first, only when it does not exist)")
    init.add_argument("--init", action="store_true", help="write .claude/gw.json from templates/gw.json + flags")
    init.add_argument("--language", choices=["es", "en"],
                      help="docs and public primary language (A12; the flags below refine each one)")
    init.add_argument("--code-language", dest="code_languages", action="append", default=[], metavar="LANG",
                      help="the language of code and identifiers, a two-letter ISO 639-1 code (A12; one value)")
    init.add_argument("--docs-language", dest="docs_languages", action="append", default=[], metavar="LANG",
                      help="a language of the internal docs (repeatable; the first is the primary one)")
    init.add_argument("--public-language", dest="public_languages", action="append", default=[], metavar="LANG",
                      help="a language of the public docs (repeatable; the first is the primary one)")
    init.add_argument("--log", metavar="PATH")
    init.add_argument("--check-command", dest="check_commands", action="append", default=[], metavar="CMD",
                      help="a `check` command (repeatable; at least one)")
    init.add_argument("--install", action="append", default=[], metavar="CMD", help="an `install` command (repeatable)")
    init.add_argument("--protected-branch", metavar="BRANCH")
    init.add_argument("--push-to-protected", choices=["direct", "pr"])
    init.add_argument("--require-retro", choices=["true", "false"],
                      help="reviewed.sh requires a decided retro on the branch (default: false)")
    init.add_argument("--agent-signatures", choices=["true", "false"],
                      help="false: the commit-msg hook rejects agent signatures in commit messages (default: true)")
    init.add_argument("--project-skill-prefix", metavar="PREFIX",
                      help="prefix of the project's own skills, e.g. gvg- (never gw-; doctor.py warns of those "
                           "without it, E73)")
    init.add_argument("--task-id", metavar="REGEX", help="the `taskId` regex (default: the template's)")
    init.add_argument("--task-id-from", metavar="FILE",
                      help="derive `taskId` from the ids that open the rows or items of this roadmap file (--task-id wins)")
    init.add_argument("--visible-language", dest="visible_languages", action="append", default=[], metavar="LANG",
                      help="a language every user-visible text must exist in (repeatable)")
    init.add_argument("--design-reference", dest="design_references", action="append", default=[], metavar="REF",
                      help="a product or standard design proposals are contrasted with (repeatable)")
    init.add_argument("--content", action="append", default=[], metavar="REGEX", help="a `content` regex (repeatable)")
    init.add_argument("--review-mark", metavar="PATH")
    init.add_argument("--stack", dest="stacks", action="append", default=[], metavar="STACK",
                      help="a stack whose .gitignore block --init writes (repeatable; default: detected, D127)")
    raw = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(config.legacy_flags(raw, OLD_FLAGS, "apply"))
    RERUN[:] = raw
    init_flags = [f for f, v in (("--language", args.language), ("--log", args.log),
                                 ("--code-language", args.code_languages),
                                 ("--docs-language", args.docs_languages),
                                 ("--public-language", args.public_languages),
                                 ("--check-command", args.check_commands), ("--install", args.install),
                                 ("--protected-branch", args.protected_branch),
                                 ("--push-to-protected", args.push_to_protected), ("--content", args.content),
                                 ("--review-mark", args.review_mark), ("--require-retro", args.require_retro),
                                 ("--agent-signatures", args.agent_signatures),
                                 ("--project-skill-prefix", args.project_skill_prefix),
                                 ("--visible-language", args.visible_languages),
                                 ("--design-reference", args.design_references),
                                 ("--stack", args.stacks)) if v]
    if len(args.code_languages) > 1:
        parser.error("--code-language takes one value (the language of the code has no others); "
                     "give it once: --code-language en")
    if args.summary and not (args.dry_run or args.update):
        parser.error("--summary only goes with --dry-run or --update; add one: python3 apply.py [PROJECT] --dry-run "
                     "--summary")
    if init_flags and not args.init:
        parser.error(f"{', '.join(init_flags)} only go with --init")
    if args.init and args.check:
        parser.error("--init writes files; run --check after it")
    if args.init and args.vendored:
        parser.error("--init writes files; run --vendored after it")

    start = args.project or os.getcwd()
    root = config.git_toplevel(start)
    if root is None:
        print(f"apply: {start} is not inside a git repository; create it first: git init {start}", file=sys.stderr)
        return 2
    root = root.resolve()
    if not args.project:
        RERUN[:] = [str(root)] + RERUN
    version = workflow_version()
    cfg = None
    wrote = []  # E28: the gw.json this --init wrote, removed again when the run then fails (so a rerun inits)

    def failed():
        for path in wrote:
            path.unlink(missing_ok=True)
            print(f"apply: removed {path} again, so --init runs whole on the rerun", file=sys.stderr)
        return 2

    if args.update and not (args.dry_run or args.check or args.vendored) and not args.allow_protected:
        # E169 (P1), before --init writes anything. Fails closed: a detached HEAD or a failed git call refuses too.
        protected = args.protected_branch or "main"
        if not args.protected_branch and (root / config.CONFIG_REL).is_file():
            try:
                protected = config.load(str(root)).get("protectedBranch") or "main"
            except config.ConfigError:
                pass  # reported below, as before
        code, branch = git(root, "symbolic-ref", "--short", "-q", "HEAD")  # also on an unborn branch
        fix = (f"create a working branch first (git switch -c update/gw-{version}) and rerun, or accept it with "
               f"--allow-protected: python3 {Path(__file__).resolve()} {root} --update --allow-protected")
        if code != 0:
            print(f"apply: --update writes files and the current branch could not be read (detached HEAD or a failed "
                  f"git call), so it may be {protected} (protectedBranch); {fix}", file=sys.stderr)
            return 2
        if branch.strip() == protected:
            print(f"apply: --update writes files and the current branch is {protected} (protectedBranch); {fix}",
                  file=sys.stderr)
            return 2

    init_runs = args.init and not (root / config.CONFIG_REL).is_file()  # an existing gw.json: --init is ignored
    if args.init:
        if (root / config.CONFIG_REL).is_file():
            print(f"apply: {root / config.CONFIG_REL} already exists; left as is (the --init flags are ignored)")
        else:
            try:
                new, schema = init_config(args, version, root)
            except ApplyError as exc:
                print(exc, file=sys.stderr)
                return 2
            text = json.dumps(new, indent=2, ensure_ascii=False) + "\n"
            if args.dry_run:
                print(f"apply: --init would write {root / config.CONFIG_REL}:\n{text}", end="")
                cfg = config.with_defaults(new, schema)
                cfg["_root"] = root
                cfg["_schemaFrom"] = config.SCHEMA_VERSION
            else:
                try:
                    write_file(root, config.CONFIG_REL, text.encode("utf-8"))
                except ApplyError as exc:
                    print(exc, file=sys.stderr)
                    return 2
                wrote.append(root / config.CONFIG_REL)
                print(f"apply: wrote {root / config.CONFIG_REL}")
    if cfg is None and not (root / config.CONFIG_REL).is_file():
        print(f"apply: {root / config.CONFIG_REL} not found, so the workflow cannot be applied; create it "
              f"with --init, or by hand from {WORKFLOW / 'templates' / 'gw.json'}: python3 {Path(__file__).resolve()} "
              f"{root} --init --check-command \"<the project's check>\" (by hand, validate it: python3 "
              f"{HERE / 'config.py'} --root {root} validate)", file=sys.stderr)
        return 2
    if cfg is None:
        try:
            cfg = config.load(str(root))
        except config.ConfigError as exc:
            print(f"apply: {exc}\napply: fix it and validate: python3 {HERE / 'config.py'} --root {root} validate",
                  file=sys.stderr)
            return failed()
    try:
        plan = build(root, version, args.update, args.extra, cfg, not (args.no_personal or args.vendored),
                     args.check or args.vendored, args.keep_paths, init_runs)
        if not (args.check or args.vendored):
            check_links(plan)  # E28: --dry-run refuses what the real run refuses; the real run, before gw.json stays
    except ApplyError as exc:
        print(exc, file=sys.stderr)
        return failed()

    if args.vendored:
        for rel in sorted(set(plan.identical)):
            print(rel)
        return 0
    lines = describe(plan)
    if args.check:
        drift = bool(plan.actions or plan.pending or plan.orphans)
        for line in lines:
            if not line.startswith("  git"):
                print(line)
        report(plan)
        if drift:
            print(f"apply: the workflow copy in {root} differs from the workflow v{version} (above); bring it up "
                  f"to date: python3 {Path(__file__).resolve()} {root}")
            return 1
        print(f"apply: workflow copy in sync with v{version}")
        return 0
    if args.dry_run:
        print(f"apply: plan for {root} (workflow v{version}, dry run, nothing written):")
        out = (summarize(plan) if args.summary else lines) + decisions(plan)
        for line in out:
            print(line)
        if not out:
            print("  nothing to do")
        if args.summary:
            for warning in plan.warnings:
                if warning not in plan.legacy_lines:
                    print(f"apply: WARNING: {warning}")
            for old, n in sorted(plan.legacy_counts.items()):
                print(f"apply: WARNING: {n} use(s) of the old name {old} (files in legacyNamesSkip not counted); "
                      f"git grep -n -F '{old}' also lists those, so its output may be longer "
                      f"(text quoting other repos: add the file to legacyNamesSkip in {config.CONFIG_REL})")
            if plan.hooks_path:
                print(f"apply: {plan.hooks_path}")
            print("apply: summary only; the full per-file plan: drop --summary")
        else:
            report(plan)
        return 0
    if not lines:
        print(f"apply: nothing to do; {root} is at workflow v{version}")
        report(plan)
        return 0
    print(f"apply: applying workflow v{version} to {root}:")
    for line in (summarize(plan) if args.summary else lines):  # E169 (P3b): --update --summary counts what it applies
        print(line)
    try:
        apply(plan)
    except ApplyError as exc:
        print(exc, file=sys.stderr)
        return failed()
    if args.summary:
        for warning in plan.warnings:
            print(f"apply: WARNING: {warning}")
        if plan.hooks_path:
            print(f"apply: {plan.hooks_path}")
    else:
        report(plan)
    for rel, rule in ignored_paths(root):
        print(f"apply: WARNING: git ignores {rel} ({rule}), so the commit would leave it out; add !{rel} to "
              f".gitignore and check: git check-ignore -v {rel}")
    if any(a[0] == "propose" for a in plan.actions):
        print(f"apply: review each *{PROPOSAL} (merge by hand, then delete it) before committing")
    if docs_language(cfg) == "es":
        title, nxt = f"Flujo Galivelop-workflow v{version}", "Siguiente: <próximo paso concreto>"
    else:
        title, nxt = f"Galivelop-workflow v{version} workflow", "Next: <next concrete step>"
    print("apply: nothing was committed; suggested commit (fill in the last line):")
    print(f"  git add -A && git commit -m \"{title}\" -m \"{nxt}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
