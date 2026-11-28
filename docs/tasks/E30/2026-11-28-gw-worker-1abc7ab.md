# 2026-11-28 · gw-worker · pending · E30

## Why

`questions.gitTimeout` limita solo la llamada a `is-code.sh` de `questions-guard.py`, no una llamada a git: se renombra a `questions.isCodeTimeout` (mismo defecto 30, rango 1-600). Además, tests de `checkTailLines` en `merge-branch.sh`, `session-start.sh` y `red-without-fix.sh`.

## Alternatives

Dejar el nombre `gitTimeout`: descartado, engaña sobre lo que limita. Las demás claves `gitTimeout` (configGuard, contextGuard, metrics, taskRecord) sí limitan git y no se tocan.

## Changed because

—
