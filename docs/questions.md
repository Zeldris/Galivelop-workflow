# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs: B9
- Status: answered
- Asked: 2026-11-18
- Question: ¿De qué tamaño es B9 en la 0.8?
- Recommendation: a) mínimo: los modelos de fuera de Anthropic entran como dato en la tabla y una guía corta de uso con opencode; leer su gasto, en la 1.x
- Answer: a
- Answered: 2026-11-18

## Q-2
- Refs: H23
- Status: answered
- Asked: 2026-11-18
- Question: ¿Hace falta una recogida nueva para la 0.8?
- Recommendation: ver si una recogida del 11-15 de noviembre cuenta para la 0.8; si no, una recogida corta
- Answer: ok
- Answered: 2026-11-18

## Q-3
- Refs: E33
- Status: answered
- Asked: 2026-11-18
- Question: ¿Crear un REVIEW.md en la raíz del repo?
- Recommendation: no: el flujo lee la plantilla instalada; dos copias se desincronizan
- Answer: ok
- Answered: 2026-11-18

## Q-4
- Refs: D142
- Status: answered
- Asked: 2026-11-19
- Question: D142, al parar por modelo o esfuerzo distinto: a) en los dos sentidos (bajar para ahorrar, subir por calidad); b) solo para bajar; c) avisar y seguir
- Recommendation: a
- Answer: a
- Answered: 2026-11-22

## Q-5
- Refs: D142
- Status: answered
- Asked: 2026-11-19
- Question: D142, orquestador: la sesión toma el modelo del trabajo que hace ella misma (planear, decidir, revisar; suele ser Sonnet medium) y solo pide Opus para diseño o causas nada obvias
- Recommendation: sí
- Answer: sí, pero teniendo siempre en cuenta las métricas de los modelos (metrics.py): quién ha funcionado mejor en cada caso o ha dado mejor calidad/coste
- Answered: 2026-11-22

## Q-6
- Refs: D142
- Status: answered
- Asked: 2026-11-19
- Question: D142: el gancho de inicio compara el modelo recomendado con el del transcript y avisa, en la misma tarea
- Recommendation: sí
- Answer: sí
- Answered: 2026-11-22

## Q-7
- Refs: D142
- Status: answered
- Asked: 2026-11-22
- Question: D142 (Q-6): ¿el aviso de modelo distinto del gancho de inicio salta también tras una compactación (matcher «compact» de SessionStart)? Hoy solo al arrancar, reanudar o tras /clear, y tras /clear el transcript es nuevo y no avisa
- Recommendation: sí: el aviso salta también tras una compactación, dentro de la misma tarea
- Answer: ok
- Answered: 2026-11-23

## Q-8
- Refs: D142
- Status: answered
- Asked: 2026-11-22
- Question: D142 (Q-6): ¿además, un aviso en cada mensaje del usuario (gancho UserPromptSubmit) mientras no cambie de modelo?
- Recommendation: no: ruido y coste en cada turno; basta con el inicio, la compactación y la regla de la skill
- Answer: ok
- Answered: 2026-11-23

## Q-9
- Refs: E77
- Status: answered
- Asked: 2026-11-19
- Question: ¿Regla general: push y check largo en segundo plano con timeout de 5400000 ms (90 min), no solo en los commits de sello?
- Recommendation: sí, una línea en «Relevos» de AGENTS.md y la nota de gw-opt-tokens.md para cualquier subida
- Answer: ok
- Answered: 2026-11-19

## Q-10
- Refs: E77
- Status: answered
- Asked: 2026-11-19
- Question: ¿Que push.sh diga el alcance (completo o relacionado) y cuánto tardó la última vez antes de empezar?
- Recommendation: no por ahora; con la regla 1 deja de importar
- Answer: no
- Answered: 2026-11-19

