# 2026-11-30 · session · pending · E104

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

Los once puntos de P8 son pequeños y de archivos disjuntos: se repartieron a tres gw-worker (guardas Python, plantillas, skills) y la sesión revisó el diff.

## Alternatives

Un solo cambio grande: se descartó por mezclar tres áreas; «por hacer» como estado abierto: se prefirió que el error de roadmap.py liste los estados aceptados, porque `open` ya es configurable.

## Changed because

Nada cambió respecto al plan. `measure.py` está en `skills/gw-opt-tokens/scripts/` (no en `scripts/`); `--task-id-from` y `--task-id` son flags nuevos de `apply.py --init`.
