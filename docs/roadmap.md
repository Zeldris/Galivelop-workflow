# Roadmap

[English](roadmap.en.md)

Qué va en cada versión, con un identificador por tarea. Es la **única fuente de ids** (D13): los commits los citan en
`Refs:` (D12, desde la `0.5`), el CHANGELOG los nombra y `trace.py <id>` (D14) junta todo lo de uno. El diseño de cada
tarea está en [`docs/design/`](design/README.md); el reparto, en [`H-roadmap.md`](design/H-roadmap.md) (mapa nuevo,
aprobado el 2026-11-01). Los evolutivos que trajeron las recogidas siguen en [`pending.md`](records/pending.md),
con su versión en cada línea (H12).

## Identificadores

- Cada tarea lleva la letra de su bloque de diseño y un número sin guion: `B3` es la pregunta 3 de
  [`B-measurement.md`](design/B-measurement.md). Los bloques: A marco, B medición y modelos, C preguntas y modos, D git, E
  calidad, G Management Center (descartado: lo cubre galivelop-ade), H roadmap, I ciclo de vida y autoridad ([`I-lifecycle.md`](design/I-lifecycle.md)).
- Una tarea nueva toma el siguiente número libre de su bloque (`handoff.py next-id <letra>`, que mira también las
  demás ramas); un número nunca se reutiliza, ni el de una tarea
  descartada. Las tareas del bloque A que salen de sus apartados y no de una pregunta empiezan en `A7` (sus preguntas
  llegan a `A-6`).
- Las preguntas que solo decidían algo (por ejemplo, D1, D2 o D4) no son tareas y no salen aquí.
- Estados: `hecho`, `en curso`, `pendiente`. Al cerrar una tarea, su fila dice el commit.
- Los ids de los scripts y los ganchos se leen de esta versión en español; [`roadmap.en.md`](roadmap.en.md) la
  traduce.

## Regla de versiones

Solo la última menor publicada recibe parches; los evolutivos van a la siguiente menor (H14, plan §7) que aún no esté en obra: con la `0.6` ya montándose, los de una
recogida van a la `0.7` (usuario, 2026-11-05). Se avanza por
la `0.x`, donde una menor puede romper: **todo lo que rompe va en la `0.5`**, para migrar una sola vez. La `1.0.0` es
la versión base, sin MMC (descartado el 2026-12-06: lo cubre galivelop-ade); cada parche deja configurable lo que toca (umbrales, rutas, comportamientos) para que el ADE lo lea y edite (G4;
usuario, 2026-11-04). A lo sumo una publicación al día (A-6). La `0.10` «Estable» solo lleva correcciones y
revisiones; lo evolutivo que llegue entonces va a la `1.x` (usuario, 2026-11-18).

## `0.4.4` — parche (no se publica)

El usuario decidió el 2026-11-03 publicar directamente la `0.5.0`: sus arreglos salen en ella y lo pendiente
pasa a la `0.5.1`.

| Id | Tarea | Estado |
|---|---|---|
| D6 | `worktree.baseRef: "head"` en el `settings.json` que instala el flujo | hecho en la `0.5.1` |
| — | Retro `0.4.2` P5: la regla QUOTED del `pre-commit` sin falsos positivos en `.md` ([`pending.md`](records/pending.md)) | pendiente (pasa a la `0.5.1`) |
| — | Arreglos del CI de Ubuntu y macOS (rama `ccr-6dfbc880-ddr41g`, `4b7bf8a`..`66a4ecd`) | hecho |
| D32 | `harvest.py` reconoce las skills con el nombre anterior a A8 y una copia vieja de `writing-for-agents` (image-generator P1, P12) | hecho (`0.5.0`, `c8681f4`) |
| D33 | `config-guard.py`: `settings.local.json`, worktrees y más órdenes que escriben; sin falso positivo en `touch -r` (portal P2, WMF P8) | hecho (`0.5.0`, `cfd8f55`) |
| D34 | `commit-msg` deja pasar un `WIP:` sin `gw.json` legible y no falla fuera de un árbol de trabajo (portal P4, WMF P11) | hecho (`0.5.0`, `df55355`) |
| D35 | `/gw-update` en un clon de una sola rama usa las etiquetas (portal P3) | hecho (`0.5.0`, `ea6195a`) |
| D36 | `reviewed.sh` sugiere `--footer` al fallar y pone `Siguiente:` por defecto con `commitNext` (WMF P2) | hecho (`0.5.0`, `b0b7fbf`) |
| E18 | Tests de las skills instaladas aislados del proyecto donde corren (WMF P3) | hecho (`0.5.0`, `fd6b6cc`) |
| D37 | `pre-commit`: `KEY_FORMATS` con claves pegadas a una letra o dígito; sin falso positivo en diccionarios de tests (image-generator P2, P3) | hecho (`0.5.0`, `c57d5b4`) |
| D38 | La marca de subida en curso del `pre-push`, una por worktree (portal P5) | hecho (`0.5.0`, `eccbad8`) |
| D39 | `subagent-cap.py`: contador que se limpia y sin enlaces simbólicos (portal P7, WMF P9) | hecho (`0.5.0`, `bdaef9d`) |

## `0.5` «Base» — lo que rompe

En este orden, porque cada paso usa el anterior.

