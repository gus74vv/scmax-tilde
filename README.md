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

## Install

The download is a Max **package**:

```
scmax/
├── package-info.json      what Max reads to list it in the Package Manager
├── externals/             scmax~.mxo
├── help/                  scmax~.maxhelp
└── licenses/              third-party notices
```

1. Unzip the download.
2. Move the `scmax` folder into `~/Documents/Max 9/Packages` (Max creates that
   folder on first launch; the same place it puts the packages the Package
   Manager installs).
3. Clear the macOS quarantine flag on the package (ad-hoc signed download —
   without this, Gatekeeper blocks the bundle):

   ```bash
   xattr -d -r com.apple.quarantine ~/Documents/Max\ 9/Packages/scmax
   ```

4. **Restart Max** (the object is loaded when the app starts).

If you installed a previous version by hand, remove those copies from
`~/Documents/Max 9/Library` (`scmax~.mxo` and `scmax~.maxhelp`): Max would
load both.

Max scans `Packages` on launch, so the object is available from any patch and
its help is reachable with **⌥-click** without copying anything into
`Library`. Nothing in the package is loaded at run time except the bundle;
`licenses/` is there to be read.

Builds are signed ad-hoc, so macOS Gatekeeper will block the download; see
[Gatekeeper](#macos-gatekeeper).

## Quick start

Create `[scmax~]`, type code, and evaluate with `⌘Return`: evaluating with the
engine closed boots it automatically. You can also click the status dot in the
title bar's left margin (red = off, green = ready; click toggles open/close).
Clicking the rest of the title bar toggles `@serverstatus` (live server
counters on/off, default 0). You can also set `@autostart 1` to boot on
creation. The `open` / `bang` messages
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

> **Warning for SuperCollider users:** do **not** press `⌘.` in Max to kill
> the sound. In Max that is *stop scheduler*, which halts Max's own scheduler
> and the whole patch stops responding. Use the `panic` message (or `⌃.` /
> `⌘/` inside `scmax~`), which touches the SC side only. If you already hit
> it, bring the scheduler back with Max's `Resume`.

## How it works

| thread | owns | does |
|---|---|---|
| Max audio (`perform`) | the SuperCollider `World` | drain OSC → `PerformOSC*` → `World_Run` → copy its buses to the DSP chain |
| engine worker | the sclang VM | boot, `eval`, `tick()` (AppClock), collect the posts |
| Max main | nothing of the engine | enqueue work, deliver the outlets |

* **The engine sits in Max's process.** `scsynth` and `sclang` are linked
  statically into the bundle, so the object does not need a helper app behind
  it. The `World` is created headless (`mRealTime = false`, no audio driver —
  the mode SuperCollider itself uses for offline renders) and `scmax~` calls
  `World_Run` from the audio thread and copies its output buses into the DSP
  chain: SC's graph becomes ordinary Max signals.
* **OSC over loopback.** The embedded sclang talks to the `World` with OSC,
  over loopback UDP through the engine's own socket — `World_OpenUDP` is
  unusable without a driver, it drops the datagram — with a reply address
  that answers back. Bundles that carry a timetag are queued and cleared by
  `/clearSched`. The `World` binds first (port `0` lets the kernel pick one,
  `@port N` forces it) and hands the real port to sclang before its library
  is compiled, which is why the SC IDE can stay open.
* **Sample rate.** The `World` is born at the DSP chain's rate (`sys_getsr`,
  which is valid with DSP off) and the sclang side is aligned to it during the
  boot, so `s.sampleRate` tells the truth. Changing the project rate with the
  patch open is reported, not followed live: `close` then `open` recreates
  the `World`.
* **A second `scmax~` attaches to the running engine.** The process boots
  once, and each instance reads its own range of the single 64-bus pool from
  the same stream: the engine renders whatever is missing and the others read
  those same samples, so a second instance costs neither a clock nor another
  socket.
