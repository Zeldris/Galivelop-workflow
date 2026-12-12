# Aplicar el flujo a un proyecto (guía para el agente)

> [English](../en/apply.md)

Esta es la guía que sigue un agente de IA para aplicar Galivelop-workflow a un proyecto, **nuevo** (lo recomendado) o
**existente** (sección propia, más abajo). Lo que exige criterio lo decide el agente con la persona; lo demás lo hace
un script (`scripts/apply.py`) y lo comprueba otro (`scripts/doctor.py`). Si la sesión usa Claude Code, la skill
`/gw-init` es un envoltorio fino de esta guía.

El resultado vive **en el repo del proyecto** (scripts, skills, ganchos, plantillas), así que funciona también en
sesiones en la nube, que no cargan plugins declarados en el repo.

## 0. Antes de empezar

1. El proyecto está clonado y es un repo git (`git init` si es nuevo).
2. Este repo, el del flujo, está clonado junto al proyecto, o la persona lo ha añadido a la sesión. Desde aquí se
   llama `<flujo>`. **Se lee con un subagente** (`gw-orchestrate-dealer`), que devuelve la tabla del paso 1 y los
   conflictos con el proyecto, con rutas; la sesión principal solo decide. **Se clona la última etiqueta publicada, no
   la rama por defecto** (que puede no ser `main` y ser una versión vieja): `git ls-remote --tags --refs --sort=-v:refname <url>` para verla (la primera línea es la última) y
   `git clone --branch vX.Y.Z <url>`. En la nube lo clona un subagente en el scratchpad: nunca `add_repo` en la sesión
   principal (la saca de la carpeta del proyecto y le quita `.claude/settings.json`). Sea cual sea el origen (clon
   nuevo o clon hermano ya existente), comprueba `git -C <flujo> describe --tags` contra la última etiqueta y, si va por detrás,
   `git -C <flujo> fetch --tags` y `git -C <flujo> checkout vX.Y.Z`. En la nube, que el repo del flujo no pase a
   ser carpeta de trabajo de la sesión (cargaría su `CLAUDE.md` y sus skills): `git clone` directo en el
   scratchpad, sin registrarlo como raíz.
3. **La sesión está abierta con el proyecto como carpeta de trabajo.** En la nube, abre cada sesión con **un solo repo**: con dos, el gancho de inicio no corre y nada lo avisa. Abierta en otra carpeta no carga
   `.claude/settings.json` (ni los ganchos). Si no es así, pide a la persona que la reabra desde el proyecto.
4. `git status` limpio en el proyecto, o la persona sabe qué hay sin subir. Los archivos generados (`__pycache__/`,
   `node_modules/`, `target/`, salidas de compilación) están en `.gitignore`: correr el check no debe ensuciar el árbol.
5. git tiene identidad para los commits (`git config user.name` y `user.email`); ponla si la máquina es nueva.
6. `python3` 3.8 o superior, `git` y `bash` disponibles (en Windows, Git Bash o WSL: ver
   [problemas](troubleshooting.md)).
7. **El `.gitignore` no ignora lo que se va a copiar.** Un `.gitignore` con `.claude/*` ignora también `.claude/gw*`
   (`.claude/gw/` y `.claude/gw.json`), y un commit dejaría fuera los scripts y el config. Antes de copiar, añade
   debajo de esa línea las excepciones (`!.claude/gw/`, `!.claude/gw.json`, `!.claude/settings.json`,
   `!.claude/skills/`) y comprueba con `git check-ignore -v <ruta>` que ninguna sale ignorada. `doctor.py` lo da por
   `FAIL` (`ignored`) con las líneas exactas si se olvida.
5. **Un entorno por repo** (E152): el gancho de inicio (`SessionStart`) corre solo si la sesión se abre desde la carpeta
   de **un** repo con el flujo. Con dos repos en la misma sesión o entorno, no corre en ninguno: abre una sesión por
   repo.
6. **Rama de trabajo sin seguimiento de la protegida:** crea las ramas con
   `git switch -c <rama> --no-track origin/<protegida>`; sin `--no-track`, `git push` sin argumentos apuntaría a la
   protegida. `merge-main.py` lo avisa si la rama actual sigue a `origin/<protegida>`.

Criterio de fin: puedes ejecutar `python3 <flujo>/scripts/apply.py --help` y `git -C <proyecto> status` sin error.

## 1. Decidir lo que exige criterio

Reúne estos datos **antes** de ejecutar nada. Todo va a `.claude/gw.json` (cada clave, en [config](config.md)).

