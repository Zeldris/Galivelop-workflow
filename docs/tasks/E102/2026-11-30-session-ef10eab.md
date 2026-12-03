# 2026-11-30 · session · pending · E102

## Why

`--staged` lee la ficha del índice porque el commit lleva esa versión; el árbol de trabajo puede diferir (ficha nueva o ampliada en el mismo PR daba avisos falsos). `deviations` oculta lo que `## Files` ya nombra.

## Alternatives

Leer también `HEAD:` (no sirve: la ficha nueva no está); borrar las entradas del registro (se pierde el rastro para la retro; `--all` lo conserva).

## Changed because

Nada: primera versión.
