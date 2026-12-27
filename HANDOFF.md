# HANDOFF — scmax / `scmax~`

> **Sesiones de 180k: leer este archivo primero.** Estado al cierre de la
> sesión del 25-dic-2026. Al final de cada sesión, actualizar esta sección
> (qué se hizo, qué quedó pendiente, próximo paso concreto).

## Estado (25-dic-2026)

- **Objeto**: `scmax~` (bundle `scmax~.mxo`). Spike de merge de `sc3~` +
  `sc_code` de `../sc` (gus74vv/sc3-tilde) en un solo box editor+engine.
- **Decisiones tomadas**: en `IDEAS.md` (sección "Decisiones tomadas"):
  desarrollo aislado en este repo, primer spike = eval + audio, resize libre
  mín. 320×120 / default 550×320, `World` compartido, mensajes de `sc3~`
  conservados.
- **Bundle instalado** ✅ (26-dic-2026): `~/Documents/Max 9/Library/scmax~.mxo`
  (12 MB, arm64, minos 11.0). Gate verde:
  `check_bundle.sh ... arm64 11.0 --self-contained` → OK payload
  (library, 26 ugens, sounds, HID + libsndfile).
  La copia de `phase1/compat/SCMaxCompat` y `licenses/` en este repo
  (verbatim desde `../sc` @ `ee05295`) resolvió el bloqueante del bundle.
- **Probado en Max** ✅ (26-dic-2026): creación, eval y audio OK. Dos
  instancias separadas por buses verificadas: `[scmax~]` → bus 0 y
  `[scmax~ 2 2]` → bus 2 (post `scmax~: nchan=2 bus=2` al crear).
- **Fixes de creación** (todos en `tools/gen_scmax.py`):
  `jbox_redraw` gateado con `created` (flip tras `jbox_ready`), y
  `class_dspinitjbox` en vez de `class_dspinit`.
- **Args posicionales**: con `NEWDICTIONARY` Max pasa `argc==1` (solo el
  diccionario); los args viven en la clave `boxtext` del diccionario
  (`"scmax~ 2 2"`), igual que `@ins`. Parsear `argv` no alcanza.
- **Cleanup post-merge** (26-dic-2026, commit `903e32f`): `keyfilter`
  (muerto) eliminado; entradas de eval unificadas en
  `scmax_eval_guard`/`scmax_dispatch_eval` (editor + `eval`/`send`/`set`/
  `evalfile`, sin cambiar semántica: `set` sin fade-in, `send` sin setup);
  mensaje `index` internalizado en `scmax_index_refresh`. Bundle instalado
  y gates verdes; índice automático verificado en Max (se genera solo
  cuando falta, con el motor abierto).
- **Test del cleanup** ✅ (26-dic-2026): `tests/make_cleanup_patch.py`
  genera `tests/cleanup.maxpat` + `tests/cleanup_evalfile.scd` (dos
  instancias bus 0/2, `loadbang` abre ambas; botones `evalfile`, `eval`,
  `send`, `set`, `index`, `info`, `panic`). Verificado en Max: todo OK;
  `index` responde `doesn't understand "index"` — esperado, el mensaje
  se internalizó en `scmax_index_refresh` (genera solo si falta el
  archivo y el engine está ready).
- **Arranque sin cableado** (26-dic-2026): `@autostart` (default **0**,
  `CLASS_ATTR_DEFAULT_SAVE`): si vale 1, un clock diferido (200 ms, tras
  `jbox_ready`) llama `scmax_open`. Dot de estado en el margen izquierdo
  de la title bar: cuadrado 10 px, rojo hasta que el engine está ready y
  verde en ready (repaint en cada transición de boot en `scmax_flush`);
  clickeable — toggle open/close. La mode-line tipo emacs
  (`../scel-mode-line.md`) queda para una fase posterior.
- **Fix nchan/bus en reopen** (26-dic-2026): al guardar y reabrir, ambas
  instancias reportaban `bus=0`. Causa: el patch no persistía los args
  posicionales (no hay `text`/`boxtext` en el box guardado; solo
  atributos, y `nchan`/`bus` no estaban registrados con save). Fix en
  `tools/gen_scmax.py`: `nchan`/`bus` como `CLASS_ATTR_LONG` +
  `CLASS_ATTR_SAVE` con setters de creación (`scmax_nchan_set`/
  `scmax_bus_set`, rechazan cambios tardíos como `@ins`), y lectura del
  diccionario guardado en `scmax_new` **antes** de crear los outlets.
  Bonus: `@ins` también quedó `CLASS_ATTR_SAVE` (misma raíz). Bundle
  reinstalado, gates verdes. **Verificado en Max** (26-dic-2026): guardar
  y reabrir conserva `nchan`/`bus` en ambas instancias.

