# 2026-12-10 · gw-selector · pending · E177

<!-- Campo commit (el tercero del título): `pending` hasta que el trabajo está en un commit; luego, su sha. -->

## Why

El job de macOS del PR #2 falló dos veces en los mismos 6 tests de interrupción, y solo en el tramo E22, que en un PR corre los tests de los archivos cambiados (en `main` el diff está vacío y no corren). `( trap - INT QUIT; exec … ) &` no restaura SIGINT en el bash 3.2 de macOS; un script que fija SIG_DFL con sigaction y hace `exec` no depende de esa semántica.

## Alternatives

Aceptar el fallo como «comprobado solo en local»: descartado, el CI arrancó y falló. Quitar los tests de interrupción del tramo E22: pierde cobertura. Reproducir en macOS: no hay en la nube; la causa sigue siendo una hipótesis hasta ver el job en verde.

## Changed because

—
