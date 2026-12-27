# Revisión crítica — `external/` como unidad independiente

**No cambié nada.** Solo lectura vía `codemode`. El `git status` estaba limpio. A continuación, hallazgos ordenados por impacto. La premisa “así viene de `sc3~`” no la uso como justificación: si algo cuesta, cuesta igual aquí.

## Veredicto general

La arquitectura de fondo es sólida: `World` compartido, `try_lock` en audio, `hist` con doble escritura, `Highlight` incremental, paint solo de filas visibles, `evalWithSetup` atómico. Los problemas están en **tres cuellos de botella medibles**: (1) trabajo `O(documento)` por tecla en el editor, (2) un `recvfrom` sin presupuesto en el hilo de audio, y (3) `tools/gen_scmax.py` como ~100 `.replace()` sin verificar.

---

## P0 — Hilo de audio (`Sc3Engine.cpp`, `scmax_perform64`)

### 1. `drainOsc()` sin presupuesto por bloque ✅ Implementado (26-dic-2026)
Tope de 32 paquetes / 64 KB por bloque (`kDrainOscMaxPackets`/`kDrainOscMaxBytes`); lo que queda drena en el siguiente `advanceLocked` → `serviceOsc`. Gate `make -C external test` verde y bundle reinstalado.

`Sc3Engine.cpp:686-705`: `for(;;) recvfrom(...)` hasta que el socket está vacío, llamado desde `advanceLocked()` en cada bloque de audio. Una ráfaga de UDP (o un cliente que inunde el puerto) hace un bloque de audio arbitrariamente largo: xruns garantizados. El `char buf[65536]` en stack es menor; lo grave es la ausencia de límite.

**Propuesta:** tope de paquetes/bytes por `advanceLocked` (p. ej. 32 paquetes o 64 KB); lo que quede se drena en el siguiente bloque. Mismo criterio que ya aplica `pumpWhenIdle` con su `budgetMs` — el audio debería tener el suyo.

### 2. `copyToHistory()` escribe cada bus dos veces bajo `copyMtx` — ❌ Medido y descartado (26-dic-2026)
Microbenchmark scratch (fuera del repo, `-O2`, `served=64`, `histFrames=4096`, bloque de 64): doble escritura **0.80 µs/bloque** vs escritura única **0.40 µs/bloque**; lectura en dos tramos igual que contigua (0.10 µs). Ahorro de 0.4 µs = **0.03% del presupuesto de bloque** (1333 µs @48 kHz) y `copyMtx` queda tomado ~0.8 µs. No vale tocar el diseño de `hist`/`pullChunk` por eso: se mantiene la doble escritura.

`Sc3Engine.cpp:838-860` (estado original, sin cambios):
`Sc3Engine.cpp:838-860`: por bloque, para `served` buses (hasta 64), hace `memcpy` + `memset` + segundo `memcpy` a `+histFrames`, todo con `copyMtx` tomado. Eso bloquea a `pullChunk` (que lee `hist`) durante la escritura completa, y duplica el trabajo.

La doble escritura existe para que cualquier ventana de `histFrames` sea contigua. La alternativa: escritura única y, en `pullChunk`, copiar en dos tramos cuando la ventana cruza el borde del anillo. Mueve el costo del path de escritura (bajo lock, por bloque) al path de lectura (por instancia, sin lock si se hace fuera de `copyMtx`). **Propuesta:** medir primero con `multi_test`; si el lock se acorta, vale. → Medida: el lock se acortaría 0.4 µs/bloque; descartado (ver arriba).

### 3. `perform64`: dos pasadas completas por bloque ✅ Implementado (26-dic-2026)
Pasada única ganancia+pico (pico post-ganancia, rampa escalar igual que antes) vía parche en `tools/gen_scmax.py`; si `!ok` solo avanza la rampa, sin tocar buffers. Gate `make -C external test` verde y bundle reinstalado.