| Id | Tarea | Estado |
|---|---|---|
| H14 | Regla de versiones nueva en `AGENTS.md` y el plan §7 | hecho (`a1ac1e3`) |
| D13 | Este roadmap, con los ids, en español e inglés | hecho |
| H12 | `pendiente-1.0.0.md` → `pending.md`, con la versión en cada línea | hecho |
| H15 | Recogida de la `0.5` (`gw-harvest`) y sus propuestas, al usuario | hecho (D32-D40, E18, E19, B14, B15) |
| A7 | Plan reescrito según la tabla de A1 (§1, §2, §7, §9, §10): repo público, cada versión se publica aquí | hecho |
| A8 | Nombres (A2, A-3, A-4): `gw-` en las skills propias, scripts en inglés, rutas del proyecto en inglés y configurables en `gw.json`; `gw-update` renombra y los ganchos aceptan los dos nombres durante la `0.x` | hecho |
| A9 | `schemaVersion` en `gw.json` y su migración en `gw-update` (A3.2) | hecho |
| D11 | Conventional Commits en la primera línea (`fix(B1): …`); `version.py` sugiere el salto | hecho |
| D12 | Trailer `Refs: <id>` obligatorio en `commit-msg` (salvo merges), validado contra este archivo | hecho |
| D15 | Trailer `Agent:` opcional, sin nombre de modelo | hecho |
| D16 | Ramas de subagente `agent/<id>-…`; `merge-branch.sh` copia `Refs:` | hecho |
| E2 | Check de datos privados en el `pre-push` (lista en `.claude/gw.local.json`); el CI, solo claves y correos | hecho (`8ffc4f5`) |
| E3 | Recogidas publicadas anonimizadas (`private-project-1`) | hecho (`d11153f`) |
| D3 | Repaso de las recogidas ya publicadas con el check de E2 | hecho (`0cb929b`) |
| E1 | Auditoría de `AGENTS.md` y `CLAUDE.md`, con check de tope de líneas | hecho (`d0dfed3`, `e02859e`) |
| E6 | Cada regla de `REVIEW.md` nombra su check o dice «criterio» | hecho |
| D18 | `scripts/ci-status.py`: estado de Actions de una rama o commit (private-project-2 P6) | hecho (`32e7f8f`) |
| D19 | Clave `ciPython`: versiones de Python de la matriz de la plantilla del CI (private-project-2 P7) | hecho (`364966d`) |
| D20 | Clave `ciIgnore`: estados de CI ajenos que no bloquean la fusión (private-project-1 P1) | hecho (`b2dd04c`) |
| D21 | Sin firmas del agente en PR, issues y comentarios; aviso de un `user.email` `noreply@anthropic.com` (private-project-1 P2) | hecho (`84580cc`) |
| E17 | El check en una orden con resumen y la salida recortada (INS P12, WMF P4) | hecho (`bb1f47a`) |
| D22 | `handoff.py own-row --staged`: la propia fila comprobada al hacer el commit (INS P9) | hecho (`08bc6b6`) |
| D23 | `handoff.py set-row` (private-project-1 P7) | hecho (`0403f2b`) |
| D24 | `reviewed.sh` avisa del código sin revisar desde la última marca (private-project-1 P6) | hecho (`e93a941`) |
| D25 | `red-without-fix.sh --fix-at <commit>`; rojo de compilación frente a rojo de aserción (private-project-1 P5) | hecho (`4c6527f`) |
| D26 | `doctor.py` avisa de worktrees ya fusionados (INS P10) | hecho (`e3a7789`) |
| D27 | `doctor.py` avisa de `cd <carpeta> && …` sin `worktreeLinks` (private-project-1 P8) | hecho (`b8926e7`) |
| D28 | `doctor.py` avisa de un `core.hooksPath` absoluto al `.githooks` del checkout principal (retro `0.4.2` P3) | hecho (`204c735`) |
| D29 | `related-tests.sh` con archivos borrados (private-project-1 P11) | hecho (`a4798a0`) |
| D30 | `version.py`: existe cada ruta citada en la entrada nueva del CHANGELOG (retro `0.4.3` R1) | hecho (`785062f`) |
| D31 | `commit-msg` exige `Siguiente:`, también en las fusiones de `merge-branch.sh`; escape `GW_NO_NEXT=1` (retro `0.4.2` P4) | hecho (`7561ebf`) |
| B14 | `recover.py --state` avisa del presupuesto de compactaciones superado (private-project-1 P1) | hecho (`0.5.0`, `e1f312f`) |
| D40 | Aviso de ramas remotas con trabajo fuera de la protegida (WMF P1, private-project-1 P4) | hecho (`0.5.0`, `e1f312f`) |
| B15 | Aviso de un subagente lanzado sin `model` (portal P1) | hecho (`0.5.0`, `bdaef9d`) |
| E19 | El check falla con una `TestCase` después de `unittest.main()` (private-project-1 P2) | hecho (`0.5.0`, `a4ab81c`) |
| — | Lo de [`pending.md`](records/pending.md) marcado `0.5` | repartido en D18-D31 y E17 |
| E95 | Barrido de los leves de `scripts/apply.py` en `pending.md` (D83 n.º 5 y 9, D127, D87 n.º 6, D7, D130 y el «P6»), para el parche `0.10.1` (retro de la `0.10`, P2; usuario 2026-11-29) | hecho (2026-12-02) |
| E98 | `review-scope.py --trivial` decide sin copia del flujo (solo `vendored` la necesita) (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E99 | `review-before-main.sh` guarda también `push_files` y `create_or_update_file` sobre la rama protegida (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E100 | `gw-update` toma la etiqueta con `git fetch origin --tags --prune` y `tag --sort=-v:refname` (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E101 | El gancho `Stop` no pide CI si el último commit solo toca `paths-ignore` de `check.yml` o el ledger (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E102 | `scope-guard.py` y `task.py deviations` leen `## Files` de la ficha que entra en el mismo commit (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E103 | Avisos de `session-start.sh`/`models.py`: `Session:` buscada hacia atrás, y pies de atribución ignorados con `agentSignatures: false` (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E104 | Barrido de mejoras pequeñas de la recogida (P8: bloque de trailers en `commit-message.py`, `roadmap.py done`, «Hecho», `taskId` en `gw-init`, `</dev/null` en `check.yml`, plantilla del log de decisiones, Flatpak en `doctor.py`, `gw-selector`, `retro`, `measure.py`, dealer) (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E105 | `gw-harvest`, `gw-init` y `agent-map.md`: el subagente clona el otro repo en el scratchpad, no `add_repo` en la sesión principal (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E113 | `gw-update`: `.gw-new` que solo cambia el reparto de párrafos, rama de la actualización con el ledger apartado, etiqueta y ruta del clon de la nube, `task.py current --clear` y `handoff.py set-row --create` (recogida de la `0.10.1`, P2; usuario 2026-11-30; `0.10.1`) | hecho (2026-11-30) |
| E114 | Aviso de la lista local que falta (`requireNames`) en `doctor.py` y al inicio, `private-check.py --init-local` y mensaje de `harvest.py` sobre `GW_LOCAL_JSON` (recogida de la `0.10.1`, P3; usuario 2026-11-30; `0.10.1`) | hecho (2026-12-01) |
| E115 | `roadmap.py list` de lo abierto de todas las versiones y `questions.py answer` con un número no abierto dice cuáles lo están (recogida de la `0.10.1`, P4; usuario 2026-11-30; `0.10.1`) | hecho (2026-12-01) |
| E116 | Calidad de la revisión: `reviewed.sh` rechaza un barrido sin sus leves, receta de `/code-review medium` y coste del subagente anidado de `gw-reviewer`, recordatorio del archivo de proyecto (recogida de la `0.10.1`, P5; usuario 2026-11-30; `0.10.1`) | hecho |
| E117 | `push.sh` muestra el CI de la última subida (recogida de la `0.10.1`, P6; usuario 2026-11-30; `0.10.1`) | hecho |
| E118 | `AGENTS.md` renderizada de 154 líneas: recortar la plantilla o subir el aviso `instructionLines` (recogida de la `0.10.1`, P7; usuario 2026-11-30; `0.10.1`) | hecho |
| E119 | Barrido de menores: nombres heredados que son herramientas del proyecto y `gw-opt-tokens` (notas a `AGENTS.md`, desconectar conectores en el cliente) (recogida de la `0.10.1`, P8; usuario 2026-11-30; `0.10.1`) | hecho |
| E120 | CI de este repo: macOS solo en PR y etiquetas, `ci-local.py` tolera un `include` por expresión (usuario 2026-11-30; `0.10.1`) | hecho (2026-11-30) |
| E121 | Arreglos de la `/code-review` del bloque `0.10.1`: 10 hallazgos de `before-stop`, `push.sh`, `ci-status`, `handoff`, `apply`, `commit-message` y `gw.json` (`0.10.1`) | hecho (2026-12-02) |
| E122 | Reparto por defecto: cada id con código va a un `gw-worker` y la sesión principal planea, revisa el diff y hace el commit (`gw-orchestrate-dealer`, `AGENTS.md`); notas de `gw-opt-tokens` (`gw-opt-tokens` del bloque `0.10.1`, P1 y P2; usuario 2026-12-02; `0.10.1`) | hecho (2026-12-02) |
| E123 | `whole-read.py` rechaza `sed -i`/`perl -i` sobre un archivo de `roadmapFiles` y remite a `roadmap.py done`; clave `roadmapEditGuard` (`gw-opt-tokens` del bloque `0.10.1`, P3; usuario 2026-12-02; `0.10.1`) | hecho (2026-12-02) |
| E125 | `roadmap.py list <versión>` toma las filas que nombran la versión en su celda de tarea, y `version.py --release` falla con una fila abierta de la versión que se publica (retro de la `0.10.1`, P1; usuario 2026-12-02; `0.10.1`) | hecho (2026-12-02) |
| E126 | `scope-guard.py`: el `commit-warn` acepta los `## Files` de cualquier id de `Refs:`; barrido de sus leves C13 n.º 7, 9 y 12 (retro de la `0.10.1`, P2 y P3; usuario 2026-12-02; `0.10.2`) | hecho (2026-12-04) |
| E129 | `docs/proposals/state.json` sin la cuenta de GitHub de la autora junto a `private-project-1`: claves con el alias, y `harvest.py` las guarda ya anonimizadas (Q-69; usuario 2026-12-02; `0.10.2`) | hecho (2026-12-04) |
| E130 | `test_doctor`: el caso de `worktreeLinks` no depende de que `make` esté instalado (rojo en un equipo sin `make`; `0.10.2`) | hecho (2026-12-03) |
| E131 | `test_merge_main`: el caso sin nada que fusionar no depende del idioma de git (rojo en un equipo en español; `0.10.2`) | hecho (2026-12-04) |
| E132 | `tests-for.py`: una clase saltada entera en `setUpClass` cuenta sus tests, como en `test-run.py`, y no rechaza la subida con «a -k pattern missed» (`0.10.2`) | hecho (2026-12-04) |
| E133 | `pre-commit`: shellcheck (SC2016) acepta el patrón literal con el que busca la línea del `commit-msg`; el CI estaba en rojo (`0.10.2`) | hecho (2026-12-04) |
| E134 | Recogida de la `0.10.2` sobre los proyectos públicos: `docs/proposals/2026-12-04-harvest-0.10.2.md` (P1-P16) y `state.json`; `portal-galivelop` espera alias para un privado que nombra (`0.10.2`) | hecho (2026-12-04; aprobadas por el usuario) |
| E135 | `review-scope.py` no cuenta lo traído de `main` al fusionar (recogida P1) (`0.10.2`) | hecho (2026-12-04) |
| E136 | `before-stop.py` calla el aviso del CI con un `ci-status.py --wait` en marcha o un CI más nuevo en verde (recogida P2) (`0.10.2`) | hecho (2026-12-05) |
| E137 | `merge-main.py`: nombra lo que bloquea un merge abortado y avisa de que no fusionó; sin `--refs` con `commitRefs: false` (recogida P3) (`0.10.2`) | hecho (2026-12-05) |
| E138 | `gw-update`: `gw-worker` para las lecturas, orden de la sección del idioma del CHANGELOG, conservar lo que remite a `gw.json` y `branchCheck` en la propuesta de `AGENTS.md` (recogida P4) (`0.10.2`) | hecho (2026-12-05) |
| E139 | `review-before-main`: matcher `^mcp__.*github.*__` y mensajes con la alternativa al cuerpo que no lee (recogida P5) (`0.10.2`) | hecho (2026-12-05) |
| E140 | `other-repo-read.py` no avisa de `review-scope.py --workflow` (recogida P6) (`0.10.2`) | hecho (2026-12-04) |
| E141 | `gw-reviewer` y `/code-review`: una sola vía, con base y rama en el encargo (recogida P7) (`0.10.2`) | hecho (2026-12-05) |
| E142 | Plantilla del encargo de `gw-orchestrate-dealer`: trailers juntos, `Explore` en 350 palabras, escritor nuevo pasados ~100k (recogida P9) (`0.10.2`) | hecho (2026-12-05) |
| E143 | `handoff.py next-id`: ids de todas las ramas y de `main`, y letra sola con `taskId` en `\.\d+` (recogida P10) (`0.10.2`) | hecho (2026-12-05) |
| E144 | Instalación: `commitRefs` coherente con `merge-main.py`; `.gitignore` con `__pycache__/` y `.claude/worktrees/` (recogida P13) (`0.10.2`) | hecho (2026-12-05) |
| E145 | `push.sh` acepta un remoto descendiente y deja `push: ok` al final (recogida P15) (`0.10.2`) | hecho (2026-12-05) |
| E146 | `gw-selector`: revisión antes de la rama protegida con diff trivial en `medium medium` (recogida P16.2) (`0.10.2`) | hecho (2026-12-05) |
| E147 | Arreglos de la `/code-review` de E135-E146: `push.sh` limita el `fetch`, `next-id` con ids exactos, `changelog.py` con el preámbulo, matcher `*` en `doctor.py`, `branchCheck` como `push_scope`, merge-main con ficheros por borrar (`0.10.2`) | hecho (2026-12-05) |
| E148 | Repaso de documentación de la `0.10.2`: `config.md` ES/EN al día con E135-E147 y entrada del CHANGELOG (`0.10.2`) | hecho (2026-12-06) |
| E149 | Recogida de la `0.10.2` (`gw-harvest`, 19 proyectos): propuestas P1-P23 en `docs/proposals/2026-12-06-harvest-0.10.2.md` (`0.10.2`) | hecho (2026-12-06; aprobadas por el usuario) |
| E150 | fricciones con el ledger sucio: `reviewed.sh`, `check.sh`, `merge-main.py`, `apply.py --update` y `pre-commit` no se niegan por un árbol cuyo único cambio es el ledger (P7 de la recogida `2026-12-06`; usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E151 | `clearAfterTask`: el aviso de arranque se calla mientras la sesión no llegue a `measure.minCalls` (P14 de la recogida `2026-12-06`; usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E152 | instalación y `doctor.py`: ignorar `__pycache__/` y `.claude/worktrees/`, `Refs:` de `merge-main.py`, `--no-track` y los avisos de `doctor.py` (P21 de la recogida `2026-12-06`; usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E153 | la marca de versión de `handoff.md` no choca al fusionar (verificar primero) (P22 de la recogida `2026-12-06`; usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E154 | alarma de arranque sin `CLAUDE_CODE_REMOTE` y `wholeReadPaths` por defecto con `.claude/gw.json` (P13 y P15 de la recogida `2026-12-06`; usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E166 | integración opcional con GVSDealer (petición `P-xva4sd`): clave `gvsd` en `.claude/gw.json`; `session-start` muestra el Buzón (`gvsd inbox --json` y, ya impreso, `gvsd inbox --ack --json`; un fallo antes de imprimir deja los items sin leer, tope 15 s, nunca bloquea); `gw-init` y `gw-update` instalan las skills (`gvsd skills install --json`); pista de instalación con la etiqueta (usuario 2026-12-06; `0.10.2`) || hecho (2026-12-07) |
| E165 | Descartar el MMC en los docs: lo cubre galivelop-ade; tras la 0.11.0 viene la 1.0.0 como base y se rehace el roadmap hasta la 2.0.0 (`0.10.2`) | hecho (2026-12-06) |
| E167 | Retro del cierre de la 0.10.2: `version.py --release` dice que hay que commitear cuando el árbol ya nombra la versión, `gw-selector` con la secuencia «Closing a version» y `agent-map.md` con `changelog.py` (`0.10.2`) | hecho (2026-12-07) |
| E168 | Recogida de la 0.11 (harvest de 19 proyectos): propuestas P1-P11 en `docs/proposals/2026-12-09-harvest-0.11.md`, aprobadas por el usuario | 0.11 | hecho (2026-12-11) |
| E169 | `apply.py`: `--update` se niega en la rama protegida salvo `--allow-protected` (P1) y avisos al actualizar: «solo cambia la marca» en `.gw-new`, bitácora y `.claude/gw/*.md`, `--summary` con `--update`, `plan_gitignore` sin líneas duplicadas (P3) | 0.11 | hecho (2026-12-09) |
| E170 | `doctor.py` y `apply.py` coherentes sobre el matcher antiguo de `review-before-main`: mismo texto en `doctor.py:768`/`:774` y quitar el antiguo cuando el nuevo (E139) lo contiene (P4) | 0.11 | hecha (recogida E168) |
| E171 | Skills `gw-update` (paso 1: worktree en vez de `checkout` del clon, una orden con `set -e`, subagente para clon y CHANGELOG; paso 3: `git diff -U0` de plantillas, P2) y `gw-selector` (nombra los `.claude/gw/<skill>.md` del gancho `PreToolUse:Agent`, P9) | 0.11 | hecho (2026-12-09) |
| E172 | `merge-branch.sh` trata `docs/metrics/ledger.jsonl` como `merge-main.py` (E65): al fusionar y al quitar el worktree del subagente (P5a) | 0.11 | hecho (2026-12-09) |
| E173 | `handoff.py next-id` saca el id de `docs/tasks/<id>.md` cuando `gw.json` no tiene `plan` (P6c) | 0.11 | hecho (2026-12-09) |
| E174 | `other-repo-read.py` no avisa para la ruta de `workflowClone`; `whole-read.py` no cuenta los argumentos de `git add/rm/mv/commit` como lectura (P7a-b) | 0.11 | hecho (2026-12-09) |
| E175 | Los tests dejan rastro: registro de `related-tests.sh` y del `pre-push` que se conserva si fallan, nombres `FAIL:`/`ERROR:` al final del `tail` del `pre-push` (clave de `gw.json`) y nota de `red-without-fix.sh` con tests en el mismo archivo (P8a-c) | 0.11 | hecho (2026-12-09) |
| E176 | Rama de versión `v/<x.y.z>`: `releaseCheckBranches` y la clave `versionBranch` (E157) aceptan `v/*`, y las docs lo dicen (P11) | 0.11 | hecho (2026-12-09) |
| E177 | El tramo E22 de `tests/check.sh` arranca con SIGINT y SIGQUIT por defecto también en macOS (CI del PR #2) | 0.11 | hecho (2026-12-11) |
| E178 | GitHub Actions solo en el PR a `main` y en la etiqueta; el resto de ramas, CI local (`ciOnPush: false`); arreglos del `/code-review` del bloque | 0.11 | hecho (2026-12-11) |
| E179 | Los repos temporales de los tests no corren mantenimiento de git en segundo plano y su borrado tolera un archivo que desaparece (`maintenance.lock`, CI de macOS del PR #6; Q-74) | 0.11 | hecho (2026-12-12) |

## `0.5.1` — parche

| Id | Tarea | Estado |
|---|---|---|
| D6 | `worktree.baseRef: "head"` en el `settings.json` que instala el flujo (de la `0.4.4`) | hecho |
| E25 | Retro `0.4.2` P5: la regla QUOTED del `pre-commit` sin falsos positivos en `.md` (de la `0.4.4`) | hecho |
| E20 | `check.sh`: registro fijo `.git/gw/check-<sha>.log`, cerrojo con pid y línea final con las secciones que fallaron; `merge-branch.sh` lo usa y apunta el verde (retro `0.5.0` R1) | hecho |
| D44 | Marcar como revisado no cuesta otro check: el `pre-push` da por verde un commit que solo añade la marca de revisión a uno ya en verde, o rama y `main` se suben en un solo `git push` (usuario, 2026-11-04: la subida de la `0.5.0` corrió tres checks casi iguales) | hecho |
| D41 | El gancho `Stop` avisa en una línea, sin pedir subir, mientras corre un check o un push (retro `0.5.0` R5; depende de E20) | hecho |
| D45 | `apply.py --update` no borra los pasos propios del CI del proyecto: por qué el `.gw-new` no salvó el `check.yml` del portal al pasar a la `0.5.0`, con su test (recogida `0.5.1`, portal P2) | hecho |
| B17 | `gw-orchestrate-dealer`: un subagente que escribe en segundo plano trabaja siempre en un worktree, aunque sea uno solo (recogida `0.5.1`, image-generator P1) | hecho |
| E23 | La caché del check se invalida al cambiar un archivo ignorado que el check lee (`.claude/gw.local.json`), o el verde reutilizado lo avisa (recogida `0.5.1`, portal P3) | hecho |
| D46 | Tras migrar nombres (A8), `apply.py --update` o `doctor.py` listan los usos de rutas viejas en los archivos propios del proyecto (recogida `0.5.1`, portal P1) | hecho |
| D47 | El `pre-push` que para datos privados dice que los commits aún no están subidos y propone `--amend` o `rebase -i` solo sobre ellos (recogida `0.5.1`, portal P4) | hecho |
| E24 | Lo probado con un doble lleva una prueba de humo con lo real: nota en `patterns.md` y regla `(criterio)` en `REVIEW.md` (recogida `0.5.1`, world-maker-fantasy P3) | hecho |
| D51 | `apply.py --update` no siembra la plantilla de la bitácora en el destino de una carpeta que mueve (con `log` dentro de ella, se perdía la bitácora al pasar a la `0.5`), con su test (recogida de cierre `0.5.1`, world-maker-fantasy P1) | hecho |
| D52 | `apply.py` decide si conserva un script viejo por su ruta entera (`.claude/gw/scripts/<nombre>`), no por un nombre igual en otra ruta, con su test (recogida de cierre `0.5.1`, world-maker-fantasy P2) | hecho |
| E26 | `red-without-fix.sh` no busca código de test en textos y datos (`.md`, `.json`, `.yml`, `.properties`, `.txt`, `.csv`): la prosa casaba con `it(`, con su test (recogida de cierre `0.5.1`, private-project-1 P1) | hecho |

## `0.5.2` — parche

| Id | Tarea | Estado |
|---|---|---|
| B20 | `measure.py` mide el registro de un subagente (`subagents/agent-*.jsonl`, todas sus líneas con `isSidechain`), con su test (recogida `0.6`, image-generator P1) | hecho |
| D57 | `harvest.py` sigue los renombrados (`-M`) y no repite las ideas de un archivo movido; una idea recortada dice «… (truncated)» (recogida `0.6`, image-generator P2) | hecho |
| D58 | La plantilla de la bitácora solo explica `logRows` si está encendido; `handoff.py close-row` avisa y sale con 1 si está apagado, como `set-row` (recogida `0.6`, image-generator P3) | hecho |
| D59 | `commitNext: true` por defecto en `templates/gw.json`, como pide la plantilla de `AGENTS.md` (recogida `0.6`, image-generator P4) | hecho |
| D60 | Las plantillas de `AGENTS.md` nombran `handoff.py set-row` y `close-row` para la fila propia de la bitácora (recogida `0.6`, private-project-1 P2) | hecho |
| D64 | `gw-selector`: la línea del modelo separa sesión y subagentes y da el actual (`Sesión: <recomendado> (actual: <X>; /model para cambiarlo) · Subagentes: <peldaño> · Skill: <y>`); si la sesión orquesta con `gw-orchestrate-dealer`, su modelo es el de la fila de más riesgo que reparte, como mínimo medio (usuario, 2026-11-05) | hecho |
| B21 | Guarda del contexto de arranque y del bucle de compactaciones: tras un `/clear` o una compactación, `measure.py` lee del registro el uso del primer turno (`input` + `cache_read` + `cache_creation`) y lo compara con el **punto de corte de la compactación** (clave en `.claude/gw.json`; por defecto, el del modelo), no con la ventana. El `SessionStart` avisa por encima del 25 % y da la alarma por encima del 50 % (claves); si tras una compactación el arranque vuelve a pasar el umbral, es un bucle: alarma y para, con el «Presupuesto de compactaciones». El aviso nombra al culpable con un desglose determinista (bitácora, `AGENTS.md`/`CLAUDE.md`, salida de los ganchos, skills y herramientas, resto del sistema) y la orden que lo arregla. Caso real: un proyecto con corte a 140k entró en bucle porque releer el contexto ocupaba el 70 %; aquí, ~82k de 200k tras `/clear` con la bitácora en ~9k (usuario, 2026-11-05) | hecho |
| D65 | Historizar la bitácora: tope de tamaño total de `docs/handoff.md` (clave en `.claude/gw.json`) que `handoff.py check` avisa y que B21 usa como culpable; `handoff.py archive` mueve los «Pendiente» y leves de versiones ya publicadas a `docs/records/handoff-archive.md` (que no se lee al empezar), dejando una línea con el enlace; tras compactar, `recover.py` y el `SessionStart` releen solo el estado y el siguiente paso (usuario, 2026-11-05) | hecho |
| D69 | Tipo `hotfix` en `commitFormat` y en `version.py` (cuenta como parche), con su test, para que los proyectos en `0.5` acepten el tipo antes de la ficha de tarea (C11) ([`I-lifecycle.md`](design/I-lifecycle.md) Q11; usuario, 2026-11-08) | hecho |
| D66 | Cada versión repasa la documentación para personas (`README.md` ↔ `README.es.md`, `docs/es/` ↔ `docs/en/`, roadmap) contra su CHANGELOG antes de la subida a `main` (`AGENTS.md`); `version.py --release` falla si un archivo de `releaseDocs` (clave en `.claude/gw.json`; por defecto `[]`, aquí los dos README) no nombra la versión que se publica. Caso real: la `0.5.1` salió con el README en «Estado: `0.4.3`» (usuario, 2026-11-06) | hecho |
| D70 | `measure.py --since` elige la sesión correcta, no la del registro más nuevo (recogida de cierre `0.6`, private-project-1 P2) | hecho (2026-11-11) |
| D71 | `handoff.py close-row` y `set-row` toman la rama del mismo modo (recogida de cierre `0.6`, private-project-1 P3) | hecho (2026-11-11) |
| D72 | El encargo de `gw-orchestrate-dealer` dice quién sube (en la rama de trabajo, el subagente; en un worktree, no) y qué hace con su commit (sin commitear, o con su fila de la bitácora en el mismo commit); la principal mira `git status -sb` al volver (recogida de cierre `0.6`, image-generator P2, world-maker P1) | hecho (2026-11-11) |
| D73 | `gw-update` termina abriendo el PR de la rama de actualización a la protegida (recogida de cierre `0.6`, instalador P1) | hecho (2026-11-11) |
| D74 | `related-tests.sh` dice cuántos archivos y la ruta de un temporal con la orden, no la lista entera (recogida de cierre `0.6`, world-maker P2) | hecho (2026-11-11) |
| D75 | Paso de cierre de una ronda de pruebas: llamar al script del proyecto que para lo levantado (servidores, modelos, inhibidores de suspensión) (recogida de cierre `0.6`, world-maker P7) | hecho (2026-11-11) |
| D88 | El gancho `Stop` no pide subir mientras hay subagentes en segundo plano (amplía D41); primero se comprueba aquí cómo lo detecta world-maker (recogida de cierre `0.6`, world-maker P4) | hecho (2026-11-11) |
| B22 | `measure.py` muestra el `action` de las llamadas a Artifact en HEAVIEST RESULTS (recogida de cierre `0.6`, portal P4) | hecho (2026-11-11) |
| B23 | `prototype` publica el Artifact (con su `quickstart`) desde un subagente que devuelve solo la URL (recogida de cierre `0.6`, portal P3) | hecho (2026-11-11) |
| B24 | La revisión de la fase 1 empieza tras `/clear` o en un subagente limpio (`AGENTS.md`, `gw-selector`) (recogida de cierre `0.6`, portal P2) | hecho (2026-11-11) |
| B25 | `gw-scout-updates` con 2 subagentes (recogida de cierre `0.6`, private-project-1 P4) | hecho (2026-11-11) |
| D76 | Candado de `check-green.sh`: el mismo pid actualiza sha y registro, un `check.lock.steal` sin pid no bloquea, un proceso de otro usuario se trata igual que en `before-stop.py`; `before-stop.py` compara el sha completo de `check.sh` con HEAD (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgos 1-4) | hecho (2026-11-11) |
| D77 | `merge-branch.sh` valida `check` y `checkWrapper` antes de fusionar (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgo 5) | hecho (2026-11-11) |
| D78 | `pre-push`: vuelve a mirar la caché de verdes tras esperar el candado; con el mismo árbol en una ref protegida y en una rama, la rama también se comprueba; `lock_wait` local (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgos 6-8) | hecho (2026-11-11) |
| D79 | `private-check.py amend_advice`: sin `rebase -i` sobre una etiqueta o `HEAD`, sin `git add -A` y sin el `cfg` que no usa (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgos 11 y 14) | hecho (2026-11-11) |
| E38 | `pre-commit`: `PROSE_ASSIGN` no deja pasar un secreto de una palabra en mayúscula entre comillas en un `.md`; `md_prose_dropped` sin un proceso por línea (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgos 12-13) | hecho (2026-11-11) |
| E39 | `check.sh` sin `--quiet` conserva TTY y colores (regresión de E17; se reproduce con un test antes) (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgo 10) | hecho (2026-11-11) |
| E40 | Poda de los `check-<sha>.log` de `.git/gw`: se guardan los últimos `checkLogKeep` (20) (recogida de cierre `0.6`, revisión `0.5.1` del instalador, hallazgo 9) | hecho (2026-11-11) |

## `0.6` «Medir»

| Id | Tarea | Estado |
|---|---|---|
| H16 | Recogida de la `0.6` (`gw-harvest`) y sus propuestas, al usuario | hecho (B20, D57-D60 a la `0.5.2`; D61-D63 a la `0.7`) |
| H17 | Notas del usuario (SDD, DDD, TDD, exploración, ficha de tarea, hecho por entorno) y cuatro referencias externas, repartidas en propuestas: [`2026-11-08-notes-and-references.md`](proposals/2026-11-08-notes-and-references.md); aprobadas las 13 y las 5 preguntas (usuario, 2026-11-08); el diseño que las une, [`I-lifecycle.md`](design/I-lifecycle.md), cerrado con su `grilling` (12 respuestas, 2026-11-08) | hecho |
| H18 | Recogida de cierre de la `0.6` (`gw-harvest`) antes de publicarla: los arreglos, al siguiente parche de la `0.5`; los evolutivos, repartidos entre las versiones (usuario, 2026-11-11) | hecho (2026-11-11; 28 propuestas y 14 hallazgos de la revisión `0.5.1` del instalador: D70-D79, D88, B22-B25 y E38-E40 a la `0.5.2`; B26-B29, D82, D84-D86 y E43 a la `0.6`; D80, D81, D83, D87 y E41 a la `0.7`; E42 a la `0.8`; portal P6 descartada) |
| H19 | Recogida de la `0.6.0` (`gw-harvest`) antes de publicarla (usuario, 2026-11-13: los arreglos, a la `0.6.0`; los evolutivos, a la `0.7` y la `0.8`) | hecho (2026-11-13; 12 propuestas: D90-D93 y B30 a la `0.6`; E48, D94-D96, E49 y B31 a la `0.7`; E50 a la `0.8`) |
| H20 | Recogida de la `0.7` (`gw-harvest`) al empezarla, con `private-project-4` por primera vez (usuario, 2026-11-14) | hecho (2026-11-14; 14 propuestas: D97-D103 al parche `0.6.1`, E51, E52, B36 y E41 ampliada a la `0.7`, E53 a la `0.8`) |
| H21 | Recogida de cierre de la `0.7` (`gw-harvest`) antes de publicarla (usuario, 2026-11-15) | hecho (2026-11-15; 15 propuestas: D109-D115 al parche `0.6.2`; E58-E61 a la `0.8`; 4 no aprobadas) |
| H22 | Recogida de apertura de la `0.8` (`gw-harvest`) al empezarla (AGENTS.md) | hecho (2026-11-15; 1 propuesta del instalador aprobada: D122 al parche `0.7.1`; su P2 amplía E58) |
| A10 | Hojas de presentación del flujo, de una página A4: para quien contrata desarrollo, `docs/es/mkt-workflow.md` ↔ `docs/en/mkt-workflow.md` (qué resuelve, cómo se trabaja, qué garantiza), y para equipos que lo instalan, `docs/es/mkt-adoption.md` ↔ `docs/en/mkt-adoption.md` (usuario, 2026-11-09), con su HTML y su PDF final generados desde el `.md` por un script, para que no se desfasen; se repasa en cada versión (D66) (usuario, 2026-11-06) | hecho (`scripts/mkt-sheet.py`, estilo del portal) |
| B1 | Gancho `Stop` que lee los logs de sesión | hecho (`scripts/metrics.py record`, clave `metrics`) |
| B2 | `docs/metrics/ledger.jsonl` en el repo | hecho (`merge=union` en `.gitattributes`; falta que `apply.py` lo ponga en los proyectos) |
| B3 | Qué se guarda: tokens por modelo y tipo, fecha, rama, `Refs`, subagente; precios en tabla con fecha | hecha (2026-11-09; campos con B1, `metrics.prices` y `metrics.py price`) |
| B4 | Informes por periodo: `metrics.py report --period …` y skill `gw-metrics` | hecho (2026-11-09; `metrics.reports`, `--write`) |
| B5 | Comparaciones: `metrics.py compare` | hecho (2026-11-09; anterior o `--against`) |
| B6 | Aviso en el `SessionStart` cuando un modelo gasta 1,5× su media | hecho (2026-11-09; `metrics.alert`, hoy y ayer) |
| B7 | `models.disabled` en `gw.json`, con su gancho | hecho (2026-11-09; `subagent-cap.py` deniega, `models.py`) |
| B8 | Señales de calidad junto al gasto (la tabla determinista, en «Después») | hecho (2026-11-09; `metrics.py quality`, trailers `Findings`/`Retries`, `metrics.quality`) |
| B10 | El `gw-selector` recomienda modelo y esfuerzo de la sesión principal | hecho (2026-11-09; columna de esfuerzo, línea `Session: <modelo> <esfuerzo> (current: …)` y `sessionEffort` en `selector.cases`) |
| B11 | Modelo y esfuerzo por agente (palancas de Claude Code) | hecho (2026-11-09; `models.agentFields` en `subagent-cap.py`, `models.checkLevers` en `doctor.py`, regla en `gw-selector` y `gw-orchestrate-dealer`) |
| E21 | `scripts/tests-for.py <archivos>` (clave `testMap`; no `related-tests.py`: chocaba con `related-tests.sh` y su test): los tests de un cambio, citado en el encargo de `gw-orchestrate-dealer`; en `REVIEW.md`, un script que hace commits se prueba con los ganchos instalados (retro `0.5.0` R2) | hecha (2026-11-09) |
| B16 | `gw-orchestrate-dealer`: los hallazgos aprobados de un `/code-review` se reparten a subagentes por grupo de archivos (retro `0.5.0` R3) | hecha (2026-11-10; regla «Approved review findings are dealt by group of files») |
| D42 | `gw-orchestrate-dealer`: carpeta `scratchpad/<id>/` por agente, comprobar la base del worktree y cortar con `TaskStop` (retro `0.5.0` R4) | hecha (2026-11-10; carpeta `{scratch}/<id>-<topic>/`, como la rama; `{head}` en el encargo) |
| E22 | `tests/check.sh` corre también, con el Python más viejo disponible (3.8+, más viejo que `python3`), la compilación de todo y los tests del cambio (`tests/old-python.sh` con `tests-for.py`; las suites de ganchos, solo si cambiaron), o avisa si no hay (retro `0.5.0` R6) | hecha (2026-11-10) |
| B18 | Revisión por bloques en una rama larga: `/code-review` del diff nuevo en cada bloque cerrado, en `gw-selector` y la plantilla de `AGENTS.md` (recogida `0.5.1`, world-maker-fantasy P1) | hecha (2026-11-10; fila «Closing a block or phase» y fase 1 de las plantillas y de `AGENTS.md`) |
| D48 | `handoff.py next-id <prefijo>`: el siguiente id libre mirando las ramas remotas antes de numerar, con `free_id` (recogida `0.5.1`, world-maker-fantasy P2) | hecha (2026-11-10; mira copia, índice y todas las ramas locales y remotas; `--fetch`; `clash` ya sugiere bien los ids sin guion) |
| D43 | Tamaño de commit y de revisión: avisar, sin bloquear, de un commit de más de ~400 líneas cambiadas (LOC); la unidad de revisión es el bloque o tarea de ~1000 líneas, revisado al cerrarse (B18), y el PR a `main` suma bloques ya revisados. No cuentan los documentos emparejados, las copias instaladas de `.claude/gw/` ni lo generado; los umbrales, en `.claude/gw.json` (usuario, 2026-11-04) | hecha (2026-11-10; `change-size.py` desde el `commit-msg`, clave `changeSize`; el bloque empieza tras el último commit con `Findings:`) |
| D49 | El `pre-push` de una rama que no es `main` exige solo los tests relacionados (`related-tests.sh`); el check completo pasa a la subida a `main` y a los cambios de entorno. El CI de GitHub sigue completo en cada push, sin bloquear, y se mira al cerrar cada bloque con `ci-status.py`; absorbe parte de D44 (usuario, 2026-11-04) | hecha (2026-11-10; claves `branchCheck` y `fullCheckPaths`, `config.py push-scope`; sin `relatedTests`, el completo) |
| D50 | Commits con traza: los `feat`/`fix` (y un `refactor` grande) llevan en el cuerpo `Técnica:` (la decisión y lo descartado) y `Problemas:` (qué falló y cómo se resolvió, o «ninguno»). El `commit-msg` comprueba que estén, con los tipos en `.claude/gw.json`; `REVIEW.md` pide su calidad como regla de criterio y la retro la repasa. Quedan fuera `docs`, `WIP` y la marca de revisión (usuario, 2026-11-04). **Absorbida por C11** (usuario, 2026-11-08): el razonamiento va a la ficha y el commit solo resume | hecho (2026-11-18; por C11: ficha docs/tasks/<id>.md y decision log) |
| D53 | `ownedFiles` en `.claude/gw.json`: archivos del flujo que el proyecto hizo suyos; `apply.py --check` no los da por desviados y `doctor.py` no recomienda `/gw-update` por ellos (recogida de cierre `0.5.1`, world-maker-fantasy P3) | hecha (2026-11-10; patrones `fnmatch`, `config.owned`; aviso si queda un `.gw-new`) |
| D54 | `ciOnPush` en `.claude/gw.json`: `check.yml` corre en cada push o solo en los PR, sin editarlo (recogida de cierre `0.5.1`, world-maker-fantasy P4) | hecha (2026-11-10; `branches-ignore: ['**']` al aplicar; pista en `ci-status.py`) |
| B19 | `gw-update` reparte la reconciliación de cada `.gw-new` a un subagente que devuelve la tabla de desvíos; el `/code-review` de la rama de actualización deja fuera las copias idénticas del flujo (recogida de cierre `0.5.1`, world-maker-fantasy P5) | hecha (2026-11-10; pasos 3-5 de la skill: tabla «desvío · arriba · decisión» por subagente ligero y `/code-review` sin las copias idénticas) |
| E27 | `shellcheckVersion` en `.claude/gw.json`: el CI instala esa versión y `tests/shellcheck.sh` avisa, con la orden para instalarla, si la local es otra (retro `0.5.1` R1) | hecha (2026-11-11; el CI la instala con `pip install shellcheck-py==X.Y.Z.*`; en el CI una versión distinta falla) |
| D55 | `roadmap.py show <id>` y `roadmap.py done <id>`: ver o marcar una fila del roadmap en los dos idiomas sin leerlo entero (retro `0.5.1` R4) | hecho (2026-11-11; `scripts/roadmap.py`, clave `roadmapFiles` (la `roadmap` reservada sigue siendo booleana); marca los dos idiomas o ninguno) |
| D56 | `ci-status.py --failed`: de cada job en rojo, solo el paso que falló y sus líneas de error, con tope en una clave y la URL del registro entero (retro `0.5.1` R5) | hecho (2026-11-11; `--failed`: el paso de la API de jobs y, del registro, de su cabecera `Run …` a su última línea `##[error]`, sin la orden plegada; tope `ciFailedLines` (40) o `--lines`) |
| B26 | Aviso al leer entera la bitácora o un registro de más de `wholeReadWarnBytes` (20000) (recogida de cierre `0.6`, private-project-1 P1) | hecho (2026-11-11) |
| B27 | Diffs triviales revisados sin subagente; los arreglos de la fase 1, a `sonnet` (recogida de cierre `0.6`, private-project-1 P7) | hecho (2026-11-11) |
| B28 | Tipo de subagente ligero (`gw-worker`, en `.claude/agents/`) con solo las herramientas del encargo; lo crea `gw-init` y lo nombra el encargo del dealer (recogida de cierre `0.6`, private-project-3 P1) | hecho (2026-11-11) |
| B29 | `measure.py` mide la sesión anterior de la misma rama si la actual tiene menos de `measure.minCalls` (5) llamadas (tras un `/clear`) (recogida de cierre `0.6`, world-maker P5) | hecho (2026-11-11) |
| D82 | Lo copiado tal cual del flujo (`vendored`) queda fuera del `/code-review` de la fase 1 (vecino de D53 y B19) (recogida de cierre `0.6`, instalador P2) | hecho (2026-11-11) |
| D84 | `templates/github/check.yml` lee de `.claude/gw.json` los directorios de Node y Rust y usa `Swatinem/rust-cache` (recogida de cierre `0.6`, instalador P5) | hecho (2026-11-11) |
| D85 | `recover.py --state` avisa de una revisión atrasada (umbral `changeSize.block`) (recogida de cierre `0.6`, world-maker P3) | hecho (2026-11-11) |
| D86 | `merge-branch.sh` reconoce el conflicto en la bitácora y da la orden para resolverlo, con su test (recogida de cierre `0.6`, portal P5) | hecho (2026-11-11) |
| E43 | `doctor.py` avisa de carpetas con `test_*.py` que ningún comando del check corre; carpetas excluidas configurables (recogida de cierre `0.6`, instalador P3) | hecho (2026-11-11) |
| E44 | El check corre `version.py --release` también en las ramas `version/*` (clave `releaseCheckBranches`), no solo en el `pre-push` a `main` (retro `0.5.2` R2) | hecho (2026-11-13; en `scripts/check.sh`, no en el `pre-push`: una subida a mitad de versión no se bloquea) |
| D81 | `scripts/backport.sh <sha>...`: cherry-pick en orden topológico (`-m 1 -x`), bitácora y roadmap con la versión del parche, vacíos saltados, para en un conflicto de código y comprueba con `git cherry`; trae también los archivos de recogida de la rama; en la guía de parches y `docs/agent-map.md` (recogida de cierre `0.6`, image-generator P1; retro `0.5.2` R3) | hecho (2026-11-13) |
| D89 | `handoff.py`: `published_version` usa la etiqueta más alta también cuando hay `plugin.json` en el repo del flujo, para que `archive` no se adelante a una versión sin publicar (retro `0.5.2` R4) | hecho (2026-11-13) |
| E45 | Check rápido: `scripts/test-run.py` corre la suite de Python en paralelo, una clase de test por proceso, las más lentas primero, entre `testJobs` procesos (por defecto, uno por núcleo) y la pasada E22 va a la vez que la principal; mismos tests en local y en el CI; objetivo, el check completo en 10-15 min (usuario, 2026-11-12: tardaba 50-80 min) | hecho (2026-11-12) |
| E46 | Los archivos de test más caros según `test-run.py --times` montan sus repos de prueba una vez por clase, con estado limpio en cada test (sigue a E45): `Snapshot` de `tests/test_hooks.py` (`build()` una vez, copia de la carpeta en la misma ruta por test) en las tres `Base`, `Hook` y `Doctor`; la suite, de 556 s a 352 s con 4 núcleos | hecho (2026-11-12) |
| E47 | El `pre-push` pide el check completo solo por las claves de `.claude/gw.json` que cambian lo que corre el check; las demás, con los tests del cambio (sigue a E45): `config.py push-scope --commits` compara las claves de cada commit nuevo con sus padres y solo cuentan las que no están en `fullCheckSkipKeys` (nueva; por defecto, las que no lee ningún script del check); un config roto o ausente a cualquier lado, completo | hecho (2026-11-12) |
| A13 | Repaso de todo lo hecho hasta la `0.6` para que `.claude/gw.json` esté lo más completo posible: cada umbral, ruta, aviso o comportamiento que aún va fijo en el código pasa a ser una clave activable o configurable, con su valor por defecto, su entrada en `config.py`, el esquema y `docs/es/config.md` (regla «Todo configurable»; usuario, 2026-11-12) | hecho (2026-11-13) |
| D90 | `handoff.py closed` da la orden que lo arregla (`handoff.py done '<id>: …'`) (recogida `0.6.0`, world-maker P1) | hecho (2026-11-13) |
| D91 | Los ejemplos de `merge-branch.sh` (plantillas de `AGENTS.md`, con `$'…'` para los saltos de línea; el dealer no tiene) llevan el trailer `Siguiente:` que pide `commitNext` (recogida `0.6.0`, instalador P2) | hecho (2026-11-13) |
| D92 | El encargo de `gw-orchestrate-dealer` pide al subagente no responder hasta que acabe su trabajo de fondo (recogida `0.6.0`, image-generator P3) | hecho (2026-11-13) |
| D93 | `gw-orchestrate-dealer`: al aplicar un documento de otro repo, el subagente devuelve cada punto con su texto literal y su ruta, no un resumen (recogida `0.6.0`, portal P1) | hecho (2026-11-13) |
| B30 | La fase 2 de las plantillas de `AGENTS.md` y `gw-opt-ai` (`disable-model-invocation`) dicen lo mismo sobre quién la lanza (recogida `0.6.0`, image-generator P1) | hecho (2026-11-13) |
| B33 | El `pre-push` de una rama no corre los tests relacionados cuando el check completo está en verde en caché sobre el mismo árbol, y cuando los corre usa `scripts/test-run.py` en paralelo (retro `0.6.0` R1) | hecho (2026-11-14) |
| B34 | `apply.py .` (o `version.py <X.Y.Z>`) deja `"version"` de `.claude/gw.json` en la versión de `plugin.json` (retro `0.6.0` R2) | hecho (2026-11-14) |
| B35 | `roadmap.py list <versión> [--status <estado>]`: ids y estado de las filas de una versión, sin leer el roadmap (retro `0.6.0` R4) | hecho (2026-11-14) |

## `0.6.1` — parche

| Id | Tarea | Estado |
|---|---|---|
| D97 | El `commit-msg` rechaza `Findings:` y `Retries:` fuera del último párrafo de trailers (`change-size.py` y `metrics.py` solo leen ese párrafo), con su test (recogida `0.7`, world-maker-fantasy P1, private-project-2 P1) | hecho (2026-11-14) |
| D98 | `red-without-fix.sh` sin `git stash`: revierte el arreglo con una copia de los archivos y la restaura siempre, con su test (recogida `0.7`, image-generator P1) | hecho (2026-11-14) |
| D99 | `gw-update`: sigue la skill de la etiqueta destino, no la copia vieja del proyecto; abre el PR tras las tres fases; el CI del PR corre el `pre-commit` viejo de la rama base y se resuelve con `gw-allow-secret` (recogida `0.7`, private-project-3 P1) | hecho (2026-11-14) |
| D100 | El aviso de nombres viejos de `apply.py` (`plan_legacy_names`) salta los `roadmapFiles` y no propone un nombre nuevo que no existe en el proyecto, con su test (recogida `0.7`, world-maker-fantasy P2) | hecho (2026-11-14) |
| D101 | `harvest.py` saca ideas solo de las líneas añadidas en el rango: archivar la bitácora no devuelve ideas viejas, con su test (recogida `0.7`, portal P1) | hecho (2026-11-14) |
| D102 | El valor por defecto de `doctorTestDirsIgnore` (esquema y `templates/gw.json`) incluye `.claude/skills` (recogida `0.7`, private-project-3 P2) | hecho (2026-11-14) |
| D103 | El encargo de `gw-orchestrate-dealer` dice dónde viven los tests de cada capa (recogida `0.7`, image-generator P3) | hecho (2026-11-14) |
| D104 | «Pendiente» sale de la bitácora a su propio archivo (clave `pendingFile`, por defecto `docs/records/pending.md`); la bitácora deja el puntero y la cuenta, y `handoff.py check --strict` lo exige (retro `0.6.1`, T1) | hecho (2026-11-14) |
| D105 | `roadmap.py check` en el check: por versión, los mismos ids en cada archivo de `roadmapFiles` (retro `0.6.1`, R1) | hecho (2026-11-14) |
| D106 | `tests-for.py --run` pasa shellcheck a los `.sh` del cambio (retro `0.6.1`, R2) | hecho (2026-11-14) |
| D107 | `gw-orchestrate-dealer`: la subida final del subagente va en primer plano, y la sesión principal para con `TaskStop` al que no vuelve con su commit ya subido (retro `0.6.1`, R3) | hecho (2026-11-14) |
| D108 | El `commit-msg` repite el aviso de presupuesto de compactaciones superado en el commit que cierra una fase o versión y pide `/clear` (retro `0.6.1`, T3) | hecho (2026-11-14) |

## `0.6.2` — parche

| Id | Tarea | Estado |
|---|---|---|
| D109 | `reviewed.sh` toma como base el árbol vacío (como el `pre-push` en una rama nueva) cuando la protegida no existe en el remoto, para que el `pre-push` deje crearla, con su test (recogida de cierre `0.7`, private-project-4 P1) | hecho (2026-11-15) |
| D110 | `before-stop.py` no cuenta como sin subir lo que ya está en la rama protegida del remoto (`@{u}..HEAD --not <remoto>/<protegida>`): los commits de `main` traídos por merge no cuentan, con su test (recogida de cierre `0.7`, world-maker-fantasy P1) | hecho (2026-11-15) |
| D111 | `gw-orchestrate-dealer`: tras la fusión, los arreglos van a un subagente nuevo con el archivo de hallazgos (`merge-branch.sh` borra el worktree) (recogida de cierre `0.7`, image-generator P1) | hecho (2026-11-15) |
| D112 | `gw-orchestrate-dealer`: un rojo solo es preexistente si falla igual en `origin/<protegida>`, con la salida de las dos corridas, y la sesión principal lo comprueba (recogida de cierre `0.7`, world-maker-fantasy P2) | hecho (2026-11-15) |
| D113 | El revisor de la fase 1 recibe `pendingFile` con «no informes de lo que ya está aquí» (`AGENTS.md`, su plantilla o `review-scope.py`) (recogida de cierre `0.7`, image-generator P2) | hecho (2026-11-15) |
| D114 | La plantilla de `AGENTS.md` nombra `ci-status.py` (y `--failed`) al mirar el CI (recogida de cierre `0.7`, private-project-4 P4) | hecho (2026-11-15) |
| D115 | La plantilla de `AGENTS.md` nombra el gancho `Stop` de la nube que pide firmar como Claude y dice que no se sigue (recogida de cierre `0.7`, private-project-1 P3) | hecho (2026-11-15) |
| D116 | `tests-for.py --run` pasa shellcheck a los `.sh` del cambio **antes** de los tests y para en su primer fallo; el encargo de `gw-orchestrate-dealer` pide shellcheck de los `.sh` tocados antes de cada commit (retro `0.6.2`, R1) | hecho (2026-11-15) |
| D117 | `merge-branch.sh --defer-check` fusiona y limpia sin check (y lo dice), para todas las ramas de una oleada salvo la última; el dealer lo usa (retro `0.6.2`, T1) | hecho (2026-11-15) |
| D118 | `tests-for.py --why` dice qué regla de `testMap` y qué archivo cambiado traen cada test, y el encargo del dealer usa `--diff {head}` como base (retro `0.6.2`, T2) | hecho (2026-11-15) |
| D119 | `subagent-cap.py` avisa cuando un `general-purpose` se lanza con `sonnet` y `low`/`medium` y existe `.claude/agents/gw-worker.md` (retro `0.6.2`, T3) | hecho (2026-11-15) |
| D120 | `gw-orchestrate-dealer`: tras aceptar el informe de un subagente, la sesión principal lo para con `TaskStop` (retro `0.6.2`, T4) | hecho (2026-11-15) |
| D121 | El mensaje de `version.py --release` sin la recogida dice cómo traerla de la rama donde se hizo (solo su archivo: `git checkout <sha> -- <proposalsDir>/<archivo>.md`) (retro `0.6.2`, N1) | hecho (2026-11-15) |

## `0.7` «Preguntar»

Lo que no se hizo en la `0.7` pasó a la `0.8` (usuario, 2026-11-15).

| Id | Tarea | Estado |
|---|---|---|
| E41 | El `pre-commit` rechaza un autor de la lista `authorDeny` (vacía por defecto en los proyectos; con Claude en este repo); cambia la línea de `AGENTS.md` que dice que ningún gancho comprueba el autor (recogida de cierre `0.6`, private-project-1 P6); también comprueba el committer y `doctor.py` avisa si `user.email` es la del agente (recogida `0.7`, image-generator P2, private-project-2 P2) | hecho (2026-11-14; `config.py author-check` con `git var` en el `pre-commit`, y sobre los commits nuevos en el `pre-push` y en `--range` del CI; sin distinguir mayúsculas: correo entero o palabra entera del nombre; un `gw.json` ilegible avisa y sigue, como `protectedPaths`) |
| E48 | `red-without-fix.sh` revierte solo el arreglo dentro del archivo del test (`--patch <diff>` o `--lines A-B`): tests en línea de Rust y otros (recogida `0.6.0`, instalador P1) | hecho (2026-11-14) |
| B32 | `apply.py` añade `docs/metrics/ledger.jsonl merge=union` al `.gitattributes` del proyecto, con su test, para que dos ramas que apuntan gasto no choquen al fusionar (revisión de fase 1 de la `0.6.0`; resto de B2) | hecho (2026-11-14) |
| E51 | El check valida el YAML de `.github/workflows/*.yml` con el lector de `ci-local.py`, tras una clave de `.claude/gw.json` (recogida `0.7`, instalador P1) | hecho (2026-11-14) |
| E52 | `apply.py --dry-run --summary` y los renombrados en el ensayo (recogida `0.7`, private-project-3 P3) | hecho (2026-11-14) |
| B36 | El registro de métricas no lleva commits propios: el `pre-commit` lo añade al siguiente commit de trabajo (recogida `0.7`, world-maker-fantasy P3; junto a B32) | hecho (2026-11-14) |
| E54 | `apply.py --update` añade `ci-local.py --validate` a la lista `check` de los proyectos ya instalados, con aviso en el resumen de `--dry-run` (pregunta abierta de E51; usuario, 2026-11-15) | hecho (2026-11-15; `plan_ci_validate` en la acción `merge` de `gw.json`: antes de `tests-after-main.py` o al final; no con `ciYamlCheck: false`, ni si ya está, ni en el repo del flujo; `check` ausente o raro falla cerrado) |
| E55 | Con `gw.json` ilegible, el `pre-commit` lee `authorDeny` de `HEAD` antes de dejar pasar el commit (menor de la revisión de E41; usuario, 2026-11-15) | hecho (2026-11-15; `config.py --rev HEAD author-check`; sin `gw.json` legible en `HEAD` (primer commit, ausente o roto) avisa y sigue) |
| B37 | Un único factor `GW_TEST_TIMEOUT_SCALE` (por defecto 1; el CI de macOS lo sube) para los esperas de los tests, desde un helper común de `tests/`, y `tests/check.sh` lista los `timeout=` literales nuevos fuera de él (retro del bloque `0.7`, P1; usuario, 2026-11-15) | hecho (2026-11-15; `tests/waits.py`: `timeout()` y `wait_for()`; `tests/test_waits.py` rechaza un `timeout=`, plazo o bucle de sondeo literal fuera de él; el CI de macOS pone 3) |
| E56 | Gancho `PreToolUse` sobre `Edit`/`Write` que, en el repo del flujo, avisa (sin bloquear) al editar `.claude/gw/`, `.claude/skills/` o `.githooks/` con la ruta de la fuente (retro del bloque `0.7`, P2; usuario, 2026-11-15) | hecho |
| E57 | `retro`: al cerrar un bloque, propone una tarea `B` de barrido con los leves de `pendingFile` de un mismo script, para la siguiente versión; el usuario decide cuáles entran (retro del bloque `0.7`, P3; usuario, 2026-11-15) | hecho |
| E62 | Subagentes ligeros para todos los peldaños: el dealer usa `gw-worker` con el `model` y el `effort` de la llamada, y `gw-reviewer` (`/code-review` sin herramientas MCP) para las revisiones; `subagent-cap.py` lo recuerda a cualquier `general-purpose` con modelo y esfuerzo propios (retro de la `0.7.0`, T1; usuario, 2026-11-15) | hecho |
| B39 | `measure.py`: «BY FILE» no cuenta como archivos los argumentos de `git config` ni el dominio de un correo (retro de la `0.7.0`, T3; usuario, 2026-11-15) | hecho |
| B40 | `version.py --release`: cuenta la recogida que un parche se trajo de la rama de la menor (ya está en su etiqueta, pero el commit que la añadió es nuevo); la subida de la `0.7.0` a `main` la paraba (usuario, 2026-11-15) | hecho |

## `0.7.1` — parche

| Id | Tarea | Estado |
|---|---|---|
| D122 | `recover.py --state`: con el presupuesto de compactaciones pasado, si el mayor culpable del arranque (desglose de `context_guard.py`) es el sistema (prompt, herramientas, MCP), el aviso dice que un `/clear` no lo baja y que solo lo baja quitar conectores que no se usan, en vez de pedir `/clear`, con su test (recogida `0.8`, instalador P1) | hecho (2026-11-16; también la alarma de bucle de compactación de `context_guard.py`) |
| D123 | `testMap`: un cambio en `templates/gw.json` trae `tests/test_config.py`, como `schema/` (retro del parche `0.7.1`, R1) | hecho (2026-11-16) |
| D124 | `version.py <X.Y.Z>` avisa al sellar si falta la recogida de la versión, con la orden que la trae, en vez de esperar a `--release` (retro del parche `0.7.1`, R2) | hecho (2026-11-16) |
| D125 | `ci-status.py`: un job cancelado sin ningún paso ejecutado (sin máquina) sigue en rojo, pero lo dice y sugiere relanzar los jobs fallidos (retro del parche `0.7.1`, R3) | hecho (2026-11-16) |

## `0.8` «Preguntas y otros agentes»

| Id | Tarea | Estado |
|---|---|---|
| C1 | `docs/questions.md`, una entrada por pregunta | hecho (2026-11-17; `questions.py` add/answer/list/count, `questions.path`, aviso al empezar sesión) |
| C2 | Lista numerada con recomendación; respuestas por número, que un script pasa al archivo | hecho (2026-11-17; `questions.py answer "5. a, 6. ok"`) |
| C3 | Sin repetir preguntas ya respondidas | hecho (2026-11-17; el inicio de sesión muestra solo las abiertas no vistas) |
| C4 | Modo restrictivo activo, con su gancho | hecho (2026-11-18) |
| C5 | Modo restrictivo inactivo: aviso y «riesgo aceptado» | hecho (2026-11-18; questions-guard.py y task.py current (tarea en curso por rama o marca), con C4) |
| C6 | Valor por defecto: inactivo en los proyectos, activo en este repo | hecho (2026-11-18; valor por defecto, con C7) |
| C7 | Un solo interruptor: skill `gw-mode` | hecho (2026-11-18) |
| C8 | `modes.careful` (antes de una orden destructiva), activo por defecto | hecho (2026-11-17; `careful.py` en PreToolUse, `modes.careful`, `modes.carefulWorktrees`) |
| C10 | Un subagente no pregunta al usuario: devuelve la pregunta | hecho (2026-11-17; regla en `AGENTS.md` y plantillas, `questions.py add --refs`) |
| D14 | `trace.py <id>` | hecho (2026-11-17; rangos y listas de ids, `--json`, `--limit`, `--no-docs`, lo declarado y lo deducido) |
| D61 | `handoff.py preflight`: lo que el `pre-push` comprueba en la bitácora (fecha de «Actualizado», ids que chocan con `main`), sin subir; en el `check` de la plantilla (recogida `0.6`, private-project-1 P1) | hecho (2026-11-17; sin `origin/<protectedBranch>` salta el choque con una nota, como el `pre-push`) |
| D62 | El `pre-push` avisa, sin bloquear, si el último CI de la rama está en rojo (`ci-status.py`, si hay `gh`) (recogida `0.6`, image-generator P5) | hecho (2026-11-17; `prepushCiWarn`, `prepushCiWarnTimeout`) |
| D63 | `templates/github/check.yml` con `workflow_call`: un `release.yml` lo llama con `uses:` y `needs:` en vez de copiar sus pasos; el del flujo también (recogida `0.6`, image-generator P6) | hecho (2026-11-17; `release.yml`: `verify` → `check` → `release`) |
| A11 | Los cuatro modos de trabajo en el plan, `AGENTS.md` y `gw-selector`: SDD siempre (ficha), DDD con dominio, TDD con comportamiento testeable, exploración acotada (H17 P2; usuario, 2026-11-08) | hecho (2026-11-18; plan §4.5, regla «Cuatro modos» de `AGENTS.md`, columna «Modes» de `gw-selector`) |
| C11 | Ficha de tarea (`docs/tasks/<id>.md`, `taskRecord`): SDD, criterios de aceptación, archivos previstos y decision log por agente en la carpeta `docs/tasks/<id>/` (un archivo por entrada, `post-commit` rellena el sha); obligatoria en `feat`/`fix`/`hotfix` con código, comprobada por el `commit-msg`; `close-row <id>` exige casillas con test o check nombrado; absorbe D50 (H17 P1; [`I-lifecycle.md`](design/I-lifecycle.md) Q1-Q4; usuario, 2026-11-08) | hecho (2026-11-18) |
| C12 | Rama de exploración `spike/<tema>` sin ficha ni `Refs:`, que el `pre-push` y `merge-branch.sh` no dejan fusionar en una rama de trabajo (H17 P2) | hecho (2026-11-18) |
| C13 | Alcance congelado (`scopeGuard`): aviso o bloqueo al tocar un archivo fuera de `Files` de la ficha, `pre-commit` como respaldo, requisito nuevo = tarea nueva, registro de desviaciones para la retro (H17 P3) | hecho (2026-11-18) |
| D68 | Fragmentos de CHANGELOG por rama (`changelog.d/`), plegados por `merge-branch.sh` o `version.py --release` (H17 P10) | hecho (2026-11-18; Fragmentos en changelog.d/<rama>.md (changelogFragments), plegados por version.py X.Y.Z o --fold; --release falla con fragmentos) |
| E33 | Contrato de revisión con anclas en `REVIEW.md`: `ruta:línea | severidad | ancla | problema. arreglo.`; sin ancla, observación (H17 P7) | hecho (2026-11-18; ruta:línea / severidad / ancla en REVIEW.md, gw-reviewer y el dealer; sin ancla, Observaciones) |
| E35 | Registro de pruebas inestables (`flaky`): el check apunta lo que falla y pasa al reintentar y propone arreglarlo tras N veces (H17 P12) | hecho (2026-11-18; flaky.retries y flaky.proposeAfter, registro en flaky.jsonl de test-run.py) |
| — | Lo de [`pending.md`](records/pending.md) marcado `0.7` | hecho (2026-11-18) |
| D80 | Aviso automático de un sello de `gw-scout-updates` caducado (recogida de cierre `0.6`, private-project-1 P5) | hecho (2026-11-17, 5e2eb7f) |
| D83 | `apply.py --update` añade al `staleRefs` del proyecto los nombres que renombra su migración (amplía D46) (recogida de cierre `0.6`, instalador P4) | hecho (2026-11-17, 69300db) |
| D87 | `gw-init` ofrece licencia doble: MIT para el código y CC BY-NC-SA 4.0 para el contenido, con la nota de terceros (recogida de cierre `0.6`, world-maker P6) | hecho (2026-11-17; oleada 3a) |
| D94 | `scripts/push.sh <rama>`: reintentos 2, 4, 8 y 16 s y éxito solo si `git ls-remote` coincide con `HEAD`; `AGENTS.md` apunta a él (recogida `0.6.0`, image-generator P4) | hecho (2026-11-16) |
| D95 | `handoff.py add-pending` y `add-decision`: añadir a la bitácora sin leerla (recogida `0.6.0`, instalador P3) | hecho (2026-11-16) |
| D96 | Celdas largas de la bitácora: `handoff.py` mueve a «Hecho» lo cerrado de una fila, o un segundo tope que falla (clave nueva) (recogida `0.6.0`, image-generator P2) | hecho (2026-11-17; `handoff.cellHardLimit`, 1600, 0 = apagado) |
| E49 | `gw-init` con `agentSignatures: false` escribe en `CLAUDE.md` la regla «sin firmas» frente al recordatorio de atribución (recogida `0.6.0`, image-generator P5) | hecho (2026-11-17; oleada 3a) |
| B31 | Aviso de contexto cerca de la ventana con el presupuesto de compactaciones gastado (`recover.py --state` o `Stop`), antes de la compactación (recogida `0.6.0`, image-generator P7) | hecho (2026-11-17; gancho `Stop`, una vez por tramo, `contextGuard.nearRatio`) |
| D7 | `AGENTS.md` legible sin `@include`; skills también en `.agents/skills` (opencode, Codex) | hecho (2026-11-18) |
| B9 | Modelos de fuera de Anthropic vía opencode | hecho (2026-11-18) |
| — | Lo de [`pending.md`](records/pending.md) marcado `0.8` | hecho (2026-11-18; salvo `push.sh` en macOS, que pasa a la `0.10`) |
| E53 | Regla de guía: en el CI, el script de instalación del entorno falla en su propio paso (recogida `0.7`, instalador P2) | hecho (2026-11-17, 889791d) |
| D126 | `gw-scout-updates` lee la versión de Rust del proyecto (`rust-toolchain(.toml)`, `rust-version` de `Cargo.toml`) (recogida `0.4`, instalador P11, `pending.md`) | hecho (2026-11-17, 5e2eb7f) |
| D127 | `apply.py --init` añade un `.gitignore` por stack en un bloque con marca, sin pisar el existente (recogida `0.4`, private-project-2 P8, `pending.md`) | hecho (2026-11-17, 69300db) |
| E63 | Plantilla de `REVIEW.md`: la regla de invariantes y el apartado «Navegadores» (recogida `0.4`, instalador P13 y portal P5, `pending.md`) | hecho (2026-11-17, 889791d) |
| E64 | `gw-orchestrate-dealer`: el último bloque no se revisa aparte si la revisión de la rama va justo después; los repos que solo se leen se clonan aparte sin registrar; el encargo de revisión lleva `git diff --stat` (private-project-2 P5, portal P4, private-project-1 P9, `pending.md`) | hecho (2026-11-17, 2230c89) |
| E58 | Avisos de lectura por Bash: clave `readPointers` (`{"<ruta>": "<orden>"}`) y `whole-read.py` ampliado a `Bash` (`cat`, `sed`, `grep`; sin contar el cuerpo de un heredoc) ; además, avisar solo al releer entero un archivo ya leído entero en la sesión y sin cambios (recogida de cierre `0.7`, world-maker-fantasy P3, portal P3; recogida `0.8`, instalador P2) | hecho (2026-11-16; `cat`, `sed` y parecidas; `grep` lee una parte y no se avisa; además `wholeReadRepeatOnly` y `wholeReadStaleDays`) |
| E59 | `recover.py --state` compara el commit local con el de `origin/<rama>` (al día, por delante, por detrás); el paso 2 de «Al empezar» apunta a esa salida (recogida de cierre `0.7`, private-project-4 P2) | hecho (2026-11-16) |
| E60 | El `commit-msg` avisa, sin rechazar, de arreglos de revisión sin `Findings:` (palabras en una clave) (recogida de cierre `0.7`, private-project-1 P1) | hecho (2026-11-16; `metrics.quality.findingsWords`) |
| E61 | `handoff.py set-row` y `close-row` imprimen la fila resultante y `n/límite` (recogida de cierre `0.7`, world-maker-fantasy P4) | hecho (2026-11-16) |
| B41 | Barrido de `scripts/merge-branch.sh` (E57): con `--defer-check` nadie corre los tests de las ramas diferidas; «nothing to merge» sale con 0 sin check ni aviso; la línea 165 del dealer que pide dos checks enteros; y el leve de `context_guard.py` (cálculos repetidos por `--state`) (retro del parche `0.7.1`) | hecho (2026-11-16; la oleada guarda su base y la última fusión corre los tests relacionados de toda ella) |
| B42 | Tests que buscan procesos con `pgrep -f` casan con los de otros agentes del mismo contenedor, y `tests-for.py --run` se quedó colgado en `test_hooks` con varios subagentes a la vez (oleada 2 de la `0.8`) | hecho (2026-11-17; marca de entorno en vez de `pgrep -f`, una sesión por unidad, `testUnitTimeout`) |
| H23 | Reparto de la `0.8`: se cierra con D68, E33, E35, D7 y B9; el front y A12 pasan a la nueva `0.9` «Front» y la «Estable» a la `0.10`, solo correcciones (usuario, 2026-11-18) | hecho (2026-11-18) |
| B44 | `scope-guard.py` no cuenta como desviación las copias del flujo (`apply.py --vendored`) ni los cambios que solo tocan la versión estampada; un commit de sello no pide ficha (retro de la `0.8.0`, P1) | hecho (2026-11-18) |
| B45 | `review-scope.py --trivial` descuenta las líneas que solo cambian la versión estampada (retro de la `0.8.0`, P2) | hecho (2026-11-18) |
| B46 | `handoff.py close-row <id>` borra la marca de tarea en curso si es esa tarea y `recover.py --state` dice la tarea en curso (retro de la `0.8.0`, P3) | hecho (2026-11-18) |

## `0.8.1` — parche

Arreglos de la recogida de apertura de la `0.9` (usuario, 2026-11-18): el gancho duplicado de la `0.8.0` y los parches aprobados.

| Id | Tarea | Estado |
|---|---|---|
| D128 | `apply.py --update` quita del proyecto el `command` de un gancho del flujo que la plantilla registra en el mismo evento con otro matcher (la `0.8.0` dejó `whole-read.py` dos veces), y `doctor.py` da `FAIL` con un mismo `command` dos veces en un evento (recogida `0.9`, instalador P1 y cuatro proyectos más) | hecho (2026-11-18) |
| D129 | `apply.py --update` escribe `pendingFile` en el `gw.json` del proyecto cuando migra la bitácora a él, o avisa con la clave y la orden (recogida `0.9`, private-project-2 P1) | hecho (2026-11-18) |
| D130 | `AGENTS.md.gw-new` se renderiza con el `gw.json` ya migrado (lista del check al día) (recogida `0.9`, private-project-2 P2) | hecho (2026-11-18) |
| D131 | Plantillas de `AGENTS.md` (es/en): `Findings:`/`Retries:` van en el último párrafo, con los demás trailers (recogida `0.9`, world-maker-fantasy P1) | hecho (2026-11-18) |
| D132 | `review-scope.py` en un proyecto sin `--workflow` ni `GW_WORKFLOW`: busca la copia del flujo o falla con la orden, en vez de tomarse el proyecto por flujo (recogida `0.9`, private-project-5 P4) | hecho (2026-11-18) |
| D133 | `recover.py --state` con `agentSignatures: false` recuerda en una línea: sin firmas del agente y trailers juntos en el último párrafo (recogida `0.9`, private-project-5 P1) | hecho (2026-11-18) |
| D134 | `handoff.py next-id`: el error con un prefijo que el plan no admite nombra los prefijos válidos y `--id-regex`/`taskId`; `--plan` vale también tras el subcomando (recogida `0.9`, private-project-2 P3 y private-project-5 P5) | hecho (2026-11-18) |
| D135 | `handoff.py check` rechaza una tabla de estado que pierde la fila «Tarea en curso» respecto a `HEAD` sin cierre de rama (recogida `0.9`, image-generator P1) | hecho (2026-11-18) |
| D136 | `merge-branch.sh` distingue un worktree bloqueado por un agente vivo: lo dice y lo deja para la siguiente pasada en vez de fallar (recogida `0.9`, image-generator P5) | hecho (2026-11-18) |
| D137 | `doctor.py` avisa de `branchCheck: related` con `relatedTests` vacío (recogida `0.9`, image-generator P6) | hecho (2026-11-18) |
| D138 | `measure.py` sin `--since` empieza en el último `/clear` o compactación del mismo archivo de sesión (recogida `0.9`, private-project-2 P4) | hecho (2026-11-18) |
| D139 | `measure.py --since` elige la sesión de la carpeta del repo antes que la de una carpeta padre (recogida `0.9`, private-project-5 P2) | hecho (2026-11-18) |
| D140 | El aviso de `handoff.py` tras un rechazo de `pre-commit` dice repetir el mismo `git commit -m …` y solo remite a `COMMIT_EDITMSG` tras un rechazo de `commit-msg` (recogida `0.9`, world-maker-fantasy P3) | hecho (2026-11-18) |
| D141 | El `Findings:` de un commit de merge cierra el bloque de revisión (`change-size.py`, aviso de `recover.py --state`) y suma en `metrics.py quality` (sin contar el merge como commit); antes se ignoraba por `--no-merges` | hecho (2026-11-19) |

## `0.8.2` — parche

Se hace al cerrar el desarrollo de la `0.9`, antes de publicarla: recogida y sus arreglos, junto con lo de abajo (usuario, 2026-11-19).

| Id | Tarea | Estado |
|---|---|---|
| H26 | Recogida de cierre de la `0.9` y del parche `0.8.2` (`gw-harvest`, 10 proyectos al día; 7 con propuestas, `docs/proposals/2026-11-22-*.md`), al usuario | hecho (2026-11-22; las 24 propuestas aprobadas y la de `next-id`: D145-D166 a este parche, E79-E83 a la `1.0`) |
| H27 | Cierre de la `0.9`: subida a `0.9.0` (plugin.json, sellos, CHANGELOG, README), recogida de cierre y las tres fases antes de `main` | hecho (2026-11-24; `main` = `8357389`, textos en `docs/records/release-v0.9.0.md`) |
| D142 | `gw-selector`: la sesión se para cuando el modelo o el esfuerzo recomendado no coincide con el actual (hoy avisa y sigue, y el orquestador toma el modelo de la fila más arriesgada, así que casi nunca baja de Opus); el comportamiento exacto, en `docs/questions.md` (usuario, 2026-11-19; Related: E66) | hecho (2026-11-22) |
| D144 | `measure.py` sin `--session` mide la sesión en curso (la más nueva de todas las carpetas); la preferencia de D139 por la carpeta del repo solo desempata (retro de la `0.8.1`; antes «D142», id repetido) | hecho (2026-11-22) |
| D145 | `test_measure.py` pasa con el flujo instalado en un proyecto (hoy 5 tests en rojo en su CI y cada `/gw-update` borra el parche local) (recogida H26, instalador P1 y world-maker-fantasy) | hecho (2026-11-22) |
| D146 | `gw-reviewer` sin `Agent` en sus herramientas: un subagente anidado con Opus gastó 2,3 M de 2,6 M tokens de una revisión (recogida H26, private-project-5 P2) | hecho (2026-11-22) |
| D147 | `gw-selector` lee solo las claves que usa con `config.py get`, no `gw.json` entero (~5k tokens por tarea); junto con D142 (recogida H26, private-project-2 P1) | hecho (2026-11-22) |
| D148 | Plantillas de `AGENTS.md` (es/en): no se hace un commit solo para el ledger aunque lo pida el gancho `Stop` de la nube (recogida H26, private-project-1 P1 e instalador) | hecho (2026-11-22) |
| D149 | `scope-guard.py`: `roadmapFiles` y `pendingFile` cuentan como archivos del flujo (~120 avisos falsos en una rama) (recogida H26, world-maker-fantasy P1) | hecho (2026-11-22) |
| D150 | `scope-guard.py` dice en una línea, con la clave `workflowClone` o la orden, que no saltó las copias del flujo por no encontrar su clon (recogida H26, world-maker-fantasy P2) | hecho (2026-11-22) |
| D151 | `measure.py` no mide la sesión de otra rama; junto con D144 (recogida H26, world-maker-fantasy P4) | hecho (2026-11-22) |
| D152 | `tests-for.py --run` no pasa shellcheck a las copias del flujo en `.claude/gw/` (sin shellcheck, la subida falla tras un `/gw-update`) (recogida H26, private-project-3 P1) | hecho (2026-11-22) |
| D153 | Plantilla del encargo de `gw-orchestrate-dealer`: `red-without-fix.sh` para cada test nuevo (recogida H26, private-project-2 P2) | hecho (2026-11-22) |
| D154 | `handoff.py set-row`/`close-row` ponen la fecha de hoy en «Actualizado» (hoy el `commit-msg` rechaza el commit siguiente) (recogida H26, world-maker-fantasy P5) | hecho (2026-11-22) |
| D155 | Las palabras sueltas «hallazgo»/«finding» del cuerpo no disparan el aviso de `Findings:` (recogida H26, world-maker-fantasy P6) | hecho (2026-11-22) |
| D156 | El aviso de arranque no salta por el contexto del sistema, que no se puede reducir (hoy salta en cada arranque en la nube) (recogida H26, private-project-5 P3) | hecho (2026-11-22) |
| D157 | `handoff.py next-id` lee también `pendingFile`, para no repetir ids (propuso D143, ya usado) (recogida H26) | hecho (2026-11-22) |
| D158 | `doctor.py` avisa si la carpeta de `workflowClone` no existe (recogida H26, instalador P2) | hecho (2026-11-22) |
| D159 | `doctor.py` avisa si `.claude/agents/gw-worker.md` está ignorado por el `.gitignore` (recogida H26, world-maker-fantasy P3) | hecho (2026-11-22) |
| D160 | `ci-local.py --record` no deja `.gw-ci/` en el árbol (recogida H26, private-project-2 P4) | hecho (2026-11-22) |
| D161 | `apply.py --dry-run --summary` da un recuento por nombre viejo en vez de ~50 líneas (recogida H26, image-generator P2) | hecho (2026-11-22) |
| D162 | Plantilla del CI: `paths-ignore` del ledger de métricas (un push que solo lo cambia no lanza el CI) (recogida H26, instalador P3) | hecho (2026-11-22) |
| D163 | La retro no da por hecho que los ids del proyecto sean de letra (recogida H26, private-project-2 P3) | hecho (2026-11-22) |
| D164 | La guía de instalación recomienda abrir cada sesión de la nube con un solo repo (recogida H26, private-project-5 P4) | hecho (2026-11-22) |
| D165 | El aviso de nombres viejos sugiere `legacyNamesSkip` cuando cita otros repos; solo el texto (detectar las citas, E83) (recogida H26, image-generator P3) | hecho (2026-11-22) |
| D166 | `recover.py --state` da una línea con las filas abiertas de la versión en curso (el aviso de `reviewed.sh`, E81) (recogida H26, private-project-5 P1) | hecho (2026-11-22) |
| D167 | La copia instalada de `gw-opt-tokens` en `.agents/skills/` halla el esquema y los scripts del proyecto (`measure.py`, `test_measure.py`) (leve de `pending.md`) | hecho (2026-11-22) |
| D168 | `gw-selector` lee solo la línea del resumen de `metrics.py quality --period month` (leve de `pending.md`) | hecho (2026-11-22) |
| D169 | El `pre-commit` avisa si un `scripts/` preparado difiere de su copia en `.claude/gw/scripts/` (antes D143, id repetido; retro del parche `0.8.1`) | hecho (2026-11-22) |
| D170 | Medios de la revisión de E85: el test de `commandKillGrace` no depende del arranque de Python; cabecera y `config.md` dicen la excepción `cat F \| head -n N` | hecho (2026-11-22) |
| D171 | Leves de la revisión de D158: `is_workflow` y `WORKFLOW_NAME` solo en `config.py`; `check_workflow_clone` calla desde un clon del flujo; `handoff.py archive` usa `today()` | hecho (2026-11-23) |
| D172 | Revisión del bloque 0.9: el aviso de copia instalada del `pre-commit` (D169) solo corre en el repo del flujo, no en los proyectos que lo usan | hecho (2026-11-23) |
| D173 | Leves de `whole-read.py` de la revisión de E85 (`head -n +N`, `-` como entrada estándar, etiqueta, rango con un solo archivo, etapas de paso) y dos observaciones de `test_session_log.py` | hecho (2026-11-23) |
| D174 | Leves `0.9` de la revisión del bloque 0.9 (copia preparada en el aviso de D169, `\b` de `pending_ids`, `ci_ledger_path`, nota de `models.py`) y P3 comprobado | hecho (2026-11-23) |
| D175 | P1 y P4 de la `0.9` comprobados (ya hechos en E84 y E86) y marcados | hecho (2026-11-23) |
| D176 | El `commit-msg` avisa de pedir `/clear` al cerrar una fila de tarea (clave `clearOnTaskClose`, retro `0.9` R1) | hecho (2026-11-23; aviso de /clear al cerrar una fila (clearOnTaskClose)) |
| D177 | `handoff.py check` avisa de una entrada abierta de `pending.md` que cita un id del roadmap ya cerrado (retro `0.9` R2) | hecho (2026-11-23; check avisa de pendientes abiertos que citan un id cerrado (pendingClosedIdCheck)) |
| D178 | Respuestas de Q-7 y Q-39: el aviso de modelo de D142 salta también tras una compactación (`recover.py --state`) y `pendingClosedIdCheck` se enciende aquí, con la excepción ampliada a «revisión»/«review» y a ids entre paréntesis | hecho (2026-11-23; aviso de modelo tras compactar y pendingClosedIdCheck encendido) |

## `0.9` «Front»

Funciones nuevas que pasan de la `0.8` para cerrarla antes (usuario, 2026-11-18): idiomas, front y lo traído de las recogidas para webs.

| Id | Tarea | Estado |
|---|---|---|
| A12 | Idiomas configurables en un bloque `languages` de `.claude/gw.json`: `code` (código, nombres y comentarios; sustituye la regla fija de A8), `docs.primary` y `docs.others` (doc interna, bitácora, roadmap y commits; el emparejado `docs/es` ↔ `docs/en` los lee), `public.primary` y `public.others` (README, release, publicaciones) y `ui` (hoy `visibleLanguages`); el idioma del agente (en el que hablan usuario y agente) va por usuario en `~/.claude/gw.json`, identificado por `git config user.email`, con el principal de la doc como respaldo; `language` y `visibleLanguages` migran con `apply.py --update`; el MMC lo edita en la `1.1` (usuario, 2026-11-08) | hecho (2026-11-20; ficha `docs/tasks/A12.md`; `names-check.py` acotado al repo del flujo) |
| E4 | Perfiles por persona y por cargo: cada correo (guardado como hash) usa su perfil, si no el de su cargo, si no `default`; un perfil cambia cualquier clave salvo lo que se instala; el CI siempre con `default`; `profile.py` (usuario, 2026-11-20; antes «perfiles de instalación», que pasa a tarea aparte) | hecho (2026-11-21) |
| E5 | Pruebas de front según la investigación | hecho (2026-11-21) |
| E7 | Guía de pruebas de front en `docs/es/patterns.md` y plantilla de config; la plantilla de CI de los proyectos corre `front.py run full` (Q-37) | hecho (2026-11-21) |
| E9-E16 | Los checks de front decididos en [`E-quality.md`](design/E-quality.md) (capturas, cuándo corren, tokens, preprocesadores, accesibilidad, referencias, sin servicios de pago, matriz) | hecho (2026-11-21) |
| E42 | Skill `gw-seo` (SEO y vistas previas de webs estáticas) traída del portal: sin rutas del portal, nombres en inglés, tests en el check, docs es/en y la LICENSE MIT de su fuente (recogida de cierre `0.6`, portal P1) | hecho (2026-11-21) |
| E50 | Gancho `PreToolUse` de `Read` que avisa, sin bloquear, al leer capturas sueltas y sugiere montarlas en una hoja (orden del proyecto en una clave) (recogida `0.6.0`, image-generator P6) | hecho (2026-11-21; en `whole-read.py`, clave `screenshotSheet`) |
| H24 | Recogida de apertura de la `0.9` (`gw-harvest`) al empezarla, tras actualizar los proyectos a la `0.8.0` (AGENTS.md) | hecho (2026-11-18; las 25 propuestas aprobadas: D128-D140 al parche `0.8.1`, E65-E76 a la `0.9`) |
| H25 | Cierre del parche `0.8.1`: CHANGELOG, README, sello (`version.py`, `apply.py .`) y fases antes de `main` | hecho (2026-11-19; `main` = `4ca45d0`, release `v0.8.1` publicada) |
| E65 | `merge-main.py`: commitea el ledger de métricas (o se niega con más cambios) antes de `git merge origin/<protectedBranch>`; las plantillas de `AGENTS.md` apuntan a él (recogida `0.9`, world-maker-fantasy P2) | hecho (2026-11-19) |
| E66 | Aviso de `/clear` al cerrar una tarea con el contexto por encima de un umbral (clave nueva) en `recover.py --state` y `before-stop.py`; un «Siguiente» tras un cierre se contesta pidiendo `/clear` (recogida `0.9`, private-project-3 P1) | hecho (2026-11-19; contextGuard.clearAfterTask; before-stop.py y recover.py --state) |
| E67 | `gw-update` presenta como decisión, antes de `--update`, las claves nuevas que crean archivos fuera de `.claude/`, con la clave que lo apaga (recogida `0.9`, private-project-2 P5) | hecho (2026-11-19) |
| E68 | `gw-selector` y el gancho de inicio recomiendan el `gw-worker` para barridos y arreglos de revisión de 2 o más puntos (recogida `0.9`, image-generator P3) | hecho (2026-11-19) |
| E69 | Plantilla del encargo de `gw-orchestrate-dealer`: el defecto se busca también en el archivo hermano (recogida `0.9`, image-generator P2) | hecho (2026-11-19) |
| E70 | `wholeReadDenyPaths`: `whole-read.py` rechaza esas rutas con su orden alternativa, no solo avisa (recogida `0.9`, image-generator P4) | hecho (2026-11-19) |
| E71 | `actionlint` en el check de los proyectos con `.github/workflows/` y aviso de `doctor.py` si no lo validan (recogida `0.9`, instalador P2) | hecho (2026-11-19) |
| E72 | Clave `generated` (`{command, paths}`): el check regenera y compara con `git diff --exit-code` (recogida `0.9`, private-project-1 P1) | hecho (2026-11-19) |
| E73 | Clave `projectSkillPrefix`: `gw-init` la escribe y `doctor.py` avisa de skills propias sin el prefijo (recogida `0.9`, private-project-3 P4) | hecho (2026-11-19) |
| E74 | Gancho `PreToolUse` que avisa, sin bloquear, al leer otro repositorio desde la sesión principal, con clave para apagarlo (recogida `0.9`, private-project-3 P3) | hecho (2026-11-19) |
| E75 | `grilling` escribe cada ronda en el archivo de preguntas (`questions.py add`) y la sube antes de presentarla (recogida `0.9`, private-project-5 P3) | hecho (2026-11-20) |
| E76 | `measure.py` muestra aparte el arranque fijo (sistema, herramientas, MCP) del coste del proyecto (recogida `0.9`, private-project-3 P2) | hecho (2026-11-20) |
| E77 | El push y el check largo, en segundo plano con `timeout` de 90 min en `AGENTS.md` (y sus plantillas), `gw-opt-tokens.md` y la subida final de `gw-orchestrate-dealer` (usuario, 2026-11-19; Q-9 a Q-11) | hecho (2026-11-19) |
| E78 | `front.py run full --update-snapshots` escribe el sello de versión de Playwright de las capturas que lee `doctor.py` (usuario, 2026-11-21; Q-36) | hecho (2026-11-21) |
| E84 | `push.sh --wip` sube un commit `WIP:` sin esperar al verde, fuera de la rama protegida, y `before-stop.py` lo recomienda con commits sin subir y el último check en rojo (retro `0.8.2`, P1) | hecho (2026-11-22) |
| E85 | `whole-read.py` avisa también de un `cat`/`sed`/`head` por `Bash` del `log` o de `roadmapFiles` por encima de `wholeReadWarnBytes`, con la orden que da lo mismo (retro `0.8.2`, P3) | hecho (2026-11-22) |
| E86 | `gw-orchestrate-dealer` reparte la revisión de la fase 1 de un diff grande (clave nueva `review.splitLines`) en revisores por grupos de archivos más uno que cruce los contratos (retro `0.8.2`, P4) | hecho (2026-11-22) |

## `0.9.1` — parche

Solo arreglos de la recogida de apertura de la `0.10` (solo la última menor publicada recibe parches, usuario, 2026-11-01).

| Id | Tarea | Estado |
|---|---|---|
| H28 | Recogida de apertura de la `0.10` (`gw-harvest`, 6 proyectos con propuestas, `docs/proposals/2026-11-24-*.md`), al usuario | hecho (2026-11-24; arreglos a la `0.9.1`, evolutivos a la `0.11`) |
| B48 | `workflowClone` se busca también en la disposición de la nube (`../<owner>/<repo>`, `/home/user/<owner>/<repo>`, sin distinguir mayúsculas): ayudante común en `config.py` para `doctor.py`, `review-scope.py` y `gw-update`; amplía D158 (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-24) |
| B49 | `other-repo-read.py` no avisa al correr `apply.py` del clon (solo en lecturas) (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B50 | `check.yml` y su plantilla ponen en `PATH` solo el binario de actionlint, no su venv (pierde PyYAML) (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-24) |
| B51 | `gw-update`: parar si la rama va por detrás de la protegida, avisar del choque con el ledger y comprobar que una clave existe antes de recomendarla (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B52 | `handoff.py next-id` lee ids en celdas de tabla (`**B3**`) y `doctor.py` avisa si ninguno casa con `taskId` (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B53 | `red-without-fix.sh` decide por ruta (`redWithoutFix.testPathRegex`) y marcas ancladas, no por el contenido del archivo (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B54 | `review-scope.py` avisa de un árbol sin confirmar y admite `--worktree` (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B55 | El gancho `pre-push` dice la ruta del registro y que hay un bloqueo al empezar su check (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-25) |
| B56 | Reglas de `REVIEW.md` (sin guardas temporales en tests; un comando con tiempo límite mata su grupo de procesos) y regla del reparto de contrastar el valor esperado con el código (recogida `2026-11-24`, usuario 2026-11-24) | hecho (2026-11-26) |
| B57 | El gancho `Stop` (`before-stop.py`) avisa cuando el último commit subido tiene el CI sin resolver (ni verde ni rojo) y no se ha programado su comprobación: una vez por commit, con clave en `stopSeverity` (retro de la `0.9.1`, usuario 2026-11-24) | hecho (2026-11-24) |
| D179 | Arreglos de la revisión de la fase 1 de la `0.9.1` (B48-B57): 6 importantes y 11 leves aprobados (usuario, 2026-11-26) | hecho (2026-11-26) |
| B58 | La caché del check ignora las rutas de `checkCacheIgnore` (por defecto, el ledger de métricas): un ledger escrito durante el check ya no obliga a repetirlo en el `pre-push` (retro de la `0.9.1`, P1; usuario 2026-11-26) | hecho (2026-11-26) |
| B59 | Un clon superficial para el check en segundos con `git fetch --unshallow`, no tras el check entero (retro de la `0.9.1`, P2; usuario 2026-11-26) | hecho (2026-11-26) |
| B60 | El encargo de `gw-orchestrate-dealer` dice cómo crear la entrada del registro de decisiones (`task.py log`) cuando `taskRecord` está activo (retro de la `0.9.1`, P3; usuario 2026-11-26) | hecho (2026-11-26) |
| B61 | `review-scope.py --worktree` en los `config.md` (retro de la `0.9.1`, P6; usuario 2026-11-26) | hecho (2026-11-26) |

## `0.10` «Estable»

Solo correcciones y revisiones, sin funciones nuevas: lo evolutivo de las recogidas va a la `0.11` (usuario, 2026-11-24; antes `1.x`).

| Id | Tarea | Estado |
|---|---|---|
| E8 | Repaso completo de la documentación, por subagentes | hecho (2026-11-28) |
| E28 | Revisión de seguridad: ganchos y scripts (entradas, rutas, `eval`), permisos de `settings.json`, CI y secretos; ideas de [`cloudflare/security-audit-skill`](https://github.com/cloudflare/security-audit-skill), leído con un subagente y con su licencia mirada antes de copiar nada (usuario, 2026-11-05) | hecho (2026-11-27) |
| E29 | Revisión de anonimización: datos privados en el historial y en los documentos, y si `private-check` y sus `EXCEPTIONS` siguen bastando (usuario, 2026-11-05) | hecho (2026-11-28) |
| E30 | Revisión de valores configurables: umbrales, rutas y comportamientos fijos en el código pasan a `.claude/gw.json` y `docs/es/config.md` (regla «Todo configurable», G4; usuario, 2026-11-05) | hecho (2026-11-28; 656bd489) |
| E31 | Refactorización y mantenimiento de los `.md`: duplicados, un dato en un solo sitio, tamaños y texto obsoleto, con `writing-for-agents` (usuario, 2026-11-05) | hecho (2026-11-28; los 12 mecánicos de E8, `docs/mapas` → `docs/maps` en `wayfinder`; los leves y partir `config.md`, a `pending.md`) |
| B38 | Barrido de los leves de `scripts/handoff.py` en `pending.md` (D104): la cuenta del puntero de pendientes duplicada y sin vigilar en un commit que solo toca `pending.md`; `archive` exige «## Pendiente» y `check`/`recover` no, y el mensaje sin archivo nombra la bitácora; el `pre-push` lee `pendingFile` de la copia de trabajo; la cuenta solo mira «Pendiente (de la bitácora)»; `move-pending` descarta líneas que parecen punteros (retro de la `0.7.0`, R2; usuario, 2026-11-15) | hecho |
| B43 | Barrido de los leves de `scripts/trace.py` en `pending.md`: plegar filas cuyo texto traducido difiere (revisión D14 n.º 2); ordenar las entradas del día por hora (C11-trace n.º 3); leer `taskRecord.sections` en vez de fijar `Acceptance` (n.º 4); no contar `- [x]` dentro de bloques de código (n.º 5); `normpath` en `taskRecord.path` (n.º 6); `parse_entry` compartido con `task.py` (n.º 7) (retro de la `0.8.0`, P5; usuario, 2026-11-18) | hecho (2026-11-26) |
| D180 | Barrido de los leves de `scripts/whole-read.py` en `pending.md`: falla abierto con `wholeReadDenyPaths` ante un comando que no sabe partir o un `limit` enorme (E70); la excepción de los ganchos que solo aconsejan, en `AGENTS.md` (E74) (retro de la `0.9.1`, P5; usuario 2026-11-26) | hecho (2026-11-26) |
| D181 | `config.py validate` rechaza las claves de `wholeReadDenyPaths` y `readPointers` absolutas o con `..`, que casaban con ficheros de fuera del repo (`validate` aplica `propertyNames`; resto de E70, D180) | hecho (2026-11-26) |
| B62 | El aviso de `findingsWords` del `commit-msg` no salta si un commit desde el último cierre de revisión ya lleva `Findings:` (contaría dos veces en `metrics.py quality`) (retro de la `0.9.1`, P4; usuario 2026-11-26) | hecho (2026-11-26) |
| B63 | El defecto de `checkCacheIgnore` sigue a `metrics.ledger` en vez de copiar su ruta: si se cambia `metrics.ledger`, la caché sigue ignorando el registro (revisión de B58-B61, leve 2; usuario 2026-11-26) | hecho (2026-11-26) |
| — | Lo de [`pending.md`](records/pending.md) marcado `0.10` | pasa a los parches `0.10.x`: son arreglos de revisiones (usuario, 2026-11-29) |

## `0.11` — evolutivos de las recogidas

Funciones nuevas que no caben en la `0.10` (solo correcciones): la siguiente menor que no está en obra (usuario, 2026-11-05 y 2026-11-24).

Las filas «pendiente» no entraron en la `0.11.0`: pasan al roadmap de la `1.0.0`, que se rehace tras ella; cada una lo nombra como destino (E165; usuario 2026-12-11, Q-73); las que piden otros proyectos por `gvsd` van a la `0.12.0` (usuario 2026-12-15, Q-77).

| Id | Tarea | Estado |
|---|---|---|
| E87 | `private-check.py` también en el `pre-commit`, con clave para apagarlo (recogida `2026-11-24`, usuario 2026-11-24; `0.12.0`) | pendiente |
| E88 | `handoff.py show <sección>` (recogida `2026-11-24`, usuario 2026-11-24; `0.12.0`) | pendiente |
| E89 | `config.py set <clave> <valor>`, validado con `schema/gw.schema.json` (recogida `2026-11-24`, usuario 2026-11-24; `1.0.0`) | pendiente |
| E90 | Clave `skillsExclude` para no instalar skills sin uso (recogida `2026-11-24`, usuario 2026-11-24; `1.0.0`) | pendiente |
| E91 | Aviso de `/clear` por subpaso (`Findings:`), decidido junto con D176 y Q-64 (recogida `2026-11-24`, usuario 2026-11-24; `1.0.0`) | pendiente |
| E92 | CI de front en local: estudiar cómo cubrir con `ci-local.py` y `check.sh` lint, tipos, tests, build y pruebas de navegador (Playwright) de un proyecto de front, y qué le falta (pasos `uses:`, Node y Chromium en la máquina); se desarrolla al llegar a la `0.11` (usuario, 2026-11-25; `1.0.0`) | pendiente |
| E93 | Registro de las decisiones de los guardianes: cada gancho que avisa o bloquea (`careful`, `scope-guard`, `questions-guard`…) añade una línea a un JSONL que solo crece (hora, gancho, herramienta, decisión, motivo), y `/retro` lo lee; además, cada propuesta de `/retro` y `gw-opt-tokens` trae su prueba y no la aprueba quien la propone (ideas de ARTEX, usuario 2026-11-26; `1.0.0`) | pendiente |
| E34 | `scripts/audit.py`: solapes y duplicados entre `AGENTS.md`, skills y `docs/`, con el dueño del dato y los tokens que ahorra; lo usan `gw-opt-tokens`, E31 y el ADE (H17 P9; `1.0.0`) | pendiente |
| E36 | Pruebas de comportamiento de las skills (un par de casos por skill, a mano antes de cada versión) (H17 P13; `1.0.0`) | pendiente |
| E37 | Citas de repos: en `docs/design` y `docs/research` quedan solo repos públicos con enlace y los proyectos privados del usuario pasan a «proyecto piloto A/B»; la regla en una línea de `AGENTS.md` y la clave `privateNames` de `.claude/gw.json` comprobada por `names-check.py` ([`I-lifecycle.md`](design/I-lifecycle.md) Q8 y Q12; usuario, 2026-11-08; `1.0.0`) | pendiente |
| E32 | `permissions.deny` de lectura para secretos y gancho `PreToolUse` sobre `cat`/`grep` de esos archivos, con test; en `docs/es/`, qué sale hacia el proveedor (H17 P6; `1.0.0`) | pendiente (pasa de la `0.7`) |
| E96 | `review-scope.py --since-findings`: resuelve solo el `--base` del último commit con `Findings:` (también para `--trivial`) (retro de la `0.10`, P1; usuario 2026-11-29; `1.0.0`) | pendiente |
| E97 | `gw-selector`: la fila de la revisión antes de `main` aclara que el peldaño grande es el del revisor y la sesión que solo reparte conserva el del orquestador (retro de la `0.10`, P3; usuario 2026-11-29; `1.0.0`) | pendiente |
| E106 | `apply.py --check` avisa de una etiqueta más nueva en `origin` (recogida de la `0.10`; usuario 2026-11-29; `1.0.0`) | pendiente |
| E107 | `recover.py --state` avisa de commits de `origin/main` que faltan a la rama; `session-start.sh` avisa de una bitácora más reciente en otra rama (recogida de la `0.10`; usuario 2026-11-29; `1.0.0`) | pendiente |
| E108 | `ci-status.py --wait` (recogida de la `0.10`; usuario 2026-11-29; `0.10.1`) | hecho (2026-11-30) |
| E109 | `gw-opt-tokens` propone partir la sesión pasado un contexto medio y un número de compactaciones (clave nueva) (recogida de la `0.10`; usuario 2026-11-29; `1.0.0`) | pendiente |
| E110 | `doctor.py` compara las órdenes citadas en `AGENTS.md` con `check`; plantillas renderizadas de `check`; `ci-local.py` recorre los Python locales de `ciPython` (recogida de la `0.10`; usuario 2026-11-29; `1.0.0`) | pendiente |
| E111 | `gw-media-content`: paso «Qué no se escribe» y lista ampliable de frases de metatexto en `check.py` (recogida de la `0.10`; usuario 2026-11-29; `0.12.0`) | pendiente |
| E112 | `pre-push` de una rama corre Stylelint (`front.py`) cuando el diff toca `front.stylelintFiles` (recogida de la `0.10`; usuario 2026-11-29; `0.12.0`) | pendiente |
| E124 | `config.py doc <clave>`: la sección de una clave en `docs/es/config.md` o `docs/en/config.md` sin leer el archivo (`gw-opt-tokens` del bloque `0.10.1`, P4; usuario 2026-12-02; `1.0.0`) | pendiente |
| E127 | Ledger de métricas fuera del árbol: las líneas nuevas van a `<git common dir>/gw/` y `merge-main.py` o `before-stop.py` las pasan al ledger versionado; clave para la ruta (retro de la `0.10.1`, P4; usuario 2026-12-02; `1.0.0`) | pendiente |
| E128 | Aviso de `PreToolUse` cuando `push.sh` o `check.sh` van sin `run_in_background`; la lista de órdenes, una clave (retro de la `0.10.1`, P5; usuario 2026-12-02; `1.0.0`) | pendiente |
| E155 | `apply.py` imprime el diff por palabras de `AGENTS.md`/`CLAUDE.md` fusionados (P3 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E156 | `gw-update` (partes minor): aviso de rama cortada de la de trabajo, check antes de aplicar y claves nuevas de `gw.json` en el dry run (P4 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E157 | `versionBranch` y `version.py open/close` (necesita ficha) (P5 de la recogida `2026-12-06`; usuario 2026-12-06; `0.12.0`) | pendiente |
| E158 | `handoff.py set-field` (P6 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E159 | `review-scope.py --unreviewed` y descartar lo traído de `main` (P10 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E160 | el aviso de las notas del dealer, en el arranque y en `gw-selector` (P12 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E161 | `gw-init` guarda la descripción del proyecto (P17 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E162 | avisos de `commit-msg` y `pre-push` (Siguiente, check en rojo, doble de `changeSize.block`) (P19 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E163 | gancho `PreToolUse` contra `mv`/`cp` hacia `/dev/` (P20 de la recogida `2026-12-06`; usuario 2026-12-06; `1.0.0`) | pendiente |
| E164 | desglose de conectores en `measure.py`, lectura de arranque con `recover.py --state` y aviso de `Read` sin `limit` (P13 y P15 de la recogida `2026-12-06`; usuario 2026-12-06; `0.12.0`) | pendiente |

## `0.11.1` — parche

Arreglos pedidos por otros proyectos en el Buzón de `gvsd` (usuario, 2026-12-15, Q-77). Cada fila nombra su petición, que se entrega al publicar.

| Id | Tarea | Estado |
|---|---|---|
| E180 | `test_check_summary.test_no_fifo_is_left_in_tmpdir_after_an_interrupt` es inestable en macOS: en la tanda de Python 3.11 el check no acabó en 270 s tras el SIGINT (CI del PR #6 sobre `6fc86b4e`; Q-75) | pendiente |
| E181 | `before-stop.py` calla mientras haya un subagente en marcha, también si la llamada `Agent` no lleva `run_in_background` (P-mmneb7 n.º 1, P-dg6837 n.º 5) | hecho (2026-12-15) |
| E182 | `doctor.py`: el aviso de `projectSkillPrefix` se salta las skills con la marca `gvsd-skill` (P-h0qgvs, P-e1ae2w n.º 2) | pendiente |
| E183 | `before-stop.py` reconoce `ci-status.py --wait` en segundo plano sin `--sha` y con redirección o tubería (P-tep7yf n.º 2) | pendiente |
| E184 | `handoff.py check <ruta>` compara con la bitácora de esa ruta y no con la de `HEAD`; antes, reproducirlo (P-tep7yf n.º 3) | pendiente |
| E185 | `test-run.py` y `tests-for.py --run` importan el `tests/__init__.py` del proyecto (P-7t0fym) | pendiente |
| E186 | `pre-push`: diagnosticar el check en rojo al crear una rama en un commit que ya está en `main`, y arreglarlo (P-hwwzdk) | pendiente |
| E187 | `apply.py --update` pone la marca de versión en las plantillas rellenas que no cambiaron, y `gw-update` pide al subagente de lectura el texto fusionado de cada `.gw-new` (P-gr64sv n.º 1 y 2) | pendiente |
| E188 | `check.py` de `gw-media-content` acepta `u/<nombre>` sin reglas y guiones en `r/u_…` (P-p25ncy, P-dg6837 n.º 10) | pendiente |
| E189 | Los 9 leves abiertos de `merge-main.py` que lista galivelop-ade (P-tj55jk R4c) | pendiente |
| E190 | `gw-opt-ai`: `log-format.md` documenta las operaciones de imagen, con un caso de `measure.py` (P-mv3kem) | pendiente |
| E191 | Enlace al Discord de Galivelop en `README.md` y `README.es.md`, en una línea (P-mhknpf) | pendiente |

## `0.12` — evolutivos del Buzón de `gvsd`

Lo nuevo que piden otros proyectos, la marca y el catálogo (usuario, 2026-12-15, Q-77). También entran E87, E88, E111, E112, E157 y E164, en la tabla de la `0.11`. La `1.0.0` sigue siendo la versión base.

| Id | Tarea | Estado |
|---|---|---|
| E192 | Clave `versionBranches`: `doctor.py` avisa de una rama de versión sin proteger y de un PR de trabajo a `main`, y la regla va en la plantilla de `AGENTS.md`; se diseña con E157 (P-31z9hn) | pendiente |
| E193 | `review-scope.py` compara con la rama de versión de destino y no siempre con la protegida; se diseña con E157 (P-qga42k) | pendiente |
| E194 | Gancho que, tras una fusión o una subida con la bitácora al día, dice el peso del contexto y pide `/clear`; junto con E91 (P-zw43bv, Q-243 del ADE) | pendiente |
| E195 | Tope de llamadas de un subagente con un contador en un gancho, y el tope como clave (P-zw43bv, P-tj55jk R4a) | pendiente |
| E196 | `whole-read.py` avisa a la tercera lectura del mismo registro y al leer la bitácora entera fuera del arranque; `merge-branch.sh --help` dice qué hace (P-zw43bv, P-dg6837 n.º 9) | pendiente |
| E197 | Aviso de una línea de `## Workflow` de `pendingFile` que nombra código del proyecto (P-zw43bv) | pendiente |
| E198 | `gw-selector` nombra `gw-reviewer` como único agente de revisión (P-tj55jk R4b, P-dg6837 n.º 12) | pendiente |
| E199 | `commit-msg`: rechaza `Siguiente:`, `Findings:` o `Retries:` en un párrafo aparte y avisa si el contador de «Pendiente» no cuadra con `pendingFile` (P-dg6837 n.º 1 y 2) | pendiente |
| E200 | `change-size`: cuenta desde el último `Findings:`, solo código y sin los archivos del flujo copiados (P-dg6837 n.º 3, P-eqgdxr n.º 1) | pendiente |
| E201 | `review-scope.py` sin copia del flujo a mano dice «trivial» o «no trivial» y marca lo que no pudo saber (P-dg6837 n.º 4) | pendiente |
| E202 | `recover.py --state` dice qué hacer con una sesión abierta fuera del repo y avisa de una rama de publicación por detrás de `main`; junto con E107 (P-dg6837 n.º 6) | pendiente |
| E203 | `pre-push` no sugiere `git rebase -i` (P-dg6837 n.º 7) | pendiente |
| E204 | `merge-branch.sh` avisa de un conflicto en la bitácora y propone la versión de la rama principal (P-dg6837 n.º 8) | pendiente |
| E205 | Guías: la revisión empieza tras `/clear`, la plantilla de encargo del dealer y la lectura delegada de `gw-update`; antes, ver qué está ya hecho; junto con E156 (P-dg6837 n.º 11, 13 y 14) | pendiente |
| E206 | `REVIEW.md`: sin guardas temporales en tests, datos sintéticos en los de lógica y selectores de atributo sin uso (P-dg6837 n.º 16) | pendiente |
| E207 | `before-stop.py` no pide esperar el CI de commits intermedios de una rama que no va a `main`, y respeta `agentSignatures: false` (P-eqgdxr n.º 6, P-hf9jb7 n.º 1) | pendiente |
| E208 | Informe de gasto que suma el ledger de varios repos de la máquina; opcional, el check dentro de `grun hold` (P-eqgdxr n.º 3) | pendiente |
| E209 | `roadmap.py done` acepta los estados abiertos del proyecto o dice cuáles acepta, y `questions.py answer` de una cerrada sugiere `questions.py add` (P-eqgdxr n.º 4 y 8) | pendiente |
| E210 | `red-without-fix.sh` acepta varias órdenes, y el worker entrega su salida por cada test nuevo (P-eqgdxr n.º 5) | pendiente |
| E211 | `merge-main.py --ledger-only`, y el commit del ledger antes de `git checkout -b` (P-eqgdxr n.º 7) | pendiente |
| E212 | Skill `retro`: con `gvsd.enabled`, envía con `gvsd send` las propuestas generales aprobadas y apunta su id (P-bx0hdb) | pendiente |
| E213 | `gw-opt-ai` para voz: `references/speech.md`, calidad por tipo de modelo y factor de tiempo real en `measure.py` (P-2f68gs) | pendiente |
| E214 | `pre-push` exporta al check la rama de destino de la subida (P-q5gb5r) | pendiente |
| E215 | `doctor.py`: línea `INFO gvsd` cuando está instalado y apagado, con la orden que lo activa (P-e1ae2w n.º 1) | pendiente |
| E216 | `pre-push` no repite el check completo cuando lo que sube es solo documentación (P-mmneb7 n.º 3) | pendiente |
| E217 | Marca de la familia: `docs/brand.md`, `Palette:` y monograma en los README (P-00hahv) | pendiente |
| E218 | Catálogo: `galivelop-product.json` y `docs/icon.svg` dentro de la release (P-7mh4cz) | pendiente |

## `1.0.0` — Versión base

El roadmap de la 1.0.0 a la 2.0.0 se rehace tras la 0.12.0 (usuario, 2026-12-06 y 2026-12-15, Q-77).

Sin MMC. Las filas siguientes son material de entrada del roadmap 1.0.0-2.0.0.

| Id | Tarea | Estado |
|---|---|---|
| G2 | Salidas JSON con versión en los scripts que use el ADE (`1.0.0`) | pendiente |
| E79 | El ledger de métricas se escribe fuera del árbol y se vuelca al commit en el `pre-commit` (hoy cada turno ensucia el árbol y el gancho `Stop` de la nube pide subir); se diseña con B2, sin perder el ledger si muere el contenedor (recogida H26, image-generator P1 y 3 proyectos más) | pendiente |
| E80 | Marca de tarea vieja o cerrada: el aviso de `scope-guard` propone `task.py current <id>` cuando el commit nombra otra tarea, y `gw-update` limpia la marca de una tarea cerrada (recogida H26, world-maker-fantasy P7) | pendiente |
| E81 | `reviewed.sh` avisa de las filas abiertas de la versión antes de cerrarla (la línea de `recover.py`, D166) (recogida H26, private-project-5 P1) | pendiente |
| E82 | Skill de revisión corta para cambios pequeños: pasada determinista y revisión ligera, con un diseño antes (recogida H26, private-project-2 P5) | pendiente |
| E83 | El aviso de nombres viejos detecta las citas de otros repos y no salta en ellas (el texto, D165) (recogida H26, image-generator P3) | pendiente |
| D9 | Entornos configurables (`environments` en `gw.json`) y nuevos | pendiente |
| D10 | Etiquetas `rc` en `uat` | pendiente |
| D17 | Roles, con la comprobación del usuario de git por entorno (capa de aviso; la autoridad la da la protección de ramas; reabierta en [`I-lifecycle.md`](design/I-lifecycle.md)) | pendiente |
| D67 | Hecho por entorno y aprobaciones: `environments[].done/approvers/requires`, `promote.py` (mismo sha, trailer `Approved-by: <rol> <usuario>`, etiqueta), `pre-push` del destino que lo exige; fusionar fuera del entorno de desarrollo lo hace una persona con rol (H17 P4; usuario, 2026-11-08) | pendiente |
| I1 | `riskPaths`: rutas de riesgo que exigen plan de vuelta atrás en la ficha y aprobador humano en cualquier entorno | pendiente |
| I2 | Declaraciones del proyecto para `prod` (`environments[].requires`: vuelta atrás, observabilidad, humo) en `docs/records/declarations/`, con fecha y caducidad | pendiente |

### Descartado: Management Center

| Id | Tarea | Estado |
|---|---|---|
| G1 | `mmc.py` en `127.0.0.1` | descartada (2026-12-06: lo cubre galivelop-ade) |
| G3 | `mmc.py --static` para la nube | descartada (2026-12-06: lo cubre galivelop-ade) |
| G4 | Config desde el MMC a través de `config.py`, con el diff y sin commit | descartada (2026-12-06: lo cubre galivelop-ade) |
| G5 | Perfiles por capas | descartada (2026-12-06: lo cubre galivelop-ade) |
| G6 | Vistas de datos | descartada (2026-12-06: lo cubre galivelop-ade) |
| G7 | Vista de git: ramas, entornos, etiquetas, check y CI | descartada (2026-12-06: lo cubre galivelop-ade) |
| G8 | Entornos y roles en el MMC | descartada (2026-12-06: lo cubre galivelop-ade) |
| G11 | Instrucciones renderizadas desde el config: las fuentes (`templates/`, `skills/`) llevan las dos ramas de cada interruptor (`<!-- gw:if clave -->…<!-- gw:else -->…<!-- gw:end -->`) y `apply.py` deja en la copia instalada solo la que toca; cambiar una clave (un botón del MMC) re-renderiza lo afectado y `doctor.py` avisa si una copia no coincide con el config. Solo interruptores de comportamiento (booleanos y enums); los documentos para personas siguen con las dos ramas. Antes: prueba con un interruptor (el modo restringido de B11) y medida del ahorro; decidir qué hacen las skills del plugin (Fase 9), que no se renderizan por proyecto (usuario, 2026-11-11) | descartada (2026-12-06: lo cubre galivelop-ade) |

## Después, sin versión

Se le pone versión al abrir la menor en que quepa, cuando exista lo que necesita.

| Id | Tarea | Necesita |
|---|---|---|
| B8 | Tabla determinista de modelos por necesidad (segunda parte) | Cuatro semanas de ledger |
| B13 | Tendencia publicada y una prueba A/B con el flujo y sin él | Ledger |
| B12 | Patrón «scouts» en `gw-orchestrate-dealer`, medido antes y después | Ledger |
| C9 | `modes.freeze <carpeta>` | C7 |
| E94 | Juez de cuestionario cerrado para `careful`: el modelo responde preguntas fijas (solo lectura, pérdida de datos, credenciales) y el código decide (idea de ARTEX, `intercept/closed_judge.go`; usuario 2026-11-26) | Datos de E93 que muestren fallos de `careful` |
| G10 | MMC multiproyecto | descartada (2026-12-06: lo cubre galivelop-ade) |
| — | OpenTelemetry como opción de B1 | B1 |
| — | Recogida de los repos privados (R3) | Acceso de lectura |
