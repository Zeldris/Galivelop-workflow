# El flujo, en una página

> [English](../en/workflow.md)

Resumen para personas. El detalle irá creciendo en esta carpeta según se construya el flujo (plan §9).

## La idea

Una sesión con un agente puede acabarse en cualquier momento. El flujo está pensado para que la siguiente sesión,
de la misma cuenta o de otra, siga **sin perder nada y sin preguntar por dónde iba**, y para que nada sin revisar
llegue a la rama protegida.

## Las piezas

| Pieza | Para qué |
|---|---|
| `AGENTS.md` | Reglas del flujo para cualquier agente: al empezar, relevos, commits, ramas |
| `CLAUDE.md` | `@AGENTS.md` + lo propio de Claude Code |
| Bitácora (`docs/handoff.md`) | Estado actual, siguiente paso, hecho y pendiente; se actualiza en el mismo commit que el trabajo |
| Skills | Cómo elegir modelo y skill, orquestar subagentes, revisar, hacer retros |
| Ganchos | Recuperar el estado tras `/clear`, no subir código sin revisión ni con el check en rojo |
| Métricas (`docs/metrics/ledger.jsonl`) | Gasto de tokens por modelo, agente, rama y tarea; informes por periodo (`gw-metrics`) y señales de calidad junto al gasto |
| `.claude/gw.json` | Lo que cambia de un proyecto a otro (idioma, bitácora, check, rama protegida…) |

## De dónde sale

De los proyectos del taller Galivelop y, antes, del trabajo de **Matt Pocock**
([mattpocock/skills](https://github.com/mattpocock/skills)), de quien aprendimos esta forma de trabajar con agentes.
Sus skills incluidas aquí llevan su mención y su licencia ([créditos](../../CREDITS.md)).

## Las reglas que más importan

1. **Lo que no está subido no existe:** commit + push en cada punto estable.
2. **La bitácora va en el mismo commit** que el trabajo que describe.
3. **Último renglón del commit:** `Next: <paso concreto>` (`Siguiente:` en los proyectos en español).
4. **A la rama protegida, solo con confirmación** y con revisión del diff: se arregla lo grave o medio; lo leve se
   apunta como pendiente y no se vuelve a revisar en ese PR. Cada hallazgo cita su ancla (una regla, un criterio de
   la ficha, una línea del plan o un fallo demostrado) con el formato `ruta:línea | severidad | ancla | problema.
   arreglo.`; sin ancla va a «Observaciones», sin severidad.
5. **Lo comprobable lo comprueba un script**, no la opinión de un agente.

## La ficha de tarea

Con `taskRecord.enabled` ([`config.md`](config.md)), cada tarea con código tiene una ficha `docs/tasks/<id>.md`
(`python3 .claude/gw/scripts/task.py new <id>`): `Goal`, `Scope`, `Acceptance` (casillas), `Files`, `Change log` y
`Verification`. Cada agente que toca la tarea añade además una entrada nueva en `docs/tasks/<id>/`
(`task.py log <id> --agent <skill|session>`) con tres apartados: `Why`, `Alternatives` y `Changed because`; nadie edita
una entrada ya subida. El `commit-msg` pide, para al menos un id de `Refs:`, la ficha (que exista, no que se edite) y una entrada nueva válida en un commit `feat`, `fix` o `hotfix` que cambia código
(no en `docs`, `WIP:`, merges ni la marca de revisión); un `--amend` no añade archivos, así que se añade antes una entrada con `task.py log`. El commit de cada entrada no se escribe en el archivo:
`task.py resolve <id>` lo lee de git.

## Guías

- [Aplicar el flujo a un proyecto](apply.md) (la guía del agente, proyectos nuevos y existentes)
- [Configuración: `gw.json`](config.md)
- [El flujo desde opencode y Codex](other-agents.md)
- [Patrones opcionales](patterns.md)
- [Problemas conocidos](troubleshooting.md)
- [Cambiar el flujo](contributing.md)