## Q-11
- Refs: E77
- Status: answered
- Asked: 2026-11-19
- Question: ¿La subida final de los subagentes de gw-orchestrate-dealer pasa de primer plano con 600000 ms a segundo plano con 90 min?
- Recommendation: sí, segundo plano con 90 min, en la misma tarea
- Answer: ok
- Answered: 2026-11-19

## Q-12
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, alcance: a) una sola ficha repartida en trozos; b) partir el idioma del agente por usuario en otra tarea con Related:
- Recommendation: a: una ficha A12, repartida en 3 trozos (esquema y lectura en config.py con migración; consumidores; idioma del agente)
- Answer: a
- Answered: 2026-11-20

## Q-13
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, forma del bloque languages en este repo (código en inglés; doc interna es+en; README y releases públicos en+es; ui vacío)
- Recommendation: sí: {"code":"en","docs":{"primary":"es","others":["en"]},"public":{"primary":"en","others":["es"]},"ui":[]}, códigos ISO 639-1
- Answer: ok
- Answered: 2026-11-20

## Q-14
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, migración: a) apply.py --update migra y config.py acepta las claves viejas como respaldo con aviso; b) migración y sin respaldo (falla cerrado)
- Recommendation: a: apply.py --update migra (language → docs.primary y public.primary; visibleLanguages → ui; code = en) y config.py sigue leyendo las claves viejas si falta el bloque, con aviso de doctor.py
- Answer: a
- Answered: 2026-11-20

## Q-15
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, plantillas de un idioma sin carpeta en templates/ (p. ej. gl): a) usar en y avisar; b) fallar cerrado
- Recommendation: a: plantillas por docs.primary; si no hay plantillas en ese idioma, las de en y aviso de doctor.py
- Answer: a
- Answered: 2026-11-20

## Q-16
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12: ¿el idioma de commits y textos generados por los scripts sale de docs.primary?
- Recommendation: sí: commits (trailer Siguiente/Next), bitácora, roadmap y textos de handoff.py/merge-main.py/task.py siguen a docs.primary
- Answer: sí
- Answered: 2026-11-20

## Q-17
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, names-check con code distinto de en: a) se salta y lo dice; b) se generaliza a cualquier par de idiomas (más trabajo)
- Recommendation: a: names-check.py solo comprueba cuando code es en (hoy solo detecta nombres en español); con otro valor, lo salta y lo dice
- Answer: a
- Answered: 2026-11-20

## Q-18
- Refs: A12
- Status: answered
- Asked: 2026-11-20
- Question: A12, idioma del agente por usuario en ~/.claude/gw.json por email, anunciado por el gancho de inicio
- Recommendation: sí: ~/.claude/gw.json {"agentLanguage": {"<email>": "es"}}; el gancho SessionStart imprime 'Agent language: es' (respaldo: docs.primary); CLAUDE.md deja de fijar el idioma
- Answer: sí
- Answered: 2026-11-20

## Q-19
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, alcance: ¿los perfiles solo eligen skills y agentes (a) o también ganchos (b)?
- Recommendation: a: los perfiles solo deciden qué skills y agentes se instalan; ganchos, scripts, plantillas y bitácora van siempre
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-20
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, reparto de skills por perfil (el diseño solo nombraba algunas)
- Recommendation: minimal = gw-init, gw-update, gw-doctor y gw-mode; core = minimal + gw-selector, gw-orchestrate-dealer, retro, gw-opt-tokens, pr, gw-metrics, diagnosing-bugs, grilling, domain-modeling, writing-for-agents y los agentes gw-worker y gw-reviewer; full = todo lo demás (resto de mattpocock, gw-media-content(-now), gw-opt-ai, gw-scout-updates); gw-harvest sigue solo en el repo del flujo
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-21
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, dónde vive el perfil
- Recommendation: clave install.profile en .claude/gw.json (defecto core), --profile en apply.py la escribe, --with suma skills sueltas encima
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-22
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, proyectos ya instalados al actualizar
- Recommendation: un proyecto sin la clave conserva todo lo que tiene (no se borra nada); bajar de perfil a propósito quita solo las copias del flujo sin tocar, y gw-update lo presenta como decisión antes de --update
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-23
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, plantillas que nombran skills ausentes
- Recommendation: las plantillas de AGENTS.md/CLAUDE.md quitan las líneas de skills no instaladas (gw-selector en minimal) con una marca por skill
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-24
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4, perfil de este repo (el flujo)
- Recommendation: full
- Answer: superada por Q-25 a Q-30 (perfiles por persona y cargo)
- Answered: 2026-11-20

