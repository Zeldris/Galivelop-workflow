# Applying the workflow to a project (guide for the agent)

> [Español](../es/apply.md)

This is the guide an AI agent follows to apply Galivelop-workflow to a project, **new** (recommended) or **existing**
(its own section, below). What needs judgement is decided by the agent with the person; the rest is done by a script
(`scripts/apply.py`) and checked by another (`scripts/doctor.py`). In Claude Code, the `/gw-init` skill is a thin
wrapper over this guide.

The result lives **in the project's repo** (scripts, skills, hooks, templates), so it also works in cloud sessions,
which do not load plugins declared in the repo.

## 0. Before starting

1. The project is cloned and is a git repo (`git init` if it is new).
2. This repo, the workflow's, is cloned next to the project, or the person has added it to the session. From here on
   it is `<workflow>`. **It is read by a subagent** (`gw-orchestrate-dealer`), which returns the step-1 table and the
   conflicts with the project, with paths; the main session only decides. **Clone the latest published tag, not the
   default branch** (which may not be `main` and may be an old version): `git ls-remote --tags --refs --sort=-v:refname <url>` to see it (the first line is the latest) and
   `git clone --branch vX.Y.Z <url>`. In the cloud, a subagent clones it in the scratchpad: never `add_repo` in the main
   session (it moves the session out of the project's folder and drops its `.claude/settings.json`). Whatever the origin
   (a new clone or an existing sibling clone), compare `git -C <workflow> describe --tags` with the latest tag and, if it is behind,
   `git -C <workflow> fetch --tags` and `git -C <workflow> checkout vX.Y.Z`. In the cloud, keep the workflow repo from
   becoming a working folder of the session (it would load its `CLAUDE.md` and skills): a plain
   `git clone` in the scratchpad, never registered as a root.
3. **The session is opened with the project as its working folder.** In the cloud, open each session with **a single repo**: with two, the start hook does not run and nothing warns about it. Opened elsewhere, it does not load
   `.claude/settings.json` (nor the hooks). If it is not, ask the person to reopen it from the project.
4. `git status` is clean in the project, or the person knows what is unpushed. Generated files (`__pycache__/`,
   `node_modules/`, `target/`, build output) are in `.gitignore`: running the check must not dirty the tree.
5. git has an identity for commits (`git config user.name` and `user.email`); set it if it is a fresh machine.
6. `python3` 3.8 or later, `git` and `bash` are available (on Windows, Git Bash or WSL: see
   [troubleshooting](troubleshooting.md)).
7. **The `.gitignore` does not ignore what is about to be copied.** A `.gitignore` with `.claude/*` also ignores
   `.claude/gw*` (`.claude/gw/` and `.claude/gw.json`), and a commit would leave the scripts and the config out.
   Before copying, add the exceptions below that line (`!.claude/gw/`, `!.claude/gw.json`, `!.claude/settings.json`,
   `!.claude/skills/`) and check with `git check-ignore -v <path>` that none is still ignored. `doctor.py` reports it
   as a `FAIL` (`ignored`) with the exact lines if forgotten.
5. **One environment per repo** (E152): the start hook (`SessionStart`) runs only when the session is opened from the
   folder of **one** repo with the workflow. With two repos in the same session or environment it runs in neither: open
   one session per repo.
6. **Work branch that does not track the protected one:** create branches with
   `git switch -c <branch> --no-track origin/<protected>`; without `--no-track`, a bare `git push` would aim at the
   protected branch. `merge-main.py` warns when the current branch tracks `origin/<protected>`.

Done when: `python3 <workflow>/scripts/apply.py --help` and `git -C <project> status` run without error.

## 1. Decide what needs judgement

Collect these facts **before** running anything. They all go into `.claude/gw.json` (every key is in
[config](config.md)).

| Fact | How it is decided |
|---|---|
| Languages (`languages`: `code`, `docs`, `public`, `ui`) | `--code-language` (code and identifiers, one), `--docs-language` and `--public-language` (repeatable; the first is the primary) and `--language` (shortcut: sets both primaries). `docs.primary` drives the templates (`templates/<language>/`; with no folder, the `en` ones with a warning) |
| Log path (`log`) | Default `docs/handoff.md` (every language); the project's own if it already has one |
| Install command(s) (`install`) | Inferred (below); empty if there are no dependencies |
| Check command(s) (`check`) | Inferred (below); **at least one**, it is what `pre-push` and CI run |
| Protected branch (`protectedBranch`) | The one that deploys or publishes: `git symbolic-ref --short refs/remotes/origin/HEAD`; if that fails (a fresh or local remote), `git remote show origin \| sed -n 's/.*HEAD branch: //p'`; otherwise ask the person |
| Pushing to it (`pushToProtected`) | `direct` if people push straight to it; `pr` if it only takes pull requests |
| Content (`content`) | Regexes for what is **not** code and needs no `/code-review`: docs, data, texts |
| Required retro (`requireRetro`) | Ask: "`/retro` on every push to the protected branch, or only on big changes?". Every push: `--require-retro true` (`reviewed.sh` will not mark without a decided retro on the branch); otherwise `false` |
| Agent signatures (`agentSignatures`) | Ask: "Does the project allow agent signatures in commits (a Claude `Co-Authored-By`, session links)?". If not: `--agent-signatures false` (the `commit-msg` hook rejects a message that carries them); if yes, leave it `true`. With `false`, `CLAUDE.md` gets the "No Claude signatures" rule, which overrides the environment's attribution reminder (E49) |
| Own skills prefix (`projectSkillPrefix`) | Ask: "Which prefix does the project give its own skills (e.g. `gvg-`)?", with candidates drawn from the project's name; `gw-` belongs to the workflow and is refused. If it has or will have its own skills: `--project-skill-prefix <prefix>`; if not, leave it empty. `doctor.py` warns of each own skill without it (E73) |
| Licence (`gw-init` offer, D87) | Ask whether they want the workflow's dual licence: MIT for the code and CC BY-NC-SA 4.0 for the content, with a third-party note. If yes, `gw-init` copies `templates/licenses/` (`LICENSE-code.txt` → `LICENSE`, `LICENSE-content.md`, `THIRD-PARTY.md`) and fills year and holder; if not, nothing is touched |
| Visible languages and design references (`languages.ui`, `designReferences`) | Only if the project has them: `--visible-language` and `--design-reference`, one flag per value |
| Optional skills | `gw-opt-ai` (local AI models) and `gw-scout-updates` (update scouting); only if the person asks |

**Inferring `install` and `check`.** Read the build file and propose commands that really exist:

| File | `install` | `check` (the most complete one there is) |
|---|---|---|
| `package.json` | `npm ci` (or `pnpm i --frozen-lockfile`, `yarn --frozen-lockfile` per the lockfile) | the `check` script, or `lint` + `test`: `npm run check` |
| `pyproject.toml` | `pip install -e .[dev]` or `uv sync` | `pytest`, plus `ruff check .` if configured |
| `Cargo.toml` | (empty) | `cargo clippy -- -D warnings` and `cargo test` |
| `pom.xml` | (empty) | `mvn -q verify` |
| `go.mod` | (empty) | `go vet ./...` and `go test ./...` |
| `Makefile` | (empty) | `make check` or `make test`, if the target exists (`make -n check`) |

Rules:

- Read the build file's scripts and **run the `check` command once** to see that it works and how long it takes. A
  command that does not exist or does not pass is found late and gets in the way of every push.
- **When unsure, ask the person**; do not invent a command. With several candidates, offer them numbered.
- A project with no tests: `check` can be a linter or a `bash -n`; say so and note it as debt in the log. A `bash -n` checks only the first file (the rest are arguments): one command per file, or `for f in …; do bash -n "$f"; done` (`doctor.py` warns about it as `check syntax-only`, also for a glob or a `$(…)` substitution). If you put `doctor.py` in `check`, in GitHub Actions (`GITHUB_ACTIONS=true`) an unset `hooks-path` is a `WARN` and does not break the run: CI has no git hooks installed; locally it stays a `FAIL`.
- If the project has an agent map (`docs/agent-map.md`, or the one `agentMap.path` declares), add `--check-command "python3 .claude/gw/scripts/agent-map.py"`: it checks that every path the map cites exists. With no map it exits 0 and does no harm; with short prefixes (`b/` for `backend/src/`), set `agentMap.prefixes` ([`config.md`](config.md)).
- If the project has Python `unittest` tests (`test_*.py` or `*_test.py`), add `--check-command "python3 .claude/gw/scripts/tests-after-main.py"`: it fails when a `TestCase` class is defined after the `unittest.main()` call (it never runs and the check stays green); a test file that cannot be parsed only warns. With no Python tests it exits 0.
- The copied skills bring their tests next to their scripts: they are discovered with `python3 -m unittest discover -s <skill>/scripts` (the workflow repo's check does it for each one).
- `content` is proposed by reading the tree: `^docs/`, `^public/`… (in JSON the backslash is doubled). **What is
  `content` goes up without a mark:** do not put scripts there, nor what an agent reads as instructions (an
  `AGENTS.md` in a subfolder, a prompt template). When in doubt, put less: what counts as code gets reviewed. The
  `.md` files of the copied skills (`^\.claude/skills/.*\.md$`) are reviewed in the workflow repo and are in the
  template's default `content`; keep them there (their scripts, no). The scripts in
  `.claude/gw/` do **not** go in `content`: they are the hooks that guard the branch, and a change to them is reviewed
  like any code.

Done when: every row of the table has an answer (or a question put to the person), and `check` has run once.

## 2. Apply

From the project root or giving it as the argument; the flags come from `--help`. `--check-command`, `--install` and
`--content` **repeat**: one flag per command or regex (two checks = two `--check-command`). Without `--content`, the
template's default applies (`^docs/`, the root `.md` files that are documentation and the copied skills' `.md`):

```bash
python3 <workflow>/scripts/apply.py <project> --dry-run --init --language en \
  --log docs/handoff.md --install "npm ci" --check-command "npm run lint" --check-command "npm test" \
  --protected-branch main --push-to-protected direct
```

`--vendored` writes nothing: it lists the copies the project holds unchanged from the workflow (`scripts/review-scope.py` leaves them out of the phase 1 review; `ownedFiles` ones and edited files are not listed; `review-scope.py` takes the workflow copy from `--workflow`, `GW_WORKFLOW` or the clone at `workflowClone` (default `../Galivelop-workflow`) at the `.claude/gw.json` version; only a folder whose `plugin.json` is named `galivelop-workflow` counts (a `--workflow` that is not one, or a `gw.json` without `version`, fails with the fixing command; another version warns), and without one fails with the command that clones the tag, D132). `--dry-run` prints the plan without writing ; the renames show in its `move`, `remove` and `merge` lines. `--dry-run --summary` (also with `--update`, where it counts what was applied) prints instead the counts per action, what needs a decision (`propose`, `merge`, pending proposals, orphans, `core.hooksPath`), the renames (`rename  old -> new`: moved paths, scripts, skills and hook commands) and the warnings. Both forms add a `decide` line for each key the project's `.claude/gw.json` does not write whose default creates files outside `.claude/` (today `agentsSkillsDir`, with `.agents/skills/`): how many it creates and the value that turns it off; `gw-update` presents it as a decision before `--update` (E67). The dry run also prints the template updates (the log, even at its old path, and `.claude/gw/gw-*.md`) and, for `REVIEW.md` and `GLOSSARY.md`, the diff from the installed version's template to the new one (the workflow's `vX` tag; without it, it warns and shows the new template against the project's file). With `--update`, the `merge` of `.claude/gw.json` also adds `python3 .claude/gw/scripts/ci-local.py --validate` (E51, `ciYamlCheck`) to the `check` list when no entry runs it yet (before `tests-after-main.py`, else last; the rest and its order untouched); with `ciYamlCheck: false` it is not added, and its `merge` line carries a `WARNING` saying so. With `--update`, when the log already points to the pending file (the line with `pendingFile`) and `.claude/gw.json` lacks the key, the same `merge` writes it with the template's value (`docs/records/pending.md`, D129); a key already present, with any value, is not touched, and when `gw.json` cannot be read or written a warning names the key and the command that adds it. `--update` refuses to run on the `protectedBranch` (E169): create a working branch or add `--allow-protected`. It fails closed: a detached HEAD or a branch git cannot read is refused too, and the guard runs before `--init` writes anything. `--update --summary` prints only the summary of what was applied (not the dry run's decisions or old-name counts). A `.gw-new` whose only difference is the version marker says so (no diff to read), and the `.gitignore` block does not repeat lines it already wrote in the block (the user's own lines outside it stay). When it is the one you want, repeat the same command **without**
`--dry-run`.

Options: `--review-mark PATH` (default `docs/records/reviewed.txt`), `--with gw-opt-ai` and `--with gw-scout-updates`.
`--init` writes `.claude/gw.json` only when it does not exist, validates it and applies as usual.

What it does (full detail in `--help`): copies `scripts/` to `.claude/gw/scripts/`, the skills to `.claude/skills/` (and to `.agents/skills/` for opencode and Codex; turn it off with `"agentsSkillsDir": ""`, see `config.md`),
the git hooks to `.githooks/`, the light subagent types `gw-worker` and `gw-reviewer` to `.claude/agents/` (the `gw-orchestrate-dealer` brief names them; a project's own file of either name is kept and the workflow's becomes a `.gw-new` proposal), the CI to `.github/workflows/check.yml`; **merges** the Claude Code hooks and
`CLAUDE_CODE_AUTO_COMPACT_WINDOW=200000` and `worktree.baseRef: "head"` (subagent worktrees branch from the current
HEAD, not the default branch; a project value is kept: to get another base set `"baseRef": "fresh"`, since removing
the key gets it re-added) into `.claude/settings.json`, removing nothing; creates `AGENTS.md`,
`CLAUDE.md`, `REVIEW.md`, `GLOSSARY.md` and the log when missing; and sets `core.hooksPath=.githooks` when nothing
else owns it. **It never commits.** It is idempotent: running it twice changes nothing.

**Migration from the names before A8 (0.x).** In the same run and without duplicates: the workflow's
`.claude/skills/{selector,orchestrate-dealer,opt-tokens,opt-ai,scout-updates}` folders are **removed** (the `gw-` ones
replace them; an optional skill already installed under the old name stays installed under the new one; `--with
opt-ai` works, with a warning); the `.claude/gw/<old>.md` notes become `.claude/gw/gw-<name>.md` (`git mv` when
tracked; if both exist, the new one is kept and a warning is printed, nothing is ever overwritten); the Spanish-named
script copies in `.claude/gw/scripts/` are removed, unless a hook, the CI or the config still runs them (a warning
says so; old names in the `.claude/settings.json` hook commands are renamed); and the paths `docs/handoff.md`,
`docs/registros/`, `docs/propuestas/` and `docs/registros/revisado.txt` move to `docs/handoff.md`, `docs/records/`,
`docs/proposals/` and `docs/records/reviewed.txt` (`git mv` when tracked; the `.claude/gw.json` keys that held the old
path are dropped, since the default is the new one). If a target already exists it **fails closed** (exit 2) with the
command that fixes it. With `--keep-paths` nothing moves and the old paths are written explicitly into
`.claude/gw.json` and `keepLegacyPaths: true` (later runs and `--check` respect it); it removes old folders and scripts only when git has them clean (no changes, no untracked files), and rewrites in `gw.json` (2-space indent) any value that points inside a moved folder. `--dry-run` shows the `move` and `remove` lines first.

**Uses of old names (D46).** After migrating, `apply.py` warns about the uses of the pre-A8 names (scripts such as `check-verde.sh`, `.claude/skills/selector`, `comprobar.yml`, `docs/traspaso.md`, `docs/registros/`...) in the project's own text files: `path:line uses the old name X; replace it with Y`. It uses `git grep` (so ignored files, `.git` and binaries are out), also looks for `docs/difusion` and a bare `comprobar.yml`, and judges each file where it will be after the run (what the run deletes is not warned about; what it moves, at its destination). It skips `gw.json` and `settings.json` (it migrates those), the log, `recordsDir`, `proposalsDir`, the `roadmapFiles` (history, D100), what `legacyNamesSkip` matches (default `CHANGELOG*`) and what the workflow installs (`.claude/gw/scripts/`, its skills, `.githooks/`, files with the workflow header except `AGENTS.md` and `CLAUDE.md`, which are scanned); `web.md`'s `estado`/`listo` are not listed (they are not paths); a name inside a longer one is not a use. Each warning suggests `legacyNamesSkip` for a file that quotes other repos' text (renaming it would break it). With `--dry-run --summary` it prints one line per old name, not per use, with its count and the `git grep -n -F` command that lists them (D161, D165). It is only a warning: the exit code does not change and nothing is written. Keys `legacyNames`, `legacyNamesSkip` and `legacyNamesMax` ([config](config.md)); with `keepLegacyPaths` or `--keep-paths` it does not warn about the `docs/` paths the project keeps on purpose. Nor does it warn about an old name whose new name does not exist in the project (renaming would break it). The name tables are the migration's above, not a copy.

**Renamed names in `staleRefs` (D83).** With `--update`, the names the migration renames (moved paths, old-named scripts and skills, hook commands) are added to the `staleRefs` of `.claude/gw.json` as regexes (the old name, escaped, not inside a longer name), so `md-links.py` keeps flagging them in `docs/` and the READMEs. It respects both forms of the key (a list, or an object `{"patterns", "skip"}`, whose `skip` is kept), never repeats an entry already there and leaves the user's own untouched; since `md-links.py` only skips the log and `.claude/`, it also adds to `staleRefs.skip` what the old-name rewriting already respects (`recordsDir`, `proposalsDir`, `legacyNamesSkip`, the `roadmapFiles`), so the key takes the object form; without `--update` it writes nothing, nor does it in the workflow repo. It is the same `gw.json` write as the rest of the migration (the `merge` line).

**Per-stack `.gitignore` with `--init` (D127).** `--init` writes into the project's `.gitignore` a block between the lines `# galivelop-workflow:gitignore begin ...` and `# galivelop-workflow:gitignore end`, with the content of `templates/gitignore/common.gitignore` (always, first: `.env`, `.env.*` except `.env.example`, `.env.sample` and `.env.template`, `.claude/settings.local.json`, `*.gw-tmp`, `__pycache__/` and `.claude/worktrees/`; E28, E144; turned off with `gitignoreCommon: false`) and of `templates/gitignore/<stack>.gitignore` for each stack (`python`, `node`, `go`, `rust`). The stacks are those of the `gitignoreStacks` key ([config](config.md)) or, when empty, those detected by their marker files in the root (python: `pyproject.toml`, `requirements.txt`, `setup.py`, `setup.cfg`, `Pipfile`; node: `package.json`; go: `go.mod`; rust: `Cargo.toml`). It is only written by an `--init` that creates `gw.json` (if it already exists, `--init` is ignored entirely, the `.gitignore` included); `--stack <stack>` (repeatable) sets `gitignoreStacks` in that new `gw.json`. The templates do not ignore folders a project often versions (`vendor/`); `build/` and `dist/` are anchored to the root. The block is recognized by the prefix of its `begin` line; a `.gitignore` that is not UTF-8 fails without being touched. The file is never overwritten: the block is appended at the end, and rerunning `--init` replaces only what is between the markers; with no stack detected the block holds only the common part; a `begin` without its `end` fails without touching anything. Without `--init`, `apply.py` does not touch it.

**Personal notes.** If the person keeps notes in `~/.claude/gw/notas/` (or in the folder of `GW_PERSONAL_NOTES`),
`apply.py` creates the missing ones in `.claude/gw/` and leaves alone those the project already has with other
content ([config](config.md#personal-notes)); `--no-personal-notes` skips them for one run.

**The scripts under `.claude/gw/scripts/` are not edited in the project.** They are tested in the workflow's repo
(their tests live there) and `--update` overwrites them. If one fails or lacks something, the change goes to the
workflow as a proposal, with the `gw-harvest` skill (`scripts/harvest.py`). The `REVIEW.md` rule "every script change
has its test" applies to the project's **own** scripts.

**Claude Code auto mode.** The auto-mode classifier may ask for permission when editing `.claude/settings.json`,
`.claude/gw/scripts/` and `.githooks/`, and the failure shows up halfway through the application. `apply.py` says so
right before writing them. **Ask the person for permission first** before launching it (or have them run it in their
own terminal with the same command) instead of retrying blindly; after a refusal, `git status` and `git diff`
before repeating.

Done when: the command ends without error and you know what was created, what was updated and what was left as
`*.gw-new`.

## 3. Review every `*.gw-new` with the person

When a file already exists and is the project's (an `AGENTS.md`, a `CLAUDE.md` without the `galivelop-workflow`
marker), `apply.py` **does not touch it**: it leaves `<file>.gw-new` next to it with the proposal. A
proposal left before the rename (`<file>.gw-nuevo`) is still recognized in `0.x`, with a warning; review it the same way.

```bash
git -C <project> ls-files --others --exclude-standard | grep '\.gw-new$'
```

For each one:

1. Show the person what the proposal brings that the file lacks (`git diff --no-index <file> <file>.gw-new`).
2. **`AGENTS.md` and `CLAUDE.md`: merge by hand**, block by block. The project's rules stay; the workflow's blocks
   are added (session start, hand-offs, checking, commits, branches). `CLAUDE.md` ends up with `@AGENTS.md` plus
   what is Claude's own. Keep the `<!-- galivelop-workflow vX.Y.Z -->` marker on the first line. The `AGENTS.md`
   proposal shows `branchCheck` with the project's value (`related` when it does not write it, E138). A project deviation
   whose text points to `.claude/gw.json` is kept: the file it points to rules. To summarise what each version brought,
   `python3 <workflow>/scripts/changelog.py --from X --to Y --lang en` prints only those entries and only that language.
3. Other files: accept the whole proposal (`mv <file>.gw-new <file>`) only if the person confirms.
4. Delete the `.gw-new` when done. `apply.py --check` counts it as a difference while it exists. A file the project keeps as its own for good goes in `ownedFiles` (`config.md`) and is no longer proposed.

Also fill in the log's placeholders (at least branch, phase and next step; the other sections can stay as they come
until there is something to write) and add the project's own rules to the "Project rules" sections of `REVIEW.md`
and `AGENTS.md` and its terms to `GLOSSARY.md`: the workflow never writes those files again.

**Conditional blocks in the templates:** `<!-- if key -->` ... `<!-- /if -->`, each marker on its own line and `key` a boolean key of `.claude/gw.json`. With the key `true` only the marker lines are dropped; with `false` or absent, the whole block (so the log explains `logRows` only when it is on). `<!-- if !key -->` is the reverse: the block stays only when the key is explicitly `false` (absent counts as the default, `true`, and hides it; so `CLAUDE.md` carries the "no signatures" rule only with `agentSignatures: false`). They do not nest; an unclosed or nested block makes `apply.py` fail, naming the template to fix.

**A `REVIEW.md` or `GLOSSARY.md` that already existed:** `apply.py` leaves it alone, but prints how it differs from
the template while it lacks the current version's marker. Bring over by hand what it misses (for instance the
"bash 3.2", "brought from another repo: this repo's contracts" and "visible languages" rules of `REVIEW.md`) and put
`<!-- galivelop-workflow vX.Y.Z -->` on its first line; from then on the diff is no longer printed.