## Tab con selección reindenta (26-dic-2026)

Portado de `../sc` rama `feature/tab-reindent-selection` (`4afb00d` +
`aa9971b`), nunca mergeada al snapshot `ee05295`: core verbatim en
`external/sc_buffer.*` + `external/sc_indent.*` y handler `K_TAB` vía
`tools/gen_scmax.py`. Verificado en Max: Tab reindenta el rango,
⇧Tab outdenta, selección preservada. (En `../sc` queda pendiente
mergear esa rama a main — fuera de este repo.)

## `help` → `webhelp` (26-dic-2026)

El menú contextual "Open scmax~ help" no abría el `.maxhelp` sino la
web: el ítem funciona enviando el método `help` al objeto, y la clase
definía uno propio (la ayuda online de SC). Renombrado a `webhelp`
(`⌘⇧D` intacto). Pendiente: confirmar en Max que el menú abre el help.

## Help fusionado (26-dic-2026)

`tools/make_help.py` fusiona `sc3~.maxhelp` + `sc_code.maxhelp` de
`../sc @ e67ee56` en `external/help/scmax~.maxhelp` (9 tabs: basic,
buses, control, input, stopping, themes, call aid, snippets, files).
Colapsa cada par editor+engine en un solo `scmax~`, outlets a 3
(audio multichannelsignal / error / post), `index` internalizado y
`examples/scmax-snippets.txt` copiado de `../sc`. `build.sh` instala
el help en `Packages/scmax/help/`. **Verificado en Max** (26-dic-2026):
click derecho → "Open scmax~ help" abre el help (tras el fix
`help` → `webhelp`). Pendiente: pulida del help — a simple ojo hay
cosas que no están del todo bien; revisar con detenimiento y corregir
vía `tools/make_help.py`.

## Tests headless migrados (26-dic-2026)

`external/tests/engine_test.cpp` + `multi_test.cpp` portados verbatim
de `../sc @ e67ee56` (incluyen el caso 7g del `Synth` desnudo y el
reset de `~sc3out`); targets `engine_test`/`multi_test`/`test` en
`external/Makefile` contra el `Sc3Engine` local. Gate verde:
`make -C external test` (engine a 48 kHz y 44.1 kHz + multi). Completado
el 26-dic-2026: `threadbus_logic_test` (con `phase1/TestClient.h` copiado
verbatim y fixture `build/cl/SCClassLibrary` desde vendor + SCMaxCompat),
`selfcontained_test` (target `payload` con `scripts/stage_bundle.sh`) y
los 16 tests de editor (`editor_test`, compilados contra todo `CORE_SRC`).
Gate completo verde. Fuera del gate: `index-real` (dump con sclang) y los
tests de `../sc` que no aplican (reopen/input/fail/loop/evalcheck,
coexist, gate de refs).

## Bare `Synth` toma el bus de la instancia (26-dic-2026, `e67ee56` integrado)

Portado de `../sc` @ `e67ee56` (rama `feature/tab-reindent-selection`):
`+ Synth` en `8_SC3Routing.sc` inyecta `\i_out`/`\out` desde
`SC3ThreadBus.defaultBus` cuando los args no traen bus (cubre `*new`,
`*newPaused`, `*replace`, `*grain` y los `*Msg`; un `\out` explícito
gana). Copia verbatim de `8_SC3Routing.sc` + `10_Sc3ThreadBus.sc` (solo
comentario) a `phase1/compat/SCMaxCompat/`. `tools/gen_scmax.py`: patch de
Tab hecho idempotente (el HEAD de `../sc` ya trae el handler) y el corte
del engine anclado en `sc3_new` (el slice fijo `129:1409` truncaba
`scmax_scan_attr` tras las 2 líneas de help nuevas). Binario suelto OK,
bundle instalado (`Packages/scmax`) y gate verde. **Verificado en Max
(26-dic-2026)**: `Synth` sin `\out` dentro de un `Routine` en una
instancia con bus 2 suena en 2, no en 0.

