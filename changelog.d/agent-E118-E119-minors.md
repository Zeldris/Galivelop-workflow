### ES

- **Plantilla de `AGENTS.md` más corta (E118):** la renderizada queda en 145 líneas (antes 154; aviso `instructionLines` a 150) al fundir puntos de estado y subagentes y acortar frases.
- **Barrido de menores (E119):** `gw-update` no renombra un nombre heredado que es también una herramienta propia del proyecto fuera de `.claude/gw/`; `gw-opt-tokens` manda a `AGENTS.md` o a un script una nota de costes que debe cambiar cómo lee la sesión, y propone desconectar en el cliente un conector, porque denegarlo no lo quita del arranque.

### EN

- **Shorter `AGENTS.md` template (E118):** the rendered file is 145 lines (was 154; `instructionLines` warns at 150) by merging the state and subagent bullets and tightening sentences.
- **Minor sweep (E119):** `gw-update` does not rename a legacy name that is also a tool of the project's own outside `.claude/gw/`; `gw-opt-tokens` sends a cost note that must change how the session reads to `AGENTS.md` or a script, and proposes disconnecting a connector in the client, since denying it does not remove it from startup.
