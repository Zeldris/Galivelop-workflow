# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El plan está en [`docs/plan.md`](plan.md)
> ([English](plan.en.md)).

## Estado actual

| Campo | Valor |
|---|---|
| Rama | **`ccr-d1e2d496-0vzck8`** (sesión 2026-12-03), con `main` fusionada; `main` = `1698d96b` = **`0.10.1`**. La `0.10.0` y la `0.10.1` se subieron desde `ccr-96d7a385-yx2p8o` |
| Check | `bash tests/check.sh` en verde en local. **El CI sí arranca** (2026-11-01, repo público). |
| Fase en curso | **6 cerrada**. Próxima: **7. Rodaje etapa 1** |
| Último punto estable | **`0.10.1` en `main`** (`1698d96b`, 2026-12-02; las tres fases hechas, `reviewed.sh` y subida; etiqueta `v0.10.1` sobre ese commit). Release de GitHub `v0.10.1` publicada (2026-12-02 22:49 UTC, por `release.yml`, con el cuerpo de `docs/records/release-v0.10.1.md`; el job de macOS se canceló una vez por la cola de runners y se relanzó) |
| Siguiente paso | **Terminar E126 y E129** (`0.10.2`): su trabajo está en commits `WIP:` **solo locales** de este equipo, en los worktrees `.claude/worktrees/E126` (rama `agent/E126-scope-guard`, `2f54d1c2`) y `.claude/worktrees/E129` (rama `agent/E129-state-alias`, `0e89f016`), basados en `ceb77ef5`; los workers se pararon antes del informe final. Para cada uno: tests del cambio (`tests-for.py --diff ceb77ef5 --run`) y criterios de `docs/tasks/<id>.md`, `/code-review` por un `gw-reviewer`, arreglos y `merge-branch.sh` (`--defer-check` en el primero); revisar antes de subir que E129 no deja el dato privado en ningún archivo. Un check completo del 2026-12-03 en la punta de `ccr-96d7a385-yx2p8o`, con los dos workers en marcha, dio dos rojos que hay que repetir sin carga: `test_doctor` `test_cd_into_folder_with_unlinked_dependencies_warns` (en este equipo `make` no está en el PATH) y `test_hooks` `PrePushWorktree.test_interrupting_the_hook_removes_its_worktree` («the check never started»); se paró antes de acabar. Después: lo que `python3 scripts/roadmap.py list 0.10.2` dé abierto y la `0.11` (E87-E92, E106-E112). Pendientes de una sesión local: recogida de los privados y de los proyectos nuevos («Para la próxima recogida» en `pending.md`). Pendiente leve: en un `pre-push`, `tests-for.py` contó 3219 de 3227 tests («a -k pattern missed», sin fallos); no se repitió. Presupuesto de compactaciones: 2 |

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

1. 2026-12-01 — E121: fila del roadmap en inglés
2. 2026-12-01 — E121: test de apply con el límite marcado como no-espera (test_waits)
3. 2026-12-01 — E121: commit-message.py sugiere Findings:/Retries: antes de Siguiente:
4. 2026-12-01 — E121: apply.py con applyFetchTimeout y aviso en fetch_tag; --task-id-from no se lee con --task-id y solo toma prefijos de filas de tabla o ítems con forma de id
5. 2026-12-01 — E121: handoff.py set-row --create no sale de la sección de estado (crea la tabla si falta)

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