## Decisión implementada y verificada (26-dic-2026)

**Outlet único `multichannelsignal` en `scmax~`** (rama
`feat/multichannelsignal-outlet`, mergeada a `master`): un solo
`outlet_new(x, "multichannelsignal")` + método `scmax_multichanneloutputs`
que devuelve `x->nchan` (Max expande el cordón: `perform64` recibe
`numouts=nchan` y `outs[ch]` — **no se tocó**). `scmax_assist` actualizado
(audio=0, error=1, post=2). Breaking change en patches guardados (4→3
outlets) — **aceptado**. Verificado en Max con `tests/cleanup.maxpat`
(una sola instancia → `mc.dac~`, sin `print`: `info` muestra
`dsp64 numouts=2` y suenan 440/550 Hz en cada canal).

## Modo flash del blink (26-dic-2026, verificado en Max)

`@blinkmode flash` + `@blinkrepeats` (default 3): parpadeo binario
estilo scnvim (destellos de `duration/repeats` ms separados por
`duration`). Default al crear: `flash` + `@blinkduration 150`
(antes fade/500); `@blinkmode fade` queda como alternativa (InCubic).
Solo parches
en `tools/gen_scmax.py`; `Blink` de `../sc` intacto.

## Temas del IDE + fuentes del sistema (26-dic-2026, verificado en Max)

- **Temas**: `tools/gen_ide_themes.py` convierte `sc_ide_conf.yaml`
  (`IDE.editor.themes`, 48 temas) a `external/ide_themes.h` (generado,
  corrido por `gen_scmax.py`); el setter de `@theme` busca ahí tras los
  7 built-in y el enum/`themes` los lista. Mapeo IDE→21 roles con
  derivaciones documentadas en el script (caret/op = text, bar =
  bg oscurecido, match/blink = searchResult con alpha). `../sc` intacto.
- **`@font`**: ya no es lista curada de 11 monospace: enumera todas las
  familias instaladas con `NSFontManager` (`external/sc_fonts.mm`,
  AppKit ya linkeado). Key = nombre con espacios → `-`; el setter
  acepta key o nombre. Default `Menlo`.

## `@font` (26-dic-2026, verificado en Max)

Lista curada de monospace, espejo de `@theme`: `@font <key>` con enum en
el Inspector, mensajes `font`/`fonts`, setter que invalida métricas y
re-pinta; `paint` usa la familia elegida vía `scmax_font_family`.
Nombre inválido: error y sin cambios. Lista actual: `menlo`, `monaco`,
`sfmono`, `courier`, `couriernew`, `jetbrainsmono`, `hack`, `consolas`,
`spacemono`, `ptmono`, `andalemono`. (`sourcecodepro` salió: espaciado
raro en Max.) Solo nombres limpios, sin variantes “for Powerline”.

- **Default size 550×320 verificado en Max** (26-dic-2026): medido de la captura, el editor
  de referencia era 545×322 lógico (zoom 200%: 1090×644 px vs. 840×280 px
  del `scmax~` nuevo). Override en `tools/gen_scmax.py`; bundle instalado
  y verificado (`550. 320.` en el binario). Solo afecta a creaciones
  nuevas; los patches guardados conservan su `rect`.

- **Panic sin duplicado verificado en Max** (26-dic-2026): `⌘/` ya no imprime la línea
  desnuda `scmax~: panic`; queda solo `scmax~: panic: CmdPeriod.run
  (nodes + clocks + hooks)` vía `scmax_note` en `scmax_panic` (el
  `object_post` redundante del handler de teclado se eliminó en
  `tools/gen_scmax.py`).

- **`@ins` verificado en Max** (26-dic-2026): entrada mono con
  `scmax~ 2 0 @ins 1` (un inlet, `SoundIn.ar(0)`, salida duplicada con
  `sig.dup(2)`). Sin cambios de código: ya estaba implementado
  (`dsp_setupjbox(x, x->ins)` + `claimInput` en `dsp64`).

