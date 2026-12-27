<!-- SPDX-License-Identifier: GPL-3.0-only -->
# scmax~ — SuperCollider inside Max, in one box

`scmax~` merges the two objects of [sc3-tilde](https://github.com/gus74vv/sc3-tilde)
— `sc3~` (the SuperCollider engine) and `sc_code` (the in-patch code editor) —
into a single Max object: the box you type in is the box that evaluates and
makes sound. The engine (sclang + scsynth) runs in-process inside Max, so a
patch does not depend on anything else running on the machine.

```
 ┌──────────────┐
 │  scmax~      │  ⌘Return evaluates the block around the caret, in place
 │  (editor)    │  audio → multichannel outlet (Max signals)
 └──────┬───────┘  error / post (text outlets)
        │
        └─ one shared engine: every [scmax~] serves its own bus range
```

![scmax~ in Max: the editor evaluates `{ SinOsc.ar([440, 442], 0, 0.2) }.play;` and the audio outlet feeds `mc.dac~`](docs/screenshot.png)

## Requirements

* **macOS 11 or newer, Apple Silicon (arm64).**
* **Max 9** (tested with 9.2).
* **SuperCollider 3.14.1** (*recommended, not required at run time*) — launching
  it once creates `~/Library/Application Support/SuperCollider`, with the
  `sclang_conf.yaml`, `Extensions` and `downloaded-quarks` that `scmax~`
  compiles at boot. A Quark installed from the IDE, or a `.sc` file dropped
  in `Extensions`, is part of your patch's library after the next boot.

The machine that runs the object does not need SuperCollider installed. The
`.mxo` carries the 3.14.1 payload — class library, stock `.scx` UGens, sounds,
HID tables — together with its own copy of libsndfile, so the engine boots on
a Mac that has never seen the SC IDE. Building needs an installation (the
payload is staged from `/Applications/SuperCollider.app`) and a pre-built
vendored SuperCollider in `vendor/supercollider` (see [`vendor/PIN.md`](vendor/PIN.md)).

## Quick start

Create `[scmax~]`, type code, and evaluate with `⌘Return`: evaluating with the
engine closed boots it automatically. You can also click the status dot in the
title bar's left margin (red = off, green = ready; click toggles open/close),
or set `@autostart 1` to boot on creation. The `open` / `bang` messages
(inherited from `sc3~`) still work. A bare `.play` uses the object's own bus
range, so code sounds from that box alone. Two instances share one engine on
different buses:

```
[scmax~ 2 0]   → buses 0-1
[scmax~ 2 2]   → buses 2-3
```

Arguments: `[scmax~ channels bus]` (channels clamped to 1-16, bus ≥ 0).
`@ins N` adds N signal inlets (inlet 2 is `SoundIn.ar(0)`, inlet 3
`SoundIn.ar(1)`, …). Outlets, left to right: audio (one `multichannelsignal`
outlet, expanded to the channel count), error, post.

## Messages

| Message | What it does |
|---|---|
| `open` / `close` | Boot / shut down the engine (idempotent) |
| `bang` | Boot if needed, otherwise report state |
| `eval <code>` | Evaluate SuperCollider code |
| `send <expr>` | Evaluate an expression as code (`send x.release(2)`) |
| `set <target> <key> <value>…` | `x.set(\freq, 300)` without quoting |
| `evalfile <path>` | Evaluate a whole `.scd` file |
| `panic` / `stop` / `hardstop` / `freeall` | `CmdPeriod.run` / `CmdPeriod.hardRun` / `s.freeAll` |
| `port <n>` | OSC port of the server (0 = auto) |
| `info` | Report engine state, port, audio path |
| `console 0/1` | Text to the text outlets only / also to the Max console |
| `debug 1` | Dump each eval to `/tmp/scmax_eval_last.scd` |
| `webhelp [<Class>\|<method>]` | Open the online SC docs in the browser (`⌘⇧D` on the word under the caret) |
| `theme <key>` / `themes`, `font <key>` / `fonts` | Editor presets and listings |
| `snippets <path>` | Load a snippets file (`snip.key` + `⌘Return` expands) |

## Attributes

| Attribute | What it does |
|---|---|
| `@autostart 0/1` | Boot the engine on creation (default 0) |
| `@serverstatus 0/1` | Title bar shows live server counters instead of `localhost:<port>` (default 0) |
| `@ins N` | N signal inlets (inlet 2 is `SoundIn.ar(0)`, inlet 3 `SoundIn.ar(1)`, …) |
| `@nchan` / `@bus` | Channel count / base bus (creation-time, saved with the patch) |
| `@titlebar 0/1` | Show the title bar with the engine state (default 1) |
| `@theme` / `@font` | Editor preset / font family (see `theme` / `font` messages) |

The editor keeps the `sc_code` behavior: `⇧Return` / `⌘Return` /
`⌘⇧Return` evaluation, syntax highlighting, undo, auto-indent, bracket
matching, `.scd` open/save, and a bottom bar with the signature of the call
under the caret plus completion. The call-aid index writes itself when it is
missing and the engine is open.

## Building from source

```sh
python3 tools/gen_scmax.py     # regenerate external/scmax.cpp
cd external && ./build.sh      # bundle + install in ~/Documents/Max 9/Packages/scmax
```

`external/scmax.cpp` is **generated** — never edit it by hand; edit
`tools/gen_scmax.py` and regenerate. The generator reads only the sources
vendored under `upstream/` (sc3-tilde @ `e67ee56`), so no sibling checkout
is needed.

Building needs two build-time prerequisites (the installed bundle does not):

* A pre-built vendored SuperCollider at `vendor/supercollider` (pinned
  Version-3.14.1; clone and build once, see [`vendor/PIN.md`](vendor/PIN.md)).
* SuperCollider 3.14.1 installed at `/Applications/SuperCollider.app` — the
  bundle's payload (class library, sounds, HID tables) and `libsndfile.dylib`
  are staged from it once. Override with `SC_APP=<path>`.

Headless gate (no Max needed):

```sh
make -C external test          # engine_test (48 kHz + 44.1 kHz), multi_test,
                               # threadbus_logic_test, selfcontained_test,
                               # editor core tests
```

## Status

`0.2.0` (functional): eval + audio, per-instance buses, title bar with the
engine state (live server counters with `@serverstatus 1`), help patch
(`external/help/scmax~.maxhelp`, generated by
`tools/make_help.py`), and the headless test gate ported from `sc3-tilde`.

The help file is a first generated draft: it works, but it is in a raw
state and still needs cleanup and polish (layout, examples, wording).
Edit `tools/make_help.py` and regenerate — do not hand-edit the `.maxhelp`.

## Documentation

* [`docs/BUILD.md`](docs/BUILD.md) — prerequisites, build, install, gates.
* [`docs/SPIKE.md`](docs/SPIKE.md) — how the merge was done and its limits.
* [`docs/MESSAGES.md`](docs/MESSAGES.md) — message and attribute inventory.
* [`docs/PROVENANCE.md`](docs/PROVENANCE.md) — `../sc` snapshot used.

## License

GPL-3.0-only — see [LICENSE](LICENSE). The engine links SuperCollider's statics
(`libsclang`, `libscsynth`) and carries its class library, UGens and sounds, which are
GPL-3.0, plus libsndfile (LGPL-2.1) and the libraries those link. Their notices travel with
the bundle: `licenses/` is inside `scmax~.mxo/Contents/Resources/` and in the release zip, and
`licenses/README.md` maps each component to its license and file. Sources are published with
every release.