## Q-25
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: ¿los perfiles de persona y de cargo se suman por capas o se sustituyen?
- Recommendation: por capas: default → cargo → propio
- Answer: ok
- Answered: 2026-11-20

## Q-26
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: ¿dónde se guardan las asignaciones correo→cargo/perfil y cargo→perfil?
- Recommendation: en .claude/gw.json
- Answer: ok
- Answered: 2026-11-20

## Q-27
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: privacidad de los correos en un repo público
- Recommendation: hash del correo, no el correo
- Answer: ok
- Answered: 2026-11-20

## Q-28
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: ¿qué obligaciones puede saltarse un perfil?
- Recommendation: cualquier clave, pero el CI siempre corre con default
- Answer: ok
- Answered: 2026-11-20

## Q-29
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: el correo de git se falsifica y los ganchos se saltan con --no-verify; ¿se acepta?
- Recommendation: aceptado: comodidad, no control de acceso
- Answer: ok
- Answered: 2026-11-20

## Q-30
- Refs: E4
- Status: answered
- Asked: 2026-11-20
- Question: E4: ¿cómo se manejan los perfiles hasta que exista el MMC (descartado 2026-12-06: lo cubre galivelop-ade)?
- Recommendation: profile.py list|new|assign|role|show; el MMC (descartado 2026-12-06: lo cubre galivelop-ade) (G4) usará las mismas órdenes
- Answer: ok
- Answered: 2026-11-20

## Q-31
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: E5, alcance: los tres trozos de la ficha (dato y generador; plantillas con fixture stable() y helpers de layout; perfiles fast/full y avisos de doctor.py), con E7 (guía y plantilla de config) aparte
- Recommendation: sí; E9-E16 quedan como decisiones aplicadas dentro de E5 y se marcan hechas con ella
- Answer: Si
- Answered: 2026-11-21

## Q-32
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: E5, formato del JSON de tokens y breakpoints: a) subconjunto W3C Design Tokens ($value, $type); b) formato propio plano (colors, spacing, fontSizes, breakpoints)
- Recommendation: a, para que un proyecto con Style Dictionary lo reutilice
- Answer: a
- Answered: 2026-11-21

## Q-33
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: E5, lenguaje de las plantillas (playwright.config, fixture, helpers): a) TypeScript; b) JavaScript
- Recommendation: a, el defecto de Playwright
- Answer: a
- Answered: 2026-11-21

## Q-34
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: E5, cómo se prueba aquí, que no tiene front: a) proyecto de ejemplo en tests/fixtures/front-sample que el check corre con node y Playwright en Linux (sin node o en macOS, se omite con aviso); b) solo tests en Python del generador
- Recommendation: a; el generador lleva además tests en Python siempre
- Answer: ok
- Answered: 2026-11-21

## Q-35
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: E5, reglas de Stylelint generadas: ¿qué propiedades se limitan a tokens y con qué plugin?
- Recommendation: stylelint-declaration-strict-value para colores, espaciados y tamaños de letra; versiones de Stylelint, Playwright y axe fijadas en la plantilla
- Answer: ok
- Answered: 2026-11-21

## Q-36
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: ¿front.py escribe el sello de versión de Playwright de las capturas (run full --update-snapshots) en vez de a mano?
- Recommendation: sí, en otra tarea
- Answer: Si 35. Si
- Answered: 2026-11-21