* **The class library runs without Qt.** Text, warnings and `post` are
  captured through the public embedding API (`SC_LanguageClient`); a small
  Qt-free module is added to the class library's include path at boot, so
  `s.boot` / `s.quit` are no-ops, a bare `.play` lands on the instance's
  buses and `Server.default` points at the engine.

## Reference

### Arguments

| syntax | meaning |
|---|---|
| `scmax~` | 2 output channels, served buses `0 … 1` |
| `scmax~ n` | `n` output channels (default 2, max 16), served buses `0 … n-1` |
| `scmax~ n bus` | `n` output channels, served buses `bus … bus+n-1` (lets two instances coexist) |

Several `scmax~` in one patch share the same engine: the second one attaches
instead of booting (send it `open`, which is instant, or just evaluate from
it). An instance that is not attached is silent, even when another one is
running.

The code evaluated in the object gets `~sc3out` (its base bus) and `~sc3n`
(its channel count) injected in the top environment, so a bare
`Ndef(...).play`, `{ ... }.play` or pattern (`Pbind`, `Pdef` / `Pbindef`)
lands on the right bus by default (an explicit `out:` / `outbus:` / `\out`
still wins).

### Inlets and outlets

* **Inlet 1 — messages.** Call a signal inlet *after* the message inlet; see `@ins`.
* **Inlets 2 … N+1 — audio input** (only with `@ins N`). `SoundIn.ar(i)` reads inlet `i`.
* **Audio outlet — one `multichannelsignal`** expanded to the channel count.
  Patch it to `mc.dac~` to play all channels, or to `mc.unpack~` to split
  it into one signal outlet per channel for further processing.
* **`error` outlet** (red): engine failures.
* **`post` outlet**: the SC console (polls, warnings, `post` output).
  With `@postraw 1` it instead emits plain symbols (no `post` selector)
  with the `-> ` result marker stripped, so `postln` data can go straight
  to other Max objects without `[route]`/`[regexp]`; the console is
  unaffected.

The `error` and `post` outlets are **optional**. By default the same text is
mirrored to **Max's console** with the SC IDE's look (raw lines, no object
prefix), so a lone `[scmax~]` shows its `post` output, warnings and errors
with nothing patched. Wire `[print]` to them only if you want to route the
text yourself, and set `console 0` first so each line is printed once
instead of twice. `console` is **per instance**: a patch that silences its
own mirroring never silences the console of another patch. The lifecycle
lines (`open`/`close`/`panic`/`hardstop`) are the exception: they always
print to the console, because with `console 0` a slow boot or a failed
`close` would look like a dead object.

### Audio input

With `[scmax~ @ins 2]`, inlets 2 and 3 are audio: `SoundIn.ar(0)` and
`SoundIn.ar(1)` read them. Only one object per `World` owns the input ring,
and the path adds two blocks of latency by design (the ring is prefilled
with silence).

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
| `webhelp [<Class>\|<method>]` | Open SC help in the browser — local SCDoc-rendered HTML when present, online `doc.sccode.org` otherwise (`⌘⇧D` on the word under the caret) |
| `theme <key>` / `themes`, `font <key>` / `fonts` | Editor presets and listings |
| `snippets <path>` | Load a snippets file (`snip.key` + `⌘Return` expands) |

## Attributes

| Attribute | What it does |
|---|---|
| `@autostart 0/1` | Boot the engine on creation (default 0) |
| `@serverstatus 0/1` | Title bar shows live server counters instead of `localhost:<port>` (default 0; click the title bar outside the status dot to toggle it) |
| `@ins N` | N signal inlets (inlet 2 is `SoundIn.ar(0)`, inlet 3 `SoundIn.ar(1)`, …) |
| `@nchan` / `@bus` | Channel count / base bus (creation-time, saved with the patch) |
| `@titlebar 0/1` | Show the title bar with the engine state (default 1) |
| `@theme` / `@font` | Editor preset / font family (see `theme` / `font` messages) |
| `@postraw 0/1` | `post` outlet emits plain symbols without the `post` selector and with `-> ` stripped (default 0) |