- **Ayuda online de clases verificada en Max** (26-dic-2026): `⌘⇧D`
  (o mensaje `webhelp` / `webhelp <Clase>`) abre
  `https://doc.sccode.org/Classes/<Clase>.html` en el navegador del
  sistema. Solo clases (mayúscula inicial), validadas contra el índice
  cuando está cargado. `⌘D` no sirve: en Max duplica el objeto (verificado
  en `../sc` SMOKE.md). `⌘⇧D` sí llega a `scmax_key`.
- **Ayuda de métodos verificada en Max** (26-dic-2026): con el caret
  sobre cualquier identificador minúsculo (p. ej. `exprand` en
  `Array.exprand` o en `x.exprand`), `⌘⇧D` abre el índice global de
  métodos `https://doc.sccode.org/Overviews/Methods.html#exprand` — el
  equivalente online al `Cmd+D` del SC IDE (lista todas las clases que
  definen el método, sin vínculo con el receptor). Valida contra
  `index->symbol_names()` cuando el índice está cargado. `webhelp exprand`
  y `webhelp Array.exprand` (solo la parte método) también. El ancla
  `#*metodo` de la página de clase se descartó a pedido: para eso se
  usa `⌘⇧D` sobre la clase directamente.

## Server status (mergeado a `master` 27-dic-2026, desde `feat/server-status`)

La antigua mode-line del title bar (métricas de scsynth) quedó como
**server status** en la title bar: `@serverstatus` (default **0**,
`DEFAULT_SAVE_PAINT`) reemplaza la leyenda `localhost:<port> (auto)` por las
métricas vivas (`cpu · u · s · g · d · sampleRate`, segmentos que caen de la
derecha si no entran entre el gutter y `sclang`). Sin bar inferior ni altura
reservada. El estado off sigue en la title bar (`scsynth off` antes
`server off`, `booting`/`failed`) y el dot rojo/verde; el texto empieza
donde termina el gutter (`gutter_w`; sin gutter, tras el dot). El puerto
efectivo entró a `Sc3EngineStatusLight` (atómico `Impl::port`, set en
`bootSequence`, reset en `release`) para no llamar `status()` completo desde
paint. `strip_clock` → `status_clock`/`scmax_status_tick` (repaint 1 Hz si
`titlebar || serverstatus`). Historia: la primera versión dibujaba una bar
inferior debajo de la de completado (27-dic-2026); quedó estética
reprobada y se reemplazó por la leyenda de la title bar (mismo día, sin bar
inferior). Gates verdes: binario + `make -C external test` + bundle instalado
(`check_bundle.sh --self-contained` OK). **Verificación en Max pendiente**:
title bar sin métricas con `@serverstatus 0`, con `@serverstatus 1` la
leyenda pasa a métricas al bootear (y sin bar inferior), `scsynth off` en
off. **Cierre 27-dic-2026**: sesión cerrada en `master` limpio; próximo paso
concreto: esa verificación en Max.

## Title bar separada del dot (27-dic-2026)

La title bar (`scsynth off`, etc.) arranca en `gutter_w`, que con 1 línea
reservaba solo 1 dígito: quedaba pegada al dot rojo. Se probó reservar un
mínimo de 4 dígitos en el gutter y se descartó: el gutter vuelve a la
fórmula original. En su lugar, el texto de la title bar arranca a una
gap fija de 3 `char_w` tras el borde derecho del dot
(`dot_right + 3. * char_w`, `dot_right = PAD_X + 2. + 8.`), sin depender
de `gutter_w` ni del número de líneas (fallback `dot_right + 8.` si
`char_w <= 0`). Aplica igual al chequeo de ancho de `@serverstatus`
(`left0 = left`). Binario + `make -C external test` + bundle instalados
y gate `check_bundle.sh --self-contained` verdes. **Verificado en Max**
(27-dic-2026): `scsynth off` queda separado del dot y el gutter/texto no
se movieron.

## Versión 0.2.0 (27-dic-2026)

Bump de `0.1.0-spike` a `0.2.0` (ya funcional, no prototipo): único
cambio en `tools/gen_scmax.py` (`SCMAX_VERSION`); `build.sh` lo extrae
del `.cpp` generado para `Info.plist`/`package-info.json`. La línea de
boot pasa a `scmax~ v0.2.0 engine=ready ...`. Bundle reinstalado, gate
`check_bundle.sh --self-contained` verde y `0.2.0` confirmado en el
binario instalado y en `package-info.json`.