`scmax.cpp:1365-1409`: tras `pull`, un bucle aplica la rampa de ganancia y **otro** bucle independiente calcula el pico (`outPeak`). Ambos recorren `nch × sampleframes`. Además, si `pull` falló y se hizo `memset` a cero, igual se recorren los buffers multiplicando ceros.

**Propuesta:** una sola pasada ganancia+pico, y saltar el trabajo cuando `!ok`. Es un cambio de ~10 líneas, riesgo bajo, ganancia cierta en cada bloque.

---

## P1 — Editor: `O(documento)` por tecla

### 4. Autoindent re-lexea el documento entero ✅ Implementado (26-dic-2026)
Las tres consultas del objeto (`indent_level_at_hl`, `indent_for_line_hl`, `indent_levels_for_range_hl`) caminan el cache por línea de `Highlight` en vez de `lex_document(text)`; las versiones de texto quedan para los tests. Equivalencia pinneada en `indent_test` (321 checks). Gate `editor_test` + `make -C external test` verdes, bundle reinstalado.

`sc_indent.cpp:160,180` (estado original):
`sc_indent.cpp:160,180` (`indent_level_at_offset`, `indent_for_line_at_offset`): cada `⏎` y cada `)`/`]`/`}` llama a `lex_document(text)` — `sc_lexer.cpp:660`, que hace `text.substr()` por línea y construye **todos** los tokens del documento. Y `indent_level_at_offset` además copia la línea con `text.substr()` para `lex_state_at`.

El highlight ya tiene la infraestructura incremental (`Highlight::ensure` con `stateIn`/`stateOut` por línea). **Propuesta:** usar el `stateIn` de la línea del caret desde el cache de highlight y lexear solo desde ahí, o cachear `DocumentTokens` por `revision()` invalidando solo el sufijo. `indent_levels_for_range` ya hace una sola pasada; su problema es que `lex_document` parte de la línea 0 en vez de `firstLine`.

### 5. `Completer::sync` reescribe el pool desde el documento completo ✅ Implementado (26-dic-2026)
`scmax_compl_refresh` gatea con `Completer::prefix_ok` (prefijo ≥ `min_prefix`) antes del `sync`; la lista de métodos del receptor ya solo se reconstruye al cambiar el receptor. Gate `editor_test` + `make -C external test` verdes, bundle reinstalado.

`sc_complete.cpp:53` (estado original):
`sc_complete.cpp:53`: en cada tecla imprimible, `scmax_compl_refresh` (`scmax.cpp:3347`) → `sync` recorre todo el texto con `std::map` (asignaciones por palabra) y reconstruye `mNames`/`mEnvvars`/`mSymbols`. La guarda es solo `revision`. Si `sync` corre antes de verificar `min_prefix` (3), se paga el costo completo incluso con `S` escrito. **Propuesta:** gatear `sync`/`suggest` por prefijo ≥ 3 y por sesión abierta; cachear la lista de métodos del receptor mientras no cambie el texto tras el punto.

### 6. `WrapCache::ensure` relayoutea todo al cambiar la revisión ✅ Implementado (26-dic-2026)
`WrapCache::invalidate_from` (mismo sitio que `Highlight::invalidate_from` en `scmax_after_key`) relayoutea solo el sufijo desde la primera línea editada; sin hint, `ensure` cae a relayout completo. Pinneado en `wrap_test` (86 checks). Gate `editor_test` + `make -C external test` verdes, bundle reinstalado.

`sc_wrap.cpp:109` (estado original):
`sc_wrap.cpp:109`: cualquier edición invalida el cache y re-calcula `layout()` para **todas** las líneas, aunque solo cambió una. El highlight ya hace esto bien (`invalidate_from`). **Propuesta:** relayout desde la primera línea editada y recalcular `mFirstRow` solo en el sufijo.

