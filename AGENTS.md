# AGENTS.md — scmax

Reglas para agentes/sesiones futuras en este repo. Las reglas globales de
Pi (`~/.pi/agent/AGENTS.md`) siguen vigentes; esto es específico del proyecto.

## Al abrir una sesión

1. Leer `HANDOFF.md` primero. Después `IDEAS.md` solo si hace falta diseño.
2. `git status --short` y `git log --oneline -3` para ubicarse.
3. Las sesiones son cortas (180k): no re-leer `external/scmax.cpp` entero
   (4298 líneas) — está generado; la fuente de verdad es
   `tools/gen_scmax.py` + `../sc`.
4. Si el contexto fue compactado (`/pi-vcc`) y falta historial, usar
   `vcc_recall` antes de afirmar que algo se perdió: el historial crudo
   sigue en el archivo de sesión.

## Codemode (obligatorio)

- Toda búsqueda o lectura no trivial (`ls`, `test -e` o un archivo chico
  conocido son lo único que va directo) va vía `codemode`: el comando adentro,
  el filtro adentro, y `text()` **solo** lo necesario. Prohibido el patrón
  "corro el comando crudo y después filtro lo que sale": los outputs grandes
  se filtran en el sandbox, no en el contexto.
- Antes del primer uso en una sesión: leer
  `docs/codemode.md` de pi (ruta en el `AGENTS.md` global).
- Llamadas independientes → batchear (`Promise.allSettled`) en un solo bloque;
  dependientes → encadenarlas dentro del mismo script.
- Lo que necesite analizarse a fondo: bloque relevante completo, no resumen.
  Salida grande que hará falta después → archivo, no contexto.
- Escape hatch: si una llamada a codemode se bloquea, da error o el resultado
  es incompleto, rehacer **esa** llamada puntual con las tools normales
  (`bash`, `read`). No reintentar codemode a ciegas.
- No llamar `models.classify()` ni `models.generateImages()` sin autorización
  explícita del usuario (excepción: modelos `nvidia`/`nvidia-nim` y
  `openrouter` `*:free`).

## Reglas del proyecto

- **`../sc` es intocable.** Referencia y lo que funciona. Si algo hay que
  cambiar ahí, proponerlo, no aplicarlo. El build solo lee de `../sc`
  (vendor SC, payload) en build-time.
- **`external/scmax.cpp` es generado.** Nunca editarlo a mano: editar
  `tools/gen_scmax.py` y correr `python3 tools/gen_scmax.py`. Si una
  divergencia es deliberada, dejarla explícita en el script.
- **Instalar solo en `~/Documents/Max 9/Library`** (o `SCMAX_OUTDIR`).
  Nunca en el paquete `sc3-tilde` de `../sc`: duplicados de objeto.
- **Scope del spike**: eval + audio. Title bar/mode-line, inventario de
  mensajes y tests migrados son fases posteriores — no mezclar sin decidir.
- Commits en inglés, estilo del repo: `docs: …`, `spike: …`, `build: …`.

## Al cerrar una sesión

1. Actualizar `HANDOFF.md`: estado, qué se hizo, próximo paso concreto.
2. `git status --short` limpio (commitear o descartar; nada en limbo).
3. Si cambió el snapshot de `../sc`, registrar el commit nuevo en
   `docs/PROVENANCE.md`.
