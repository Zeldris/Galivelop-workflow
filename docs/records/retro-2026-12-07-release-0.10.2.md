# Retro del cierre de la 0.10.2 (2026-12-07)

**Estado:** P1, P2 y P3 aprobadas por el usuario («seguimos tus recomendaciones», 2026-12-07) y aplicadas.

Sesión: cierre de la `0.10.2` (E166 revisada y subida, subida de versión, repaso de documentación). 32 llamadas,
contexto medio 103k, arranque fijo 79 % (`gw-opt-tokens`: nada que recortar en el proyecto).

## Candidatos

**P1 · Herramienta (general, al flujo).** Para mirar qué dice el CHANGELOG hice `head -40 CHANGELOG.md`: una sola
lectura de 1.740 tokens que arrastró 50.460 (cada entrada es una línea enorme). Ya existe `changelog.py`. Propuesta:
una línea en `docs/agent-map.md` («del CHANGELOG, `changelog.py`; nunca `head`/`cat`») y que `version.py` imprima esa
orden en su error de uso. Riesgo: ninguno.

**P2 · Mensaje de un script (general, al flujo).** `version.py --release` lee `releaseDocs` de `HEAD`, no del árbol.
Tras editar los README volví a correrlo y repitió «stale release doc» sin decir por qué: dos llamadas perdidas.
Propuesta: si el archivo del árbol ya nombra la versión pero `HEAD` no, que el mensaje añada «commit it first».
Riesgo: ninguno.

**P3 · Orden del cierre (general, a `gw-selector`).** El cierre de versión tuvo que ir en este orden: `version.py
X.Y.Z`, `apply.py .`, README, `roadmap.py done`, commit, `version.py --release`. Nada lo lista. Propuesta: una
sección «Cerrar una versión» de seis líneas en el skill, con esa secuencia. Riesgo: ninguno.

## Sin propuesta

- **Barrido de leves:** `pendingFile` tiene 96 entradas abiertas y ningún script con dos o más leves, así que no
  se propone tarea de barrido.
- **Desviaciones del alcance:** 401 entradas, casi todas de E141 en `tests/`; son ya conocidas y están en la ficha.
- **Gancho de parada del entorno:** avisó cuatro veces de que el ledger estaba sin subir. Vive fuera del repo
  (`~/.claude/stop-hook-git-check.sh`); no se modifica desde aquí.
- **Skills:** `gw-opt-tokens` y `gw-selector` funcionaron; el `/code-review` de E166 ya se hizo y no hay código nuevo
  desde entonces.

## For Galivelop-workflow

P1, P2 y P3 son del flujo: este repo es el flujo, así que se aplican aquí mismo si el usuario las confirma.