The editor also exposes the inherited editor attributes: `@fontsize`,
`@snippets`, `@file`, `@autowrite`, `@autoload`, `@readonly`, `@wrap`,
`@tabwidth`, `@linenumbers`, `@matchbrackets`, `@callaid`, `@indexfile`,
`@scrollspeed`, plus low-level color overrides (`@bgcolor`, `@textcolor`, …)
on top of `@theme`. Full inventory: [`docs/MESSAGES.md`](docs/MESSAGES.md).

The editor keeps the `sc_code` behavior: `⇧Return` / `⌘Return` /
`⌘⇧Return` evaluation, syntax highlighting, undo, auto-indent, bracket
matching, `.scd` open/save, and a bottom bar with the signature of the call
under the caret plus completion. The call-aid index (`scmax~-index.txt`,
shared by every instance) writes itself when it is missing and the engine
is open; right-click → **Regenerate index** rewrites it from the current
VM state. To recompile the class library (pick up edited `.sc` files),
click the status dot to close the engine and click it again to reopen:
reopening recompiles the library, then **Regenerate index** refreshes
the completion data.

## Known limits

* **The engine has no GUI.** Qt is not linked into the bundle, so `plot`,
  `Window` and any code that opens a window fails with an error. UI belongs
  to Max, `eval` to the logic. `MouseX` / `MouseY` / `MouseButton` do work —
  they read the **screen** mouse, not the patch.
* **`⌘.` is not caught** by the object, and no external can catch it: Max
  handles it first, as *stop scheduler*. Out of SC habit it is the easiest
  way to freeze the whole patch. Use the `panic` message, or `⌃.` / `⌘/` in
  `scmax~`.
* **One expression per `eval`**: `( … )` for a block, but two sibling
  `( … )` blocks in one call is a parse error.
* **Inside a pushed `ProxySpace`, `~sc3out` is not the bus.** There it is a
  JITLib variable again, so `LazyEnvir` answers with a `NodeProxy` and
  `Out.ar(~sc3out, sig)` is *silent* — no error, nodes are created. A bare
  `.play` / `.playN` is unaffected (an `Ndef` or a `{ ... }.play` alike):
  those read the bus from the interpreter's `topEnvironment`. Inside a space
  use `~out.play`, `topEnvironment.at(\sc3out)`, or capture the bus before
  the `push` (`b = ~sc3out; p = ProxySpace.push(s.boot); … Out.ar(b, sig)`).
  A `.play` deferred from a `Routine`, a `Task`, `Tdef(...).play` or a
  pattern (`Pbind`, `Pdef`, `Pbindef`) carries the bus of the eval that
  started it (the module snapshots `~sc3out` when `.play` is called, and a
  `.play` started inside a thread that already carries a bus inherits it),
  so it keeps sounding on the right instance even if another `scmax~` is
  evaluated in between. `Tdef(...).fork` is covered too (it plays a
  `Routine`). A bare function handed to `clock.sched`/`defer` does not go
  through that path: give it the bus explicitly (`out:` for an `Ndef`,
  `outbus:` for `{ ... }.play`).
* **A bare `Synth(...)` with no `\out`/`\i_out` takes the instance bus** (the
  carried bus inside a `Routine`/`Task`/`Tdef`, else `~sc3out`); an explicit
  `\out` wins. Only a SynthDef that hardcodes `Out.ar(0, …)` and ignores its
  arguments stays on bus 0: give it an `out` (or initial-rate `i_out`)
  argument, which a pattern event fills with its `\out`, or drive it from
  `~sc3out`.