## Próximos pasos (en orden)

1. **Probar en Max** (patch nuevo, sin `sc3~`/`sc_code`): [HECHO — ver Estado]
   - `[scmax~]` → `open` (o `bang`) → escribir código, `⌘⏎` evalúa y suena
     de ese mismo box. `info` muestra estado.
   - Dos instancias: `[scmax~ 2 0]` y `[scmax~ 2 2]` (buses por instancia).
   - Resize, `panic` (`⌘.` / `⌘/`), `close`.
3. **Inventario de mensajes** (conservar / internalizar / eliminar) antes de
   tocar más superficie: `index` ya quedó interno (eval directo); quedan
   `snippets`, `theme`, etc. a revisar. [HECHO: `docs/MESSAGES.md`]
4. **Title bar / mode-line** con los 6 contadores del server. [HECHO y
   verificado en Max en branch `feat/server-strip`: strip anclado a la
   izquierda (`cpu` primero, `u/s/g/d`), dot circular de 8 px, auto-boot
   al evaluar con el motor cerrado; `Sc3EngineStatus` local extendido
   (divergencia registrada en `docs/PROVENANCE.md`). La segunda instancia
   muestra el estado global del World y se attacha lazy al evaluar:
   comportamiento aceptado, sin distinción visual por ahora.]
5. **Dirty al editar texto** [HECHO y verificado en Max, 26-dic-2026,
   `feat/server-strip`]: las ediciones en el editor marcan el patcher
   como modificado vía `jpatcher_set_dirty(((t_jbox *)x)->b_patcher, 1)`
   en los sitios de mutación (con chequeo de longitud para no ensuciar
   al mover el caret). `object_attr_touch` no sirve para esto; el texto
   vive en el diccionario de `jsave`, no en un atributo.

6. **Revisión crítica de optimización** (26-dic-2026): hallazgos P0/P1/P2
documentados en `docs/OPTIMIZATION-REVIEW.md`. Abordar por sesiones por
lote, con consentimiento explícito por lote. **Lote 1 hecho (26-dic-2026)**:
P0-1 (tope 32 paquetes / 64 KB en `drainOsc`, `Sc3Engine.cpp`) y P0-3
(pasada única ganancia+pico en `scmax_perform64` vía `tools/gen_scmax.py`)
— gate `make -C external test` verde, bundle reinstalado y gate de bundle
verde; marcados ✅ en el review. **P0 cerrado**: P0-2 (`copyToHistory`) medido 26-dic-2026 y descartado
(doble escritura 0.80 µs/bloque vs 0.40 µs única = 0.03% del presupuesto;
evidencia en el review). **Lote P1-editor 4/5/6 hecho (26-dic-2026)**: indent desde el cache de
`Highlight` (variantes `_hl` en `sc_indent`, equivalencia pinneada en
`indent_test`), gate de `sync` por `Completer::prefix_ok` en
`scmax_compl_refresh`, `WrapCache` incremental con `invalidate_from`
(auto-recupera a relayout completo sin hint). Gate `editor_test` +
`make -C external test` + bundle verdes; marcados ✅ en el review.
**P1-8 hecho (26-dic-2026)**: barrera de 1 Hz en `scmax_index_refresh`
(`index_check_ms`) + chequeo explícito en `scmax_strip_tick`, vía
`tools/gen_scmax.py`; gate `make -C external test` + binario + bundle verdes
(verificado en Max 27-dic-2026: el index se genera si no existe). Al regenerar se detectó que P1-4/5/6 estaban
editados a mano en el generado: se portaron a `gen_scmax.py` (mismo diff
final, regeneración sin regresión). **P1-11 hecho (26-dic-2026)**: backpressure en la cola de evals —
`Impl::enqueueJob` con tope `kMaxPendingEvals = 32`, descarte del job
nuevo + aviso en `err` y contador `droppedEvals()`; test headless de flood
de 400 en `engine_test`. Gates `make -C external test` + binario + bundle
verdes. **P1-9 hecho (26-dic-2026)**: `statusLight()` atómico-only para el
strip de paint y el chequeo/watchdog de `scmax_flush`; `status()` completo
solo en transiciones de boot e `info`. Gates `make -C external test` +
binario + bundle verdes. **P1-7 hecho (26-dic-2026)**: `splice_text`
con `mLineStarts` incremental (dirty solo al cruzar `\n`) y undo por
diffs de splices con coalescing por burst. Gates `make -C external test`
(358 checks) + binario + bundle verdes. **P1-10 hecho (26-dic-2026)**: `tickLocked` + espera hasta `nextTime` con cap `kTickCapMs = 20` (el tick también drena OSC entrante: esperar sin timeout rompía 3 checks de `engine_test`); `evalSilent` ahora notifica. Gates `make -C external test` + binario + bundle verdes (verificado en Max 27-dic-2026: `fork`/`wait` en orden, `SynthDef.add` sync OK, blips con `doneAction`, eval durante la secuencia, `panic`/`info` OK). **P2 hecho (26-dic-2026)**: P2-12 — `tools/gen_scmax.py` con helpers
`patch`/`patch_all` verificando el conteo en los 110 sitios, slice del
engine anclado en la forward de `sc3_pump_start` y assert final real
(exponiendo y corrigiendo 3 no-ops silenciosos: defines `SC_KEY_*`,
`line_before` de Tab idempotente y el repaint del dot en transiciones,
perdido tras P1-9); salida regenerada +2 líneas. P2-13 — `external/Makefile`
con reglas `build/%.o` (`.cpp`/`.mm`, deps `ALL_HDR`); tocar un `.cpp`
recompila 1 objeto. Gates `make -C external test` + binario + bundle
(`check_bundle.sh --self-contained`) verdes. **Revisión de optimización
completa (P0+P1+P2)**. Al cerrar cada lote, marcar el hallazgo como
implementado en el propio `docs/OPTIMIZATION-REVIEW.md`.