## Q-37
- Refs: E5, E7
- Status: answered
- Asked: 2026-11-21
- Question: ¿La plantilla de CI de los proyectos corre front.py run full dentro de E7?
- Recommendation: sí, en E7
- Answer: Si
- Answered: 2026-11-21

## Q-38
- Refs: E5
- Status: answered
- Asked: 2026-11-21
- Question: front.py solo enlaza node_modules en front.dir: si front.dir importa la plantilla desde fuera, @playwright/test no se resuelve. ¿Lo documentamos o se enlaza también en la raíz de la copia?
- Recommendation: documentarlo en templates/front/README.md: la plantilla se copia dentro de front.dir
- Answer: lo recomendado (documentarlo en templates/front/README.md)
- Answered: 2026-11-21

## Q-39
- Refs: D177
- Status: answered
- Asked: 2026-11-23
- Question: D177 está apagado en este repo (pendingClosedIdCheck=false) por unos 60 falsos avisos de pending.md: ¿ampliar la excepción y encenderlo, limpiar pending.md, o dejarlo apagado?
- Recommendation: ampliar la excepción de D177 a ids dentro de «Revisión …» o de un paréntesis «(B42, …)» y encender la clave; la alternativa, dejarla apagada aquí, hace que el aviso no proteja al propio flujo
- Answer: ok, Q-7. ok, Q-8. ok
- Answered: 2026-11-23

## Q-40
- Refs: D180
- Status: answered
- Asked: 2026-11-26
- Question: D180: con wholeReadDenyPaths configurado, ¿whole-read.py rechaza lo que no entiende (comando que no sabe partir, limit enorme, claves / o ../) en vez de dejarlo pasar? a) rechazar (falla cerrado solo para rutas denegadas); b) dejar pasar y documentarlo como límite
- Recommendation: a) sí: con wholeReadDenyPaths configurado, un comando que no se sabe partir y nombra una ruta denegada se rechaza, un limit por encima del tamaño del archivo cuenta como lectura entera, y config.py validate rechaza claves como / o ../
- Answer: a
- Answered: 2026-11-26

## Q-41
- Refs: B43
- Status: answered
- Asked: 2026-11-26
- Question: B43: ¿qué sección de la ficha cuenta como aceptación en trace.py? a) Acceptance o la tercera de sections; b) una clave nueva en gw.json
- Recommendation: a) Acceptance si está en taskRecord.sections; si no, la tercera
- Answer: a
- Answered: 2026-12-02

## Q-42
- Refs: B43
- Status: answered
- Asked: 2026-11-26
- Question: B43: contract_errors y entry_text de task.py siguen fijando Acceptance; ¿se apunta como leve de la 0.10?
- Recommendation: apuntarlo como leve 0.10 en pending.md, fuera de B43
- Answer: ok
- Answered: 2026-12-02

## Q-43
- Refs: E28
- Status: answered
- Asked: 2026-11-27
- Question: E28: ¿se arreglan ya las inyecciones de opciones, los enlaces simbólicos, el token de release.yml, persist-credentials y el .gitignore? a) sí; b) solo los medios
- Recommendation: a) arreglar A1, B1-B4, C1, C2 y C4 en esta tarea, con tests
- Answer: a
- Answered: 2026-11-27

## Q-44
- Refs: E28
- Status: answered
- Asked: 2026-11-27
- Question: E28 C3: ¿acciones de CI fijadas por SHA (también en la plantilla) o por etiqueta? a) SHA; b) etiqueta, apuntado
- Recommendation: a) fijar por SHA con comentario de versión
- Answer: a
- Answered: 2026-11-27

## Q-45
- Refs: E28
- Status: answered
- Asked: 2026-11-27
- Question: E28 D: ¿qué modelo de confianza para el repo abierto? a) de confianza, documentado, con los arreglos baratos; b) no confiable: pedir permiso antes de D1/D2 y todo D
- Recommendation: a) el repo abierto es de confianza (como make o npm); se documenta y se arreglan los baratos: D4 entorno mínimo, D5 usar is-code.sh del flujo, D3 --ignore-scripts; D1, D2, D6 y D7 quedan documentados
- Answer: a
- Answered: 2026-11-27

