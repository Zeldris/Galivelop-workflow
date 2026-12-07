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
| Siguiente paso | `0.10.2` preparada en la rama: versión, README, E165 hecha, documentación repasada, fase 1 sin código nuevo desde `631ee9ba` (CI en verde), `/gw-opt-tokens` sin cambios y retro `docs/records/retro-2026-12-07-release-0.10.2.md` con P1-P3 aprobadas y aplicadas (`version.py` «commit it first», `gw-selector` «Closing a version», `agent-map.md`). Falta la fase 3: `bash scripts/reviewed.sh` y la subida a `main` solo con confirmación expresa del usuario; luego `docs/records/release-v0.10.2.md` y preguntarle cómo se crea la release. Pendiente de acceso a `Zeldris/gvsd-data`: `gvsd show/accept/deliver` de P-xva4sd y el aviso del ADE al portal. Después la `0.11` (E87-E92, E106-E112, E155-E164) y la `1.0.0` como base |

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

1. 2026-12-07 — E166: integración opcional con GVSDealer (clave `gvsd`, Buzón en `session-start`, `gvsd.py skills-install` en gw-init y gw-update; revisión con 7 hallazgos arreglados). Quedan `gvsd show/accept/deliver` de P-xva4sd, que piden escritura en `Zeldris/gvsd-data`
2. 2026-12-07 — E150-E154 (recogida P7, P13-P15, P21, P22): el ledger sucio no frena `reviewed.sh`/`check.sh`/`merge-main.py`; `clearAfterTask` espera `measure.minCalls`; avisos de `doctor.py`/`merge-main.py` (E152, sin (b2): la entrada de bitácora al activar `commitRefs`, a la `0.11`); `merge-main.py` resuelve la marca de versión de la bitácora (E153); alarma de bucle sin el sistema y `wholeReadPaths` con `.claude/gw.json` (E154; las partes minor, en E164)
3. 2026-12-06 — E165: el MMC descartado en plan, README, config, diseño y fichas (lo cubre galivelop-ade); la `1.0.0` es la versión base y las fases 7-10 son material de entrada
4. 2026-12-06 — E149: fusionada la recogida local de 19 proyectos (P1-P23) y renumerados sus ids para no chocar con E134-E148
5. 2026-12-06 — E148: repaso de documentación de la `0.10.2` (`config.md` ES/EN con E135-E147) y entrada del CHANGELOG

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

```bash
git fetch origin && git status && git log --oneline -10
```