## Reglas duras

- **`../sc` no se toca.** Es la referencia y lo que funciona. Todo cambio va
  en este repo. El build solo *lee* de ahí (vendor SC y payload en
  build-time).
- **`external/scmax.cpp` es generado**: no editarlo a mano. Editar
  `tools/gen_scmax.py` y regenerar (`docs/SPIKE.md`).
- **No instalar en el paquete `sc3-tilde`**: `build.sh` instala en
  `~/Documents/Max 9/Library` (o `SCMAX_OUTDIR`).

## Mapa de docs

| Archivo | Para qué |
|---|---|
| `IDEAS.md` | Diseño: hechos verificados, decisiones, preguntas abiertas |
| `docs/BUILD.md` | Prerequisitos, build, install, gates, troubleshooting |
| `docs/SPIKE.md` | Cómo se hizo el merge, qué cambió, limitaciones |
| `docs/PROVENANCE.md` | De dónde salió cada fuente (snapshot de `../sc`) |
| `AGENTS.md` | Reglas para agentes/sesiones futuras en este repo |
| `docs/OPTIMIZATION-REVIEW.md` | Revisión crítica de optimización (P0/P1/P2), pendiente de implementar por lotes |

## Compactación (pi-vcc)

El usuario corre `/pi-vcc` a mano para compactar la sesión (compactador
algorítmico de `@sting8k/pi-vcc`, config en `~/.pi/agent/pi-vcc-config.json`:
`overrideDefaultCompaction` + `smartKeepTail` + `summarizeBranches`).
La compactación es segura porque el estado durable vive en este repo
(HANDOFF + IDEAS + docs), no en la conversación. Si tras compactar falta
historial, recuperarlo con `vcc_recall` (busca en el archivo de sesión
crudo) antes de decir que el contexto se perdió.

## Comandos mínimos

```sh
python3 tools/gen_scmax.py          # regenerar external/scmax.cpp
cd external && make build/scmax~    # binario suelto (compila ✅)
./external/build.sh                 # bundle + payload (pendiente, ver arriba)
git status --short                  # debe quedar limpio al cerrar sesión
```

## Gotchas ya resueltos (no re-investigar)

- Un `jbox` con audio va como `t_pxjbox` + `dsp_setupjbox` (patrón
  `pictmeter~` del SDK), no como `t_jbox` + `dsp_setup`.
- `jpatcher_syms.c` se compila en **C** (definiciones tentativas duplicadas
  son legales en C, no en C++).
- El eval del editor llama directo a `Sc3Engine::evalWithSetup` con el
  contexto `~sc3out`/`~sc3n` de la instancia; `index` y el panic de teclado
  también son directos (sin outlet).