## Q-46
- Refs: E28
- Status: answered
- Asked: 2026-11-27
- Question: E28 E: ¿hasta dónde se endurecen careful.py y review-before-main.sh? a) los baratos y preguntar ante sustituciones; b) todo E3; c) solo documentar
- Recommendation: a) arreglar E1, E2 y E4 (gh pr edit --base, gh alias, graphql, gh api/curl a pulls) y que una sustitución $(…) o comilla invertida junto a git/gh/rm pida confirmación; documentar el resto como límite
- Answer: a
- Answered: 2026-11-27

## Q-47
- Refs: E28
- Status: answered
- Asked: 2026-11-27
- Question: E28 F: ¿los leves a pending.md? a) sí, menos F5 y F6; b) arreglarlos ya
- Recommendation: a) F1-F4 y E5 a pending.md como leves de la 0.10; F5 y F6, no
- Answer: a
- Answered: 2026-11-27

## Q-48
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 A1 (docs/records/anonymization-review-E29.md): N5 se apuntó como privado y sigue con su nombre en 25 archivos de main. a) alias private-project-N; b) ya es público, se acepta
- Recommendation: a) alias private-project-N en esta rama
- Answer: a
- Answered: 2026-11-27

## Q-49
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 A2: N6 (47 sitios, recogida del 2026-10-25) ¿es privado? a) privado, alias; b) público, se acepta
- Recommendation: a) si es privado, alias como A1; dime cuál
- Answer: a
- Answered: 2026-11-27

## Q-50
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 A3, B1, B2: N1-N5 en el historial de main y en 6 ramas viejas, 140 commits con enlaces de sesión y 3 con tu nombre completo. a) no reescribir main y borrar las ramas viejas; b) reescribir todo el historial con git filter-repo y forzar main (rompe clones y etiquetas); c) nada
- Recommendation: a) no reescribir main (rompe clones, etiquetas, releases e instalaciones, y GitHub guarda copias igual); borrar las 6 ramas viejas que aún los llevan en su árbol, tras confirmar que ninguna tiene trabajo vivo
- Answer: a
- Answered: 2026-11-27

## Q-51
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 C1: en la nube no hay gw.local.json y los nombres nunca se miran. a) variable GW_PRIVATE_NAMES en el entorno de la nube + fallo cerrado al subir a main y al recoger sin lista; b) solo fallo cerrado; c) lista con hash pública
- Recommendation: a) GW_PRIVATE_NAMES como segunda fuente y fallo cerrado en la rama protegida y en harvest
- Answer: a
- Answered: 2026-11-27

## Q-52
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 C2, C3: a) detectar enlaces de sesión, rutas personales e IP privadas (privateCheck.patterns) y revisar etiquetas en pre-push; b) solo enlaces de sesión; c) nada
- Recommendation: a) los tres patrones por defecto y revisar etiquetas y nombres de ref
- Answer: a
- Answered: 2026-11-27

## Q-53
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 C4: la marca gw-allow-private salta todo en la línea. a) acotarla a contenido y contarla; b) quitarla; c) dejarla
- Recommendation: a) sin efecto en rutas ni mensajes y recuento en --all
- Answer: a
- Answered: 2026-11-27

## Q-54
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 C5: git@ y noreply@ se admiten con cualquier dominio. a) acotar git@; b) dejarlo
- Recommendation: a) git@ solo con forma git@host:ruta; noreply@ se queda
- Answer: a
- Answered: 2026-11-27

## Q-55
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 B3: tu correo está en allowEmails (público). a) se queda; b) pasarlo a gw.local.json y usar el noreply de GitHub en adelante
- Recommendation: a) se queda: ya es público en el autor de todos los commits
- Answer: a
- Answered: 2026-11-27