### 7. `Buffer::ensure_lines` rescanea todo tras cada edición ✅ Implementado (26-dic-2026)
`sc_buffer.cpp:102-115`: `mLinesDirty` tras cada inserción → la próxima consulta de línea reescanea `mText` completo. Y el undo guardaba snapshots completos del texto (el header mismo lo reconocía: “copying the whole text 50 times”). **Implementado:** primitiva `splice_text`/`apply_edit` por la que pasan todas las mutaciones: mantiene `mLineStarts` incremental (desplazamiento del sufijo, O(líneas)) y solo marca dirty —rebuild perezoso— cuando la edición cruza un `\n`. El undo pasó a diffs: cada entrada es la lista de splices del burst (pos + texto borrado + insertado) con caret/anchor antes y después; undo los aplica en reversa y redo en orden, con el mismo coalescing por burst y tope 50. `revision()` sigue subiendo 1 por operación (bump en `finish_edit`, no por splice). Tests nuevos en `buffer_test`: índice incremental tras insertar/borrar/split y undo/redo de wrap y `reindent_range` (multi-splice). Gate `make -C external test` (358 checks en `buffer_test`) + binario + bundle (`check_bundle.sh --self-contained`) verdes.

### 8. `scmax_index_refresh` hace `stat` en **cada** paint ✅ Implementado (26-dic-2026)
`scmax.cpp:2078`, llamado desde `paint` (`scmax.cpp:3594`). El comentario dice “two syscalls, cheaper than a timer”, pero el paint corre en cada tecla y en el blink (cada 25 ms). **Implementado** en `tools/gen_scmax.py`: barrera de 1 Hz dentro de `scmax_index_refresh` (`index_check_ms` + `scmax_now_ms` monótono, compartida por paint / completion / Tab / help) y chequeo explícito en `scmax_strip_tick` (1 Hz, con forward decl). El parseo sigue solo cuando `mtime/size` cambian. Gate `make -C external test` + binario + bundle (`check_bundle.sh --self-contained`) verdes. Verificado en Max (27-dic-2026): el index se genera si no existe.

---

## P1 — Motor / hilo principal

### 9. `scmax_flush` copia todo `Sc3EngineStatus` cada 100 ms, por instancia ✅ Implementado (26-dic-2026)
`scmax.cpp:1208` → `Sc3Engine::status()` (`Sc3Engine.cpp:1691`) copiaba el struct completo (strings incluidos) bajo `outMtx`, y con N instancias son N copias por ciclo. **Implementado:** `Sc3EngineStatusLight`/`statusLight()` solo con atómicos (ready/booting/failed/bootMs/sampleRate/contadores/CPU/busyMs/stuck; espejo atómico de `sampleRate` fijado en `bootSequence`). El strip de paint y el chequeo de transición + watchdog de `scmax_flush` usan la versión light; el `status()` completo se pide una sola vez dentro del bloque de transición (versionNote/error/degradeReport) y en `info`/`scmax_report_status`. Test headless en `engine_test`: `statusLight()` espeja `status()` en los campos atómicos al estar ready. Gates `make -C external test` + binario + bundle (`check_bundle.sh --self-contained`) verdes.

### 10. El worker hace polling cada 2 ms y llama `tick()` en vacío ✅ Implementado (26-dic-2026)
`Sc3Engine.cpp` (loop de `workerMain`): `cv.wait_for(..., 2ms)` + `client->tick()` en cada iteración, ~500 `tick()`/s en idle. **Medido:** `tick()` = `AppClock.tick` (procesa la cola del scheduler: `fork`/`Routine` dormidos) **y** drena OSC entrante en sclang (respuestas `/synced`, `/status.reply` llegan vía tick). Esperar sin timeout rompe 3 checks de `engine_test` (determinista): `/sync` no llega a sclang y nodos con `doneAction` no se liberan. **Implementado:** `tickLocked(&nextSecs)` bajo `lock()` (patrón QtCollider/TerminalClient) y espera hasta el próximo evento, con cap `kTickCapMs = 20` (latencia OSC acotada; 25× menos ticks que 500/s). `evalSilent` ahora notifica como `eval()` (antes dependía del sondeo). Gates `make -C external test` + binario + bundle (`check_bundle.sh --self-contained`) verdes; verificado en Max (27-dic-2026): `fork`/`wait` en orden, `SynthDef.add` sync OK, blips con `doneAction`, eval durante la secuencia, `panic`/`info` OK.

