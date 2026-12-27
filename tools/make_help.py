#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# make_help.py — build external/help/scmax~.maxhelp by merging the two help
# patches vendored under upstream/: external/help/sc3~.maxhelp (engine) and
# external/sc_code/help/sc_code.maxhelp (editor).
#
# The merge is not a copy-paste: in scmax~ the editor and the engine are the
# same box, so every sc_code + sc3~ pair collapses into one scmax~, the eval
# outlet disappears, the outlet set shrinks to audio (multichannelsignal) /
# error / post, and `index` is internal (scmax_index_refresh). Each tab is
# transformed explicitly below; the script asserts on every box it expects,
# so a re-layout in the upstream helps fails loudly instead of shipping a stale help.
#
#   python3 tools/make_help.py
#
# Output: external/help/scmax~.maxhelp (JSON, 4-space indent, as Max writes).
# Run it after any change to the two source helps; the result is committed.

import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SC = os.path.join(ROOT, "upstream")
OUT = os.path.join(ROOT, "external", "help", "scmax~.maxhelp")


def load(path):
    with open(path) as f:
        return json.load(f)


# --- helpers -----------------------------------------------------------------

def tab(patcher, name):
    """Subpatcher of the top-level tab box named 'p <name>'."""
    for b in patcher["boxes"]:
        box = b["box"]
        if box.get("text") == "p " + name:
            return box["patcher"]
    raise AssertionError(f"tab 'p {name}' not found")


def box(sub, oid):
    for b in sub["boxes"]:
        if b["box"].get("id") == oid:
            return b["box"]
    raise AssertionError(f"box {oid} not found in tab")


def drop_box(sub, oid):
    """Remove a box and every line touching it."""
    sub["boxes"] = [b for b in sub["boxes"] if b["box"].get("id") != oid]
    sub["lines"] = [l for l in sub["lines"]
                    if l["patchline"]["source"][0] != oid
                    and l["patchline"]["destination"][0] != oid]


def line(sub, src, src_out, dst, dst_in):
    sub["lines"].append({"patchline": {"source": [src, src_out],
                                        "destination": [dst, dst_in]}})


def drop_line(sub, src, src_out, dst, dst_in):
    before = len(sub["lines"])
    sub["lines"] = [l for l in sub["lines"]
                    if not (l["patchline"]["source"] == [src, src_out]
                            and l["patchline"]["destination"] == [dst, dst_in])]
    assert len(sub["lines"]) == before - 1, f"line {src},{src_out}->{dst},{dst_in} not found"


def retarget(sub, src, src_out, dst, new_dst, new_dst_in=None):
    """Move a line to a different destination (same source)."""
    for l in sub["lines"]:
        if l["patchline"]["source"] == [src, src_out] and l["patchline"]["destination"][0] == dst:
            l["patchline"]["destination"] = [new_dst,
                                             new_dst_in if new_dst_in is not None
                                             else l["patchline"]["destination"][1]]
            return
    raise AssertionError(f"line {src},{src_out}->{dst} not found")


def rehome(sub, old_id, new_id):
    """Point every line touching old_id at new_id (source and destination).
    Lines that become self-loops (the old sc_code -> sc3~ eval wire) drop:
    in scmax~ the eval is internal."""
    for l in sub["lines"]:
        if l["patchline"]["source"][0] == old_id:
            l["patchline"]["source"][0] = new_id
        if l["patchline"]["destination"][0] == old_id:
            l["patchline"]["destination"][0] = new_id
    sub["lines"] = [l for l in sub["lines"]
                    if l["patchline"]["source"][0] != l["patchline"]["destination"][0]]


def set_src_outlet(sub, src, old_out, dst, new_out):
    """Change the source outlet of a line (outlet set shrank)."""
    for l in sub["lines"]:
        if l["patchline"]["source"] == [src, old_out] and l["patchline"]["destination"][0] == dst:
            l["patchline"]["source"] = [src, new_out]
            return
    raise AssertionError(f"line {src},{old_out}->{dst} not found")


