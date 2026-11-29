# Release de GitHub `v0.10.0` (textos)

- **Etiqueta:** `v0.10.0`, sobre `3baa570`, el commit de `main` de la subida del 2026-11-29.
- **Título:** el bloque de abajo.
- **Cuerpo:** el segundo bloque. La entrada completa está en el CHANGELOG.
- **Publicada:** 2026-11-29: la etiqueta la subió esta sesión, `release.yml` creó la release y el cuerpo se cambió por este con `gh release edit`.

```text
Galivelop-workflow v0.10.0
```

````markdown
## Galivelop-workflow v0.10.0 «Estable» — 2026-11-29

**ES** · [English below](#en)

Versión «Estable»: solo correcciones y revisiones, sin funciones nuevas. Lo que no entró pasa a la `0.10.1` y a la
`0.11`.

### Al actualizar

- La skill `wayfinder` pasa su carpeta de `docs/mapas/` a `docs/maps/`. En un proyecto que ya tenga mapas:
  `git mv docs/mapas docs/maps`.
- Un `metrics.ledger` absoluto o con `..` ya no pasa `config.py validate` y los ganchos se paran con ese mensaje:
  mueve el archivo dentro del repo y pon su ruta en `.claude/gw.json`.

### Cambios

- Revisión de la documentación (E8, E31): 49 hallazgos en `docs/records/docs-review-E8.md`; los 12 mecánicos,
  aplicados.
- Seguridad (E28): `apply.py` no escribe ni borra a través de enlaces; `careful.py` y la guarda de PR antes de `main`
  cubren más formas de las órdenes (abreviaturas, refspecs, `gh`, `curl`, alias, la API) y fallan cerradas ante lo
  ilegible; acciones de CI fijadas por SHA, permisos de solo lectura y checkout sin token; `protectedBranch` tiene
  que ser un nombre de rama válido y los fetch van con `--`; el ledger de métricas, siempre dentro del repo.
- Anonimización (E29): `private-check` detecta sesiones, rutas e IP privadas; el `pre-push` revisa también etiquetas
  y nombres de ref; registro `docs/records/anonymization-review-E29.md`.
- Valores configurables (E30): límites de tiempo de guardianes y `doctor`, `runnableCommands`, `releaseTagPattern`,
  `protectedBranch` y otras listas y avisos pasan a `.claude/gw.json`, explicados en `docs/es/config.md`.
- Barridos de leves (B43, B62, B63, D180, D181): `trace.py`, `whole-read.py`, `config.py validate`, el aviso de
  `findingsWords` y el defecto de `checkCacheIgnore`.

---

<a id="en"></a>

**EN**

"Stable" release: fixes and reviews only, no new features. What did not make it moves to `0.10.1` and `0.11`.

### When updating

- The `wayfinder` skill moves its folder from `docs/mapas/` to `docs/maps/`. In a project that already has maps:
  `git mv docs/mapas docs/maps`.
- An absolute `metrics.ledger`, or one with `..`, no longer passes `config.py validate` and the hooks stop with that
  message: move the file into the repo and set its path in `.claude/gw.json`.

### Changes

- Documentation review (E8, E31): 49 findings in `docs/records/docs-review-E8.md`; the 12 mechanical ones applied.
- Security (E28): `apply.py` neither writes nor deletes through links; `careful.py` and the PR guard before `main`
  cover more command forms (abbreviations, refspecs, `gh`, `curl`, aliases, the API) and fail closed on unreadable
  input; CI actions pinned by SHA, read-only permissions and checkout without a token; `protectedBranch` must be a
  valid branch name and fetches use `--`; the metrics ledger always lives inside the repo.
- Anonymization (E29): `private-check` detects sessions, paths and private IPs; `pre-push` also checks tags and ref
  names; record `docs/records/anonymization-review-E29.md`.
- Configurable values (E30): guard and `doctor` timeouts, `runnableCommands`, `releaseTagPattern`, `protectedBranch`
  and other lists and warnings become `.claude/gw.json` keys, explained in `docs/es/config.md`.
- Minor sweeps (B43, B62, B63, D180, D181): `trace.py`, `whole-read.py`, `config.py validate`, the `findingsWords`
  warning and the `checkCacheIgnore` default.
````
