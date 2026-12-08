# 2026-12-07 · gw-worker · pending · E154

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

La alarma medía el arranque bruto: un arranque que era casi todo sistema (prompt, herramientas, MCP) contaba como bucle y en la nube aconsejaba desconectar conectores que allí no se pueden desactivar.

## Alternatives

Sin `CLAUDE_CODE_REMOTE` en un `measure.py` (no existe); `over()` de `context_guard.report` usa ahora la parte controlable del último tramo. Clave `contextGuard.remoteSystemAdvice` (false) en vez de comprobar el entorno sin salida. Para P15, un puntero de la bitácora por defecto en `readPointers`.

## Changed because

El puntero por defecto pisaba el aviso de rangos de la bitácora (`kind_of` devolvía `pointer`): `check` mira el tipo sin punteros para los rangos. Los tests de `context_guard` limpian `CLAUDE_CODE_REMOTE` porque el contenedor de la nube lo fija.
