### ES

- **CI de la última subida (E117):** tras una subida correcta, `push.sh` imprime el estado del CI del commit que tenía `origin` antes, para que un rojo no pase varias subidas sin verse; solo informa, y `pushShowCi: false` lo apaga.

### EN

- **CI of the last push (E117):** after a successful push, `push.sh` prints the CI state of the commit `origin` had before it, so a red does not go unseen for several pushes; it only informs, and `pushShowCi: false` turns it off.
