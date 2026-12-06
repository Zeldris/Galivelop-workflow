# Galivelop-workflow

[English](README.md)

La forma de trabajar del taller Galivelop con agentes de programación (primero Claude Code), sacada de proyectos
reales y generalizada para cualquier repositorio. Es la **fuente única y versionada** de sus skills, ganchos, scripts
y plantillas: una mejora se hace una vez aquí y llega a todos los proyectos que lo usan.

> **Estado: `0.10.1`, etapa 1 en rodaje.** Ya se aplica a proyectos reales con un agente de IA. Solo la última menor
> publicada recibe parches (hoy `0.10.x`); lo nuevo va a las siguientes menores (la `0.11` es la siguiente), y la `1.0.0` será la versión base (la gestión visual la cubre galivelop-ade). Ver el
> [roadmap](docs/roadmap.md), el [plan](docs/plan.md), la [bitácora](docs/handoff.md) y el [changelog](CHANGELOG.md).

## Qué resuelve

Trabajar con agentes de IA tiene cuatro problemas que se repiten en todos los proyectos:

1. **Las sesiones se acaban.** Por tokens, por el contenedor o por un cambio de cuenta, y la siguiente sesión no sabe
   por dónde iba la anterior.
2. **No siempre se elige bien.** Un modelo caro para una tarea mecánica, o uno barato para una que pide criterio.
3. **Lo que el agente da por bueno no siempre lo está.** Código sin revisar en la rama protegida, tests que pasan
   con el fallo y sin él, un CI que nunca llegó a arrancar.
4. **El gasto de tokens crece sin que nadie lo mida.** El contexto largo es casi todo el coste.

Galivelop-workflow responde a los cuatro con reglas escritas y, sobre todo, con **scripts y ganchos que las hacen
cumplir**.

## Lo que lo hace distinto

### Las reglas las hace cumplir un script, no la buena voluntad del agente

Un agente puede olvidar una regla escrita en un `.md`; un gancho no. Lo comprobable lo comprueba un script, y las
skills y guías quedan solo para lo que exige criterio. Si una regla se sigue rompiendo, se convierte en una
comprobación.

- El `pre-push` corre el check del proyecto **sobre el commit exacto que se sube**, no sobre lo que haya en la
  carpeta.
- El `commit-msg` comprueba el formato (Conventional Commits con el id del roadmap, `Refs:` y `Siguiente:`) y frena
  las firmas del agente, y avisa (sin frenar) de un commit o un bloque de revisión que crece demasiado; el `pre-push`
  frena además los datos privados (claves, correos, nombres privados) y los ids
  que chocan con `main`.
- Un check que ya pasó sobre el mismo árbol no se repite: `scripts/check.sh` apunta el verde.
- Los ganchos **fallan cerrados**: si les falta un dato (sin configuración, sin git), no dejan pasar.
- El gancho `Stop` no deja que el agente acabe con commits sin subir ni con cambios que la bitácora no menciona.

### Relevos de verdad entre sesiones y entre cuentas

- **Lo que no está subido no existe.** Commit + push en cada punto estable, y la bitácora (`docs/handoff.md`) se
  actualiza **en el mismo commit** que el trabajo que describe, nunca al final.
- Cada commit acaba con `Siguiente: <paso concreto>`: la próxima sesión sabe qué hacer sin preguntar.
- Tras una compactación o un `/clear`, `recover.py` devuelve el estado de la bitácora y los últimos commits, y
  busca un detalle perdido en el registro de la sesión sin tener que releerlo entero.
- **Varias sesiones a la vez** (dos cuentas, una local y otra en la nube): cada sesión tiene su propia rama, y con
  `"logRows": true` cada rama escribe solo en su fila de la bitácora; el `pre-push` rechaza tocar la de otra.
  Siempre merge, nunca rebase, porque las ramas están subidas.

### Nada sin revisar llega a la rama protegida

- **Tres fases** antes de subir: revisión del código (`/code-review` del diff contra la rama protegida), entorno
  (`gw-opt-tokens` y `retro`, presentadas a la persona) y cierre.
- `reviewed.sh` escribe una **marca de revisión atada a un commit concreto**; sin la marca del mismo commit, los
  ganchos rechazan la subida o el pull request.