def rename_sc3(box):
    """sc3~ newobj -> scmax~: 4 outlets (ch0, ch1, error, post) become
    3 (multichannelsignal audio, error, post)."""
    assert box["maxclass"] == "newobj" and box["text"].startswith("sc3~"), box
    box["text"] = box["text"].replace("sc3~", "scmax~", 1)
    box["numoutlets"] = 3
    box["outlettype"] = ["signal", "", ""]


def sc_code_to_scmax(sub, oid):
    """An sc_code editor box becomes the scmax~ box itself: same id and
    geometry, sample text preserved (sc_code_text -> scmax_text)."""
    b = box(sub, oid)
    assert b["maxclass"] == "sc_code", b
    if "sc_code_text" in b:
        b["scmax_text"] = b.pop("sc_code_text")
    for k in ("sc_code_caret", "sc_code_scroll", "indexfile", "snippets"):
        b.pop(k, None)
    b["maxclass"] = "newobj"
    b["text"] = "scmax~"
    b["numinlets"] = 1
    b["numoutlets"] = 3
    b["outlettype"] = ["signal", "", ""]
    b.setdefault("fontname", "Arial")
    b.setdefault("fontsize", 13.0)


def rename_texts(sub):
    """sc3~ -> scmax~ in every text/comment of the subpatcher."""
    for b in sub["boxes"]:
        if "text" in b["box"]:
            b["box"]["text"] = b["box"]["text"].replace("sc3~", "scmax~")


# --- sc3~ tabs ---------------------------------------------------------------

def fix_basic(sub):
    jsui = box(sub, "obj-1")
    assert jsui["maxclass"] == "jsui"
    jsui["jsarguments"][0] = "scmax~"
    # The editor box is the object now; the separate sc3~ box goes away.
    sc_code_to_scmax(sub, "obj-7")
    for m in ("obj-2", "obj-3", "obj-4", "obj-5"):  # open/close/info/panic
        retarget(sub, m, 0, "obj-8", "obj-7")
    drop_box(sub, "obj-8")  # also drops its two audio lines
    line(sub, "obj-7", 0, "obj-10", 0)  # audio (multichannel) -> ezdac~ inlet 0
    box(sub, "obj-9")["text"] = (
        "Outlets: left to right: audio (one multichannelsignal outlet, "
        "expanded to the channel count), error, post. \n"
        "The text also prints in the Max console.\n"
        "Wire the audio outlet to ezdac~ inlet 0: Max routes every channel.")
    box(sub, "obj-12")["text"] = (
        "scmax~ runs SuperCollider 3.14.1 inside Max. The editor and the engine "
        "are the same box: Cmd+Return evaluates the block around the caret, in "
        "place. The class library, the UGens and libsndfile travel inside the "
        ".mxo: no SuperCollider installation needed. Your Quarks and Extensions "
        "are compiled on top. Do not press Cmd+. in Max: it stops Max's "
        "scheduler. Use panic.\n\n"
        "Return auto-indents; brackets and quotes close themselves; Cmd+Z "
        "undoes. Right-click: Undo, Redo, Cut, Copy, Paste, Delete, Select "
        "All, Save to .scd, Load from .scd. Drop files from the Finder to "
        "insert their paths as strings. The text is saved with the patch.")
    rename_texts(sub)


def fix_buses(sub):
    drop_box(sub, "obj-3")  # sc_code editor (eval is internal now)
    drop_box(sub, "obj-4")
    for meter in ("obj-7", "obj-8", "obj-9", "obj-10"):  # per-channel meters
        drop_box(sub, meter)
    rename_sc3(box(sub, "obj-5"))
    rename_sc3(box(sub, "obj-6"))
    drop_line(sub, "obj-5", 1, "obj-11", 1)  # outlet 1 is error now
    drop_line(sub, "obj-6", 1, "obj-11", 1)
    rename_texts(sub)


def fix_control(sub):
    # The demo editor and the engine were two boxes; now one scmax~.
    sc_code_to_scmax(sub, "obj-3")
    rehome(sub, "obj-13", "obj-3")
    drop_box(sub, "obj-13")
    drop_line(sub, "obj-3", 1, "obj-14", 1)   # second audio outlet is gone
    set_src_outlet(sub, "obj-3", 2, "obj-15", 1)  # error: outlet 2 -> 1
    set_src_outlet(sub, "obj-3", 3, "obj-16", 2)  # post:  outlet 3 -> 2
    box(sub, "obj-20")["text"] = box(sub, "obj-20")["text"].replace(
        "/tmp/sc3_eval_last.scd", "/tmp/scmax_eval_last.scd")
    rename_texts(sub)


