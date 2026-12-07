# Release de GitHub `v0.10.2` (textos)

- **Etiqueta:** `v0.10.2`, sobre el commit de `main` de la subida del 2026-12-07 (el sha se pone al subir).
- **Título:** el bloque de abajo.
- **Cuerpo:** el segundo bloque. La entrada completa está en el CHANGELOG.
- **Publicada:** pendiente. La publica el usuario con el agente desde una sesión local (decisión del 2026-12-07; el
  proxy de la nube rechaza la creación de la release): subir la etiqueta `v0.10.2` (`release.yml` crea la release) y
  luego ponerle este cuerpo con `gh release edit v0.10.2 --notes-file <archivo con el bloque>`.

```text
Galivelop-workflow v0.10.2
```

````markdown
## Galivelop-workflow v0.10.2 — 2026-12-07

**ES** · [English below](#en)

Parche de la `0.10`: arreglos de la recogida de la `0.10.2` (19 proyectos), de la revisión de sus bloques y de su
retro, más la integración opcional con GVSDealer.

### Al actualizar

- `gw-update` migra solo las claves `wholeReadPaths` y `readPointers` de `.claude/gw.json`; revisa el diff.
- La integración con GVSDealer (clave `gvsd`) viene apagada: no hace nada hasta que pongas `"enabled": true`.

### Cambios

- Guarda de alcance en el `commit-msg` (E126) y arreglos de pruebas y CI (E130-E133).
- Recogida (E129, E134, E149): `state.json` solo con el alias de los repos privados; propuestas P1-P23 fusionadas.
- Revisión y subida (E135, E140, E145): `review-scope.py` no cuenta lo traído de `main`; `push.sh` acepta un remoto
  descendiente y deja `push: ok` al final.
- Cierre de turno y fusión (E136, E137, E150-E154): menos avisos falsos de `before-stop.py` y `merge-main.py`; un
  árbol cuyo único cambio es el ledger no frena `reviewed.sh` ni `check.sh`; alarma de arranque que mide solo la parte
  controlable.
- `gw-update` y skills (E138, E141, E142, E146): `gw-worker` y `changelog.py` en `gw-update`; una sola vía para
  `gw-reviewer` y `/code-review`; plantilla del encargo del dealer.
- Ganchos e instalación (E139, E143, E144): `review-before-main` guarda cualquier servidor MCP de GitHub;
  `handoff.py next-id` lee todas las ramas; `--init` ignora `__pycache__/` y `.claude/worktrees/`.
- GVSDealer opcional (E166): `scripts/gvsd.py inbox` muestra el Buzón al iniciar la sesión; nunca bloquea.
- Cierre de la versión (E165, E167): el MMC se descarta (lo cubre galivelop-ade) y la `1.0.0` pasa a ser la versión
  base; `version.py --release` avisa de que hay que commitear antes.

---

<a id="en"></a>

**EN**

Patch of `0.10`: fixes from the `0.10.2` harvest (19 projects), the review of its blocks and its retro, plus the
optional GVSDealer integration.

### When updating

- `gw-update` migrates only the `wholeReadPaths` and `readPointers` keys of `.claude/gw.json`; review the diff.
- The GVSDealer integration (`gvsd` key) ships off: it does nothing until you set `"enabled": true`.

### Changes

- Scope guard in the `commit-msg` (E126) and test and CI fixes (E130-E133).
- Harvest (E129, E134, E149): `state.json` holds only the alias of private repos; proposals P1-P23 merged.
- Review and push (E135, E140, E145): `review-scope.py` does not count what a merge of `main` brought in; `push.sh`
  accepts a descendant remote and prints `push: ok` last.
- Turn end and merge (E136, E137, E150-E154): fewer false warnings from `before-stop.py` and `merge-main.py`; a tree
  whose only change is the ledger no longer blocks `reviewed.sh` or `check.sh`; a startup alarm that measures only
  the controllable part.
- `gw-update` and skills (E138, E141, E142, E146): `gw-worker` and `changelog.py` in `gw-update`; one route for
  `gw-reviewer` and `/code-review`; dealer brief template.
- Hooks and install (E139, E143, E144): `review-before-main` guards any GitHub MCP server; `handoff.py next-id` reads
  every branch; `--init` ignores `__pycache__/` and `.claude/worktrees/`.
- Optional GVSDealer (E166): `scripts/gvsd.py inbox` shows the Inbox at session start; it never blocks.
- Version close (E165, E167): the MMC is dropped (galivelop-ade covers it) and `1.0.0` becomes the base version;
  `version.py --release` warns that you must commit first.
````
