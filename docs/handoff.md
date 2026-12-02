# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El plan está en [`docs/plan.md`](plan.md)
> ([English](plan.en.md)).

## Estado actual

| Campo | Valor |
|---|---|
| Rama | **`ccr-96d7a385-yx2p8o`** (sesión 2026-11-26), sacada de `ccr-d1e2d496-0vzck8` (`7cb0d10`); `main` = `664c0dd` = **`0.9.1`** |
| Check | `bash tests/check.sh` en verde en local. **El CI sí arranca** (2026-11-01, repo público). |
| Fase en curso | **6 cerrada**. Próxima: **7. Rodaje etapa 1** |
| Último punto estable | **`0.10.0` en `main`** (`3baa570d`, 2026-11-29; las tres fases hechas, `reviewed.sh` y subida; etiqueta `v0.10.0` sobre ese commit). Release de GitHub `v0.10.0` publicada (2026-11-29 10:44 UTC, por `release.yml`) |
| Siguiente paso | `0.10.1` lista para `main`: tres fases, `reviewed.sh` en `f62b702b` y CI en verde (`461aaa8f`). Falta la subida, que exige la lista de nombres privados: `GW_LOCAL_JSON` está en el entorno Default (2026-12-02) y llega a una sesión nueva; en local, `.claude/gw.local.json`. 1) `git fetch origin main` (debe seguir en `3baa570d`); 2) `private-check.py --names-required --dest refs/heads/main` en 0; 3) `git push origin f62b702b:main` y `git ls-remote`; 4) `docs/records/release-v0.10.1.md` como `release-v0.4.0.md`, al usuario; 5) preguntarle: release a mano o etiqueta `v0.10.1` (`release.yml`). Marca en E121 (la cambia el usuario). Presupuesto de compactaciones: 2 (6 gastadas) |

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