Done when: no `*.gw-new` is left, no `REVIEW.md`/`GLOSSARY.md` diff is printed, and the log has a next-step line.

## 4. Check with `doctor.py`

```bash
python3 <project>/.claude/gw/scripts/doctor.py
```

It prints `OK`, `WARN` or `FAIL` per check, and with each problem the command that fixes it. Repeat (fix, run again)
until **no `FAIL` is left**; explain the `WARN`s to the person (what each means is in
[troubleshooting](troubleshooting.md)). With `--json` the output is machine-readable.

It also reports `FAIL` if `AGENTS.md`, `CLAUDE.md` or a `SKILL.md` holds invisible or bidirectional characters (a hidden
instruction is an injection; the line carries the command that removes them) and warns when `AGENTS.md`/`CLAUDE.md`
run past 150 lines (`FAIL` from 250).

Done when: `doctor.py` exits 0.

## 5. Commit and push

`apply.py` ended by printing a suggested commit:

```bash
git add -A && git commit -m "Galivelop-workflow v0.1.0 workflow" -m "Next: <next concrete step>"
```

Replace the last line with the real concrete step (the one the log declares) and add any attribution lines the
project asks for in the same final block (no agent signature with `agentSignatures: false`). The commit already goes through the new `pre-commit` (it refuses secrets
and, for agents, the `protectedPaths`) and, with `logRows`, through `commit-msg` (it checks the staged log with `handoff.py check`); if it stops, read its message. Then `git push -u origin <branch>`: the new `pre-push` runs the `check` on
the commit being pushed; if it fails, fix it and push again (never with `--no-verify`, except a red `WIP:`).