| Dato | Cómo se decide |
|---|---|
| Idiomas (`languages`: `code`, `docs`, `public`, `ui`) | `--code-language` (código e identificadores, uno), `--docs-language` y `--public-language` (repetibles; el primero es el principal) y `--language` (atajo: fija el principal de ambos). `docs.primary` manda sobre las plantillas (`templates/<idioma>/`; sin carpeta, las de `en` con un aviso) |
| Ruta de la bitácora (`log`) | Por defecto `docs/handoff.md` (en todos los idiomas); si el proyecto ya tiene una, esa |
| Orden de instalación (`install`) | Se infiere (abajo); vacío si no hay dependencias |
| Orden(es) de comprobación (`check`) | Se infiere (abajo); **al menos una**, es lo que corre el `pre-push` y el CI |
| Rama protegida (`protectedBranch`) | La que despliega o publica: `git symbolic-ref --short refs/remotes/origin/HEAD`; si falla (remoto nuevo o local), `git remote show origin \| sed -n 's/.*HEAD branch: //p'`; si no, pregunta a la persona |
| Subir a ella (`pushToProtected`) | `direct` si se hace push directo; `pr` si solo entra por pull request |
| Contenido (`content`) | Expresiones regulares de lo que **no** es código y no necesita `/code-review`: docs, datos, textos |
| Retro obligatoria (`requireRetro`) | Pregunta: «¿`/retro` en cada subida a la rama protegida, o solo en cambios grandes?». En cada subida: `--require-retro true` (`reviewed.sh` no marca sin una retro decidida en la rama); si no, `false` |
| Firmas del agente (`agentSignatures`) | Pregunta: «¿El proyecto admite firmas del agente en los commits (`Co-Authored-By` de Claude, enlaces de sesión)?». Si no: `--agent-signatures false` (el `commit-msg` rechaza el mensaje que las lleve); si sí, déjalo en `true`. Con `false`, `CLAUDE.md` recibe la regla «Sin firmas de Claude», que manda sobre el recordatorio de atribución del entorno (E49) |
| Prefijo de las skills propias (`projectSkillPrefix`) | Pregunta: «¿Con qué prefijo nombra el proyecto sus propias skills (p. ej. `gvg-`)?», con candidatos sacados del nombre del proyecto; `gw-` es del flujo y no vale. Si tiene o tendrá skills propias: `--project-skill-prefix <prefijo>`; si no, se deja vacío. `doctor.py` avisa de cada skill propia sin él (E73) |
| Licencia (oferta de `gw-init`, D87) | Pregunta si quiere la licencia doble del flujo: MIT para el código y CC BY-NC-SA 4.0 para el contenido, con nota de terceros. Si sí, `gw-init` copia `templates/licenses/` (`LICENSE-code.txt` → `LICENSE`, `LICENSE-content.md`, `THIRD-PARTY.md`) y rellena año y titular; si no, no se toca |
| Idiomas visibles y referencias de diseño (`languages.ui`, `designReferences`) | Solo si el proyecto los tiene: `--visible-language` y `--design-reference`, una bandera por valor |
| Skills opcionales | `gw-opt-ai` (modelos de IA locales) y `gw-scout-updates` (revisar actualizaciones); solo si la persona las pide |

**Inferir `install` y `check`.** Mira el archivo de construcción y propón órdenes que existan de verdad:

| Archivo | `install` | `check` (la más completa que haya) |
|---|---|---|
| `package.json` | `npm ci` (o `pnpm i --frozen-lockfile`, `yarn --frozen-lockfile` según el lockfile) | el script `check`, o `lint` + `test`: `npm run check` |
| `pyproject.toml` | `pip install -e .[dev]` o `uv sync` | `pytest`, más `ruff check .` si está configurado |
| `Cargo.toml` | (vacío) | `cargo clippy -- -D warnings` y `cargo test` |
| `pom.xml` | (vacío) | `mvn -q verify` |
| `go.mod` | (vacío) | `go vet ./...` y `go test ./...` |
| `Makefile` | (vacío) | `make check` o `make test`, si el objetivo existe (`make -n check`) |

Reglas:

- Lee los scripts del archivo de construcción y **ejecuta la orden de `check` una vez** para ver que funciona y cuánto
  tarda. Una orden que no existe o no pasa se detecta tarde y estorba en cada push.
- **Si hay duda, pregunta a la persona**; no inventes una orden. Con varios candidatos, ofrécelos numerados.
- Un proyecto sin tests: `check` puede ser un linter o un `bash -n`; dilo y apúntalo como deuda en la bitácora. Un `bash -n` solo comprueba el primer archivo (los demás son argumentos): una orden por archivo, o `for f in …; do bash -n "$f"; done` (`doctor.py` lo avisa en `check syntax-only`, también con un glob o una sustitución `$(…)`). Si pones `doctor.py` en `check`, en GitHub Actions (`GITHUB_ACTIONS=true`) el `hooks-path` sin poner sale en `WARN` y no rompe: el CI no tiene los ganchos de git puestos; en local sigue siendo `FAIL`.
- Si el proyecto tiene mapa para agentes (`docs/agent-map.md`, o el que declare `agentMap.path`), añade `--check-command "python3 .claude/gw/scripts/agent-map.py"`: comprueba que cada ruta que cita existe. Sin mapa sale en 0 y no estorba; con prefijos cortos (`b/` por `backend/src/`), configura `agentMap.prefixes` ([`config.md`](config.md)).
- Si el proyecto tiene tests `unittest` de Python (`test_*.py` o `*_test.py`), añade `--check-command "python3 .claude/gw/scripts/tests-after-main.py"`: falla si una clase `TestCase` está definida después de la llamada a `unittest.main()` (nunca corre y el check sigue en verde); un archivo de tests que no se puede analizar solo avisa. Sin tests de Python sale en 0.
- Las skills copiadas traen sus pruebas junto a sus scripts: se descubren con `python3 -m unittest discover -s <skill>/scripts` (el check del repo del flujo lo hace con cada una).
- `content` se propone leyendo el árbol: `^docs/`, `^public/`… (en JSON, la barra se escribe doble). **Lo que sea
  `content` sube sin marca:** no pongas ahí scripts ni lo que un agente lee como instrucciones (un `AGENTS.md` en una
  subcarpeta, una plantilla de prompt). Cuando dudes, deja menos: lo que cuenta como código se revisa. Los `.md` de
  las skills copiadas (`^\.claude/skills/.*\.md$`) se revisan en el repo del flujo y están en el `content` por
  defecto de la plantilla; déjalos (sus scripts, no).
  Los scripts de `.claude/gw/` **no** van en `content`: son los ganchos que guardan la rama, y un cambio en ellos se
  revisa como cualquier código.

