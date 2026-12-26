# SPDX-License-Identifier: GPL-3.0-only
# Generates tests/cleanup.maxpat: manual test patch for the post-merge
# cleanup (commit 903e32f) + nchan/bus persistence (202192d) +
# single multichannelsignal outlet (feat/multichannelsignal-outlet).
#
#   python3 tests/make_cleanup_patch.py
#
# Open the patch and follow the comment box. loadbang opens both instances
# automatically; everything else is one click per check. Expected console
# output is written in the comment box.
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

boxes = []


def obj(bid, cls, text, rect, numinlets, numoutlets, outlettype, extra=None):
    box = {
        "id": bid,
        "maxclass": cls,
        "text": text,
        "numinlets": numinlets,
        "numoutlets": numoutlets,
        "outlettype": outlettype,
        "patching_rect": rect,
    }
    if extra:
        box.update(extra)
    boxes.append({"box": box})


def message(bid, text, rect, numinlets=2):
    obj(bid, "message", text, rect, numinlets, 1, [""])


def scmax(bid, rect, text, nchan, bus):
    """scmax~ box with preloaded editor text. nchan/bus are stored as box
    keys (the same form Max writes when saving) so scmax_new reads them
    from the dictionary — this is the persistence path under test."""
    obj(
        bid,
        "scmax~",
        "",
        rect,
        1,
        3,
        ["multichannelsignal", "", ""],
        {
            "nchan": nchan,
            "bus": bus,
            "scmax_text": text,
            "scmax_caret": 0,
            "scmax_scroll": 0,
            "indexfile": "",
            "snippets": "",
        },
    )


# --- instance A: bus 0, audio to dac~ -------------------------------------
scmax(
    "obj-a",
    [20, 60, 420, 140],
    "(\n{ SinOsc.ar(440) * 0.2 }.play;\n)",
    2,
    0,
)
# --- instance B: bus 2, no audio wiring (info/index checks only) ----------
scmax(
    "obj-b",
    [20, 260, 420, 140],
    "(\n{ SinOsc.ar(220) * 0.2 }.play;\n)",
    2,
    2,
)

obj("obj-1", "newobj", "loadbang", [20, 20, 70, 22], 1, 1, ["bang"])
message("obj-2", "open", [20, 220, 60, 22])  # A (loadbang)
message("obj-3", "open", [480, 20, 60, 22])  # B

# eval paths (A). Code through a message box: keep it free of `\` and `,`
# (Max lexer eats them) — `1.postln` / `2.postln` exercise the dispatch.
message("obj-4", "eval 1.postln", [480, 60, 120, 22])
message("obj-5", "send 2.postln", [480, 100, 120, 22])
message("obj-6", "set t freq 220", [480, 140, 140, 22])
message("obj-7", "evalfile " + os.path.join(HERE, "cleanup_evalfile.scd"), [480, 180, 430, 22])
message("obj-8", "index", [480, 220, 60, 22])  # removed message: expect no-op
message("obj-9", "info", [480, 260, 60, 22])  # A
message("obj-10", "info", [480, 300, 60, 22])  # B
message("obj-11", "panic", [480, 340, 60, 22])  # A

obj("obj-12", "newobj", "dac~", [20, 440, 50, 22], 2, 0, [])
obj("obj-13", "newobj", "print post", [240, 440, 100, 22], 1, 0, [])
obj("obj-14", "newobj", "print error", [360, 440, 100, 22], 1, 0, [])
obj("obj-15", "newobj", "print postB", [240, 490, 100, 22], 1, 0, [])
obj("obj-16", "newobj", "print errorB", [360, 490, 100, 22], 1, 0, [])

obj(
    "obj-17",
    "comment",
    "CLEANUP TEST (903e32f) + nchan/bus persistence (202192d)\n"
    "\n"
    "On open (loadbang) both instances open. Console must show:\n"
    "  scmax~: nchan=2 bus=0   (A)\n"
    "  scmax~: nchan=2 bus=2   (B)\n"
    "\n"
    "Then click, in order:\n"
    "  1. evalfile  -> defines synth t and plays it (setup + fade-in)\n"
    "  2. eval 1.postln  -> console shows 1\n"
    "  3. send 2.postln  -> console shows 2 (no setup, raw eval)\n"
    "  4. set t freq 220 -> pitch drops, no error\n"
    "  5. index  -> no-op: the message was internalized (no crash, no dump)\n"
    "  6. info (A) / info (B) -> status dumps; B shows bus=2; A shows\n"
    "     dsp64 numouts=2 (the single multichannelsignal outlet expanded)\n"
    "  7. panic -> silence\n"
    "\n"
    "Editor: click inside A and press Cmd-Return -> the 440 Hz tone plays.\n"
    "Index auto-generation: delete the generated index file (info shows its\n"
    "path) and create a new instance -> it regenerates without any message.\n"
    "\n"
    "Persistence: save this patch, close it, reopen -> the two posts at\n"
    "open must still be bus=0 and bus=2 (regression of 202192d).",
    [480, 400, 460, 200],
    1,
    0,
    [],
)

lines = []


def connect(src, outlet, dst, inlet=0):
    lines.append({"patchline": {"source": [src, outlet], "destination": [dst, inlet]}})


# loadbang -> open A and open B
connect("obj-1", 0, "obj-2")
connect("obj-1", 0, "obj-3")
# A: open, eval/send/set/evalfile/index/info/panic
for src in ("obj-2", "obj-4", "obj-5", "obj-6", "obj-7", "obj-8", "obj-9", "obj-11"):
    connect(src, 0, "obj-a")
# B: open, info
connect("obj-3", 0, "obj-b")
connect("obj-10", 0, "obj-b")
# A: one multichannelsignal outlet (0) -> dac~; post (2) / error (1)
connect("obj-a", 0, "obj-12", 0)
connect("obj-a", 2, "obj-13")
connect("obj-a", 1, "obj-14")
# B post (2) / error (1)
connect("obj-b", 2, "obj-15")
connect("obj-b", 1, "obj-16")

patch = {
    "patcher": {
        "fileversion": 1,
        "appversion": {"major": 9, "minor": 2, "revision": 0, "architecture": "arm64", "modernui": 1},
        "rect": [80, 80, 1000, 720],
        "bglocked": 0,
        "openinpresentation": 0,
        "default_fontsize": 12,
        "default_fontface": 0,
        "default_fontname": "Arial",
        "gridonopen": 0,
        "gridsize": [15, 15],
        "gridsnap": 0,
        "boxes": boxes,
        "lines": lines,
        "dependency_cache": [],
        "autosave": 0,
        "locked_bg": 0,
        "editing_bgcolor": [0.9, 0.9, 0.9, 1.0],
        "default_fontface": 0,
    }
}

out = os.path.join(HERE, "cleanup.maxpat")
with open(out, "w") as fh:
    json.dump(patch, fh, indent=1)
    fh.write("\n")
print("wrote", out)
