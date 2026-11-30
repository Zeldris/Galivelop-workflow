### ES

- **`ci-status.py --wait` (E108):** espera a un CI pendiente (cada `ciWaitInterval` s, hasta `ciWaitTimeout` s; `--wait-timeout` para una llamada) y sale con su resultado; un rojo corta la espera. Claves nuevas `ciWaitTimeout` (5400) y `ciWaitInterval` (30).

### EN

- **`ci-status.py --wait` (E108):** waits for a pending CI (every `ciWaitInterval` s, up to `ciWaitTimeout` s; `--wait-timeout` for one call) and exits with its result; a red stops the wait. New keys `ciWaitTimeout` (5400) and `ciWaitInterval` (30).
