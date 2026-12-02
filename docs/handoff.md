# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El plan está en [`docs/plan.md`](plan.md)
> ([English](plan.en.md)).

## Estado actual

| Campo | Valor |
|---|---|
| Rama | **`ccr-d1e2d496-0vzck8`** (sesión 2026-11-29), con `main` fusionada; `main` = `3baa570` = **`0.10.0`**. La `0.10.0` se subió desde `ccr-96d7a385-yx2p8o` |
| Check | `bash tests/check.sh` en verde en local. **El CI sí arranca** (2026-11-01, repo público). |
| Fase en curso | **6 cerrada**. Próxima: **7. Rodaje etapa 1** |
| Último punto estable | **`0.10.0` en `main`** (`3baa570`, 2026-11-29; las tres fases hechas: fase 1 con `Findings: 0`, retro aprobada E95-E97, `reviewed.sh`; CI de `3baa570` en verde). Etiqueta `v0.10.0` sobre `3baa570`, release publicada (2026-11-29, `release.yml` y cuerpo con `gh release edit`); textos en `docs/records/release-v0.10.0.md` |
| Siguiente paso | Q-70 hecha (2026-12-02): borradas en `origin` las ramas ya en `main` `version/1.0.0`, `ccr-76251061-b1yiwq`, `version/0.6.0`, `version/0.6.2`, `version/0.7.1` y `agent/A10-mkt-sheet`; se quedan `claude/galivelop-workflow-inicio` (por si el entorno de la nube arranca de ella) y las que tienen trabajo propio (`ccr-05edcf12-0gntze`, `ccr-6dfbc880-ddr41g`, `version/0.8.2`). `.claude/gw.local.json` creado en local y en `GW_LOCAL_JSON` de la nube (2026-12-02). Luego la `0.10.1` (con E129, Q-69) (E98-E105 y los leves `0.10` de `pending.md`), luego la `0.11` (E87-E92, E106-E112). Pendientes de una sesión local: recogida de los privados y de los proyectos nuevos («Para la próxima recogida» en `pending.md`). `task.py current` sigue en E86 (solo lo cambia el usuario). Presupuesto de compactaciones: 2 |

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

1. 2026-11-27 — E28 cerrada: revisión de seguridad con todas las recomendaciones del usuario (Q-43 a Q-47). Arreglados A1, B1-B4, C1-C4 (acciones por SHA, permisos de solo lectura, checkout sin token), D3-D5, E1, E2, E4 y E3 acotado, con tests; D1, D2, D6 y D7 y los límites de careful y de la guarda de PR, en `config.md`; F1-F4, firmas y otros menores, a `pending.md`.
2. 2026-11-27 — E28: B43, B62, D180, B63 y D181 hechos antes de E28 (D181 sin revisar: va en la revisión del bloque)
3. 2026-11-26 — Fase 2 de la `0.9.1`: `/gw-opt-tokens` y `/retro` (`docs/records/retro-2026-11-26-release-0-9-1.md`), aprobadas por el usuario. Aplicadas B59 (el check para en segundos en un clon superficial, `tests/test_check_shallow.py`), B60 (el encargo de `gw-orchestrate-dealer` nombra `task.py log`) y B61 (`review-scope.py --worktree` en los `config.md`); B58 (`checkCacheIgnore`: la caché del check ignora el ledger, `check-green.sh strip`); B62 (aviso de `Findings:`) y D180 (barrido de `whole-read.py`) a la `0.10`. Versión `0.9.1` subida (`8ee45f27`).
4. 2026-11-26 — D179: 17 arreglos de la revisión de la fase 1 de la `0.9.1` (n.º 1-14, 16-18; el 15 va a la `0.11` y el 19 a la `0.10`, en `pending.md`): `before-stop.py` (CI `none` cuenta como pendiente; caché de estados por sha), `red-without-fix.sh` (tabulador en `testRegex`; rutas absolutas), `handoff.py` (id en otra celda solo para next-id y nunca tras un guion del texto), `doctor.py` (`plan ids` con `$GW_TASK_ID`; aviso del clon con las carpetas probadas), `config.py` (URL SSH; carpetas de otro dueño), `review-scope.py`, `pre-push`, `other-repo-read.py`, roadmap y `config.md`; cada arreglo con su test, copias instaladas idénticas. Check completo pendiente.
5. 2026-11-26 — B56: dos reglas «(criterio)» en `templates/{es,en}/REVIEW.md` (un test no depende de que exista lo que comprueba; un comando con tiempo límite mata su grupo de procesos) y, en `gw-orchestrate-dealer` (tres copias), el encargo contrasta el valor esperado con el código y devuelve `QUESTIONS` si no cuadra; ficha `docs/tasks/B56.md`. Check completo pendiente.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
