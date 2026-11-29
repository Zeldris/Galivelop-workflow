# E8 · Repaso de la documentación: hallazgos

Auditoría de solo lectura (2026-11-28) en tres zonas por lectores de contexto limpio: A (`README*`, `docs/es|en`),
B (`AGENTS.md`, `CLAUDE.md`, plantillas, skills) y C (plan, roadmap, diseño, `agent-map`, bitácora). Versión actual:
`0.9.1`. Los hallazgos de mayor riesgo se comprobaron a mano al consolidar. Los arreglos son de E31 (`Related:` E8).
Cuenta: 49 hallazgos (zona A 17, B 12, C 20); sin enlaces rotos en ninguna zona; las 31 skills llevan
`metadata.version` `0.9.1`; las copias `.claude/skills` y `.agents/skills` son idénticas a `skills/`.

## Comprobado al consolidar

- `roadmap.en.md` 279-281, 286 y 407 dicen «pending»/«in progress» y `roadmap.md` 280-282, 287 y 408 dicen «hecho»: cierto.
- `vendored` no es clave del config (`config.py get vendored`: sin valor, sin defecto; 0 apariciones en el esquema): cierto.
- `plan.md` 339-344 dice «hoy `0.4.x`/`0.5`» y manda lo evolutivo a la `1.x`; el roadmap (usuario, 2026-11-24) lo manda a la
  `0.11`: cierto.
- `contributing.md` es:132-133 y en:131-132 describen `Fase 4: …` y «el bloque final con la atribución», que `AGENTS.md`
  prohíbe: cierto. `wayfinder` 145 y 149 usan `docs/mapas/`: cierto.
- Descartado: la celda «Siguiente paso» de `handoff.md` ya se acortó (582 caracteres) y `roadmap.md` 456/460 no son fallo.

## Mecánicos (E31 los arregla sin preguntar)

| Id | Dónde | Arreglo |
|---|---|---|
| M1 | `roadmap.en.md` 279-281, 286, 407 | copiar el estado de `roadmap.md` y mirar la línea que falta (535 frente a 534) |
| M2 | `plan.md` 339-344 y `plan.en.md` 342-348 | quitar los «hoy», `0.9.x`/`0.10`, y lo evolutivo a la `0.11` |
| M3 | `contributing.md` es:132-133, 81 y en:131-132, 81 | formato real (Conventional Commits, `Refs:` y `Siguiente:`, sin atribución) y el «hoy» fuera, con remisión al roadmap |
| M4 | `AGENTS.md` 75 y plantillas es:114, en:113 | `vendored` pasa a «lo que lista `review-scope.py`» |
| M5 | `workflow.md` es:35 | decir `Next:` como el en |
| M6 | `config.md` es:200 y 145 | `--group-token`; mismo ejemplo de `plan` que el en |
| M7 | `config.md` es/en 23, 51, 289/287 | una sola explicación de `language`/`visibleLanguages` y enlaces |
| M8 | `H-roadmap.md` 9, 31, 136-139, 152; `design/README.md` 21-22 | marcar superado por `roadmap.md` (H23) y el estado de I |
| M9 | `handoff.md` 33 y 38 | «hoy la `0.9`» y fuera el orden de publicación de 0.6.2/0.7.0 |
| M10 | `agent-map.md` | filas de `md-links.py`, `red-without-fix.sh`, `related-tests.sh` y `stamp.py` |
| M11 | `gw-orchestrate-dealer/SKILL.md` 53 | quitar las cifras fechadas |
| M12 | `AGENTS.md` 77 y 79, plantillas es/en (38, 47, 82, 123-124) | reenvolver a ~120 columnas y partir el bullet de `agentSignatures` |

## Decisiones del usuario (preguntas en `docs/questions.md`)

- `docs/mapas/` de `wayfinder`: renombrar a `docs/maps/` (recomendado, ningún script lo usa) o excepción en `names-check.py`.
- `AGENTS.md` repite casi literal relevos, CI, commits y fases de `templates/es/AGENTS.md`: dejarlo (recomendado, se carga
  entero con `@AGENTS.md` y es el repo fuente) o reducirlo a punteros.
- `config.md` pesa ~150 KB (10 filas de más de 2000 caracteres): partirlo por áreas ahora o a `pending.md` (recomendado: a
  `pending.md`, rompe enlaces y la `0.10` es de correcciones).

## Leves, a `pendingFile`

Nombres viejos repetidos en `apply.md`, `config.md` y `troubleshooting.md` (dueño: `config.md`); fase 1 de las plantillas en
un solo bullet de ~14 líneas; `Siguiente:`/`Refs:` explicados tres veces en las plantillas; `CLAUDE.md` 5-10 frente a su
plantilla; tamaño de las skills largas (`gw-orchestrate-dealer` 200 líneas); `handoff.md` 13 y 28 mezclan fases y versiones;
«Hecho» 3 y 4 repiten `B58-B61`; `agent-map.md` sin revisar script a script; zonas sin leer a fondo (cuerpos de las 31
`SKILL.md`, `design/A-G`, frase a frase de `config.md`, `patterns`, `troubleshooting`, `mkt-*`).
