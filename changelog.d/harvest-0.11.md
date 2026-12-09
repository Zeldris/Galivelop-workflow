### ES

- `apply.py --update` se niega en la rama `protectedBranch` salvo con `--allow-protected` (E169).
- `apply.py`: un `.gw-new` que solo cambia la marca de versión lo dice, `--summary` vale también con `--update`, y el bloque de `.gitignore` salta las líneas que el archivo ya tiene (E169).

### EN

- `apply.py --update` refuses to run on the `protectedBranch` unless given `--allow-protected` (E169).
- `apply.py`: a `.gw-new` that only changes the version marker says so, `--summary` also works with `--update`, and the `.gitignore` block skips the lines the file already has (E169).
