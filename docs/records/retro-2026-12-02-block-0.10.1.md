# Retro de la `0.10.1` (2026-12-02)

Sesión en la nube del bloque `0.10.1` (E98-E123), desde `3baa570` (29-11-2026). Medida con `measure.py`: 773 llamadas
en la principal, 123k de contexto medio, 4 compactaciones (presupuesto 2) y 95M de entrada; el arranque fijo
(88k por llamada) es el 71 %. Solo 3 `gw-worker` (86 llamadas). Las propuestas de ahorro, en el `gw-opt-tokens` del
bloque (E122-E124, en `.claude/gw/gw-opt-tokens.md`). Desviaciones (`task.py deviations`): 24 avisos recientes, casi
todos de archivos de tareas nuevas (E115, E119, E122, E123) mientras la marca seguía en otra (E114, E118, E121).

**Estado:** aprobada (usuario, 2026-12-02): P1 aprobada y aplicada en la `0.10.1` como E125, con E95 hecha ahora en un `gw-worker` (opción a); P2 y P3 aprobadas y aplazadas a la `0.10.2` (E126); P4 y P5 aprobadas y aplazadas a la `0.11` (E127, E128).

## Propuestas

1. **Una fila abierta de la versión que se publica no se ve** (automated check; general, para la `0.10.1`). E95
   (barrido de `apply.py`, marcada «para el parche `0.10.1`») sigue `pendiente` y la bitácora dio el bloque por
   cerrado. `roadmap.py list 0.10.1` falla («no section for version»): las filas de un parche viven en la tabla de
   otra sección y llevan la versión en el texto. Cambio: `roadmap.py list <versión>` también toma las filas cuya
   celda de tarea nombra `` `<versión>` ``, y `version.py --release` (en el `pre-push` a `main`) falla si una fila
   de la versión que se publica está abierta, con la orden que la muestra. Riesgo: falsos positivos con filas que
   solo citan la versión; los tests cubren una fila que la cita como origen («recogida de la `0.10.1`»).
   Y E95: (a) hacerla ahora en un `gw-worker` antes de `main`, o (b) pasarla al parche siguiente, la `0.10.2`.
2. **`scope-guard.py` compara con la marca y no con el `Refs:` del commit** (automated check; general, para la
   `0.10.2`). Al abrir E122 y E123 con la aprobación del usuario, cada archivo avisó contra E121, porque la marca la
   cambia el usuario. El `commit-msg` ya conoce `Refs: E122`. Cambio: en el `commit-warn`, el guarda acepta los
   `## Files` de cualquier id de `Refs:`, y avisa solo de lo que no está en ninguno. Riesgo: ninguno; sigue avisando
   de lo que no figura en ninguna ficha.
3. **Barrido de `scope-guard.py` del cierre** (barrido; para la `0.10.2`, con la 2). Es uno de los scripts con más
   leves abiertos (3, empatado con `apply.py`, ya en E95, y `task.py`) y el que más estorbó en esta sesión: C13 n.º 7
   (los avisos únicos `broken-config` y `git-stuck` no caducan), n.º 9 (apunta la desviación antes de saber si la
   edición sigue) y n.º 12 (repite el trabajo de `questions-guard.py`). Segundo candidato: `task.py` (C11 n.º 5 y 6,
   C13 n.º 8).
4. **El ledger de métricas ensucia el árbol en cada turno** (information access/tool economy; general, para la
   `0.11`). El gancho `Stop` del entorno (fuera del repo) pide commit y push cada vez que cambia
   `docs/metrics/ledger.jsonl`, y cada push lanza un CI que el `Stop` propio pide esperar: commits y CI sin
   contenido. Cambio: las líneas nuevas van a `<git common dir>/gw/` y `merge-main.py` (o el siguiente commit con
   trabajo) las pasa al ledger versionado; clave de config para la ruta. Riesgo: perder líneas si el contenedor muere
   antes del commit; se compensa pasándolas también en `before-stop.py`.
5. **`push.sh` y `check.sh` en primer plano** (automated check; general, para la `0.11`). Esta sesión lanzó
   `push.sh` en primer plano y se cortó a los 600 s, contra la regla de `AGENTS.md`. El gancho `PreToolUse` de `Bash`
   ve `run_in_background`: `careful.py` (o uno nuevo) avisa cuando una de esas órdenes va sin él, con la orden correcta.
   Riesgo: ninguno, es un aviso; la lista de órdenes, una clave.

## Skills

- `gw-selector` paró al empezar por la diferencia de modelo (D142) y el usuario cambió a Opus: funcionó.
- `gw-orchestrate-dealer` no se usó para implementar en casi todo el bloque: lo arregla E122.
- `gw-opt-tokens` encontró el arrastre del roadmap y propuso la guarda (E123); `measure.py` no dice con qué orden
  se leyó cada archivo, y hubo que buscarlo en el registro de la sesión (leve, a `pending.md`).

## For Galivelop-workflow

Este repo es el flujo: lo aprobado se aplica aquí.