Criterio de fin: tienes una respuesta (o una pregunta hecha a la persona) por cada fila de la tabla, y `check` se
ha ejecutado una vez.

## 2. Aplicar

Desde la raíz del proyecto o indicándola; las banderas salen de `--help`. `--check-command`, `--install` y
`--content` **se repiten**: una bandera por orden o regex (dos checks = dos `--check-command`). Sin `--content`, vale
el de la plantilla (`^docs/`, los `.md` de la raíz que son documentación y los `.md` de las skills copiadas):

```bash
python3 <flujo>/scripts/apply.py <proyecto> --dry-run --init --language es \
  --log docs/handoff.md --install "npm ci" --check-command "npm run lint" --check-command "npm test" \
  --protected-branch main --push-to-protected direct
```

`--vendored` no escribe: lista las copias que el proyecto tiene tal cual del flujo (`scripts/review-scope.py` las deja fuera de la revisión de la fase 1; las de `ownedFiles` y los archivos editados no salen; `review-scope.py` toma la copia del flujo de `--workflow`, `GW_WORKFLOW` o el clon de `workflowClone` (por defecto `../Galivelop-workflow`) en la versión de `.claude/gw.json`; solo vale una carpeta cuyo `plugin.json` se llame `galivelop-workflow` (un `--workflow` que no lo es, o un `gw.json` sin `version`, fallan con la orden que lo arregla; otra versión avisa), y sin ninguna falla con la orden que clona la etiqueta, D132). `--dry-run` imprime el plan sin escribir ; los renombrados salen en sus líneas `move`, `remove` y `merge`. `--dry-run --summary` (también con `--update`, donde cuenta lo aplicado) da en su lugar los recuentos por acción, lo que pide decisión (`propose`, `merge`, propuestas pendientes, huérfanos, `core.hooksPath`), los renombrados (`rename  viejo -> nuevo`: rutas movidas, scripts, skills y comandos de gancho) y los avisos. Las dos formas añaden una línea `decide` por cada clave que el `.claude/gw.json` del proyecto no escribe y cuyo valor por defecto crea archivos fuera de `.claude/` (hoy `agentsSkillsDir`, con `.agents/skills/`): cuántos crea y el valor que la apaga; `gw-update` la presenta como decisión antes de `--update` (E67). El ensayo imprime también las actualizaciones de plantilla (la bitácora, aunque siga en su ruta vieja, y `.claude/gw/gw-*.md`) y, para `REVIEW.md` y `GLOSSARY.md`, el diff de la plantilla de la versión instalada a la nueva (etiqueta `vX` del flujo; sin ella avisa y muestra la plantilla nueva contra el archivo del proyecto). Con `--update`, el `merge` de `.claude/gw.json` añade además `python3 .claude/gw/scripts/ci-local.py --validate` (E51, `ciYamlCheck`) a la lista `check` si ninguna entrada lo ejecuta ya (antes de `tests-after-main.py`, o al final; sin tocar el resto ni el orden); con `ciYamlCheck: false` no lo añade, y su línea `merge` lleva un `WARNING` que lo dice. Con `--update`, si la bitácora ya apunta al archivo de pendientes (la línea con `pendingFile`) y `.claude/gw.json` no tiene la clave, el mismo `merge` la escribe con el valor de la plantilla (`docs/records/pending.md`, D129); una clave ya presente, con cualquier valor, no se toca, y si `gw.json` no se puede leer o escribir, un aviso nombra la clave y la orden que la añade. `--update` se niega en la rama `protectedBranch` (E169): crea una rama de trabajo o añade `--allow-protected`. Falla cerrado: con HEAD desacoplado o si git no deja leer la rama también se niega, y la guarda corre antes de que `--init` escriba nada. `--update --summary` imprime solo el resumen de lo aplicado (sin las decisiones ni los recuentos de nombres viejos del ensayo). Un `.gw-new` cuya única diferencia es la marca de versión lo dice (sin diff que leer), y el bloque de `.gitignore` no repite las líneas que ya escribió en el bloque (las que el usuario tiene fuera se conservan). Cuando sea el que quieres, repite la misma orden **sin** `--dry-run`.

Opciones: `--review-mark RUTA` (por defecto `docs/records/reviewed.txt`), `--with gw-opt-ai` y `--with gw-scout-updates`.
`--init` solo escribe `.claude/gw.json` si no existe, lo valida y aplica como siempre.

