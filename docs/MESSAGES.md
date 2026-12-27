# Inventario de mensajes de `scmax~`

Auditoría 26-dic-2026. Fuente: `external/scmax.cpp` (generado) y
`tools/gen_scmax.py`. No se eliminó nada todavía: las bajas se deciden
con aprobación explícita. Los handlers de jbox (key, mouse*, paint,
jload/jsave, dropfile, focus*) no son mensajes de usuario y no figuran.

## Mensajes (inlet)

### Motor / audio — conservar

| Mensaje | Handler | Rol |
|---|---|---|
| `bang` | `scmax_bang` | Arranque idiomático: boot si no hay motor, si no reporta estado |
| `open` / `close` | `scmax_open` / `scmax_close` | Ciclo de vida del motor (idempotente / retry tras fallo) |
| `eval` | `scmax_eval` | Evalúa código SC (también desde el editor) |
| `send` | `scmax_send` | Evalúa un mensaje SC (`send s.boot`) |
| `set` | `scmax_set` | `set <target> <key> <value>…` (control de nodos) |
| `evalfile` | `scmax_evalfile` | Evalúa un archivo `.scd` |
| `panic` / `stop` | `scmax_panic` | CmdPeriod.run |
| `hardstop` | `scmax_hardstop` | CmdPeriod.hardRun |
| `freeall` | `scmax_freeall` | s.freeAll |
| `port` | `scmax_port_msg` | Puerto OSC del servidor |
| `info` | `scmax_info` | Reporta estado del motor |
| `console` | `scmax_console` | Espejo de salida a la consola de Max |
| `debug` | `scmax_debug` | Dump de eval a `/tmp/scmax_eval_last.scd` (ayuda de desarrollo) |
| `webhelp` / `webhelp <Clase>` / `webhelp <método>` | `scmax_help_msg` | Abre la ayuda online de SC en el navegador: clases en `doc.sccode.org/Classes/<Clase>.html`; métodos (cualquier identificador minúsculo, sin importar el receptor) en el índice global `Overviews/Methods.html#<método>`, como el `Cmd+D` del IDE. Sin argumento usa la palabra bajo el caret. Atajo: `⌘⇧D` (`⌘D` es duplicar objeto en Max). El método NO se llama `help`: el menú "Open scmax~ help" de Max envía ese método y una clase que lo define se lo roba (abriría la web en vez del `.maxhelp`) |

### Editor — conservar

| Mensaje | Handler | Rol |
|---|---|---|
| `theme <key>` / `themes` | `scmax_theme_msg` / `scmax_themes_msg` | Preset de colores + listado (espejo de `@theme`): los 7 built-in de `../sc` + los temas del IDE (`sc_ide_conf.yaml` vía `tools/gen_ide_themes.py` → `external/ide_themes.h`, regenerado por `gen_scmax.py`) |
| `font <key>` / `fonts` | `scmax_font_msg` / `scmax_fonts_msg` | Familia instalada + listado (espejo de `@font`): todas las familias del sistema (`NSFontManager` en `external/sc_fonts.mm`); la key es el nombre con espacios → `-` |
| `snippets <path>` | `scmax_snippets_msg` | Carga el archivo de snippets (`@snippets`); wrapper de mensaje por la misma razón que `theme` (el atributo solo no garantiza el mensaje) |
| `scrollspeed <v>` | `scmax_scrollspeed_msg` | Wrapper de `@scrollspeed` |

### Ya internalizado

| Mensaje | Estado |
|---|---|
| `index` | Eliminado como mensaje: la generación vive en `scmax_index_refresh` (auto al faltar el archivo con motor abierto; `@callaid`/`@indexfile` siguen) |

## Atributos (`@…`)

- **Motor**: `@ins` (arg posicional), `@nchan`, `@bus`, `@autostart`,
  `@titlebar` — conservar.
- **Editor**: `@font`, `@fontsize`, `@theme`, `@snippets`, `@file`,
  `@autowrite`, `@autoload`, `@readonly`, `@wrap`, `@tabwidth`,
  `@linenumbers`, `@matchbrackets`, `@scrollspeed`, `@callaid`,
  `@indexfile` — conservar.
- **Colores low-level**: `@bgcolor`, `@textcolor`, `@selcolor`,
  `@curlinecolor`, `@commentcolor`, `@stringcolor`, `@numbercolor`,
  `@keywordcolor`, `@classcolor`, `@builtincolor`, `@primitivecolor`,
  `@operatorcolor`, `@envvarcolor`, `@symbolcolor`, `@bracketcolor`,
  `@matchcolor`, `@caretcolor`, `@blinkcolor`, `@blinkduration`,
  `@blinkmode` (`flash` default / `fade`: `@blinkrepeats` destellos
  binarios de `duration/repeats` ms separados por `duration`; default
  `blinkduration` 150, `blinkrepeats` 3),
  `@barcolor`, `@barhighlight` — overrides puntuales sobre el theme.
  **Diferir**: revisar si quedan expuestos tras la mode-line (#2) o se
  ocultan como internos del preset.

## Candidatos a revisar (sin acción)

- `debug`: solo útil en desarrollo; ¿marcar como interno o mantener?
- `console`: ¿vale la pena mantener el espejo si la mode-line (#2) da
  estado? Hoy no duplica nada: seguir conservando hasta decidir.
- Colores low-level: ver arriba.

## Próximos pasos

1. Confirmar bajas (si las hay) y aplicarlas en `tools/gen_scmax.py`.
2. Mode-line (#2) con los 6 contadores del server.
3. Help file + migración de tests headless (#3). [HECHO 26-dic-2026:
   `tools/make_help.py` + gate `make -C external test` completo]