def fix_input(sub):
    sc_code_to_scmax(sub, "obj-4")
    rehome(sub, "obj-8", "obj-4")
    drop_box(sub, "obj-8")
    drop_line(sub, "obj-4", 1, "obj-9", 1)  # single audio outlet
    rename_texts(sub)


def fix_stopping(sub):
    sc_code_to_scmax(sub, "obj-3")
    rehome(sub, "obj-10", "obj-3")
    drop_box(sub, "obj-10")
    drop_line(sub, "obj-3", 1, "obj-11", 1)  # single audio outlet
    box(sub, "obj-12")["text"] = box(sub, "obj-12")["text"].replace(
        "From the sc_code editor", "From the scmax~ editor")
    rename_texts(sub)


# --- sc_code tabs ------------------------------------------------------------

def fix_themes(sub):
    sc_code_to_scmax(sub, "obj-16")
    rename_texts(sub)


def fix_call_aid(sub):
    sc_code_to_scmax(sub, "obj-6")
    drop_box(sub, "obj-4")  # `index` message: internal now
    drop_box(sub, "obj-7")  # separate sc3~ box
    drop_box(sub, "obj-8")  # ezdac~
    line(sub, "obj-2", 0, "obj-6", 0)  # open -> scmax~
    box(sub, "obj-5")["text"] = "2. the index writes itself when missing (engine open)"
    box(sub, "obj-11")["text"] = (
        "the index writes itself: when it is missing and the engine is open, "
        "scmax~ generates it automatically (once), and reuses it afterwards. "
        "The file is scmax~-index.txt, derived from the bundle path, shared "
        "by every scmax~; @indexfile points elsewhere. The editor only reads it.")
    rename_texts(sub)


def fix_snippets(sub):
    sc_code_to_scmax(sub, "obj-5")
    retarget(sub, "obj-4", 0, "obj-6", "obj-5")  # open
    retarget(sub, "obj-8", 0, "obj-6", "obj-5")  # panic
    drop_box(sub, "obj-6")  # separate sc3~ box
    drop_box(sub, "obj-7")  # ezdac~
    box(sub, "obj-2")["text"] = (
        "snippets ~/Documents/Max 9/Packages/scmax/examples/scmax-snippets.txt")
    box(sub, "obj-1")["text"] = box(sub, "obj-1")["text"].replace(
        "examples/sc_code-snippets.txt", "examples/scmax-snippets.txt")
    rename_texts(sub)


def fix_files(sub):
    sc_code_to_scmax(sub, "obj-6")
    rename_texts(sub)


def main():
    engine = load(os.path.join(SC, "external", "help", "sc3~.maxhelp"))
    editor = load(os.path.join(SC, "external", "sc_code", "help", "sc_code.maxhelp"))

    patcher = engine["patcher"]
    fix_basic(tab(patcher, "basic"))
    fix_buses(tab(patcher, "buses"))
    fix_control(tab(patcher, "control"))
    fix_input(tab(patcher, "input"))
    fix_stopping(tab(patcher, "stopping"))

    # Editor tabs come after the engine tabs; the editor 'basic' tab is
    # redundant (its content was folded into the engine 'basic' tab).
    template = copy.deepcopy(patcher["boxes"][0]["box"])
    for name, fix in (("themes", fix_themes), ("call aid", fix_call_aid),
                      ("snippets", fix_snippets), ("files", fix_files)):
        sub = copy.deepcopy(tab(editor["patcher"], name))
        fix(sub)
        tab_box = copy.deepcopy(template)
        tab_box["text"] = "p " + name
        tab_box["patcher"] = sub
        patcher["boxes"].append({"box": tab_box})

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(engine, f, indent=4)
        f.write("\n")
    print(f"wrote {OUT} ({len(patcher['boxes'])} tabs)")


if __name__ == "__main__":
    main()