- **Código y contenido se distinguen.** Cada proyecto declara con expresiones regulares qué es contenido (docs,
  datos, textos, imágenes) y no necesita revisión de código; lo demás es código y la necesita.
- Un gancho de Claude Code no deja crear ni fusionar un pull request sin la revisión del mismo código, y para
  fusionar exige el CI en verde. **Un CI que no arranca** (sin cuota, sin runners) **cuenta como rojo**.
- A la rama protegida solo se va con la confirmación de la persona.

### Tests que de verdad prueban algo

- `red-without-fix.sh` comprueba que un test nuevo **falla sin su arreglo**: un test que pasa en los dos casos no
  prueba nada.
- Un test que espera un fallo comprueba **el motivo**, no solo el código de salida.
- El `pre-push` puede correr también los tests relacionados con lo que cambia.

### Preguntas, ficha de tarea y alcance

- **Las preguntas a la persona** son una lista numerada, cada una con su recomendación; la persona responde por número
  (`questions.py answer "5. a, 6. ok"`) y las respuestas pasan a `docs/questions.md`, así que nada se pregunta dos
  veces. Un subagente nunca pregunta: devuelve la pregunta.
- **Modos** que se cambian con `gw-mode`: `questions` (restrictivo: un gancho frena el trabajo mientras haya preguntas
  abiertas) y `careful` (pregunta antes de una orden destructiva, activo por defecto).
- **Cuatro formas de trabajar:** una ficha de tarea (`docs/tasks/<id>.md`, con criterios de aceptación, archivos
  previstos y decision log) obligatoria en los cambios de código y comprobada por el `commit-msg`; modelado de dominio
  donde hay dominio; tests primero donde hay comportamiento testeable; y exploración solo en ramas `spike/<tema>`, que
  el `pre-push` y `merge-branch.sh` no dejan entrar en una rama de trabajo.
- **Alcance congelado** (`scopeGuard`): tocar un archivo fuera de `Files` de la ficha avisa o bloquea (el
  `commit-msg` lo respalda, con los `Files` de los `Refs:` del mensaje); un requisito nuevo es una tarea nueva.

### El gasto de tokens se mide, no se supone

- `gw-selector` elige al empezar cada tarea la skill y el modelo: el de la sesión lo decide la persona, y el de los
  subagentes es el más barato que haga bien el trabajo.
- `gw-orchestrate-dealer` convierte la sesión principal en orquestadora: reparte el trabajo a subagentes de contexto
  limpio y puede seguir horas sin `/clear`.
- `gw-opt-tokens` mide en el registro de la sesión dónde se fue el gasto y propone cambios del entorno.
- El gancho `Stop` apunta los tokens de cada sesión por modelo, agente, rama y tarea en `docs/metrics/ledger.jsonl`;
  `gw-metrics` los lee por periodo, junto a señales de calidad, y el `SessionStart` avisa cuando un modelo gasta 1,5×
  su media. Los modelos se pueden apagar para los subagentes y las recomendaciones (`models.disabled`).
- Un gancho pregunta a la persona cuando una sesión ha lanzado muchos subagentes, para que un bucle no gaste sin
  que nadie lo vea.
- **Calidad primero:** un ahorro que empeora el resultado no es ahorro.

### El flujo aprende de los proyectos que lo usan

- Una `retro` que descubre una mejora general no parchea la copia local, que la próxima versión pisaría: la deja en
  su archivo bajo `## Para Galivelop-workflow`.
- Desde este repo, `gw-harvest` (con `harvest.py`) recorre los proyectos conectados y recoge, como propuestas, sus
  copias editadas, sus skills nuevas y lo que dicen sus retros. **Nada se aplica sin confirmación**: lo aprobado
  entra con su entrada en el CHANGELOG y una versión nueva.
- `/gw-update` lleva cada proyecto a la versión nueva y **enseña los cambios de las plantillas** antes de aplicar lo
  que la persona confirme.

### Se protege a sí mismo

- Un gancho pide permiso a la persona antes de que el agente edite la configuración del propio flujo.
- `md-links.py` encuentra enlaces rotos y referencias desfasadas en el Markdown, y `agent-map.py` comprueba que
  el mapa para agentes no apunta a nada que ya no exista. `tests-after-main.py` falla si una clase de test de
  `unittest` queda después de `unittest.main()`, donde nunca correría.