If the project has CI, check that the `Check` workflow passes. Node, Python and Java are set up on their own when
`package.json`, `pyproject.toml`/`requirements*.txt` or `pom.xml`/`build.gradle*` exist; another toolchain
(rust-toolchain…) must be added, as the header of `check.yml` says.

Done when: the push went through, `doctor.py` is still green and the log says what comes next. Remember the warning in step 6: until a new session, the PR guard is not active.

## 6. Prove the protection works

**Warning:** a `.claude/settings.json` created mid-session is not loaded until the next one. In the session that
applies the workflow the `PreToolUse` hook (the PR guard) is **not active**: until you open a new session from the
project, check the mark by hand before creating or merging a PR (`bash .claude/gw/scripts/reviewed.sh`).

On the working branch, commit a small code change and try to push it straight to the protected branch, as a dry
run (`pre-push` runs all the same, nothing is pushed even if it passed, and Claude Code's auto mode does not block it
as it blocks the real push to the protected branch):

```bash
git push --dry-run origin HEAD:<protectedBranch>
```

With either `pushToProtected` it **must be refused**, for one of two reasons: "the pushed commit has no review mark"
(there is no mark) or "code changed after the review mark" (there is a mark, with code after it). With `pr`, the same
check also happens when the pull request is created or merged. Then drop the test commit
(`git reset --hard HEAD~1`, only if it was not pushed anywhere). The normal way in is `/code-review`, fixes,
`bash .claude/gw/scripts/reviewed.sh` and the push.