### 11. Cola de evals sin backpressure ✅ Implementado (26-dic-2026)
`Sc3Engine::eval*` (`Sc3Engine.cpp:1726-1760`) hacía `push_back` sin límite. Si un eval se cuelga (el caso `stuck` que ya detectan), el usuario puede encolar decenas de evals que se ejecutarán en secuencia cuando —si— vuelva. **Implementado:** `Impl::enqueueJob` con tope `kMaxPendingEvals = 32` (mismo número que `drainOsc`); al llenarse se descarta el job NUEVO (los ya encolados no se tocan), se cuenta en `droppedEvals()` y se reporta en el buffer `err` (outlet `error`). Los tres `eval*` pasan por el helper; `evalSilent` conserva su no-notify (el worker sondea a 2 ms) — corregido en P1-10: ahora notifica como `eval()`. Test headless en `engine_test`: flood de 400 evals → `queuedJobs ≤ 32`, 368 descartes, drain a idle y aviso en `error`. Gates `make -C external test` + binario + bundle (`check_bundle.sh --self-contained`) verdes.

---

## P2 — Generación y build (mantenibilidad, no runtime)

### 12. `gen_scmax.py`: ~100 `.replace()` sin verificación ✅ Implementado (26-dic-2026)
Solo 49 `assert` para ~100 reemplazos; varios `t.replace(...)` sin `count` ni chequeo posterior. Si `../sc` cambia un espacio, el generador produce un `scmax.cpp` que compila pero sin la feature. Peores: el corte del engine arranca en `engine_src[129:]` (línea mágica 130, aunque el final sí está anclado en `sc3_new`), y el assert final `assert "sc3_tilde" not in ... or True` es un no-op. **Implementado:** helpers `patch(text, old, new, count=1)` (falla si el ancla no aparece exactamente `count` veces) y `patch_all` (renames globales, falla si falta) aplicados a los 110 sitios; inicio del slice anclado en la forward de `sc3_pump_start` (con su comentario) y final en `sc3_new`; assert final real (solo la mención de procedencia). La verificación expuso 3 no-ops silenciosos: los defines `SC_KEY_*` ya renombrados por el `re.sub` previo (eliminados), el `line_before` de Tab ya presente en `../sc` HEAD (idempotente) y el repaint del dot en transiciones, perdido tras P1-9 (ancla corregida, restaurado). Salida regenerada: +2 líneas vs. antes. Gates `make -C external test` + binario + bundle verdes.

### 13. Build monolítico ✅ Implementado (26-dic-2026)
`external/Makefile`: una sola invocación `c++` con todos los `CORE_SRC` + `scmax.cpp` + `Sc3Engine.cpp` + `.mm`. Cualquier cambio recompila todo (y `scmax.cpp` solo ya son 4816 líneas en un TU). **Implementado:** reglas `build/%.o` (`.cpp` y `.mm`) con dependencia de todos los headers locales (`ALL_HDR`); `$(BIN)` enlaza solo los `.o`. Verificado: tocar `sc_lexer.cpp` recompila 1 objeto y re-enlaza. Sin cambiar el código generado. Gates `make -C external test` + binario + bundle (`check_bundle.sh --self-contained`) verdes.

---

## Lo que **no** tocaría

`try_lock` en audio/pump, `status()` con guarda de booting (evita leer strings a mitad de escritura), `evalWithSetup` en job atómico, `Highlight::ensure` incremental, paint limitado a filas visibles, y el diseño de `hist` (el problema es el doble `memcpy`, no el concepto). `scmax_pump_tick` con presupuesto de 4 ms y detección de DSP por objeto es correcto.

---

**Prioridad sugerida si aprobás algo:** P0-1 (tope de `drainOsc`) y P0-3 (pasada única) son cambios pequeños y verificables con `make -C external test`; P1-4/5/6 son el mayor retorno en uso real del editor. Decime qué lote querés y lo implemento con tests antes/después — sin tocar nada hasta tu OK.