## Q-56
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 A4: pistas débiles en las recogidas con alias (nombres de retro, stack). a) aceptar y anonimizar los nombres de retro en adelante; b) limpiar también las ya publicadas; c) nada
- Recommendation: a) aceptar y que harvest.py renombre los archivos de retro a retro-<fecha>-<n>
- Answer: a
- Answered: 2026-11-27

## Q-57
- Refs: E29
- Status: answered
- Asked: 2026-11-27
- Question: E29 C6: caracteres invisibles, binarios, test de merge con conflicto y aviso de privateCheck false. a) a pending.md; b) arreglarlos ya
- Recommendation: a) a pending.md como leves de la 0.10
- Answer: a
- Answered: 2026-11-27

## Q-58
- Refs: E29
- Status: answered
- Asked: 2026-11-28
- Question: E29 A5: docs/records/pending.md (línea «proyectos nuevos para la próxima recogida») nombra uno de N5/N6 sin alias, como repo público. a) cambiarlo por su alias private-project-N; b) ya es público: aceptarlo y quitarlo de la lista local
- Recommendation: a) alias: N5 se apuntó como privado y la lista de repos públicos salió de una búsqueda, no de ti
- Answer: a
- Answered: 2026-11-28

## Q-59
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30: ¿qué alcance se hace? a) la ola 1 (las que pasan a clave con un uso real: listas, timeouts, nombres) y los leves, a pendingFile; b) todas las que pasan a clave (≈43); c) solo las de gravedad alta (A1, A2, D1, D4, D14, C2)
- Recommendation: a) Ola 1 (≈25 claves, tabla de docs/records/configurable-review-E30.md) y la ola 2 a pendingFile
- Answer: a
- Answered: 2026-11-28

## Q-60
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30: los tiempos límite de git (10 s y 30 s fijos en task.py, questions-guard, context_guard, config-guard, scope-guard, doctor). a) una clave por script, cada una con su defecto actual; b) una sola clave común (gitTimeout) que unifica los defectos
- Recommendation: a) una clave por script con el defecto actual: no cambia ningún comportamiento
- Answer: a
- Answered: 2026-11-28

## Q-61
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30 D14: los detectores de secretos del pre-commit pasan a privateCheck.keyFormats y secretNames. a) solo AÑADEN a los fijos actuales; b) sustituyen a los fijos (el proyecto puede quitarlos)
- Recommendation: a) solo añaden; un detector quitado debilitaría el gancho de secretos
- Answer: a
- Answered: 2026-11-28

## Q-62
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30 C4/C5: las listas de rutas protegidas de config-guard.py y review-before-main.sh (tres copias). a) se quedan fijas por seguridad y se unifican en una constante; b) se hacen configurables
- Recommendation: a) fijas, y unificar las tres copias en una constante compartida (pendingFile)
- Answer: a
- Answered: 2026-11-28

## Q-63
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30 C2: review-before-main.sh no pone tiempo límite a sus llamadas a git. a) añadirlo con la clave reviewGitTimeout (120 s; es un arreglo, no solo una clave); b) solo documentarlo en pendingFile
- Recommendation: a) sí, defecto 120 s; un fetch colgado bloquea hoy el gancho
- Answer: a
- Answered: 2026-11-28

## Q-64
- Refs: E30
- Status: answered
- Asked: 2026-11-28
- Question: E30 D11/D27/D28: el pre-push, session-start, merge-branch y red-without-fix muestran 5-30 líneas del log fallido. a) todos leen checkTailLines (40; muestran más líneas que ahora); b) cada uno conserva su número con clave propia
- Recommendation: a) checkTailLines, con un defecto de 40 líneas en todos
- Answer: a
- Answered: 2026-11-28

