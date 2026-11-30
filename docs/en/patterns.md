# Optional patterns

> [Español](../es/patterns.md)

Ways of working the workflow allows but does not impose. None is needed to apply it ([apply](apply.md)); adopt them
when the project asks. They all rest on the same ground: what is not pushed does not exist, the log says where things
stood, and a script, not an opinion, decides whether something may be pushed.

## Weekly scheduled task

A session that starts by itself every week (a Claude Code "scheduled task") for repeatable work: updating
dependencies, checking broken links, running `gw-scout-updates`, tidying the log. The workflow **does not ship** the
concrete prompt: each project writes its own.

How it is set up, generically:

1. **Every firing is a fresh session** with the complete instruction (it cannot assume an earlier conversation): what
   to do, on which branch, what to check and when to stop.
2. **It starts like any session**: reads the log, `git fetch`, brings in the protected branch and runs
   `python3 .claude/gw/scripts/doctor.py` and the `check`. If something is red before it touches anything, it notes
   that in the log and stops.
3. **It works on its own branch** (`claude/weekly-<date>`), with commits and pushes as usual and the log up to date.
4. **To the protected branch, per the configuration** ([config](config.md)):
   - `pushToProtected: pr`: it opens a pull request; the PR hook and CI stand guard and a person decides.
   - `direct`: it may push to the protected branch **only if the review mark covers the code** (`pre-push` requires it
     and fails closed). If the task changes code without review, it does not push: it leaves the branch with its log
     for a person to review. A `content`-only change needs no mark (that is why `content` holds no scripts nor
     instructions for agents).
5. **It ends with a short report** in the log: what it did, what it left pending and the next step.

The task's brief (its runbook under `docs/`, or the saved prompt) runs with nobody watching: it stays out of
`content` or is reviewed as code, and every change to it is reviewed before the task follows it
([`REVIEW.md`](../../templates/en/REVIEW.md)).

Authorisation: a task that pushes to the protected branch with nobody present deserves to be written as a rule in
`AGENTS.md`, so it is on record who allowed it.

## Two accounts relaying

Two accounts (or two people, or a local session and a cloud one) work the same project in turns and sometimes at the
same time.

- **Each session, its own branch.** Two sessions at once never push to the same one. If the log's branch is already
  in use, create `claude/<topic>` from it and write its row in the log.
- **Row-based log** (`"logRows": true`): each branch writes only in its "Current task · `<branch>`" row, at most 600
  characters. `pre-push` rejects touching another branch's row or a shared one; for a shared one (e.g. adding your
  branch to "Working branches"), `BITACORA_COMPARTIDA=1 git push`.
- **Merge, never rebase**, at the start of every task (`git fetch origin <protected>` and `git merge
  origin/<protected>`): branches are pushed. Their work returns to the main branch by `git merge` before the PR.
