# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El plan está en [`docs/plan.md`](plan.md)
> ([English](plan.en.md)).

## Estado actual

| Campo | Valor |
|---|---|
| Rama | **`ccr-96d7a385-yx2p8o`** (sesión 2026-12-04; `ccr-d1e2d496-0vzck8` quedó en el mismo commit), con `main` fusionada; `main` = `1698d96b` = **`0.10.1`**. La `0.10.0` y la `0.10.1` se subieron desde `ccr-96d7a385-yx2p8o` |
| Check | `bash tests/check.sh` en verde en local. **El CI sí arranca** (2026-11-01, repo público). |
| Fase en curso | **6 cerrada**. Próxima: **7. Rodaje etapa 1** |
| Último punto estable | **`0.10.1` en `main`** (`1698d96b`, 2026-12-02; las tres fases hechas, `reviewed.sh` y subida; etiqueta `v0.10.1` sobre ese commit). Release de GitHub `v0.10.1` publicada (2026-12-02 22:49 UTC, por `release.yml`, con el cuerpo de `docs/records/release-v0.10.1.md`; el job de macOS se canceló una vez por la cola de runners y se relanzó) |
| Siguiente paso | Aplicar lo aprobado de la recogida de la `0.10.2` (usuario, 2026-12-04): **E135-E146** en el roadmap (todas hechas el 2026-12-05; subidas con `scripts/check.sh` en verde, 4372 tests, y CI en verde sobre `2f009507`), lo de la `0.11`, en `pending.md` («De la recogida del 2026-12-04»). Luego repaso de documentación de la `0.10.2`. **Antes de las tres fases hacia `main` hay que volver a hacer una recogida (`gw-harvest`) en local, en la sesión del usuario, de todos los repos nuevos** (usuario, 2026-12-06): hay otros nuevos que añadir a la lista (y el alias `private-project-8`, en `pending.md`); la recogida de los privados que estaba antes como paso queda anulada, esta la sustituye. Después las tres fases; a `main` solo con confirmación del usuario. Después la `0.11` (E87-E92, E106-E112). Presupuesto de compactaciones: 2 |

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

1. 2026-12-05 — E147: arreglos de la `/code-review` de E135-E146 (10 aceptados): `push.sh` limita el `fetch`, `next-id` con ids exactos y `WIP:`, `changelog.py` con preámbulo, matcher `*` en `doctor.py`, `branchCheck` vía `push_scope`, merge-main nombra «removed by merge», `<base>...<branch>` y diff trivial en el dealer
2. 2026-12-05 — E142-E146 (recogida P9, P10, P13, P15, P16.2): plantilla del dealer (trailers juntos, `Explore` 350 palabras, escritor nuevo pasados ~100k), `next-id` con ids de todas las ramas y letra sola, `.gitignore` con `__pycache__/` y `.claude/worktrees/` (`commitRefs` ya coherente por E137), `push.sh` acepta remoto descendiente, `gw-selector` revisión trivial en `medium medium`
3. 2026-12-05 — E141: una sola ruta de revisión, `gw-reviewer` con `/code-review`, base y rama en el encargo y rango revisado en la respuesta
4. 2026-12-05 — E139: `review-before-main` guarda cualquier servidor MCP de GitHub (`^mcp__.*github.*__`) y su bloqueo por un cuerpo ilegible dice la salida
5. 2026-12-05 — E138: gw-update (`gw-worker`, `changelog.py`, desvíos que remiten a `gw.json`) y `branchCheck` en la propuesta de `AGENTS.md`

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