Qué hace (el detalle completo, en `--help`): copia `scripts/` a `.claude/gw/scripts/`, las skills a
`.claude/skills/` (y a `.agents/skills/` para opencode y Codex; se desactiva con `"agentsSkillsDir": ""`, ver `config.md`), los ganchos de git a `.githooks/`, los tipos de subagente ligeros `gw-worker` y `gw-reviewer` a `.claude/agents/` (los nombra el encargo de `gw-orchestrate-dealer`; uno propio con esos nombres se respeta y el del flujo queda como propuesta `.gw-new`), el CI a `.github/workflows/check.yml`; **fusiona** en
`.claude/settings.json` los ganchos de Claude Code, `CLAUDE_CODE_AUTO_COMPACT_WINDOW=200000` y
`worktree.baseRef: "head"` (los worktrees de los subagentes salen del HEAD actual, no de la rama por defecto; un valor
del proyecto se respeta: quien quiera otra base pone `"baseRef": "fresh"`, porque quitar la clave hace que se vuelva a
añadir) sin quitar nada; crea
`AGENTS.md`, `CLAUDE.md`, `REVIEW.md`, `GLOSSARY.md` y la bitácora si faltan; y pone `core.hooksPath=.githooks` si
nadie más lo usa. **Nunca hace commit.** Es idempotente: ejecutarlo dos veces no cambia nada.

**Migración desde los nombres anteriores a A8 (0.x).** En la misma ejecución y sin duplicados: las carpetas
`.claude/skills/{selector,orchestrate-dealer,opt-tokens,opt-ai,scout-updates}` del flujo se **borran** (las sustituyen
las `gw-`; una skill opcional ya instalada con el nombre viejo sigue instalada con el nuevo; `--with opt-ai` vale, con
aviso); las notas `.claude/gw/<vieja>.md` pasan a `.claude/gw/gw-<nombre>.md` (`git mv` si están en git; si existen
las dos, se queda la nueva y se avisa, nunca se sobrescribe); las copias de scripts con nombre español de
`.claude/gw/scripts/` se borran, salvo que un gancho, el CI o la config todavía las ejecuten (se avisa; los nombres
viejos en los comandos de `.claude/settings.json` se renombran); y las rutas `docs/handoff.md`, `docs/records/`,
`docs/propuestas/` y `docs/registros/revisado.txt` pasan a `docs/handoff.md`, `docs/records/`, `docs/proposals/` y
`docs/records/reviewed.txt` (con `git mv` si están en git; las claves de `.claude/gw.json` que tenían la ruta vieja
se quitan, porque el valor por defecto es la nueva). Si el destino ya existe, **falla cerrado** (salida 2) con la
orden que lo arregla. Con `--keep-paths` no se mueve nada y las rutas viejas se escriben explícitas en
`.claude/gw.json` y `keepLegacyPaths: true` (las siguientes ejecuciones y `--check` las respetan); solo borra carpetas y scripts viejos si git los tiene limpios (sin cambios ni archivos sin seguir), y reescribe en `gw.json` (sangrado de 2 espacios) los valores que apunten dentro de una carpeta movida. `--dry-run` muestra los `move` y `remove` antes.

**Usos de nombres viejos (D46).** Tras migrar, `apply.py` avisa de los usos de los nombres anteriores a la A8 (scripts como `check-verde.sh`, `.claude/skills/selector`, `comprobar.yml`, `docs/traspaso.md`, `docs/registros/`…) en los archivos de texto propios del proyecto: `ruta:línea usa el nombre viejo X; cámbialo por Y`. Usa `git grep` (no mira ignorados, `.git` ni binarios), también `docs/difusion` y `comprobar.yml` suelto, y juzga cada archivo donde quedará tras la ejecución (lo que ella borra no se avisa; lo que mueve, en su destino). Salta `gw.json` y `settings.json` (los migra él), la bitácora, `recordsDir`, `proposalsDir`, los `roadmapFiles` (historia, D100), lo que casa con `legacyNamesSkip` (por defecto `CHANGELOG*`) y lo que instala el flujo (`.claude/gw/scripts/`, sus skills, `.githooks/`, archivos con la cabecera del flujo salvo `AGENTS.md` y `CLAUDE.md`, que sí se miran); `estado`/`listo` de `web.md` no se avisan (no son rutas); un nombre dentro de otro más largo no cuenta. Cada aviso sugiere `legacyNamesSkip` por si el archivo cita texto de otros repos (renombrarlo lo rompería). Con `--dry-run --summary` no sale una línea por uso sino una por nombre viejo, con su recuento y la orden `git grep -n -F` que los lista (D161, D165). Es solo un aviso: no cambia el código de salida ni escribe nada. Claves `legacyNames`, `legacyNamesSkip` y `legacyNamesMax` ([config](config.md)); con `keepLegacyPaths` o `--keep-paths` no avisa de las rutas de `docs/` que el proyecto conserva a propósito. Tampoco avisa de un nombre viejo cuyo nombre nuevo no existe en el proyecto (cambiarlo lo rompería). Las tablas de nombres son las de la migración de arriba, no una copia.

