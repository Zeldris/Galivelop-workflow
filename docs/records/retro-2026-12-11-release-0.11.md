# Retro del cierre de la 0.11 (2026-12-11)

**Estado:** P1 y P2 aprobadas por el usuario («Todo ok», 2026-12-11) y aplicadas.

Sesión: fase 1 y fase 2 antes de `main` de la `0.11` (E168-E178), tras `/clear`. 9 llamadas, contexto medio 94k,
arranque fijo 87 % (`gw-opt-tokens`: nada que recortar en el proyecto).

## Candidatos

**P1 · Skill `gw-opt-tokens` (general, al flujo).** Antes de `main` la medición corre sobre «la sesión más nueva desde
el último `/clear`»: aquí son 9 llamadas de cierre, no la versión. Dio un resultado válido pero vacío, y la `0.11`
(varias sesiones, 35 compactaciones) quedó sin medir. Propuesta: en la fase 2 del `AGENTS.md` y en el skill, que antes
de `main` se mida con `--since <merge-base con origin/main>` (o por sesión, con `--session`) y que, si eso no es
posible, el informe diga «solo mide el cierre». Riesgo: ninguno; una medición más larga cuesta más al leerla, y
`measure.py` ya resume.

**P2 · Orden del cierre antes de `main` (general, a `gw-selector`).** El camino de hoy fue: fusionar `main`
(`merge-main.py`), revisar lo posterior al último `Findings:` (4 líneas de `pre-push`), `gw-opt-tokens`, retro,
y quedan la recogida y `version.py --release`. Nada lo lista junto y hubo que reconstruirlo del `AGENTS.md`, de la
bitácora y de `docs/records/`. Propuesta: una sección «Antes de `main`» de siete líneas en `gw-selector` con esa
secuencia y con lo que cada paso comprueba. Riesgo: ninguno; es una lista de lo que ya manda `AGENTS.md`.

## Sin propuesta

- **Barrido de leves:** `pendingFile` tiene leves abiertos que mencionan `pre-push` (n.º 10 de C12 y uno de
  E75-E77), pero el segundo solo lo nombra de paso; ningún script junta dos leves abiertos propios, así que no se
  propone tarea de barrido (siguiente id libre: E179, por si el usuario quiere abrir una).
- **Desviaciones del alcance:** las nuevas son de E175 y E178 (`tests/`, `CHANGELOG.md`, `docs/*/contributing.md`),
  ya nombradas en sus fichas; no se repite ninguna ruta entre tareas.
- **Regresión del arreglo 8 de E178:** vaciar `$log` rompió `tail`/`grep` del `pre-push`; el check del push la cazó
  antes de subir y se arregló (`$kept`). Funcionó el guardarraíl, no hay nada que añadir.
- **Gancho de parada del entorno:** volvió a avisar del ledger sin subir; vive fuera del repo
  (`~/.claude/stop-hook-git-check.sh`) y no se modifica desde aquí.
- **Front (E5) rojo por falta de red:** conocido y aceptado por el usuario para el PR a `main` (`ci-local.md`).
- **Skills:** `gw-selector`, `gw-opt-tokens` y `retro` funcionaron; el `/code-review` del bloque ya se hizo.

## For Galivelop-workflow

P1 y P2 son del flujo; este repo es el flujo, así que se aplican aquí mismo si el usuario las confirma.
