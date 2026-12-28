# Smoke checklist — manual verification in Max

Run this checklist against the **release zip**, not the local install.
The headless gate (`make -C external test`) covers the engine and the
editor core, but not the `jbox`, the DSP chain, or Max integration —
those are what this checklist covers. If a check fails, do not tag.

## Prerequisites

- Max 9 (verified on 9.2), Apple Silicon (arm64), macOS 11+.
- A fresh download of the release zip (not a previous install).
- No `scmax~.mxo` / `scmax~.maxhelp` left in `~/Documents/Max 9/Library`.
- SuperCollider 3.14.1 installed is *not* required at run time; test
  both with and without it if possible (see check 6).

## Install from the zip

1. Unzip the download and move the `scmax/` folder into
   `~/Documents/Max 9/Packages`.
2. Clear the quarantine flag:

   ```bash
   xattr -d -r com.apple.quarantine ~/Documents/Max\ 9/Packages/scmax
   ```

3. Restart Max. The object must appear in the object browser and the
   help must open with ⌥-click.

## Checks

| # | Check | Expected |
|---|---|---|
| 1 | Create `[scmax~]`, connect the audio outlet to `mc.dac~`, type `{ SinOsc.ar([440, 442], 0, 0.2) }.play;` and press `⌘Return` | Engine boots automatically, the dot turns green, both tones sound |
| 2 | Create `[scmax~ 2 0]` and `[scmax~ 2 2]`, evaluate a tone in each, then save and reopen the patch | Each instance sounds on its own bus range; `nchan`/`bus` are preserved after reopen |
| 3 | Create `[scmax~ 2 0 @ins 2]`, connect two signals to inlets 2 and 3, evaluate `{ SoundIn.ar(0) + SoundIn.ar(1) }.play` | The input signals are heard on the output |
| 4 | Click the status dot (open/close), then click the rest of the title bar | Dot toggles the engine; title-bar click toggles `@serverstatus` (live counters vs. `localhost:<port>`) |
| 5 | Send `info`, `eval`, `send`, `set`, `evalfile`, `panic`, `stop`, `hardstop`, `freeall` from the inlet; use `⌃.` / `⌘/` in the editor | Each message works; `panic` stops the SC side only — Max's scheduler keeps running. Do **not** press `⌘.` (Max *stop scheduler*) |
| 6 | Press `⌘⇧D` on a class name, then on a method name, with and without SuperCollider installed | Local SCDoc HTML opens when present; otherwise the online `doc.sccode.org` page opens |
| 7 | Type a partial class name (e.g. `Henon`) and complete; right-click → **Regenerate index** after closing and reopening the engine | Completion offers `HenonC`; the index is rewritten from the current VM state |
| 8 | Try `plot` or opening a window | Fails with an error, no crash (no GUI in the bundle) |
| 9 | Evaluate two sibling `( … )` blocks in one `⌘Return` | Parse error, no crash (one expression per eval) |

## Record

Fill in before tagging:

- Version / tag:
- Date:
- Max version / macOS:
- SuperCollider installed: yes / no
- Result: pass / fail (checks failed, if any):