- El propio repo pasa **más de mil pruebas automáticas**, en Linux y macOS (y, en local, otra vez los tests de cada
  cambio con el Python 3.8+ más viejo de la máquina), y se trabaja con su propio flujo: si una
  regla estorba aquí, estorba en todos los proyectos.

## Cómo es una tarea

1. **Al empezar:** la sesión lee la bitácora, trae la rama protegida (merge, nunca rebase) y comprueba que el check
   está en verde antes de tocar nada.
2. **Antes de trabajar:** `gw-selector` dice en una línea qué skill y qué modelo pide el caso.
3. **Mientras trabaja:** commit + push en cada punto estable, nunca más de 30-45 minutos sin subir, con la bitácora
   en el mismo commit. Lo de varios pasos va a subagentes con `gw-orchestrate-dealer`.
4. **Antes de la rama protegida:** las tres fases, la marca con `reviewed.sh` y la subida con la confirmación de la
   persona.
5. **Al cerrar una fase:** se mira el CI de la última subida y, con la bitácora al día, se recomienda `/clear`.

## Qué incluye

### Skills

29 skills en formato abierto [Agent Skills](https://github.com/agentskills/agentskills).

**Propias del flujo (14):**

| Skill | Para qué |
|---|---|
| `gw-selector` | Elegir skill y modelos al empezar cada tarea |
| `gw-orchestrate-dealer` | Repartir el trabajo a subagentes de contexto limpio y trabajar horas sin `/clear` |
| `gw-opt-tokens` | Medir dónde se fue el gasto de una sesión y proponer cómo bajarlo sin empeorar el resultado |
| `gw-opt-ai` | Opcional: medir latencia, calidad y configuración de modelos de IA locales (Ollama, llama.cpp, vLLM…) por máquina |
| `gw-scout-updates` | Opcional: buscar actualizaciones de dependencias, imágenes, acciones de CI y modelos en fuentes primarias, solo como propuesta |
| `gw-init` | Aplicar el flujo a un proyecto nuevo o existente |
| `gw-update` | Llevar un proyecto a la versión nueva, enseñando antes los cambios |
| `gw-doctor` | Comprobar que está bien montado y explicar cada fallo con su arreglo |
| `gw-harvest` | Recoger como propuestas lo que los proyectos cambiaron o inventaron |
| `gw-metrics` | Leer los informes de tokens por periodo (por modelo, agente, rama y tarea) y explicar adónde fue el gasto |
| `gw-mode` | Ver o cambiar los modos del flujo (careful, questions) con una sola orden |
| `gw-media-content` | Proponer publicaciones para las redes del proyecto |
| `gw-media-content-now` | Preparar una publicación concreta, con textos por canal e imágenes |
| `gw-seo` | Comprobar el SEO y las vistas previas de una web estática antes de publicarla |

**De [Matt Pocock](https://github.com/mattpocock) (15):** `codebase-design`, `diagnosing-bugs`, `domain-modeling`,
`grill-with-docs`, `grilling`, `improve-codebase-architecture`, `pr`, `prototype`, `research`, `retro`,
`to-questionnaire`, `to-spec`, `wait-what`, `wayfinder` y `writing-for-agents` (ver [Agradecimientos](#agradecimientos)).

### Ganchos

- **De git:** `pre-commit` (busca secretos: archivos `.env` o `.pem` y patrones de claves conocidas), `commit-msg`
  (formato, `Refs:`, `Siguiente:`, firmas del agente y aviso de tamaño) y `pre-push` (check sobre el commit que se sube, datos
  privados, marca de revisión y reglas de la bitácora).
- **De Claude Code:** recuperar el estado al empezar, no acabar sin subir, revisión antes de un pull request, aviso
  por exceso de subagentes, guardia de la configuración, guardia antes de órdenes destructivas (`careful`), otra para las preguntas abiertas y
  el alcance de la tarea, y sin firmas del agente en lo que se publica en GitHub.

### Scripts

Deterministas, en Python y en bash compatible con la versión de macOS: `apply.py` (montar el flujo), `doctor.py`
(diagnóstico con la orden que arregla cada problema), `reviewed.sh` (marca de revisión), `recover.py` (estado
tras `/clear`), `merge-main.py` (trae la rama protegida, commiteando antes el ledger de métricas), `merge-branch.sh` (traer la rama de un subagente, `agent/<id>-<tema>`, con el check en verde, sus `Refs:` en el mensaje de la fusión, la orden para resolver un conflicto en la bitácora y limpiar su copia de trabajo),
`check.sh` (el check, con su verde apuntado, cerrojo y registro), `handoff.py` (la bitácora), `version.py` (versión
y comprobaciones de la publicación), `private-check.py`, `ci-status.py` y `ci-local.py` (el CI, remoto y en local),
`questions.py` y `task.py` (preguntas y fichas de tarea), `red-without-fix.sh`, `harvest.py`, `metrics.py` y `models.py` (gasto y modelos), `test-run.py` y `tests-for.py` (la
suite en paralelo y los tests de un cambio), `review-scope.py` y `change-size.py` (qué se revisa y cuándo),
`roadmap.py`, `backport.sh` (llevar commits a un parche) y las comprobaciones de enlaces y del mapa para agentes.

### Patrones opcionales

Para casos que no todos los proyectos tienen ([patrones](docs/es/patterns.md)): una **tarea semanal programada** que
actualiza y publica sola, **dos cuentas que se relevan**, una **sesión local que no puede crear PR** y se lo deja a
la de la nube, **contenido para redes** y la **recogida de mejoras** de vuelta al flujo.

## Cómo se aplica

- **Etapa 1 (hoy):** un agente de IA aplica el flujo a tu proyecto, nuevo (lo recomendado) o existente, siguiendo
  la [guía de aplicación](docs/es/apply.md). Lo que exige criterio (idioma, check, rama protegida, qué es
  contenido…) lo decide contigo; `scripts/apply.py` copia y configura, y `scripts/doctor.py` confirma que queda
  bien montado. En Claude Code, `/gw-init` lo aplica, `/gw-update` lo pone al día y `/gw-doctor` lo revisa.
- Todo queda **en el repo del proyecto** (`.claude/gw/`, `.claude/skills/`, `.githooks/` y `.claude/gw.json`), así
  que funciona también en sesiones en la nube, que no cargan plugins.
- Lo propio de cada proyecto va en un solo archivo, `.claude/gw.json` ([configuración](docs/es/config.md)).
- Requisitos: `git`, `bash` y `python3` 3.8 o superior (en Windows, Git Bash o WSL).
- **Etapa 2 (más adelante):** instalación automática sin IA, para proyectos nuevos y existentes.

Las reglas del flujo viven en `AGENTS.md`, un estándar abierto que lee cualquier agente; `CLAUDE.md` lo importa y
añade lo propio de Claude Code.

## Documentación

- [Visión general del flujo](docs/es/workflow.md)
- [Aplicarlo a un proyecto](docs/es/apply.md) · [Configuración](docs/es/config.md) · [Patrones](docs/es/patterns.md)
- [Problemas conocidos](docs/es/troubleshooting.md) · [Cambiar el flujo](docs/es/contributing.md)
- [Desde opencode y Codex](docs/es/other-agents.md) (`AGENTS.md` y `.agents/skills` funcionan fuera de Claude Code)
- [Plan](docs/plan.md) · [Mapa para agentes](docs/agent-map.md) · [Changelog](CHANGELOG.md)

## Agradecimientos

Aprendimos a trabajar así gracias al trabajo de **[Matt Pocock](https://github.com/mattpocock)**, sobre todo su
[mattpocock/skills](https://github.com/mattpocock/skills): la idea de guiar a los agentes con skills pequeñas y bien
escritas, el ciclo de revisión y retro, y muchas de las skills que se incluyen aquí, que son suyas (MIT), con su
mención en cada una y en [`CREDITS.md`](CREDITS.md). Gracias, Matt.

## Licencia

[MIT](LICENSE). Las skills de [mattpocock/skills](https://github.com/mattpocock/skills) conservan su licencia MIT
([`LICENSE-mattpocock-skills`](LICENSE-mattpocock-skills)); ver [`CREDITS.md`](CREDITS.md).
