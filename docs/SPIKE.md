# El spike: cómo se hizo el merge

## Idea

Un solo objeto `scmax~`: box que es **editor y engine a la vez**, estilo
`textedit` de Max. `sc_code` (editor) y `sc3~` (engine) de `../sc` se
fusionan en una clase. `Sc3Engine` (worker, `World` singleton, adopción)
queda intacto. El `eval` deja de pasar por outlet y llama directo al engine.

## Generación

`external/scmax.cpp` **no se edita a mano**. Se genera con:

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
| `index` emitía el generador por outlet | `scmax_index_refresh`: generación interna (automática cuando falta el archivo y el engine está ready); el mensaje `index` ya no existe |
| Sin outlets de audio ni `dsp64` | Un outlet `multichannelsignal` (expande a `nchan`) + `error` + `post`; `dsp64`/`perform64` del engine |
| Args: solo editor | `[scmax~]` = 2 ch bus 0 · `[scmax~ n]` · `[scmax~ n bus]` · `@ins`/`@port`/`@console` |
| Mensajes de `sc3~` en otro objeto | Registrados en `scmax~`: `open`, `close`, `bang`, `info`, `eval`, `send`, `set`, `evalfile`, `panic`, `stop`, `hardstop`, `freeall`, `debug`, `console`, `port`, `webhelp` (ayuda online de SC; no se llama `help` para no robarle el menú "Open Help" a Max) y los del editor (`theme`, `font`, `snippets`, `scrollspeed`) |
| Title bar de `sc_code` ("sclang") | Mode-line con los 6 contadores del server (`cpu`, `u/s/g/d` …) + dot de estado, repaint ~1 s |
| Dos helps por separado | Uno fusionado: `tools/make_help.py` → `external/help/scmax~.maxhelp` (9 tabs) |

## Estado (26-dic-2026)

Probado en Max: creación, eval y audio, dos instancias por bus, mode-line,
dirty al editar, índice automático, `webhelp` y ayuda online. Gate headless
completo (`make -C external test`): engine, multi, threadbus, self-contained
y los 16 tests de editor, portados verbatim desde `../sc @ e67ee56`.

## Limitaciones conocidas

- **Resize mínimo 320×120 decidido, no enforceado**: no se encontró API de
  min-size en el SDK; queda `JBOX_GROWBOTH` con default 550×320.
- **Help en pulida**: funciona desde el menú contextual, pero a simple ojo
  hay detalles por corregir (revisar con detenimiento; corregir vía
  `tools/make_help.py`).
- **Segunda instancia**: muestra el estado global del World y se attacha
  lazy al evaluar; sin distinción visual por ahora (comportamiento
  aceptado).
- **`../sc` sigue siendo la referencia**: los cambios que vengan de ahí
  se portan verbatim y se registran en `docs/PROVENANCE.md`.
