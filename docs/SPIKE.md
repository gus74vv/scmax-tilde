# El spike: cómo se hizo el merge

## Idea

Un solo objeto `scmax~`: box que es **editor y engine a la vez**, estilo
`textedit` de Max. `sc_code` (editor) y `sc3~` (engine) de `../sc` se
fusionan en una clase. `Sc3Engine` (worker, `World` singleton, adopción)
queda intacto. El `eval` deja de pasar por outlet y llama directo al engine.

## Generación

`external/scmax.cpp` (4298 líneas) **no se edita a mano**. Se genera con:

```sh
python3 tools/gen_scmax.py
```

El script toma dos snapshots de `../sc` y los une en una TU:

1. **Editor**: `../sc/external/sc_code/sc_code.cpp` renombrado
   `sc_code` → `scmax~`, `t_sc_code` → `t_scmax`, `sc_code_*` → `scmax_*`
   (el namespace `sc_code::` de los helpers `sc_*.h` queda intacto).
2. **Engine**: el cuerpo de `../sc/external/sc3_tilde.cpp` entre la
   declaración de la clase y `sc3_new` (todo lo que no es `new`/`free`/
   `ext_main`), renombrado `sc3` → `scmax`. `sc3_new`/`sc3_free`/`ext_main`
   no se toman: son los del editor, extendidos con init/teardown de engine.

Para cambiar comportamiento: editar `tools/gen_scmax.py` (transformación) o
las fuentes de origen en `../sc` y regenerar. Si hay que divergir de la
generación, hacerlo explícito en el script, no con un parche manual en
`scmax.cpp`.

## Qué cambió respecto a los originales

| Original | En `scmax~` |
|---|---|
| `sc_code` era `t_jbox` puro | `t_pxjbox` + `dsp_setupjbox` (UI con audio) |
| Eval por outlet `eval <code>` | `Sc3Engine::evalWithSetup(ctx, code)` directo, con `~sc3out`/`~sc3n` por instancia |
| `panic` de teclado por outlet | `scmax_panic(x)` directo |
| `index` emitía el generador por outlet | Eval directo del `index_generator_code`; la lectura del dump sigue en `paint` |
| Sin outlets de audio ni `dsp64` | Outlets: post, error, audio `n` (orden de `sc3~`); `dsp64`/`perform64` del engine |
| Args: solo editor | `[scmax~]` = 2 ch bus 0 · `[scmax~ n]` · `[scmax~ n bus]` · `@ins`/`@port`/`@console` |
| Mensajes de `sc3~` en otro objeto | Registrados en `scmax~`: `open`, `close`, `bang`, `info`, `eval`, `send`, `set`, `evalfile`, `panic`, `stop`, `hardstop`, `freeall`, `debug`, `console`, `port` |

## Limitaciones conocidas del spike

- **Sin probar en Max.** Compila, pero el runtime (boot, audio, eval) está
  sin verificar. Primer trabajo: probarlo (HANDOFF paso 2).
- **Mínimo 320×120 decidido, no enforceado**: no se encontró API de
  min-size en el SDK; queda `JBOX_GROWBOTH` con default 420×140.
- **Sin title bar / mode-line**: los 6 contadores del server
  (`numUnits`, `numGraphs`, `numGroups`, `numSynthDefs`, `avgCPU`,
  `peakCPU`) y el repaint ~1s van en una fase posterior. El title bar hoy
  es el de `sc_code` ("sclang").
- **Sin tests migrados**: los 1373 checks headless del editor siguen en
  `../sc/external/sc_code`. El core `sc_*` se copió verbatim.
- **Sin help file**: falta `scmax~.maxhelp`.
- **`index` internalizado** (cleanup post-merge): ya no hay mensaje `index`;
  la generación vive en `scmax_index_refresh` (automática cuando falta el
  archivo y el engine está ready; se re-arma si el archivo desaparece).