* **`Splay` with a lazy multichannel input expands past stereo.**
  `Splay.ar(osc * EnvGen.kr(env, …))` where `osc`/`env` are multichannel
  builds a `2 * ~size`-channel graph, so `Out.ar(0, …)` writes buses
  `0..2*~size-1` — a second `scmax~` instance (buses 2-3) hears it whenever
  `~size > 1`. Stock SuperCollider behaviour, not a bus bug: `Splay` receives
  the un-evaluated `BinaryOpFunction` as one multichannel UGen instead of an
  array of stereo pans. The same graph is built in the SC IDE — only a
  stereo server reads buses 0-1, so the extra channels go nowhere
  observable. In `scmax~` each instance owns a bus block, so buses 2-3
  belong to the next instance and the leak is audible. Pre-evaluate the
  input — `Splay.ar((osc * EnvGen.kr(env, …)).value, …)` — and it stays
  stereo for every `~size`.
* `Buffer:setn` takes pairs: `setn(0, [ … ])`. The user's `startup.scd` runs
  **twice** when the SC IDE is also open (one sclang per app). Harmless, but
  it explains duplicated posts. The engine picks a free UDP port by default,
  so the SC IDE and its server can stay open at the same time. Forcing
  `@port 57110` puts you back in the classic single-server collision.

## macOS Gatekeeper

The release is signed **ad-hoc**, so a freshly downloaded bundle is
quarantined. After unzipping and moving the package into
`~/Documents/Max 9/Packages`, clear the flag on the whole package (recursively,
including `externals/scmax~.mxo`) before restarting Max:

```bash
xattr -d -r com.apple.quarantine ~/Documents/Max\ 9/Packages/scmax
```

Then restart Max. If the bundle is still blocked, run the same command
again on the `scmax` folder — do not move it after clearing the flag.

Builds from source on your own machine have no quarantine flag and need
nothing extra.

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

`0.3.0` (functional, not yet released): eval + audio, per-instance buses,
title bar with the engine state (live server counters with `@serverstatus 1`,
toggled by clicking the title bar), context-menu **Regenerate index**,
local-first `webhelp`, help patch
(`external/help/scmax~.maxhelp`, generated by
`tools/make_help.py`), and the headless test gate ported from `sc3-tilde`.

The help file is a first generated draft: it works, but it is in a raw
state and still needs cleanup and polish (layout, examples, wording).
Edit `tools/make_help.py` and regenerate — do not hand-edit the `.maxhelp`.

## Documentation

* [`CHANGELOG.md`](CHANGELOG.md) — notable changes by version.
* [`docs/BUILD.md`](docs/BUILD.md) — prerequisites, build, install, gates.
* [`docs/SMOKE.md`](docs/SMOKE.md) — manual verification checklist in Max.
* [`docs/MESSAGES.md`](docs/MESSAGES.md) — message and attribute inventory.

## Credits

`scmax~` derives from [sc3-tilde](https://github.com/gus74vv/sc3-tilde)
(`sc3~` + `sc_code`), whose Max package layout, self-contained payload and
tabbed help patches come from [shakfu](https://github.com/shakfu)'s fork,
proposed in [issue #1](https://github.com/gus74vv/sc3-tilde/issues/1).
They were ported by reimplementing them in this tree, with his authorship
on the commits that carry his code and text.

## Contributing

Pull requests are welcome. A patch is easier to take if it runs the gate
first:

```sh
make -C external test          # headless gate (no Max)
```

`external/scmax.cpp` is generated: edit `tools/gen_scmax.py` and regenerate,
never the `.cpp` by hand. User-facing text is in English. Every source file
carries an SPDX line (`GPL-3.0-only`, or the matching one for vendored
code). Contributions come in under the same license as the rest of the tree.

## License

GPL-3.0-only — see [LICENSE](LICENSE). The engine links SuperCollider's statics
(`libsclang`, `libscsynth`) and carries its class library, UGens and sounds, which are
GPL-3.0, plus libsndfile (LGPL-2.1) and the libraries those link. Their notices travel with
the bundle: `licenses/` is inside `scmax~.mxo/Contents/Resources/` and in the release zip, and
`licenses/README.md` maps each component to its license and file. Sources are published with
every release.
