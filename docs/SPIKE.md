# The spike: how the merge was done

## Idea

A single `scmax~` object: a box that is **editor and engine at once**,
`textedit`-style in Max. `sc_code` (editor) and `sc3~` (engine) from `../sc`
are merged into one class. `Sc3Engine` (worker, `World` singleton, adoption)
stays intact. `eval` no longer goes through an outlet and calls the engine
directly.

## Generation

`external/scmax.cpp` **is never edited by hand**. It is generated with:

```sh
python3 tools/gen_scmax.py
```

The script takes two snapshots of `../sc` and merges them into one TU:

1. **Editor**: `../sc/external/sc_code/sc_code.cpp` renamed
   `sc_code` → `scmax~`, `t_sc_code` → `t_scmax`, `sc_code_*` → `scmax_*`
   (the `sc_code::` namespace of the `sc_*.h` helpers stays intact).
2. **Engine**: the body of `../sc/external/sc3_tilde.cpp` between the class
   declaration and `sc3_new` (everything that is not `new`/`free`/
   `ext_main`), renamed `sc3` → `scmax`. `sc3_new`/`sc3_free`/`ext_main`
   are not taken: they are the editor's, extended with engine init/teardown.

To change behavior: edit `tools/gen_scmax.py` (transformation) or the
upstream sources in `../sc` and regenerate. If divergence from the
generation is needed, make it explicit in the script, not with a manual
patch in `scmax.cpp`.

## What changed vs. the originals

| Original | In `scmax~` |
|---|---|
| `sc_code` was pure `t_jbox` | `t_pxjbox` + `dsp_setupjbox` (UI with audio) |
| Eval via `eval <code>` outlet | Direct `Sc3Engine::evalWithSetup(ctx, code)`, with `~sc3out`/`~sc3n` per instance |
| Keyboard `panic` via outlet | Direct `scmax_panic(x)` |
| `index` emitted the generator via outlet | `scmax_index_refresh`: internal generation (automatic when the file is missing and the engine is ready); the `index` message no longer exists |
| No audio outlets nor `dsp64` | One `multichannelsignal` outlet (expands to `nchan`) + `error` + `post`; engine `dsp64`/`perform64` |
| Args: editor only | `[scmax~]` = 2 ch bus 0 · `[scmax~ n]` · `[scmax~ n bus]` · `@ins`/`@port`/`@console` |
| `sc3~` messages in another object | Registered in `scmax~`: `open`, `close`, `bang`, `info`, `eval`, `send`, `set`, `evalfile`, `panic`, `stop`, `hardstop`, `freeall`, `debug`, `console`, `port`, `webhelp` (SC online help; not called `help` so as not to steal Max's "Open Help" menu) and the editor ones (`theme`, `font`, `snippets`, `scrollspeed`) |
| `sc_code` title bar ("sclang") | Mode-line with the server's 6 counters (`cpu`, `u/s/g/d` …) + status dot, repaint ~1 s |
| Two separate helps | One merged: `tools/make_help.py` → `external/help/scmax~.maxhelp` (9 tabs) |

## Status (2026-12-26)

Tested in Max: creation, eval and audio, two instances per bus, mode-line,
dirty on edit, automatic index, `webhelp` and online help. Full headless
gate (`make -C external test`): engine, multi, threadbus, self-contained
and the 16 editor tests, ported verbatim from `../sc @ e67ee56`.

## Known limitations

- **Minimum resize 320×120 decided, not enforced**: no min-size API was
  found in the SDK; it stays `JBOX_GROWBOTH` with default 550×320.
- **Help still being polished**: works from the context menu, but at a
  glance there are details to fix (review carefully; fix via
  `tools/make_help.py`).
- **Second instance**: shows the global `World` state and attaches lazily
  on eval; no visual distinction for now (accepted behavior).
- **`../sc` remains the reference**: changes coming from there are ported
  verbatim and recorded in `docs/PROVENANCE.md`.