## Q-65
- Refs: E8
- Status: answered
- Asked: 2026-11-28
- Question: wayfinder usa docs/mapas/ (nombre en español): ¿se renombra a docs/maps/ o va a EXCEPTIONS de names-check.py?
- Recommendation: Renombrar a docs/maps/: ningún script ni el esquema usan docs/mapas y names-check.py exige nombres en inglés
- Answer: a
- Answered: 2026-11-28

## Q-66
- Refs: E8, E31
- Status: answered
- Asked: 2026-11-28
- Question: AGENTS.md repite casi literal relevos, CI, commits y fases de templates/es/AGENTS.md: ¿se deja o se reduce a punteros?
- Recommendation: Dejarlo: se carga entero con @AGENTS.md, es el repo fuente y reducirlo a punteros obliga a abrir dos archivos; solo se arregla la clave vendored y el reenvuelto
- Answer: a
- Answered: 2026-11-28

## Q-67
- Refs: E8, E31
- Status: answered
- Asked: 2026-11-28
- Question: config.md pesa unos 150 KB (10 filas de más de 2000 caracteres): ¿se parte por áreas en la 0.10 o pasa a pending.md?
- Recommendation: A pending.md: partir config.md rompe enlaces y claves citadas, y la 0.10 solo lleva correcciones; ahora solo se acortan las filas de más de 2000 caracteres que sean duplicados (M7)
- Answer: a
- Answered: 2026-11-28

## Q-68
- Refs: E31
- Status: answered
- Asked: 2026-11-29
- Question: 0.10 «Estable»: el roadmap tiene 5 filas sin hacer (G2, E34, E36, E37, E32) y pending.md 82 entradas marcadas 0.10. ¿a) se hacen antes de publicar; b) se publica con lo hecho y el resto pasa a la 0.11; c) se publica con lo hecho y los leves de pending.md se hacen en 0.10.x?
- Recommendation: b) cerrar la 0.10 con lo hecho (E8, E28-E31 y los barridos) y pasar G2, E34, E36, E37, E32 y los 82 leves abiertos de pending.md a la 0.11 salvo los que sean arreglos
- Answer: b
- Answered: 2026-11-29

## Q-69
- Refs: E29
- Status: answered
- Asked: 2026-12-02
- Question: docs/proposals/state.json:2-3 publica la cuenta de GitHub de la autora junto a private-project-1, y private-check.py --all falla con la lista de gw.local.json; ¿cómo se arregla?
- Recommendation: cambiar esas claves por el alias sin la cuenta y que harvest.py las guarde ya anonimizadas (tarea nueva)
- Answer: a
- Answered: 2026-12-02

## Q-70
- Refs: E29
- Status: answered
- Asked: 2026-12-02
- Question: El nombre real de private-project-1 sigue en 25 mensajes de commit y en archivos de ramas subidas (claude/galivelop-workflow-inicio, que es la rama por defecto, version/1.0.0, ccr-05edcf12-0gntze, ccr-6dfbc880-ddr41g, ccr-76251061-b1yiwq); ¿qué se hace?
- Recommendation: como mínimo, borrar las ramas viejas que ya no sirven y poner main como rama por defecto; reescribir el historial solo si lo decides tú
- Answer: a
- Answered: 2026-12-02

## Q-71
- Refs: E126
- Status: answered
- Asked: 2026-12-03
- Question: ¿Cableamos en E126 el guarda de alcance en el commit-msg? Sin eso, el aviso contra archivos de tareas aprobadas sigue saliendo en cada commit.
- Recommendation: sí: el commit-msg pasa el mensaje y el aviso sale del pre-commit (en este repo y en la plantilla)
- Answer: sí
- Answered: 2026-12-03

## Q-72
- Refs: E126
- Status: answered
- Asked: 2026-12-03
- Question: El leve C13 n.º 12 (trabajo repetido entre scope-guard y questions-guard) pide unir los dos ganchos en los settings. ¿Se hace ahora o se deja pendiente?
- Recommendation: dejarlo fuera de la 0.10.2, anotado en pending
- Answer: pendiente
- Answered: 2026-12-03