Done when: the dry run was refused for one of those two reasons and the test commit is gone.

## Existing projects

Everything above applies; these are the points that change.

**A hook manager already installed (husky, lefthook, pre-commit…).** `apply.py` does not overwrite
`core.hooksPath` when another manager owns it, and `doctor.py` and the session-start warning say so. **Chain, do not
overwrite.** Add as the last line of the manager's `pre-push`, `pre-commit` and `commit-msg` (with `<hook>` the file's name):

```bash
"$(git rev-parse --show-toplevel)/.githooks/<hook>" "$@" || exit 1
```

The workflow's `pre-push` reads git's ref lines from standard input: if the manager does not forward them (in
lefthook, `use_stdin: true`), it cannot tell what is being pushed. Check with a real push: it must print
`pre-push: pushing N commit(s)`.

**An existing `CLAUDE.md` or `AGENTS.md`.** Merge by hand (step 3). If there is only a `CLAUDE.md` holding Claude's
own bits, keep that text and move the shared rules to `AGENTS.md`. If the project already has a different rule for
something the workflow covers (branches, commit messages), **the project's wins**: note the difference in the merge.

**A red check or lint on adoption.** Do not block the first push or switch the check off. Two ways:

1. Fix it first, as a task of its own, if it is small.
2. If it is large debt, open a **debt task** in the log and make `check` look **only at what changes while that task
   stays open**: e.g. a script that runs the linter on `git diff --name-only origin/<protected branch>...HEAD`. When
   the debt is closed, `check` goes back to checking everything. New code comes out clean without blocking the rest.

