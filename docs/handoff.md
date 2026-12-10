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
| Siguiente paso | **`0.11` en obra** (2026-12-09): versión `v/0.11.0`, trabajo `harvest/0.11` (flujo: trabajo → PR → `v/<x.y.z>` → PR → `main`). Aprobado: P1-P4, P5a, P6c, P7a-b, P8a-c, P9, P11 de `docs/proposals/2026-12-09-harvest-0.11.md` (E168). **E169-E176 hechas (E170: `236003b0`); E169 revisada (`86e9abc3` + arreglos `c8dc9b3d`)**; CHANGELOG `0.11.0` escrito (2026-12-09); `update-state` de los 19 hecho por el usuario en local (`741daa49`, 2026-12-10); PR #2 a `harvest/0.11` abierto (2026-12-10): Ubuntu y check local en verde; **macOS falló dos veces (69d8c581 y 2278120b) en los mismos 6 tests de interrupción/SIGINT** (`sleep 30` corre entero, como si SIGINT se ignorase; la misma imagen `macos-26-arm64 20261130` pasó en `v0.10.2`; el diff no toca señales, causa sin hallar). Sin resolver: no se sustituye por «solo en local» sin que lo confirme el usuario. El alias privado de `private-project-1` está solo en `.claude/gw.local.json`; `stash@{0}` se puede soltar |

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

1. 2026-12-09 — E176: `releaseCheckBranches` acepta `v/*` por defecto (junto a `version/*`); `versionBranch` es de E157 (P11)
2. 2026-12-09 — E175: los tests dejan rastro: registro del `pre-push` y de `related-tests.sh` en `gw/test-logs` (`testLogKeep`), nombres `FAIL:`/`ERROR:` tras el `tail` (`checkFailNames`) y nota de `red-without-fix.sh` con tests en línea (P8a-c)
3. 2026-12-09 — E174: `other-repo-read.py` no avisa dentro del clon del flujo (`workflowClone`/`workflowCloneAlso`) y `whole-read.py` no toma por lectura los argumentos de `git add/rm/mv/commit` en una orden que no puede partir (P7a-b)
4. 2026-12-09 — E173: `handoff.py next-id` saca el id de `docs/tasks/<id>.md` cuando `gw.json` no tiene `plan` (P6c)
5. 2026-12-09 — E172: `merge-branch.sh` trata el ledger como `merge-main.py`: lo commitea solo antes de fusionar y traspasa el ledger sucio del worktree del subagente antes de quitarlo (P5a)

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
