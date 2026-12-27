# Provenance — de dónde salió cada fuente

Snapshot aislado de `../sc` (gus74vv/sc3-tilde). `../sc` **no se modifica**.
Las fuentes de generación viven vendoreadas en `upstream/` (copias de `../sc`
@ `e67ee56`); el vendor SC es un clone local pineado (`vendor/PIN.md`,
Version-3.14.1), no versionado.

## Snapshot usado

- Repo de origen: `../sc`, commit **`ee05295`** ("docs: Known limits —
  Splay with a lazy multichannel input expands past stereo").
- Versiones de origen: `sc3~` **0.16.5**, `sc_code` **0.9.14**.
- Fecha del snapshot: 25-dic-2026.
- Actualización parcial (26-dic-2026): `phase1/compat/SCMaxCompat/SystemOverwrites/8_SC3Routing.sc` y `10_Sc3ThreadBus.sc` sincronizados verbatim con `../sc` @ **`e67ee56`** (`+ Synth` inyecta `\i_out`/`\out` desde `SC3ThreadBus.defaultBus` cuando los args no traen bus). El resto del snapshot sigue en `ee05295`.

## Copiado verbatim

| Este repo | Origen en `../sc` |
|---|---|
| `external/sc_*.h`, `external/sc_*.cpp`, `external/sc_*.mm` | `external/sc_code/` (helpers del editor; sin `sc_code.cpp`) |
| `external/Sc3Engine.cpp`, `Sc3Engine.h`, `Sc3LangClient.h` | `external/` |
| `external/scripts/stage_bundle.sh`, `build_sc.sh` | `external/scripts/` |
| `external/check_bundle.sh`, `check_flat_symbols.py` | `external/` |

## Generado / parcheado

| Archivo | Cómo se obtuvo |
|---|---|
| `external/scmax.cpp` | `tools/gen_scmax.py` sobre `sc_code.cpp` + cuerpo de `sc3_tilde.cpp` (ver `docs/SPIKE.md`) |
| `external/sc.mk` | Copia con `SC_ROOT ?= ../../sc/vendor/supercollider` (antes: `../vendor`) |
| `external/Info.plist.in` | Copia con bundle `scmax~` / `org.scmax.scmax` |
| `external/Makefile`, `external/build.sh` | Receta nueva, espejo de la de `sc3~`/`sc_code` |

## Pendiente de copiar (bloqueante del bundle)

`scripts/stage_bundle.sh` espera en la raíz de este repo:

- `phase1/compat/SCMaxCompat/` (módulo Qt-free del engine)
- `licenses/` (avisos de terceros del payload)

Ambos viven en `../sc`. Copiarlos acá (o parchear el script) es el paso 1
del HANDOFF. Hasta entonces `build.sh` compila el binario pero no arma el
`.mxo`.

## Sincronización

**Abierta** (ver `IDEAS.md` → Preguntas abiertas): cuando `Sc3Engine` o el
editor cambien en `../sc`, ¿re-copia manual registrando el commit de origen
acá, o se congela la versión del spike? Decidir antes de la primera
re-copia.

## Divergencias locales (branch `feat/server-strip`, 26-dic-2026)

La copia local de `external/Sc3Engine.{h,cpp}` ya no es idéntica a `../sc`:

- `Sc3EngineStatus` ganó `numGraphs`, `numGroups`, `numSynthDefs`,
  `avgCPU`, `peakCPU` (title bar strip de `scmax~`).
- `advanceLocked` (único path de render) temporiza `World_Run` y actualiza
  los contadores del `World` + `HiddenWorld::mGraphDefLib->NumItems()`.
- `external/sc.mk` suma `-I$(SC)/external_libraries/libsndfile` (lo exige
  `SC_HiddenWorld.h`).

Re-copiar desde `../sc` sin re-aplicar estos deltas pierde la mode-line.