**A log that already exists.** If the project has one, set it as `log` (it is what the whole workflow reads) and add
by hand what the template has and it lacks: current state with a next step, recent work, pending items and how to
check the state. `doctor.py` requires a "Next step" (or "Siguiente paso") line.

**Existing CI.** `check.yml` is one more workflow; if the project already runs its check, keep one of the two to
avoid duplicating it, but keep the step that runs the base branch's `pre-commit` over the PR. That step works as a
standalone piece in an existing CI: copy only the "Base branch's pre-commit over the pull request" step of
`check.yml` (it needs `fetch-depth: 0`); it runs `bash .githooks/pre-commit --range <base>..HEAD` with the base
branch's `pre-commit`, so a PR cannot weaken the review that checks it. If CI installs differently, set `ciInstall` in
the config; `doctor.py` does not suggest `check.yml` when another workflow already runs the `check`. If your `check.yml` has steps of its own (Node 22, an npm cache, a build), `apply.py` leaves it as it is, with `--update` too, and writes `check.yml.gw-new` (key `ciKeepSteps`); merge with `diff .github/workflows/check.yml .github/workflows/check.yml.gw-new`, keep the proposal's header line and delete the `.gw-new`: a copy with the current version's header that has every template line and adds its own is up to date. Limits: lines are compared one by one, so a line of the project's own equal to a line of some released template, or a template step the project deleted, is not seen (the copy is replaced); a value that comes from the config (`protectedBranch`) does not count as the project's own. With `ciKeepSteps: false`, `--update` replaces the file and deletes the project's own steps.