- **On stop**, the `Stop` hook (`before-stop.py`) does not let a session finish with unpushed commits or with
  changes the log does not mention; if it cannot check (no git, no config), it warns instead of blocking. While a
  `pre-push` is running (its `gw-push-in-progress.<pid>` marker in that worktree's git dir, with a live pid, under an hour old and
  the current `HEAD` sha among the local shas it lists) it does not block either: it warns that this commit is being
  pushed and not to push again (two concurrent pushes race); wait and check `git status -sb`. A marker of another
  branch or of an older `HEAD` (commits made after the push started), with a dead pid, too old or unreadable blocks
  as usual. Untracked files
  under `.claude/worktrees/` (Claude Code's isolated worktrees) do not count as uncommitted changes.
- **On touching the workflow's configuration**, the `PreToolUse` hook `config-guard.py` asks the person before
  `.claude/settings.json`, `.claude/gw.json`, `.githooks/`, `.claude/gw/scripts/` or the profiles folder
  (`profiles.dir`, by default `.claude/gw/profiles/`) are edited (with `Edit`, `Write` or
  a `Bash` command that writes there; also `.claude/settings.local.json` and the same paths under `.claude/worktrees/`;
  git commands that rewrite the tree —`merge`, `checkout`, `switch`, `reset --hard`, `stash pop`, `rebase`,
  `cherry-pick`, `revert`, `apply`— ask only if they would change one of those paths, or if it cannot work that out; `stash` and `clean -f` too when they would touch something protected, and git aliases are followed one level, with `!` or chains asking). `pull` always asks (what it merges is not known until its `fetch`: better `git fetch` and then `git merge`), and so do `am`, `bisect`, `checkout-index`, `read-tree -u` and `stash branch`. A `find` that deletes or writes from the project folder asks unless it only filters with `-name`/`-iname` and no protected name matches. Limits: `fetch && merge` in one command is judged before the `fetch`; with uncommitted changes in a protected path it may ask needlessly (false positive); and a session opened inside a worktree does not protect the main repo's `.claude`. A `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_CONFIG*` or `GIT_COMMON_DIR` assigned or exported anywhere in the command (also inside `sh -c`) makes every tree-rewriting git call in it ask. Not watched: `clean -i`, `worktree add`, `find -exec sh -c`, `xargs rm` and aliases more than one level deep. If it cannot read the event it asks too. To regenerate the applied copy:
  `python3 scripts/apply.py .`.
  It also asks before `profile.py new|assign|role` runs, since they write `.claude/gw.json` or a profile.
- **When dealing work to subagents**, the `PreToolUse` hook `subagent-cap.py` counts the session's `Agent`/`Task`
  calls and, at `subagentCap` (30 by default) and every 10 after, asks the person to check they are not looping
  (`gw-opt-tokens`); it never blocks. If the call has no `model` (`inherit` does not count) and the `subagent_type` does not set its own in
  `.claude/agents/`, the same hook warns that the subagent may run on the session's model and to pick one with
  `gw-selector`; the warning arrives with the tool result, so it serves the next calls (a warning, not a block).
- **When reading**, the `PreToolUse` hook `whole-read.py` warns (without blocking) that a `Read` with no `offset`,
  `limit` or `pages` takes whole the log, its archive or a file under `recordsDir` of more than `wholeReadWarnBytes`
  (20000 by default, `0` = do not warn), and points to `recover.py --state` or to `grep -n` and Read with
  `offset`/`limit`. It also watches Bash: `cat` and the like, and (E85) a range of the log or a `roadmapFiles` file
  (`sed -n 1,80p`, `head -n 80`) longer than `wholeReadShortLines` (40 by default), pointing to `recover.py --state` or
  `roadmap.py show <id>`; a shorter range (`sed -n 1,20p`) says nothing.
- **On start**, the new session reads the log and checks that the last commit matches what it says; it does not ask
  where things stood. After a `/clear` or compaction, `recover.py --state` reminds it.
- When the branch closes, `handoff.py close-row <branch>` leaves its row as "merged, branch finished" so the
  protected branch does not inherit a stale "Next". With a task id that has a record (`docs/tasks/<id>.md`),
  `close-row <id>` closes the **task**: it refuses, listing every reason, if an `Acceptance` box is unticked or names
  no test (`tests/test_X.py::Class` or a `== section` of `check`, in backticks) or if `Verification` lacks an existing
  commit and a command; when all is in order it marks its row in `roadmapFiles` done. If the name is both a branch
  and an id, the record's existence decides (`--branch <branch>` forces the branch).
- **With `logRows`, your own row mid-task:** `handoff.py set-row "text"` rewrites the current branch's row (`--branch
  <branch>` for another) without closing it, with the 600-character limit checked and nothing written if the row is
  missing (`--create` adds it under the last branch row), the text is empty or spans more than one line. And the `pre-commit` runs `handoff.py own-row --staged`: if
  the staged log changes another branch's row or a shared row, the commit stops (before, only the `pre-push` saw it,
  with the commit already made); on a detached HEAD it warns and passes, and for a shared row on purpose,
  `GW_SHARED_LOG=1 git commit` and, when pushing, `GW_SHARED_LOG=1 git push` (the `pre-push` checks the commit again).
- **A short log, with or without `logRows`:** `handoff.py check --strict` fails if a cell of the state table passes
  800 characters or if "Done (last 5)" has more than 5 items, badly numbered or glued on one line (without
  `--strict` it only prints `WARNING:`). `handoff.py done "text"` adds the `1.` item with the date, renumbers and
  drops the extra ones, leaving the rest of the file alone. If the log passes `logSize` characters, `check` warns and
  `handoff.py archive` moves the "Pending" items of versions already published to `logArchive` (`--dry-run` only
  shows what it would move); after a compaction, `recover.py` returns only the first section.

## A local session that cannot create PRs

Some environments (a laptop without `gh`, a console) let the session work and push branches but not create the PR.
Split it like this:

1. The local session finishes the work and passes review (`/code-review`, and a `retro` if configured). Then it
   writes the PR description with the `pr` skill into `docs/records/pr/<branch>.md`.
2. In its log row it leaves **"PR ready"** with the title, and pushes **everything in the last commit** of the
   branch.
3. A **cloud session** (with a GitHub tool) checks that nothing comes after that commit (`git log
   <commit>..origin/<branch>` is empty), runs `bash .claude/gw/scripts/reviewed.sh` to leave the mark of the same
   commit, creates the PR with that description, and follows CI and, when the person confirms, the merge.

The PR hook blocks creating or merging without the mark of the same commit, so a slip (something pushed after "PR
ready") shows up as a block, not as unreviewed code.

## Social content

Two skills prepare, **without publishing**, posts about the project: `gw-media-content` proposes up to 10 (post type, hook,
networks, facts with their source) and `gw-media-content-now` produces one piece in a dated folder: one file per channel
and language, plus the images. Starting networks: X, Reddit, LinkedIn and Discord; the project may declare others
(*extra channels*). Per-network limits live in `rules.json`, marked `P` (verified), `S` (per the source) or `NV` (not
verified: the skill says so when a proposal leans on one). The person publishes; no skill does.

They need Python 3 and git for the figures (`figures.py`). Rendering images (`render.mjs`) also needs Node with Playwright
and ImageMagick with WebP; `check.py` runs without them, and **CI does not cover the real render** (its tests use a
stand-in except where Chromium is present). If the project has the skill's note or folder, `doctor.py` warns about
whatever is missing (`media tools`).

Without a project note the defaults apply (and it is said once). To change them, `.claude/gw/gw-media-content.md`, one
`key: value` line per item (the keys are those of the table in `skills/gw-media-content/note.md`, in English); the
workflow neither creates nor overwrites it. An *extra channel* is declared with `limit: N` (checked with
`--limit <channel>=N`) or with `format: own` and `template: <path>` (its file is consumed by another system;
checked with `--own-format <channel>`). The `web` channel is the project's own website: `web.md` holds a JSON
block with `status` (`draft` until the person writes `ready`), `date`, the text per language (`text`) and an optional
wall entry (`wall`) with its images; the site may have more languages than the piece (`Web languages`, passed with
`--web-languages`). In `0.x`, `web.md` carries every key twice, with the same value: the English one and the old Spanish one
(`estado`, `fecha`, `texto`, `muro`...), so a website that reads the old ones does not break; `check.py` fails when they differ and
the Spanish ones are removed in `1.0`. A generic example:

```
Folder: docs/media
Languages: es, en
Channels: x, reddit, linkedin, discord, web
Web languages: es, gl, en
Extra channels:
- mastodon: limit: 500; tone: friendly
- portal: format: own; template: docs/media/portal.json
Palette: --background #101418; --accent #4cc38a
Screenshots: start the app (npm run dev), open /panel, capture the window at 1280x720
Task prefixes: INS,FLU   (passed to check.py --task-prefixes)
Reddit: r/example, rules pasted by the person on 2026-10-25: "no self-promotion more than once a month; tag [Project]"
```

## What a double tests, the real thing also tests

A component that the tests replace with a double (fake, mock, stub) also gets a **smoke test against the real
thing**: the double only repeats what its author believed about the real one, so it misses a contract that changes, an
argument the real one rejects or a format it returns differently. The smoke test starts the real component and makes
one end-to-end call. If the real one is missing (tool, service, credential), it is skipped locally with the reason; in
CI, it fails.

## In CI, the install fails in its own step

The script that installs or prepares the environment (dependencies, tools, a test database) runs in a CI step of its
own, before the tests step, not hidden inside it. An install failure then shows as what it is, with its output, and not
as a red test that sends you looking where the fault is not. The `templates/github/check.yml` template already does
this: the `Install` step (`ciInstall`, else `install`) comes before the `Check` step.

## Front tests

For a project with a web front end: Stylelint, layout, accessibility and screenshots with Playwright, deterministic and
with no paid services (E5, E7). The design rules are written as data and the workflow generates the rules and the
matrix from it.

1. **Tokens:** a JSON in the W3C Design Tokens format (groups, leaves with `$value` and `$type`, aliases
   `{group.token}`), with a group of breakpoints in `px`. `front.tokens` in `.claude/gw.json` points at it; without it
   nothing runs ([config](config.md)).
2. **Template:** copy the workflow's `templates/front/` into the `front.dir` folder and keep **inside** it everything
   that imports `@playwright/test`, axe or Stylelint: `node_modules` is linked only there (Q-38). The packages are
   installed outside the tree: `python3 .claude/gw/scripts/front.py install --browsers chromium`.
3. **Generate:** `front.py generate` writes `tokens.css`, `_tokens.scss`, the Stylelint rules and the Playwright
   projects; declare them in `generated` so the check compares them.
4. **When it runs:** the `pre-push`, `front.py run fast` (no screenshots, main breakpoints); the closing check
   (`scripts/check.sh`) and the template's CI, `front.py run full` (everything, the whole matrix). `run full` only on
   Linux or with Docker: on macOS without Docker it refuses, never a false green.
5. **Baselines:** the `@visual` tests compare against screenshots taken on Linux with the pinned Playwright;
   `doctor.py` warns of baselines from another platform or version and of large ones outside Git LFS.

## Harvesting improvements back

The workflow learns from the projects that use it. There are two halves:

- **The project pushes.** A `retro` that finds a **general** improvement (to a skill, script, template or `AGENTS.md`
  rule) does not patch the local copy, which the next update would overwrite: it proposes it to the workflow, as an
  issue or PR on this repo, or leaves it in the retro file under a `## For Galivelop-workflow` heading (or
  `## Para Galivelop-workflow`).
- **The workflow pulls.** From this repo, the `gw-harvest` skill walks the connected projects that have
  `.claude/gw.json`. The mechanical part is `python3 scripts/harvest.py <project>...` (edited workflow copies, new
  skills, retro sections, commits since the last harvest); the agent only decides what is general and writes
  `docs/proposals/YYYY-MM-DD-<repo>.md`. **It never applies anything without confirmation**: what is approved goes in
  as a normal change with a CHANGELOG entry and a new version ([contributing](contributing.md)).

Projects are read, never modified, from the session that harvests.
