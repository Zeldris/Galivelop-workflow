# 2026-12-04 · session · pending · E133

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

El CI falló en shellcheck (SC2016) en la línea que E126 añadió al `pre-commit`.

## Alternatives

Reescribir el patrón con comillas dobles y escapes; descartada: menos legible.

## Changed because

Se anota la excepción junto a la línea.
