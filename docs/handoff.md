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
| Siguiente paso | **`0.11` en obra** (2026-12-09): versión `v/0.11.0`, trabajo `harvest/0.11` (flujo: trabajo → PR → `v/<x.y.z>` → PR → `main`). Aprobado: P1-P4, P5a, P6c, P7a-b, P8a-c, P9, P11 de `docs/proposals/2026-12-09-harvest-0.11.md` (E168). **E169, E170 y E171 hechas (E170: `236003b0`); E169 revisada (`86e9abc3` + arreglos `c8dc9b3d`)**; siguen E172-E176 en serie con `gw-worker` (sin push por pieza; fichas en `docs/tasks/`). Luego `--update-state` de los 19, CHANGELOG y PR a `v/0.11.0`. El alias privado de `private-project-1` está solo en `.claude/gw.local.json`; `stash@{0}` se puede soltar |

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

1. 2026-12-09 — E171: `gw-update` (paso 1 con worktree, una orden con `set -e` y subagente; paso 3 con `git diff -U0`) y `gw-selector` (nombra los `.claude/gw/<skill>.md` del gancho) (P2, P9)
2. 2026-12-09 — E170: `apply.py --update` quita el matcher antiguo de `review-before-main` si el nuevo lo contiene (regex) y `doctor.py` dice lo mismo que `apply.py` (P4)
3. 2026-12-08 — E167: release v0.10.2 publicada (etiqueta sobre ea99a600, CI de Linux y macOS en verde, cuerpo de release-v0.10.2.md)
4. 2026-12-07 — E166: integración opcional con GVSDealer (clave `gvsd`, Buzón en `session-start`, `gvsd.py skills-install` en gw-init y gw-update; revisión con 7 hallazgos arreglados). Quedan `gvsd show/accept/deliver` de P-xva4sd, que piden escritura en `Zeldris/gvsd-data`
5. 2026-12-07 — E150-E154 (recogida P7, P13-P15, P21, P22): el ledger sucio no frena `reviewed.sh`/`check.sh`/`merge-main.py`; `clearAfterTask` espera `measure.minCalls`; avisos de `doctor.py`/`merge-main.py` (E152, sin (b2): la entrada de bitácora al activar `commitRefs`, a la `0.11`); `merge-main.py` resuelve la marca de versión de la bitácora (E153); alarma de bucle sin el sistema y `wholeReadPaths` con `.claude/gw.json` (E154; las partes minor, en E164)

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
