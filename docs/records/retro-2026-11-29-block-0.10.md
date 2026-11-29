# Retro de la `0.10` (2026-11-29)

Sesión en la nube del 2026-11-29, tras `/clear`: cierre de la `0.10` (E28-E31) con la fase 1 de revisión y la fase 2.
Medida con `measure.py`: 7 llamadas, 0 compactaciones, 96,8k de contexto medio; el arranque fijo (~80,6k por llamada)
es el 83 % de la entrada. Sesión demasiado corta para proponer ahorros; el gasto del bloque (E28-E31) quedó en sus
retros y registros de revisión. Desviaciones del bloque (`task.py deviations`): solo E31, con `CHANGELOG.md`,
`README*.md` y `docs/es|en/` fuera de `## Files`; la ficha ya los incluye desde `66604de7`, sin propuesta.

**Estado:** aprobada (usuario, 2026-11-29): P1, P2 y P3 aprobadas y apuntadas en el roadmap como E96, E95 (`0.10.1`) y E97; ninguna se aplica en la `0.10`.

## Propuestas

1. **`review-scope.py --since-findings`** (tool economy; general, para la `0.11`). La regla de `AGENTS.md` pide
   revisar en una rama larga solo desde el último `Findings:`, pero `review-scope.py` mide contra `origin/main`
   (192 commits, 5416 líneas, «no trivial»). Hubo que sacar a mano el commit (`git log --grep='^Findings:'`, tres
   llamadas) y repetir con `--base 1fc4ef5a`, que dio «trivial: no code» (9 archivos). Cambio: la opción resuelve
   ella sola ese `--base` (con `Findings: 0` incluido) y la usa también `--trivial`; clave de config si se quiere otro
   trailer. Riesgo: ninguno si falla cerrado (sin ningún `Findings:` usa `origin/main`); caso en los tests.
2. **Barrido de `apply.py` (E95, para la `0.10.1`)** (barrido del cierre). Es el script con más leves abiertos de
   `pending.md` marcados `0.10` y lo cambió E28: `--init --stack` con lista vacía no quita el bloque `.gitignore`
   (D83 n.º 5); análisis y unión de `staleRefs` duplicados (D83 n.º 9); `--update` no refresca el bloque `.gitignore`
   (D127); test de `! clave` con espacio (D87 n.º 6); `agentsSkillsDir` cambiado deja la carpeta vieja sin aviso
   (D7); `migrated_config` solo toma `check` e `install` (D130); el barrido que ya anuncia «P6». El usuario elige
   qué leves entran. Segundo candidato: `scope-guard.py`/`task.py` (C11 n.º 5, 6, C13 n.º 7-12, `close-row`).
3. **`gw-selector`: el peldaño de la fila «Revisión antes de `main`»** (skill; general, para la `0.11`). La fila pide
   sesión grande y esfuerzo alto, pero la regla del orquestador manda tomar el del trabajo propio. Esta sesión repartió
   la revisión y la hizo ella misma por ser solo documentos: usó `sonnet medium` sin parar a preguntar. Cambio: una
   frase en la fila: el peldaño grande es el del revisor; la sesión que solo reparte o revisa un diff trivial conserva
   el del orquestador. Riesgo: una revisión floja en la sesión; lo acota `--trivial` (sin código).

## Decisiones abiertas del cierre (no son propuestas)

- `gw-harvest` antes de dar por cerrada la `0.10` (usuario, 2026-11-28): faltan siete proyectos en
  `docs/proposals/state.json` y los alias locales de cuatro repos privados (`pending.md`, «proyectos nuevos»).
- Subida de versión (`version.py --release`, `plugin.json` sigue en `0.9.1`) y la release de GitHub.
