# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El plan está en [`docs/plan.md`](plan.md)
> ([English](plan.en.md)).

## Estado actual

| Campo | Valor |
|---|---|
| Rama | **`ccr-96d7a385-yx2p8o`** (sesión 2026-12-09; con `harvest/0.11` y `ccr-d1e2d496-0vzck8` fusionadas; el trabajo de la `0.11` se sube aquí y va a `harvest/0.11` por PR). `main` = `ea99a600` = **`0.10.2`** |
| Check | `bash tests/check.sh` en verde en local. **El CI sí arranca** (2026-11-01, repo público). |
| Fase en curso | **6 cerrada**. Próxima: **7. Rodaje etapa 1** |
| Último punto estable | **`0.10.1` en `main`** (`1698d96b`, 2026-12-02; las tres fases hechas, `reviewed.sh` y subida; etiqueta `v0.10.1` sobre ese commit). Release de GitHub `v0.10.1` publicada (2026-12-02 22:49 UTC, por `release.yml`, con el cuerpo de `docs/records/release-v0.10.1.md`; el job de macOS se canceló una vez por la cola de runners y se relanzó) |
| Siguiente paso | **`0.11` en obra** (2026-12-09): versión `v/0.11.0`, trabajo `harvest/0.11` (flujo: trabajo → PR → `v/<x.y.z>` → PR → `main`). E168-E176 hechas, CHANGELOG `0.11.0` escrito y `update-state` de los 19 hecho por el usuario (`741daa49`). PR #2 a `harvest/0.11` abierto y **CI en verde (Ubuntu y macOS) en 9b17371e** tras el arreglo E177 (`scripts/exec-default-signals.py`; macOS había fallado en 6 tests de SIGINT del tramo E22). **E178 (2026-12-10, usuario): GitHub Actions solo en el PR a `main` (de `v/X.Y.Z`) y en la etiqueta; el resto, CI local** (`check.yml` sin `push`, `pull_request` con `branches: [main]`, `ciOnPush: false`, `AGENTS.md` al día; tests relacionados del CI en curso al commitear). `/code-review` del bloque hecho: 10 hallazgos (5 importantes: related-tests.sh:70 tubería a tee, exec-default-signals.py:20 SIGPIPE/SIGXFSZ heredadas, other-repo-read.py:211 worktree de gw-update, apply.py:695 `matcher_contains` sin anclar, merge-branch.sh:253 spike con ledger sucio; leves: merge-branch.sh:265 y :261, check-green.sh:386, pre-push:345, handoff.py:911). Falta: arreglarlos con `gw-worker` (A: 1,7,8; B: 2,3,4; C: 5,6,9,10) y commit `Findings: 10`, fusionar el PR #2 con confirmación del usuario y seguir a `v/0.11.0`. El alias privado de `private-project-1` está solo en `.claude/gw.local.json`; `stash@{0}` se puede soltar |

### Fases

- [x] 0. Verificar (2026-10-21)
- [x] 1. Esqueleto (2026-10-21)
- [x] 2. Skills (2026-10-21)
- [x] 3. Ganchos y scripts (2026-10-22; CI en verde en Linux y macOS)
- [x] 4. Plantillas y aplicación (2026-10-22)
- [x] 5. Piloto: Portal-Galivelop (2026-10-22; cerrada con el usuario)
- [x] 6. Piloto: Tarkor e instalador (2026-10-23; private-project-1, en la Fase 8)
- [ ] 7. Rodaje etapa 1
- [ ] 8. Instalador sin IA (etapa 2)
- [ ] 9. Plugin y npm
- [ ] 10. Lanzamiento (antes «Público»; plan §9, A7)

## Para la próxima publicación

**Política de versiones** (usuario, 2026-11-01, plan §7): solo la última menor publicada recibe parches (hoy la `0.9`);
los evolutivos van a la siguiente menor que no esté en obra (`docs/roadmap.md`). Cada versión se publica en este repo
(público), a lo sumo una al día. La sesión en la nube no puede subir etiquetas (403 del proxy): la release, a mano o
desde una sesión local.

## Hecho (5 últimas)

1. 2026-12-10 — E177: el tramo E22 arranca con SIGINT/SIGQUIT por defecto (exec-default-signals.py); macOS del PR #2 en verde (2026-12-10)
2. 2026-12-09 — E176: `releaseCheckBranches` acepta `v/*` por defecto (junto a `version/*`); `versionBranch` es de E157 (P11)
3. 2026-12-09 — E175: los tests dejan rastro: registro del `pre-push` y de `related-tests.sh` en `gw/test-logs` (`testLogKeep`), nombres `FAIL:`/`ERROR:` tras el `tail` (`checkFailNames`) y nota de `red-without-fix.sh` con tests en línea (P8a-c)
4. 2026-12-09 — E174: `other-repo-read.py` no avisa dentro del clon del flujo (`workflowClone`/`workflowCloneAlso`) y `whole-read.py` no toma por lectura los argumentos de `git add/rm/mv/commit` en una orden que no puede partir (P7a-b)
5. 2026-12-09 — E173: `handoff.py next-id` saca el id de `docs/tasks/<id>.md` cuando `gw.json` no tiene `plan` (P6c)

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