**Nombres renombrados en `staleRefs` (D83).** Con `--update`, los nombres que la migración renombra (rutas movidas, scripts y skills con nombre viejo, comandos de hooks) se añaden al `staleRefs` de `.claude/gw.json` como expresiones (el nombre viejo escapado, que no esté dentro de otro más largo), para que `md-links.py` los siga señalando en `docs/` y los README. Respeta las dos formas de la clave (lista, u objeto `{"patterns", "skip"}`, que conserva su `skip`), no repite una entrada ya presente y no toca las del usuario; como `md-links.py` solo salta la bitácora y `.claude/`, añade también a `staleRefs.skip` lo que la reescritura de nombres ya respeta (`recordsDir`, `proposalsDir`, `legacyNamesSkip`, los `roadmapFiles`), así que la clave pasa a la forma objeto; sin `--update` no escribe nada, y en el repo del flujo tampoco. Es la misma escritura de `gw.json` que el resto de la migración (línea `merge`).

**`.gitignore` por stack con `--init` (D127).** `--init` escribe en el `.gitignore` del proyecto un bloque entre las líneas `# galivelop-workflow:gitignore begin …` y `# galivelop-workflow:gitignore end`, con el contenido de `templates/gitignore/common.gitignore` (siempre, primero: `.env`, `.env.*` salvo `.env.example`, `.env.sample` y `.env.template`, `.claude/settings.local.json`, `*.gw-tmp`, `__pycache__/` y `.claude/worktrees/`; E28, E144; se quita con `gitignoreCommon: false`) y de `templates/gitignore/<stack>.gitignore` de cada stack (`python`, `node`, `go`, `rust`). Los stacks son los de la clave `gitignoreStacks` ([config](config.md)) o, vacía, los que se detectan por sus archivos marca en la raíz (python: `pyproject.toml`, `requirements.txt`, `setup.py`, `setup.cfg`, `Pipfile`; node: `package.json`; go: `go.mod`; rust: `Cargo.toml`). Solo se escribe con un `--init` que crea `gw.json` (si ya existe, `--init` se ignora entero, también el `.gitignore`); `--stack <stack>` (repetible) fija `gitignoreStacks` en ese `gw.json` nuevo. Las plantillas no ignoran carpetas que un proyecto suele versionar (`vendor/`); `build/` y `dist/` van ancladas a la raíz. El bloque se reconoce por el prefijo de su línea `begin`; un `.gitignore` que no es UTF-8 falla sin tocarlo. Sin pisar el archivo: el bloque se añade al final, y al repetir `--init` solo se reemplaza lo que hay entre las marcas; sin stack detectado el bloque lleva solo la parte común; un `begin` sin su `end` falla sin tocar nada. Sin `--init`, `apply.py` no lo toca.

