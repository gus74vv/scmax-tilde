# SPDX-License-Identifier: GPL-3.0-only
# Generates tests/cleanup.maxpat: manual test patch for the post-merge
# cleanup (commit 903e32f) + single multichannelsignal outlet
# (feat/multichannelsignal-outlet).
#
#   python3 tests/make_cleanup_patch.py
#
# One scmax~ instance only. Its single multichannelsignal outlet goes to
# mc.dac~ (a plain dac~ would only take one channel). No [print] objects:
# scmax_post already mirrors to the Max console (console_on, default 1),
# so prints only duplicated the output.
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
    from the dictionary — the persistence path."""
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


# --- one instance: bus 0, stereo (440 Hz left, 550 Hz right) via mc.dac~ ---
scmax(
    "obj-a",
    [20, 60, 420, 140],
    "(\n{ SinOsc.ar([440, 550]) * 0.2 }.play;\n)",
    2,
    0,
)

obj("obj-1", "newobj", "loadbang", [20, 20, 70, 22], 1, 1, ["bang"])
message("obj-2", "open", [20, 220, 60, 22])  # loadbang
message("obj-3", "evalfile " + os.path.join(HERE, "cleanup_evalfile.scd"), [480, 20, 430, 22])
message("obj-4", "eval 1.postln", [480, 60, 120, 22])
message("obj-5", "send 2.postln", [480, 100, 120, 22])
message("obj-6", "set t freq 220", [480, 140, 140, 22])
message("obj-7", "index", [480, 180, 60, 22])  # removed message: expect no-op
message("obj-8", "info", [480, 220, 60, 22])
message("obj-9", "panic", [480, 260, 60, 22])

obj("obj-10", "newobj", "mc.dac~", [20, 440, 60, 22], 1, 0, [])

obj(
    "obj-11",
    "comment",
    "CLEANUP TEST (903e32f) + multichannelsignal outlet\n"
    "\n"
    "On open (loadbang) the instance opens. Console must show:\n"
    "  scmax~: nchan=2 bus=0\n"
    "\n"
    "Then click, in order:\n"
    "  1. evalfile  -> defines synth t and plays it (setup + fade-in)\n"
    "  2. eval 1.postln  -> console shows 1\n"
    "  3. send 2.postln  -> console shows 2 (no setup, raw eval)\n"
    "  4. set t freq 220 -> pitch drops, no error\n"
    "  5. index  -> no-op: the message was internalized (no crash, no dump)\n"
    "  6. info -> status dump; must show `dsp64: ... numouts=2` (the single\n"
    "     multichannelsignal outlet expanded to nchan) and `ch=2 buses=0..1`\n"
    "  7. panic -> silence\n"
    "\n"
    "Audio: the single multichannelsignal outlet feeds mc.dac~. Click inside\n"
    "the box and press Cmd-Return -> 440 Hz in the left channel, 550 Hz in\n"
    "the right (both buses of this instance).",
    [480, 320, 460, 200],
    1,
    0,
    [],
)

lines = []


def connect(src, outlet, dst, inlet=0):
    lines.append({"patchline": {"source": [src, outlet], "destination": [dst, inlet]}})


connect("obj-1", 0, "obj-2")  # loadbang -> open
for src in ("obj-2", "obj-3", "obj-4", "obj-5", "obj-6", "obj-7", "obj-8", "obj-9"):
    connect(src, 0, "obj-a")
# One multichannelsignal outlet (0) -> mc.dac~. post (2) / error (1) stay
# unconnected: scmax_post mirrors to the Max console directly.
connect("obj-a", 0, "obj-10")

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