**Calling the check from `release.yml`** (D63). `check.yml` also starts with `on: workflow_call`: a project's `release.yml` reuses it instead of copying its steps, with a job `check: {uses: ./.github/workflows/check.yml}` and `needs: check` on the job that publishes (so nothing is published with a red check). The flow's own `release.yml` already does it. The caller must grant at least `contents: read` (with `permissions: {}` the check cannot check out). The called `check.yml` has to be on the same ref (branch or tag) as the `release.yml`.

**A protected branch with several people.** `pre-push` asks for the mark on every direct push with code; with
`pushToProtected: pr`, the `PreToolUse` hook also asks for it when pull requests are created and merged. Choose by
how code already reaches it today.

**Migrating from an earlier copy of the workflow.** On top of the above:

- **Many `.gw-new` proposals are normal** (a hand-made copy gave 17): every skill or script the project touched
  comes out as a proposal. Merge them one at a time: the workflow's version goes in whole and the project's own part
  (language, paths, local rules) goes to `.claude/gw/<skill>.md`, which the workflow never overwrites.
- **Files of a skill the workflow replaces** (for instance the bench and `evals` of a project-made `gw-scout-updates`):
  `apply.py` does not delete them, it lists them as "no longer in the workflow (kept)". Move them to a folder of the
  project (e.g. `tools/scout/`) or `git rm` them if nothing uses them; do not leave them inside `.claude/skills/`.