## Q-73
- Refs: E178
- Status: answered
- Asked: 2026-12-11
- Question: ¿Adónde van los ~30 evolutivos pendientes (E87-E164) de la sección 0.11 del roadmap al cerrar la 0.11.0? a) dejarlos con una línea «pasan al roadmap 1.0.0»; b) sección nueva 0.12; c) moverlos a la sección 1.0.0
- Recommendation: a) dejarlos en la sección 0.11 con una línea: no entraron en la 0.11.0 y pasan al roadmap 1.0.0, que se rehace tras ella (E165)
- Answer: a
- Answered: 2026-12-11

## Q-74
- Refs: E178
- Status: answered
- Asked: 2026-12-12
- Question: El CI de macOS del PR #6 salió rojo por una carrera en el borrado de repos temporales de los tests (maintenance.lock del mantenimiento en segundo plano de git). ¿a) arreglarla antes de main, o b) relanzar solo el job de macOS sin cambios?
- Recommendation: a: arreglar la carrera (E179) en la rama, llevarla a v/0.11.0 por PR y esperar el CI nuevo del PR #6
- Answer: a
- Answered: 2026-12-12

## Q-75
- Refs: E179
- Status: answered
- Asked: 2026-12-13
- Question: El CI de macOS del PR #6 sobre 6fc86b4e falló por otra cosa: la carrera de maintenance.lock ya no aparece, pero test_check_summary.test_no_fifo_is_left_in_tmpdir_after_an_interrupt agotó su espera (270 s) en la tanda de Python 3.11; Linux en verde y en los CI anteriores esa prueba pasó. a) relanzar solo macOS (unas 2,5 h) y apuntar la prueba como inestable para 0.11.1; b) investigarla y arreglarla antes de relanzar.
- Recommendation: a: relanzar solo el job de macOS y apuntar la prueba inestable como tarea nueva para 0.11.1
- Answer: a
- Answered: 2026-12-13

## Q-76
- Refs: E179
- Status: answered
- Asked: 2026-12-14
- Question: ¿La release v0.11.0 de GitHub se crea a mano (a) o subiendo la etiqueta v0.11.0 para que la cree release.yml (b)?
- Recommendation: b: subir la etiqueta v0.11.0 sobre 25958268 desde aquí; si el proxy da 403, queda pendiente para una sesión local o a mano
- Answer: c: la sube el usuario con los agentes desde una sesión local (etiqueta v0.11.0 sobre 25958268)
- Answered: 2026-12-14

## Q-77
- Refs: E166
- Status: answered
- Asked: 2026-12-15
- Question: Las 24 peticiones del Buzón de gvsd están aceptadas: ¿en qué versión entra lo nuevo? a) 0.11.1 para los arreglos y abrir una 0.12.0 para lo evolutivo (cambia E165 y Q-73); b) 0.11.1 para los arreglos y lo evolutivo a la 1.0.0
- Recommendation: a: 0.11.1 solo con arreglos (E180, P-mmneb7 n.º 1, P-h0qgvs, P-e1ae2w prefijo, P-tep7yf, P-7t0fym, P-hwwzdk, P-gr64sv, P-p25ncy, P-mv3kem, P-mhknpf, leves de merge-main.py de P-tj55jk) y una 0.12.0 nueva con los evolutivos, marca y catálogo; la 1.0.0 queda como versión base
- Answer: a
- Answered: 2026-12-15

## Q-78
- Refs: E127
- Status: open
- Asked: 2026-12-15
- Question: P-tep7yf (world-maker-fantasy) solo se da por entregada con el ledger de métricas fuera del árbol (E127/E79), que hoy está en la 1.0.0: ¿a) sube a la 0.12.0, o b) se queda en la 1.0.0 y se les dice en el Hilo?
- Recommendation: a: subir E127 (que cubre E79) a la 0.12.0 y dejar E80 y E89 en la 1.0.0
