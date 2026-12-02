# Release de GitHub `v0.10.1` (textos)

- **Etiqueta:** `v0.10.1`, sobre `1698d96b`, el commit de `main` de la subida del 2026-12-02.
- **Título:** el bloque de abajo.
- **Cuerpo:** el segundo bloque. La entrada completa está en el CHANGELOG.
- **Publicada:** 2026-12-02 22:49 UTC, por `release.yml` al subir la etiqueta; luego se le puso el cuerpo de abajo con `gh release edit`.

```text
Galivelop-workflow v0.10.1
```

````markdown
## Galivelop-workflow v0.10.1 — 2026-12-02

**ES** · [English below](#en)

Parche de la `0.10`: arreglos de la recogida de la `0.10`, de la revisión del bloque y de su retro.

### Al actualizar

- Antes de la primera subida a `main`, crea la lista local de nombres privados con
  `python3 .claude/gw/scripts/private-check.py --init-local` y complétala (en la nube, su texto JSON va en la
  variable `GW_LOCAL_JSON`); `doctor.py` y el inicio de sesión avisan si falta.

### Cambios

- Otros repos desde la nube (E105): un subagente clona el otro repo en el scratchpad, en vez de `add_repo` en la
  sesión principal.
- `ci-status.py --wait` (E108) espera a un CI pendiente y sale con su resultado (`ciWaitTimeout`, `ciWaitInterval`);
  tras cada subida, `push.sh` dice cómo quedó el CI de la anterior (E117).
- `gw-update` (E100, E113): trae la etiqueta con `--tags --prune`, crea la fila de rama que falta y avisa de los
  `.gw-new` que solo cambian saltos de línea.
- Lista local de nombres privados (E114): `private-check.py --init-local` y avisos en `doctor.py` y al iniciar.
- Roadmap (E115, E123, E125): `roadmap.py list` de lo abierto de todas las versiones y de las filas destinadas a una;
  `version.py --release` falla con una fila abierta de la versión; `whole-read.py` deniega `sed -i` sobre el roadmap.
- Revisión y reparto (E116, E122): `reviewed.sh` exige que un barrido de la retro liste sus leves; el trabajo con
  código va por defecto a un `gw-worker`.
- Arreglos de la recogida (E98-E104) y barridos (E95, E119, E121): `review-scope.py --trivial`, la guarda de `main`
  con `push_files`, el gancho `Stop`, `scope-guard.py`, los avisos de `Session:`, `apply.py` y otros.
- Plantilla de `AGENTS.md` más corta (E118) y CI de este repo con macOS solo en PR y etiquetas (E120).

---

<a id="en"></a>

**EN**

Patch of `0.10`: fixes from the `0.10` harvest, the block's review and its retro.

### When updating

- Before the first push to `main`, create the local list of private names with
  `python3 .claude/gw/scripts/private-check.py --init-local` and fill it in (in the cloud, its JSON text goes in the
  `GW_LOCAL_JSON` variable); `doctor.py` and the session start warn when it is missing.

### Changes

- Other repos from the cloud (E105): a subagent clones the other repo in the scratchpad instead of `add_repo` in the
  main session.
- `ci-status.py --wait` (E108) waits for a pending CI and exits with its result (`ciWaitTimeout`, `ciWaitInterval`);
  after each push, `push.sh` reports the CI of the previous one (E117).
- `gw-update` (E100, E113): fetches the tag with `--tags --prune`, creates the missing branch row and flags `.gw-new`
  files that only change line breaks.
- Local list of private names (E114): `private-check.py --init-local` and warnings in `doctor.py` and at session start.
- Roadmap (E115, E123, E125): `roadmap.py list` of what is open in every version and of the rows bound for one;
  `version.py --release` fails on an open row of the version; `whole-read.py` denies `sed -i` on the roadmap.
- Review and dealing (E116, E122): `reviewed.sh` requires a retro sweep to list its minors; work with code goes to a
  `gw-worker` by default.
- Harvest fixes (E98-E104) and sweeps (E95, E119, E121): `review-scope.py --trivial`, the `main` guard with
  `push_files`, the `Stop` hook, `scope-guard.py`, the `Session:` warnings, `apply.py` and more.
- Shorter `AGENTS.md` template (E118) and this repo's CI with macOS only on PRs and tags (E120).
````