- **Old hooks in `.claude/settings.json`.** `apply.py` merges the new ones, drops from the project a `command` the template now registers under another matcher in the same event when the old matcher is equal to or narrower than the template's; a wider one is kept with a warning naming the entry to delete by hand (D128; the project's own hooks are never touched) and warns
  ("also runs '…'") about a `SessionStart`, `PreToolUse` or `Stop` entry that runs a workflow script from outside
  `.claude/gw/scripts/`; so does `doctor.py`. Delete it by hand, or it runs twice.
- **`recover.py` on the command line**, to get back what a compaction or a `/clear` dropped:
  `python3 .claude/gw/scripts/recover.py --state` (the log, `git status`, the last commits, the other worktrees
  with their branch and row, and the compactions in the session and since the task started, which is the merge base
  with `protectedBranch`; the budget from `Compaction budget: N` in the log, with a warning when exceeded; with the
  budget spent and the context near the cutoff, the `Stop` hook asks the agent to close the step once per stretch,
  with the window written in `contextGuard` (`nearRatio`, B31); and the
  remote branches with commits the protected branch lacks, 10 at most, from local refs only),
  a review-overdue warning (lines changed since the last commit with a `Findings:` trailer above `changeSize.block`,
  counted against `origin/<protected>` or the local branch; with neither it stays silent; it names the fix:
  `/code-review` of that diff) and
  `--search TEXT` (matching session fragments, printed as data after a header line, with control characters
  stripped; `--max N`, `--width N`, `--session PATH`). `--state` stops at 9,500 characters, at a whole line, and says so.
