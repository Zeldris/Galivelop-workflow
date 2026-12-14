# 2026-12-09 · gw-worker · pending · E170

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

apply.py conservaba el matcher antiguo por comparar cadenas de alternativas, así que `mcp__github__...|Bash` nunca se reconocía dentro de la regex de E139 y el gancho corría dos veces; doctor.py decía que `--update` lo quita siempre.

## Alternatives

Solo cambiar el texto de doctor.py: deja el doble disparo. Se eligió contención por regex.

## Changed because

No aplica: primera entrada.
