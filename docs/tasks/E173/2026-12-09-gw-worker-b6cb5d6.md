# 2026-12-09 · gw-worker · pending · E173

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

Un proyecto sin `plan` en `gw.json` no podía usar `next-id` aunque tuviera fichas en `docs/tasks/`.

## Alternatives

Una clave nueva de config: descartada, `taskRecord.path` ya dice dónde están las fichas.

## Changed because

`next-id` solo leía el plan; ahora, sin plan, toma los ids de los nombres de `<taskRecord.path>/<id>.md` y sigue con commits y pendiente.