**Notas personales.** Si la persona tiene notas en `~/.claude/gw/notas/` (o en la carpeta de `GW_PERSONAL_NOTES`),
`apply.py` crea en `.claude/gw/` las que faltan y no toca las que el proyecto ya tiene distintas
([config](config.md#notas-personales)); `--no-personal-notes` las salta en esa ejecución.

**Los scripts de `.claude/gw/scripts/` no se editan en el proyecto.** Se prueban en el repo del flujo (allí están
sus tests) y `--update` los sobrescribe. Si uno falla o falta algo, el cambio va al flujo como propuesta, con la
skill `gw-harvest` (`scripts/harvest.py`). La regla de `REVIEW.md` «cada cambio en un script lleva su caso en los
tests» vale para los scripts **propios** del proyecto.

**Modo automático de Claude Code.** El clasificador del modo automático puede pedir permiso al editar
`.claude/settings.json`, `.claude/gw/scripts/` y `.githooks/`, y el fallo aparece a mitad de la aplicación. `apply.py`
lo avisa justo antes de escribirlos. **Pide permiso a la persona antes** de lanzarlo (o que lo lance ella en su
terminal con la misma orden) en vez de reintentar a ciegas; tras un rechazo, `git status` y `git diff` antes de
repetir.

Criterio de fin: la orden termina sin error y sabes qué se creó, qué se actualizó y qué quedó como `*.gw-new`.

## 3. Revisar cada `*.gw-new` con la persona

Cuando un archivo ya existe y es del proyecto (un `AGENTS.md`, un `CLAUDE.md` sin la marca
`galivelop-workflow`), `apply.py` **no lo toca**: deja al lado `<archivo>.gw-new` con la propuesta. Una
propuesta de antes del cambio de nombre (`<archivo>.gw-nuevo`) se sigue reconociendo en la `0.x`, con un aviso; se
revisa igual.

```bash
git -C <proyecto> ls-files --others --exclude-standard | grep '\.gw-new$'
```

Para cada uno:

1. Muestra a la persona qué trae la propuesta que el archivo no tiene (`git diff --no-index <archivo> <archivo>.gw-new`).
2. **`AGENTS.md` y `CLAUDE.md`: fusiona a mano**, bloque a bloque. Las reglas del proyecto se quedan; se añaden los
   bloques del flujo (inicio de sesión, relevos, comprobar, commits, ramas). `CLAUDE.md` acaba con `@AGENTS.md` más
   lo propio de Claude. Mantén la marca `<!-- galivelop-workflow vX.Y.Z -->` de la primera línea. La propuesta de
   `AGENTS.md` trae `branchCheck` con el valor del proyecto (`related` si no lo escribe, E138). Un desvío del proyecto cuyo
   texto remite a `.claude/gw.json` se conserva: manda el archivo al que remite. Para resumir qué trajo cada versión,
   `python3 <flujo>/scripts/changelog.py --from X --to Y --lang es` imprime solo esas entradas y solo ese idioma.
3. Otros archivos: acepta la propuesta entera (`mv <archivo>.gw-new <archivo>`) solo si la persona lo confirma.
4. Borra el `.gw-new` al terminar. `apply.py --check` lo cuenta como diferencia mientras exista. Si el proyecto quiere conservar un archivo propio para siempre, lo lista en `ownedFiles` (`config.md`) y deja de proponerse.

Rellena también los huecos de la bitácora (como mínimo rama, fase y siguiente paso; el resto de secciones puede
quedarse como viene hasta que haya algo que escribir) y añade las reglas propias del proyecto en las secciones
«Reglas del proyecto» de `REVIEW.md` y `AGENTS.md` y sus términos en `GLOSSARY.md`: el flujo nunca vuelve a escribir
esos archivos.

**`REVIEW.md` y `GLOSSARY.md` que ya existían:** `apply.py` no los toca, pero imprime su diferencia con la plantilla
mientras no lleven la marca de la versión actual. Pasa a mano lo que les falte (por ejemplo, las reglas «bash 3.2»,
«traído de otro repo: contratos de este» e «idiomas visibles» de `REVIEW.md`) y pon en su primera línea
`<!-- galivelop-workflow vX.Y.Z -->`; desde entonces el diff ya no sale.

Criterio de fin: no queda ningún `*.gw-new`, ni diff impreso de `REVIEW.md`/`GLOSSARY.md`, y la bitácora tiene una línea de siguiente paso.

## 4. Comprobar con `doctor.py`

```bash
python3 <proyecto>/.claude/gw/scripts/doctor.py
```

Imprime `OK`, `WARN` o `FAIL` por comprobación, y con cada problema la orden que lo arregla. Repite (arreglar,
volver a correr) hasta que **no quede ningún `FAIL`**; los `WARN` se explican a la persona (qué significa cada uno,
en [problemas](troubleshooting.md)). Con `--json` sale legible por máquina.

También da `FAIL` si `AGENTS.md`, `CLAUDE.md` o una `SKILL.md` llevan caracteres invisibles o bidi (una instrucción
escondida es una inyección; la orden que los quita viene en la línea) y avisa si `AGENTS.md`/`CLAUDE.md` pasan de 150
líneas (`FAIL` a partir de 250).

Criterio de fin: `doctor.py` sale con código 0.

## 5. Commit y subida

`apply.py` terminó imprimiendo un commit sugerido:

```bash
git add -A && git commit -m "Flujo Galivelop-workflow v0.1.0" -m "Siguiente: <próximo paso concreto>"
```

Sustituye la última línea por el paso concreto de verdad (el que la bitácora declara) y añade las líneas de
atribución que pida el proyecto en el mismo bloque final (ninguna firma del agente con `agentSignatures: false`). El commit ya pasa por el nuevo `pre-commit` (rechaza
secretos y, para agentes, las `protectedPaths`) y, con `logRows`, por `commit-msg` (revisa la bitácora preparada con `handoff.py check`); si se para, lee su mensaje. Después, `git push -u origin <rama>`: el nuevo `pre-push`
corre el `check` sobre el commit que se sube; si falla, se arregla y se vuelve a subir (nunca con `--no-verify`, salvo
un `WIP:` en rojo).

Si el proyecto tiene CI, comprueba que el workflow `Comprobar` pasa. Node, Python y Java se instalan solos si están
`package.json`, `pyproject.toml`/`requirements*.txt` o `pom.xml`/`build.gradle*`; otra cadena de herramientas
(rust-toolchain…) hay que añadirla, como dice la cabecera de `check.yml`.

Criterio de fin: el push ha subido, `doctor.py` sigue en verde y la bitácora dice lo que sigue. Recuerda el aviso del paso 6: hasta una sesión nueva, la guarda del PR no está activa.

## 6. Comprobar que la protección funciona

**Aviso:** un `.claude/settings.json` creado a mitad de sesión no se carga hasta la siguiente. En la sesión que aplica
el flujo el gancho `PreToolUse` (la guarda del PR) **no está activo**: hasta abrir una sesión nueva desde el proyecto,
comprueba a mano la marca antes de crear o fusionar un PR (`bash .claude/gw/scripts/reviewed.sh`).

En la rama de trabajo, haz commit de un cambio pequeño de código e intenta subirlo directamente a la rama protegida,
en simulacro (el `pre-push` corre igual, no se sube nada aunque pasara, y el modo automático de Claude Code no lo
bloquea como bloquea la subida real a la rama protegida):

```bash
git push --dry-run origin HEAD:<protectedBranch>
```

Con cualquier `pushToProtected` **tiene que rechazarse**, con uno de estos dos motivos: «the pushed commit has no
review mark» (no hay marca) o «code changed after the review mark» (hay marca y código detrás). Con `pr`, la misma
comprobación ocurre además al crear o fusionar el pull request. Después quita el commit de prueba
(`git reset --hard HEAD~1`, solo si no se ha subido a ningún sitio). La entrada normal es `/code-review`, arreglos,
`bash .claude/gw/scripts/reviewed.sh` y la subida.

Criterio de fin: el simulacro se rechazó por uno de esos dos motivos y el commit de prueba ya no está.

## Proyectos existentes

Lo anterior vale igual; estos son los puntos que cambian.

**Gestor de ganchos ya instalado (husky, lefthook, pre-commit…).** `apply.py` no pisa `core.hooksPath` si lo
usa otro, y `doctor.py` y el aviso de inicio de sesión lo dicen. **Se encadena, no se sobrescribe.** Añade como
última línea de `pre-push`, `pre-commit` y `commit-msg` del gestor (con `<hook>` el nombre del archivo):

```bash
"$(git rev-parse --show-toplevel)/.githooks/<hook>" "$@" || exit 1
```

El `pre-push` del flujo lee por la entrada estándar las líneas de referencias de git: si el gestor no las reenvía
(en lefthook, `use_stdin: true`), no verá qué se sube. Compruébalo con un push real: debe imprimir
`pre-push: pushing N commit(s)`.

**`CLAUDE.md` o `AGENTS.md` existentes.** Se fusionan a mano (paso 3). Si solo hay `CLAUDE.md` con lo propio de
Claude, deja ese texto y pasa las reglas compartidas a `AGENTS.md`. Si el proyecto ya tiene una regla distinta para
algo que el flujo dice (ramas, mensajes de commit), **gana la del proyecto**: se anota la diferencia en la fusión.

**Un check o lint en rojo al adoptar.** No bloquees el primer push ni lo apagues. Dos caminos:

1. Arreglarlo antes, como una tarea propia, si es pequeño.
2. Si es deuda grande, abre una **tarea de deuda** en la bitácora y haz que `check` revise **solo lo que cambia
   mientras esa tarea siga abierta**: p. ej. un script que corre el linter sobre
   `git diff --name-only origin/<rama protegida>...HEAD`. Al cerrar la deuda, `check` vuelve a revisar todo. Así lo
   nuevo ya sale limpio sin bloquear el resto.

**Una bitácora que ya existe.** Si el proyecto ya tiene una, ponla en `log` (es lo que lee todo el flujo) y añade
a mano lo que falte de la plantilla: estado actual con siguiente paso, hecho reciente, pendiente y cómo comprobar el
estado. `doctor.py` exige una línea de «Siguiente paso»/«Next step».

**Bloques condicionales en las plantillas:** `<!-- if clave -->` … `<!-- /if -->`, cada marcador en su propia línea y `clave` una clave booleana de `.claude/gw.json`. Con la clave en `true` se quitan solo las líneas de marcador; con `false` o ausente, el bloque entero (así la bitácora solo explica `logRows` si está encendido). `<!-- if !clave -->` es el inverso: el bloque queda solo con la clave explícitamente en `false` (ausente cuenta como el valor por defecto, `true`, y lo oculta; así `CLAUDE.md` lleva la regla «sin firmas» solo con `agentSignatures: false`). No se anidan; un bloque sin cerrar o anidado hace fallar a `apply.py` con el mensaje y la plantilla a arreglar.

**CI existente.** `check.yml` es un workflow más; si el proyecto ya corre su check, deja uno de los dos para no
duplicarlo, pero conserva el paso del `pre-commit` de la rama base sobre el PR. Ese paso sirve suelto en una CI que ya
exista: copia solo los pasos «Base branch's pre-commit over the pull request» de `check.yml` (necesita
`fetch-depth: 0`); corre `bash .githooks/pre-commit --range <base>..HEAD` con el `pre-commit` de la rama base, para que
un PR no debilite la revisión que lo revisa. Si instalas distinto en CI, usa `ciInstall` en el config; `doctor.py` no
propone `check.yml` cuando otro workflow ya corre el `check`. Si tu `check.yml` lleva pasos propios (Node 22, caché de npm, un build), `apply.py` lo deja como está, también con `--update`, y escribe `check.yml.gw-new` (clave `ciKeepSteps`); fusiona con `diff .github/workflows/check.yml .github/workflows/check.yml.gw-new`, deja la cabecera de la propuesta y borra el `.gw-new`: una copia con la cabecera de la versión actual que tiene todas las líneas de la plantilla y añade las suyas queda al día. Límites: se compara por líneas sueltas, así que una línea propia idéntica a una de alguna plantilla publicada, o un paso de la plantilla que el proyecto borró, no se detectan (la copia se sustituye); un valor que sale del config (`protectedBranch`) no cuenta como propio. Con `ciKeepSteps: false`, `--update` sustituye el archivo y borra los pasos propios.

**Llamar al check desde `release.yml`** (D63). `check.yml` también arranca con `on: workflow_call`: un `release.yml` del proyecto lo reutiliza en vez de copiar sus pasos, con un job `check: {uses: ./.github/workflows/check.yml}` y `needs: check` en el job que publica (así no se publica con el check en rojo). El `release.yml` del propio flujo ya lo hace. El que llama debe dar al menos `contents: read` (con `permissions: {}` el check no puede hacer checkout). El `check.yml` llamado tiene que estar en la misma rama o etiqueta que el `release.yml`.

**Rama protegida con varias personas.** El `pre-push` pide la marca a todo push directo con código; con
`pushToProtected: pr`, además, el gancho de `PreToolUse` la pide al crear y fusionar pull requests. Elige según cómo
entra el código ya hoy.

**Migrar desde una copia anterior del flujo.** Además de lo anterior:

- **Muchas propuestas `.gw-new` son lo normal** (una copia a mano dio 17): cada skill o script que el proyecto
  retocó sale como propuesta. Fusiónalas de una en una: la versión del flujo entra entera y lo propio del proyecto
  (idioma, rutas, reglas locales) va a `.claude/gw/<skill>.md`, que el flujo no sobrescribe.
- **Archivos de una skill que el flujo sustituye** (por ejemplo, el banco y los `evals` de un `gw-scout-updates`
  propio): `apply.py` no los borra, los lista como «no longer in the workflow (kept)». Muévelos a una carpeta del
  proyecto (p. ej. `tools/scout/`) o bórralos con `git rm` si nada los usa; no los dejes dentro de `.claude/skills/`.
- **Ganchos viejos en `.claude/settings.json`.** `apply.py` fusiona los nuevos, quita del proyecto el `command` que la plantilla registra ahora con otro matcher en el mismo evento si el matcher viejo es igual o más estrecho que el de la plantilla; si es más ancho lo deja y avisa con la entrada a borrar a mano (D128; lo propio no se toca) y avisa
  («also runs '…'») de una entrada de `SessionStart`, `PreToolUse` o `Stop` que ejecuta un script del flujo desde fuera de
  `.claude/gw/scripts/`; `doctor.py` también. Bórrala a mano, o correrá dos veces.
- **`recover.py` por línea de órdenes**, para recuperar lo que una compactación o un `/clear` se llevó:
  `python3 .claude/gw/scripts/recover.py --state` (la bitácora, `git status`, los últimos commits, los otros
  worktrees con su rama y su fila, y las compactaciones de la sesión y desde el inicio de la tarea, que es el commit
  base con `protectedBranch`; el presupuesto de `Presupuesto de compactaciones: N` en la bitácora, con aviso si se
  supera; con el presupuesto gastado y el contexto cerca del corte, el gancho `Stop` pide al agente cerrar el paso
  una vez por tramo, con la ventana escrita en `contextGuard` (`nearRatio`, B31); y las ramas remotas con commits que la protegida no tiene, 10 como mucho, solo con refs locales),
  un aviso de revisión atrasada (líneas cambiadas desde el último commit con `Findings:` por encima de
  `changeSize.block`, contadas contra `origin/<protegida>` o la rama local; sin ninguna de las dos, calla; nombra el
  arreglo: `/code-review` de ese diff) y
  `--search TEXTO` (fragmentos de la sesión que casan, como datos tras una línea de cabecera y sin caracteres de
  control; `--max N`, `--width N`, `--session RUTA`). `--state` se corta en 9.500 caracteres, por línea entera, y lo dice.
- **`trace.py <id>` por línea de órdenes**, para juntar todo lo de una tarea sin leer cada archivo: `python3
  .claude/gw/scripts/trace.py D14` (lo **declarado**: su fila en el roadmap de `roadmapFiles`, una sola con la
  traducción como «also», los commits cuyo trailer `Refs:` o ámbito del asunto lo citan y las fusiones que lo nombran
  —lo más cercano a un PR sin red—; y lo **deducido**: las líneas de la bitácora y de `pendingFile` y los `.md`
  versionados que lo mencionan; la ficha `<taskRecord.path>/<id>.md` con su Goal y el estado de su Acceptance y las
  entradas del decision log de `<taskRecord.path>/<id>/`, por fecha, se declaran y salen una vez, no otra como
  documentos). Calcula al momento, sin índice. El id tiene que encajar con `taskId`. Sale con 0 si
  algo lo nombra, 1 si nada (dice dónde miró) y 2 si el id está mal formado o el config no se lee; `--json` da un
  objeto con `declared`, `deduced` y una lista por fuente, `--limit N` (20) recorta el texto y `--no-docs` salta la
  búsqueda en los `.md` (sin leerlos).
- **`install` a mano.** `session-start.sh` solo lo corre en la nube y cuando cambian las órdenes de `install`/`setup`
  o los lockfiles. Para forzarlo, borra el sello (`rm "$(git rev-parse --git-path gw-install.sha)"`) y abre la sesión
  de nuevo, o ejecuta tú las órdenes de `install` del config.

## Lo que el agente no hace

- No registra como raíz de la sesión los repos que solo lee (el del flujo incluido): sus skills homónimas taparían
  las del proyecto ([problemas](troubleshooting.md)).
- No ejecuta `apply.py --update` ni sobrescribe archivos del proyecto sin que la persona lo pida.
- No inventa `install` ni `check`: si no puede ejecutarlo, pregunta.
- No hace commit ni push antes de pasar `doctor.py` sin `FAIL`.
- No sube a la rama protegida sin confirmación de la persona.
- No usa `git push --no-verify` ni `git config core.hooksPath` apuntando a otro sitio para saltarse un gancho.
- No borra archivos que el flujo avisa que ya no tiene: los informa a la persona.
- No modifica otros repos: el del flujo se lee, nunca se edita desde la sesión del proyecto.
- No copia el `.claude/settings.json` de otro proyecto: lo fusiona `apply.py`.
