# Release de GitHub `v0.11.0` (textos)

- **Etiqueta:** `v0.11.0`, sobre `25958268`, el commit de `main` de la fusión del PR #6 (2026-12-14; CI en verde en Linux y macOS, este tras relanzar el job).
- **Título:** el bloque de abajo.
- **Cuerpo:** el segundo bloque. La entrada completa está en el CHANGELOG.
- **Publicada:** 2026-12-14, 09:26 UTC, por `release.yml` al subir la etiqueta (Linux y macOS en verde); el cuerpo se sustituyó
  después con `gh release edit` por el bloque de abajo.
  <https://github.com/Zeldris/Galivelop-workflow/releases/tag/v0.11.0>

```text
Galivelop-workflow v0.11.0
```

````markdown
## Galivelop-workflow v0.11.0 — 2026-12-09

**ES** · [English below](#en)

Menor de la recogida de la `0.11` (19 proyectos): arreglos de `apply.py --update`, ganchos de aviso, fusión y tests,
y GitHub Actions solo en el PR a `main`. Es la última menor antes de la `1.0.0`, que será la versión base; lo que
quedaba abierto de la `0.11` pasa a su roadmap.

### Al actualizar

- `apply.py --update` se niega en la rama protegida salvo con `--allow-protected`: actualiza desde una rama de trabajo.
- GitHub Actions corre solo en el PR a `main` y en la etiqueta (`ciOnPush: false`); en el resto de ramas, el CI local
  con `python3 scripts/ci-local.py --record`.
- `releaseCheckBranches` acepta las ramas de versión `v/<x.y.z>`.

### Cambios

- Recogida de la `0.11` (E168): 19 proyectos, propuestas P1-P11 aprobadas.
- `apply.py --update` y avisos (E169, E170): «solo cambia la marca» también en `.gw-new`, bitácora y
  `.claude/gw/*.md`; `--summary` con `--update`; `.gitignore` sin líneas duplicadas; `doctor.py` y `apply.py`
  coherentes sobre el matcher antiguo de `review-before-main`.
- Skills (E171): `gw-update` usa `worktree add --detach` y delega el clon y el CHANGELOG en un subagente;
  `gw-selector` nombra las notas `.claude/gw/<skill>.md` y gana «Before the protected branch».
- Fusión e ids (E172, E173): `merge-branch.sh` trata el ledger de métricas como `merge-main.py`; `handoff.py next-id`
  saca el id de `docs/tasks/` sin `plan`.
- Ganchos de aviso (E174): `other-repo-read.py` calla dentro del clon del flujo y `whole-read.py` no toma por lectura
  los argumentos de `git add/rm/mv/commit`.
- Tests con rastro (E175, E177, E179): el registro de `related-tests.sh` y del `pre-push` se conserva si fallan, con los
  `FAIL:`/`ERROR:` al final; el tramo E22 de `tests/check.sh` arranca con señales por defecto también en macOS, y la
  batería de `tests/check.sh` (el CI) no lanza mantenimiento de git en segundo plano.
- Rama de versión y CI (E176, E178): ramas `v/*` en `releaseCheckBranches`; Actions solo en el PR a `main` y en la
  etiqueta; `gw-opt-tokens` mide desde la base de la rama.

---

<a id="en"></a>

**EN**

Minor from the `0.11` harvest (19 projects): fixes to `apply.py --update`, warning hooks, merge and tests, and GitHub
Actions only on the PR to `main`. It is the last minor before `1.0.0`, which will be the base version; what was still
open in `0.11` moves to its roadmap.

### When updating

- `apply.py --update` refuses to run on the protected branch unless `--allow-protected`: update from a work branch.
- GitHub Actions runs only on the PR to `main` and on the tag (`ciOnPush: false`); on every other branch, the local CI
  with `python3 scripts/ci-local.py --record`.
- `releaseCheckBranches` accepts the `v/<x.y.z>` version branches.

### Changes

- `0.11` harvest (E168): 19 projects, proposals P1-P11 approved.
- `apply.py --update` and warnings (E169, E170): "only the mark changes" also for `.gw-new`, the log and
  `.claude/gw/*.md`; `--summary` with `--update`; `.gitignore` without duplicate lines; `doctor.py` and `apply.py`
  agree on the old `review-before-main` matcher.
- Skills (E171): `gw-update` uses `worktree add --detach` and delegates the clone and the CHANGELOG to a subagent;
  `gw-selector` names the `.claude/gw/<skill>.md` notes and gains "Before the protected branch".
- Merge and ids (E172, E173): `merge-branch.sh` treats the metrics ledger like `merge-main.py`; `handoff.py next-id`
  reads the id from `docs/tasks/` without `plan`.
- Warning hooks (E174): `other-repo-read.py` stays quiet inside the workflow clone and `whole-read.py` does not count
  the arguments of `git add/rm/mv/commit` as a read.
- Tests leave a trace (E175, E177, E179): the `related-tests.sh` and `pre-push` log is kept when they fail, with
  `FAIL:`/`ERROR:` last; the E22 stretch of `tests/check.sh` starts with default signals also on macOS, and the
  `tests/check.sh` suite (the CI) runs no background git maintenance.
- Version branch and CI (E176, E178): `v/*` branches in `releaseCheckBranches`; Actions only on the PR to `main` and
  on the tag; `gw-opt-tokens` measures from the branch base.
````