- **`trace.py <id>` on the command line**, to gather everything about a task without reading each file: `python3
  .claude/gw/scripts/trace.py D14` (what is **declared**: its row in the roadmap of `roadmapFiles`, listed once with
  the translation as "also", the commits whose `Refs:` trailer or subject scope cites it and the merges that name it
  -the closest to a PR without a network-; and what is **deduced**: the lines of the log and of `pendingFile` and the
  tracked `.md` files that mention it; the task record `<taskRecord.path>/<id>.md` with its Goal and Acceptance state and the decision log entries in `<taskRecord.path>/<id>/`, by date, are declared and listed once, not again as documents). It computes on the spot, with no index. The id must match `taskId`. Exit 0
  when something names it, 1 when nothing does (it says where it looked) and 2 when the id is malformed or the config
  cannot be read; `--json` gives one object with `declared`, `deduced` and a list per source, `--limit N` (20) trims
  the text and `--no-docs` skips the search in `.md` files (it reads none).
- **`install` by hand.** `session-start.sh` runs it only in the cloud and only when the `install`/`setup` commands or
  the lockfiles change. To force it, delete the stamp (`rm "$(git rev-parse --git-path gw-install.sha)"`) and open the
  session again, or run the config's `install` commands yourself.

## What the agent leaves alone

- Does not register as session roots the repos it only reads (the workflow's included): their same-name skills would
  shadow the project's ([troubleshooting](troubleshooting.md)).
- `apply.py --update` and overwriting project files happen only when the person asks.
- `install` and `check` are never invented: if the agent cannot run them, it asks.
- Commit and push come after `doctor.py` shows no `FAIL`.
- The protected branch gets pushes only with the person's confirmation.
- A hook is never skipped with `git push --no-verify` or by pointing `core.hooksPath` elsewhere.
- Files the workflow reports it no longer has are reported to the person, not deleted.
- Other repos are read, never edited: the workflow's repo is read from the project session, never changed.
- Another project's `.claude/settings.json` is never copied: `apply.py` merges it.
