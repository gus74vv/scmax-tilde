#!/usr/bin/env python3
"""Generate external/scmax.cpp for the scmax~ spike.

Snapshot merge from upstream/ (vendored copies of sc3-tilde @ e67ee56):
  * editor:  upstream/external/sc_code/sc_code.cpp, renamed sc_code -> scmax~,
    outlet eval replaced by a direct Sc3Engine eval.
  * engine:  the body of upstream/external/sc3_tilde.cpp (everything between the
    class declaration and sc3_new), renamed sc3 -> scmax, dropped into the
    same translation unit after the t_scmax struct. sc3_new/sc3_free/ext_main
    are NOT taken: scmax_new/free/ext_main are the editor's, extended with the
    engine init/teardown.

Run:  python3 tools/gen_scmax.py
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SC = ROOT / "upstream" / "external"
OUT = ROOT / "external" / "scmax.cpp"


def patch(text, old, new, count=1):
    """Replace exactly `count` occurrences; fail loudly if the anchor drifted."""
    found = text.count(old)
    if found != count:
        raise AssertionError(f"patch anchor found {found}, expected {count}: {old[:120]!r}")
    return text.replace(old, new, count)


def patch_all(text, old, new):
    """Replace every occurrence (global renames); fail if the anchor is gone."""
    if old not in text:
        raise AssertionError(f"patch_all anchor not found: {old[:120]!r}")
    return text.replace(old, new)


# IDE editor themes (sc_ide_conf.yaml) -> external/ide_themes.h, first.
subprocess.run([sys.executable, str(ROOT / "tools" / "gen_ide_themes.py")], check=True)

editor = (SC / "sc_code" / "sc_code.cpp").read_text()
engine_src = (SC / "sc3_tilde.cpp").read_text().splitlines(keepends=True)

# --- engine section: from the pump forward declarations to just before
# sc3_new. Both ends are anchored on declarations, not line numbers:
# insertions in the upstream snapshot (e.g. e67ee56's help lines) would otherwise
# truncate the last function of the section.
_pump_at = next(i for i, ln in enumerate(engine_src)
                if ln.startswith("static void sc3_pump_start"))
assert engine_src[_pump_at + 1].startswith("static void sc3_pump_stop")
_start = _pump_at - 1 if engine_src[_pump_at - 1].lstrip().startswith("/*") else _pump_at
_new_at = next(i for i, ln in enumerate(engine_src)
               if ln.startswith("static void *sc3_new"))
engine = "".join(engine_src[_start:_new_at])
engine = patch_all(engine, "t_sc3", "t_scmax")
engine = re.sub(r"\bsc3_", "scmax_", engine)
engine = patch_all(engine, "SC3_TILDE_VERSION", "SCMAX_VERSION")
engine = patch_all(engine, "sc3~", "scmax~")
engine = patch_all(engine, "((t_pxobject *)x)", "((t_pxjbox *)x)")
# `bang` must not dump twice: scmax_open already dumps on the attach path
# (and the boot path dumps once at ready, in scmax_flush), so the
# unconditional report_status fired a second, stale `booting` dump.
engine = patch(engine, 
    "\tif (!x->opened || Sc3Engine::instance().status().failed)\n"
    "\t\tscmax_open(x);\n"
    "\tscmax_report_status(x);",
    "\tif (!x->opened || Sc3Engine::instance().status().failed)\n"
    "\t\tscmax_open(x); /* attach dumps; boot dumps once at ready */\n"
    "\telse\n"
    "\t\tscmax_report_status(x);", 1)

# perf/lazy-zero (diagnostic): `info` also reports the history size and the
# largest cursor lag seen, so the histFrames 4096 -> 1024/512 decision can be
# made from measured drift instead of from the underruns count alone.
engine = patch(engine,
    '\tscmax_post(x, "  3.5: ch=%ld buses=%ld..%ld (of %ld served) underruns=%ld",\n'
    '\t         x->nchan, x->busoff, x->busoff + x->nchan - 1, eng.servedBuses(),\n'
    '\t         eng.underruns());',
    '\tscmax_post(x, "  3.5: ch=%ld buses=%ld..%ld (of %ld served) underruns=%ld histFrames=%ld maxLag=%ld",\n'
    '\t         x->nchan, x->busoff, x->busoff + x->nchan - 1, eng.servedBuses(),\n'
    '\t         eng.underruns(), eng.histFrames(), eng.maxLagSamples());', 1)

# P1-9: scmax_flush runs every 100 ms per instance. The transition check and
# the stuck watchdog only need atomics; the full status() (outMtx + strings)
# is fetched once, inside the transition block, for versionNote / error /
# degradeReport. The watchdog then reads the light snapshot.
_old = (
    "\t\tSc3Engine &eng = Sc3Engine::instance();\n"
    "\t\tSc3EngineStatus st = eng.status();\n"
    "\t\tconst int now = st.ready ? 2 : (st.failed ? 3 : (st.booting ? 1 : 0));\n"
    "\t\tif (now != x->boot_seen) {\n"
    "\t\t\tx->boot_seen = now;")
assert engine.count(_old) == 1, "P1-9 flush patch anchor not found"
engine = patch(engine, 
    _old,
    "\t\tSc3Engine &eng = Sc3Engine::instance();\n"
    "\t\tconst Sc3EngineStatusLight lt = eng.statusLight();\n"
    "\t\tconst int now = lt.ready ? 2 : (lt.failed ? 3 : (lt.booting ? 1 : 0));\n"
    "\t\tif (now != x->boot_seen) {\n"
    "\t\t\tSc3EngineStatus st = eng.status(); /* full status: once per transition */\n"
    "\t\t\tx->boot_seen = now;", 1)
for _old, _new in (
    ("\t\tif (st.stuck) {", "\t\tif (lt.stuck) {"),
    ("std::to_string(st.busyMs / 1000)", "std::to_string(lt.busyMs / 1000)"),
    ("} else if (st.busyMs == 0) {", "} else if (lt.busyMs == 0) {")):
    assert engine.count(_old) == 1, f"P1-9 watchdog patch anchor not found: {_old!r}"
    engine = patch(engine, _old, _new, 1)

# @postraw: the `post` outlet emits plain symbols (no `post` selector) with
# the `-> ` result marker stripped, for routing data to other Max objects
# without [route]/[regexp]. The Max console is untouched (scmax_console_mirror
# still gets the original text). Only the `post` outlet; `error` is unchanged.
engine = patch(engine,
    "static void scmax_emit(t_scmax *x, void *outlet, const char *selector, const char *text)\n"
    "{\n\tif (!outlet || !text)\n\t\treturn;\n\tscmax_emit_text(outlet, selector, std::string(text));\n}",
    "/* @postraw: drop the `-> ` result marker sclang puts at the start of a line\n"
    " * (interpretPrintCmdLine) so the outlet carries the value alone. */\n"
    "static std::string scmax_strip_result_marks(const std::string &text)\n"
    "{\n\tstd::string out;\n\tout.reserve(text.size());\n\tsize_t pos = 0;\n"
    "\twhile (pos < text.size()) {\n"
    "\t\tsize_t nl = text.find('\\n', pos);\n"
    "\t\tsize_t end = nl == std::string::npos ? text.size() : nl;\n"
    "\t\tif (end - pos >= 3 && text.compare(pos, 3, \"-> \") == 0)\n"
    "\t\t\tpos += 3; /* skip the marker, keep the rest of the line */\n"
    "\t\tout.append(text, pos, end - pos);\n"
    "\t\tif (nl != std::string::npos)\n\t\t\tout.push_back('\\n');\n"
    "\t\tpos = end + 1;\n\t}\n\treturn out;\n}\n\n"
    "static void scmax_emit_plain(void *outlet, const std::string &text)\n"
    "{\n\t/* Selector-less: one symbol per chunk, exactly like scmax_emit_text\n"
    "\t * but with outlet_list (outlet_anything needs a real selector —\n"
    "\t * NULL segfaults in typedmess_lookup_quiet). No `post` to route. */\n"
    "\tif (!outlet || text.empty())\n\t\treturn;\n\tsize_t pos = 0;\n"
    "\twhile (pos < text.size()) {\n"
    "\t\tsize_t end = pos + kMaxChunk;\n"
    "\t\tif (end < text.size()) {\n"
    "\t\t\tsize_t nl = text.rfind('\\n', end);\n"
    "\t\t\tif (nl != std::string::npos && nl >= pos)\n\t\t\t\tend = nl + 1;\n"
    "\t\t} else {\n\t\t\tend = text.size();\n\t\t}\n"
    "\t\tchar buf[kMaxChunk + 1];\n\t\tsize_t n = end - pos;\n"
    "\t\tstd::memcpy(buf, text.data() + pos, n);\n\t\tbuf[n] = '\\0';\n"
    "\t\tt_atom a;\n\t\tatom_setsym(&a, gensym(buf));\n"
    "\t\toutlet_list(outlet, NULL, 1, &a);\n\t\tpos = end;\n\t}\n}\n\n"
    "/* Text through an outlet as a symbol (`post <text>` / `error <text>`).\n"
    " * With @postraw 1, the `post` outlet instead emits plain symbols (no\n"
    " * selector) with the `-> ` result marker stripped — the Max console is\n"
    " * untouched either way (it is fed by scmax_console_mirror). */\n"
    "static void scmax_emit(t_scmax *x, void *outlet, const char *selector, const char *text)\n"
    "{\n\tif (!outlet || !text)\n\t\treturn;\n"
    "\tif (x->postraw && outlet == x->out_post) {\n"
    "\t\tscmax_emit_plain(outlet, scmax_strip_result_marks(text));\n\t\treturn;\n\t}\n"
    "\tscmax_emit_text(outlet, selector, std::string(text));\n}", 1)
assert 'scmax_strip_result_marks' in engine and 'scmax_emit_plain' in engine, "@postraw emit patch not added"

# --- editor part -------------------------------------------------------------
t = editor

# Header: spike, not sc_code.
t = patch(t, "/* sc_code.cpp — S1: the Max object `sc_code` (in-patch code editor for `sc3~`).",
              "/* scmax.cpp — SPIKE: the Max object `scmax~` (editor + engine in one box).\n"
              " * Generated by tools/gen_scmax.py from upstream/ (snapshot merge).")
t = patch(t, """ *   - evaluation: emits `eval <code>` (ONE symbol) to the `sc3~` of the patch.
 *
 * Hard project rule: `sc_code` NEVER touches the engine. It only speaks through the
 * outlet, with patchable messages, just like `[message]` but with no parser in
 * between.""",
              """ *   - evaluation: DIRECT call to Sc3Engine (no outlet, no `sc3~` in the
 *     patch). The engine half of this file is the body of `sc3_tilde.cpp`.""")
t = patch(t, '#define SC_CODE_VERSION "0.9.14"', '#define SCMAX_VERSION "0.3.0"')
t = patch(t, '#define SC_TITLE_TEXT "sclang"', '#define SC_TITLE_TEXT "SCLang"')
# Auto-generate the index when missing (merged object: the engine is in-process,
# unlike sc_code which could only emit through the outlet). State field + init.
t = patch(t, "\tlong index_warned;          /* the \"never generated\" notice goes once per object */",
              "\tlong index_warned;          /* the \"never generated\" notice goes once per object */\n"
              "\tlong index_auto_requested;  /* 1 once auto-generation was emitted (engine open) */\n"
              "\tdouble index_check_ms;      /* last scmax_index_refresh stat (0 = never; 1 Hz throttle) */")
t = patch(t, "\tx->index_warned = 0;", "\tx->index_warned = 0;\n\tx->index_auto_requested = 0;\n\tx->index_check_ms = 0.;")
# P1-8: throttle the stamp check to 1 Hz inside scmax_index_refresh so paint
# (every keystroke / blink), completion and Tab share one stat per second;
# the parse itself already only runs when mtime/size changed. The 1 Hz
# strip_tick calls it explicitly, so idle instances still notice a new dump.
t = patch(t, " * asynchronously and nothing in `sc_code` waits for it). The stamp is `stat`ed on every\n"
              " * paint — two syscalls, cheaper than a timer and it can never leave the bar stale —\n"
              " * and the 1,16 MB file is parsed ONLY when mtime/size changed (once per regeneration,",
              " * asynchronously and nothing in `sc_code` waits for it). The stamp is `stat`ed at most\n"
              " * once per second (throttled by index_check_ms, shared by paint / completion / Tab) —\n"
              " * and the 1,16 MB file is parsed ONLY when mtime/size changed (once per regeneration,", 1)
# (pre-rename: sc_code_ names here; the re.sub below makes them scmax_.)
t = patch(t, "static void sc_code_index_refresh(t_sc_code *x) {\n\tif (!x->callaid || !x->index)\n\t\treturn;",
              "static void sc_code_index_refresh(t_sc_code *x) {\n\tif (!x->callaid || !x->index)\n\t\treturn;\n"
              "\tconst double now = sc_code_now_ms();\n"
              "\tif (x->index_check_ms > 0. && now - x->index_check_ms < 1000.)\n\t\treturn; /* < 1 Hz: no stat */\n"
              "\tx->index_check_ms = now;", 1)
assert 'index_check_ms' in t and 'now - x->index_check_ms < 1000.' in t, 'P1-8 throttle not wired'
# P1-4/5/6 (dea0d43, previously hand-edited into the generated file):
# keep them in the generator so regeneration does not lose them.
# WrapCache: invalidate from the first touched line, like the highlight cache.
t = patch(t, "\tx->hl.invalidate_from(line_before < line_after ? line_before : line_after);",
              "\tconst int first = line_before < line_after ? line_before : line_after;\n"
              "\tx->hl.invalidate_from(first);\n\tx->wraps.invalidate_from(first);", 1)
# Completion: below the prefix threshold, do not pay the full document scan of sync.
t = patch(t, "\tx->completer->sync(text, x->buf->revision());",
              "\t/* Below the threshold there is nothing to suggest (`suggest` would say so\n"
              "\t * anyway): do not pay the full document scan of `sync` for it. The pool\n"
              "\t * stays stale until a keystroke reaches `min_prefix`, which is when it\n"
              "\t * matters. */\n"
              "\tif (!sc_code::Completer::prefix_ok(text, x->buf->caret(), min_prefix)) {\n"
              "\t\tsc_code_compl_close(x);\n\t\treturn false;\n\t}\n"
              "\tx->completer->sync(text, x->buf->revision());", 1)
# Completion cache key: `compl_receiver` must start as a SENTINEL, not "":
# sc_code_compl_receiver returns "" for every context without a dot, so an
# empty initial value made the first keystroke compare equal and
# `set_external(class_names())` never ran — the external pool stayed empty
# until the user typed a dot after an uppercase identifier and deleted it.
# Same for the ⌃Space toggle: clearing to "" did not force a refresh either.
t = patch(t, "\tx->completer = new sc_code::Completer();\n\tx->compl_open = 0;",
              "\tx->completer = new sc_code::Completer();\n"
              "\tx->compl_receiver = \"\\x01\"; /* sentinel, not a receiver: forces set_external on the first keystroke */\n"
              "\tx->compl_open = 0;")
t = patch(t, "\tx->compl_receiver.clear(); /* fresh candidate source for this caret */",
              "\tx->compl_receiver = \"\\x01\"; /* sentinel: force a fresh candidate source for this caret */")
# ...and do not cache the receiver when there is no index yet: otherwise a
# refresh that ran before the dump was loaded pins the key to "" and the
# pool is never rebuilt when the index finally arrives.
t = patch(t, "\t\tx->compl_receiver = receiver;\n\t\tconst bool have_index = x->index && x->index->entries() > 0;",
              "\t\tconst bool have_index = x->index && x->index->entries() > 0;\n"
              "\t\tif (have_index) /* no index yet: keep the old key so the next keystroke retries */\n"
              "\t\t\tx->compl_receiver = receiver;")
# Indent: read the Highlight cache instead of re-lexing the document.
t = patch(t, "const int level = sc_code::indent_level_at_offset(buf.text(), buf.caret());",
              "const int level = sc_code::indent_level_at_hl(\n\t\t\t\tx->hl, buf, buf.line_of_offset(buf.caret()), buf.col_of_offset(buf.caret()));", 1)
t = patch(t, "sc_code::indent_levels_for_range(buf.text(), first, last)",
              "sc_code::indent_levels_for_range_hl(x->hl, buf, first, last)", 1)
t = patch(t, "const sc_code::LineIndent li = sc_code::indent_for_line_at_offset(buf.text(), buf.caret());",
              "const sc_code::LineIndent li = sc_code::indent_for_line_hl(x->hl, buf, line);", 1)
assert 'x->wraps.invalidate_from(first)' in t and 'Completer::prefix_ok' in t, 'P1-5/6 not wired'
assert 'indent_level_at_hl' in t and 'indent_levels_for_range_hl' in t and 'indent_for_line_hl' in t, 'P1-4 not wired'
# In scmax_index_refresh: generate automatically when the file is missing and
# the engine is open (once); keep the `index` message as manual override.
t = patch(t, "\t\t/* Never generated: ONE notice per object (the index is shared by the whole\n"
              "\t\t * installation, so generating it from any `sc_code` fixes this one too). */",
              "\t\t/* Never generated. scmax~ has the engine in-process (sc_code could not\n"
              "\t\t * do this): generate it ourselves, once, when the engine is open. */")
t = patch(t, "\t\tif (!x->index_warned) {\n"
              "\t\t\tx->index_warned = 1;\n"
              "\t\t\tobject_post((t_object *)x, \"call aid: no index yet — send `index` to write %s\",\n"
              "\t\t\t\t\t\tpath.c_str());\n"
              "\t\t}", 
              "\t\tif (!x->index_auto_requested && x->opened && Sc3Engine::instance().isReady()) {\n"
              "\t\t\tx->index_auto_requested = 1;\n"
              "\t\t\tobject_post((t_object *)x, \"call aid: no index yet — generating %s automatically\", path.c_str());\n"
              "\t\t\tSc3Engine::instance().eval(sc_code::index_generator_code(path));\n"
              "\t\t} else if (!x->index_warned) {\n"
              "\t\t\tx->index_warned = 1;\n"
              "\t\t\tobject_post((t_object *)x, \"call aid: no index yet — open the engine to write %s\", path.c_str());\n"
              "\t\t}")

# Includes for the engine half.
t = patch(t, '#include "jgraphics.h"',
              '#include "jgraphics.h"\n#include "z_dsp.h" /* dsp64 for a jbox: t_pxjbox */\n\n'
              '#include <algorithm>\n#include <atomic>\n#include <cstdarg>\n#include <filesystem>\n#include <vector>\n\n'
              '#include "Sc3Engine.h"')

# Renames (word-boundary so `sc_code::` namespace of the helpers is untouched).
t = re.sub(r"\bsc_code_", "scmax_", t)
t = re.sub(r"\bt_sc_code\b", "t_scmax", t)
t = re.sub(r"\bs_sc_code_class\b", "s_scmax_class", t)
t = re.sub(r"\bSC_CODE_VERSION\b", "SCMAX_VERSION", t)
t = patch(t, 'class_new("sc_code"', 'class_new("scmax~"')
# ("sc_code_text" / "_caret" / "_scroll" are already renamed by the
# `sc_code_` re.sub above; only the hyphenated index file needs this.)
t = patch_all(t, "sc_code-index.txt", "scmax~-index.txt")

# UI dsp object: first field t_pxjbox, jbox access through (t_jbox *)x.
t = patch(t, "\tt_jbox j_box;", "\tt_pxjbox j_box;               /* must be the first field (dsp) */")
t = patch_all(t, "&x->j_box", "(t_jbox *)x")
t = patch(t, "x->j_box.b_firstin", "x->j_box.z_box.b_firstin")

# Engine fields (from t_sc3, minus the pxobject header).
engine_fields = """
	/* --- engine (from sc3~; first field is the pxjbox above) ---------------- */
	long nchan;          /* audio channels (outlets) = consecutive buses */
	long busoff;         /* base bus of THIS instance (busoff .. busoff+nchan-1) */
	long port;           /* World UDP port. 0 = auto */
	long allowscversion; /* 1 = accept an SC install with another minor version */
	Sc3AudioCursor cur;  /* read position in the World stream */
	void *out_post;      /* text outlet (rightmost) */
	void *out_err;       /* text outlet */
	double sr;           /* DSP chain sample rate, refreshed in dsp64 */
	double sr_warned;
	long maxvec;
	void *clock;         /* post/error flush (main thread) */
	void *stop_clock;    /* deferred SC stop (main thread) */
	void *pump_clock;    /* advances the World with DSP off (main thread) */
	int pump_running;
	int pending_stop;    /* 0 = none, 1 = panic, 2 = hardstop, 3 = freeall */
	std::atomic<int> opened;
	int boot_seen;
	int console_on;
	long postraw;        /* 1 = `post` outlet emits plain symbols, `-> ` stripped */
	long ins;
	int created;
	int input_claimed;
	int input_conn[16];
	int input_warned;
	std::atomic<float> gain_target;
	float gain;
	std::atomic<float> outPeak;
	std::atomic<long> dspBlocks;
	std::atomic<long> dspNumouts;
	std::atomic<unsigned> dspNulls;
	int stuck_warned;
"""
t = patch(t, "\tt_pxjbox j_box;               /* must be the first field (dsp) */",
              "\tt_pxjbox j_box;               /* must be the first field (dsp) */" + engine_fields, 1)

# No eval outlet any more.
t = patch(t, "\tvoid *out_eval;             /* outlet: eval <code> (ONE symbol, multiline) */\n", "")
t = patch(t, "\tx->out_eval = outlet_new((t_object *)x, NULL);\n", "")

# Editor eval + index: direct engine calls (both used to emit `eval` via outlet).
_out, _seen = [], 0
for _ln in t.splitlines(keepends=True):
    if 'outlet_anything(x->out_eval, gensym("eval")' in _ln:
        _seen += 1
        assert _out[-1].strip().startswith("atom_setsym") and _out[-2].strip() == "t_atom a;"
        _out = _out[:-2]
        if _seen == 1:
            _out.append("\t/* Direct engine eval via scmax_dispatch_eval (was: outlet `eval` to sc3~). */\n")
            _out.append('\tif (!scmax_eval_guard(x, "eval"))\n')
            _out.append("\t\treturn;\n")
            _out.append("\tscmax_dispatch_eval(x, code, true, true);\n")
        else:
            _out.append('\tif (scmax_require_engine(x, "index"))\n')
            _out.append("\t\tSc3Engine::instance().eval(code);\n")
    elif 'outlet_anything(x->out_eval, gensym("panic")' in _ln:
        _out.append("\t\tscmax_panic(x);\n")
    else:
        _out.append(_ln)
assert _seen == 2, f"expected 2 outlet eval sites, got {_seen}"
t = "".join(_out)
# Keyboard panic: drop the bare `object_post "panic"` — scmax_panic already
# notes the detailed line ("panic: CmdPeriod.run ..."), so the bare one was
# a duplicate. Message `panic`/`stop` go straight to scmax_panic too.
t = patch(t, "\tif (panic_key) {\n\t\tobject_post((t_object *)x, \"panic\");\n\t\tscmax_panic(x);",
              "\tif (panic_key) {\n\t\tscmax_panic(x); /* notes the detailed line */", 1)
# Engine section goes right after the struct (before the evaluation section),
# so the editor code can call scmax_require_engine / scmax_panic / ... .
marker = "static t_class *s_scmax_class = NULL;"
assert marker in t
t = patch(t, marker, marker + "\n\nstatic const double kFadeSeconds = 0.008;\nstatic const double kStopDelayMs = 40.0; /* > kFadeSeconds, with margin */\n\n/* --- engine half (sc3_tilde.cpp body, renamed) ------------------ */\n" + engine, 1)

# --- Single multichannel audio outlet -------------------------------------
# One `multichannelsignal` outlet instead of n `signal` outlets: Max expands
# it to nchan slots (multichanneloutputs below), so perform64 still receives
# numouts=nchan and outs[ch]. Outlet order: audio (leftmost), then error,
# then post. assist and the perform comment are updated to match.
t = patch(t, """\t} else {
\t\t// Issue #1 item 10: audio = 0 … n-1, then error = n, post = n+1.
\t\tconst long n = x->nchan;
\t\tif (a >= 0 && a < n)
\t\t\tsnprintf(s, 256, "audio ch%ld (signal, bus %ld)", a, x->busoff + a);
\t\telse if (a == n)
\t\t\tsnprintf(s, 256, "error (text)");
\t\telse if (a == n + 1)
\t\t\tsnprintf(s, 256, "post / SC console (text)");
\t\telse
\t\t\tsnprintf(s, 256, "outlet %ld", a);
\t}""", """\t} else {
\t\t// Single multichannelsignal outlet (expanded to nchan by Max):
\t\t// audio = 0, error = 1, post = 2.
\t\tif (a == 0)
\t\t\tsnprintf(s, 256, "audio (multichannelsignal, %ld ch, buses %ld..%ld)",
\t\t\t         x->nchan, x->busoff, x->busoff + x->nchan - 1);
\t\telse if (a == 1)
\t\t\tsnprintf(s, 256, "error (text)");
\t\telse if (a == 2)
\t\t\tsnprintf(s, 256, "post / SC console (text)");
\t\telse
\t\t\tsnprintf(s, 256, "outlet %ld", a);
\t}""", 1)
assert 'audio (multichannelsignal' in t, 'assist outlet branch not rewritten'
# Channel count for the multichannel outlet (Max SDK: api_19_mc.h).
assert 'static void scmax_assist(t_scmax *x, void *b, long m, long a, char *s)' in t
t = patch(t, 'static void scmax_assist(t_scmax *x, void *b, long m, long a, char *s)', """static long scmax_multichanneloutputs(t_scmax *x, long outletindex)
{
\t(void)outletindex; /* one multichannelsignal outlet */
\treturn x->nchan;
}

static void scmax_assist(t_scmax *x, void *b, long m, long a, char *s)""", 1)
assert 'static long scmax_multichanneloutputs' in t
t = patch(t, """\t/* Issue #1 item 10: for the patch cords, channel `ch` IS outlet `ch`, and the
\t   outlets were created post, error, ch(n-1) … ch0 (each new outlet goes to the
\t   LEFT, so the visual order ends up ch0, ch1, …, error, post). `outs[]` follows
\t   that visual order, so the descending creation is exactly what puts channel
\t   `ch` in `outs[ch]`: no mirror here (issue #4 measured that the earlier
\t   `outs[nch-1-ch]` swapped the stereo channels). */""", """\t/* Single `multichannelsignal` outlet: Max expands it to `nchan` slots
\t   (see scmax_multichanneloutputs), so channel `ch` is `outs[ch]` — no
\t   mirror here (issue #4 measured that the earlier `outs[nch-1-ch]`
\t   swapped the stereo channels). */""", 1)
assert 'Single `multichannelsignal` outlet' in t, 'perform comment not updated'

# --- Single pass in perform64: gain ramp + peak -----------------------------
# Upstream runs two full nch x sampleframes sweeps (ramp, then peak). Merge
# them: the ramp advances once per sample frame (shared by all channels, as
# before) and the peak is taken on the value actually written, post-gain.
# When `pull` failed the buffers are already zeroed, so only the scalar ramp
# advances and no buffer is touched (peak stays 0, as over the zeroed buffers).
t = patch(t, """\t// There is a single gain ramp for all channels (the fade belongs to the
\t// object, not to a channel). The target is set by main (panic → 0, eval → 1).
\tfor (long i = 0; i < sampleframes; i++) {
\t\tif (g < target) {
\t\t\tg += step;
\t\t\tif (g > target)
\t\t\t\tg = target;
\t\t} else if (g > target) {
\t\t\tg -= step;
\t\t\tif (g < target)
\t\t\t\tg = target;
\t\t}
\t\tif (g != 1.0f)
\t\t\tfor (long ch = 0; ch < nch; ++ch)
\t\t\t\touts[ch][i] *= (double)g;
\t}
\tx->gain = g;

\t/* Diagnostic for `info`: the peak of what actually left the object. It is the
\t   one number that splits "the engine no longer produces audio" from "the audio
\t   leaves the object and something downstream eats it" (a live.gain~ slider at
\t   -inf, an ezdac~ switched off). */
\t{
\t\tfloat pk = 0.0f;
\t\tfor (long ch = 0; ch < nch; ++ch) {
\t\t\tconst double *o = outs[ch];
\t\t\tfor (long i = 0; i < sampleframes; ++i) {
\t\t\t\tconst double a = o[i] < 0.0 ? -o[i] : o[i];
\t\t\t\tif (a > pk)
\t\t\t\t\tpk = (float)a;
\t\t\t}
\t\t}
\t\tx->outPeak.store(pk, std::memory_order_relaxed);
\t\tx->dspBlocks.store(x->dspBlocks.load(std::memory_order_relaxed) + 1,
\t\t                   std::memory_order_relaxed);
\t}""", """\t// Single pass: gain ramp + peak. The ramp advances once per sample frame
\t// (shared by all channels, as before) and the peak is taken on the value
\t// actually written, post-gain. When `pull` failed the buffers are already
\t// zeroed: only the scalar ramp advances, no buffer traffic.
\tfloat pk = 0.0f;
\tfor (long i = 0; i < sampleframes; i++) {
\t\tif (g < target) {
\t\t\tg += step;
\t\t\tif (g > target)
\t\t\t\tg = target;
\t\t} else if (g > target) {
\t\t\tg -= step;
\t\t\tif (g < target)
\t\t\t\tg = target;
\t\t}
\t\tif (ok) {
\t\t\tfor (long ch = 0; ch < nch; ++ch) {
\t\t\t\tdouble v = outs[ch][i];
\t\t\t\tif (g != 1.0f) {
\t\t\t\t\tv *= (double)g;
\t\t\t\t\touts[ch][i] = v;
\t\t\t\t}
\t\t\t\tconst double a = v < 0.0 ? -v : v;
\t\t\t\tif (a > pk)
\t\t\t\t\tpk = (float)a;
\t\t\t}
\t\t}
\t}
\tx->gain = g;

\t/* Diagnostic for `info`: the peak of what actually left the object. It is the
\t   one number that splits "the engine no longer produces audio" from "the audio
\t   leaves the object and something downstream eats it" (a live.gain~ slider at
\t   -inf, an ezdac~ switched off). */
\t{
\t\tx->outPeak.store(pk, std::memory_order_relaxed);
\t\tx->dspBlocks.store(x->dspBlocks.load(std::memory_order_relaxed) + 1,
\t\t                   std::memory_order_relaxed);
\t}""", 1)
assert 'Single pass: gain ramp + peak' in t, 'perform64 single pass not applied'
assert 'const double *o = outs[ch];' not in t, 'perform64 peak sweep still present'

# --- Tab with a selection: reindent the range from the syntax ------------
# Port of ../sc feature/tab-reindent-selection (4afb00d + aa9971b), not in
# the ee05295 snapshot: the core (sc_buffer/sc_indent) was applied verbatim
# to external/; here only the sc_code.cpp handler, renamed to scmax.
# Without this, Tab with a selection falls into insert_tab and deletes it.
# Idempotent like the K_TAB patch below: ../sc HEAD already carries this.
if 'buf.has_selection() ? buf.selection_start() : buf.caret()' not in t:
    t = patch(t, """\t/* The edit (if any) can touch lines from here on: the highlight cache is
\t * invalidated at the end, with the minimum between this line and the final
\t * caret line. */
\tconst int line_before = buf.line_of_offset(buf.caret());""", """\t/* The edit (if any) can touch lines from here on: the highlight cache is
\t * invalidated at the end, with the minimum between this line and the final
\t * caret line. With a selection the edit can reach lines ABOVE the caret
\t * (Tab reindenting the range, paste over a selection), so the first line
\t * that can be touched is the one of `selection_start`, not the caret's:
\t * invalidating from the caret line alone leaves stale token columns above
\t * and paint draws the text shifted. */
\tconst int line_before = buf.line_of_offset(buf.has_selection() ? buf.selection_start() : buf.caret());""", 1)
assert 'buf.has_selection() ? buf.selection_start() : buf.caret()' in t, 'line_before not updated'
# Idempotent: ../sc HEAD (feature/tab-reindent-selection) already carries
# this handler verbatim, so only patch when the snapshot lacks it.
if 'With a selection, Tab reindents the whole range' not in t:
    _old_tab = """\t\tif (x->readonly)
\t\t\treturn 1;
\t\tif (shift) {
\t\t\tbuf.outdent((int)x->tabwidth);"""
    assert t.count(_old_tab) == 1, 'K_TAB anchor not unique'
    t = patch(t, _old_tab, """\t\tif (x->readonly)
\t\t\treturn 1;
\t\t/* With a selection, Tab reindents the whole range from the syntax
\t\t * (IDE `indent()` over startBlock..endBlock, one undo step) and
\t\t * ⇧Tab outdents it; it never replaces the selection with spaces.
\t\t * A selection ending at column 0 does not pull in the next line. */
\t\tif (buf.has_selection()) {
\t\t\tconst int first = buf.line_of_offset(buf.selection_start());
\t\t\tint end = buf.selection_end();
\t\t\tif (end > buf.selection_start() && buf.col_of_offset(end) == 0)
\t\t\t\t--end;
\t\t\tconst int last = buf.line_of_offset(end);
\t\t\tif (shift) {
\t\t\t\tbuf.outdent_range(first, last, (int)x->tabwidth);
\t\t\t} else {
\t\t\t\tconst std::vector<sc_code::LineIndent> levels =
\t\t\t\t\tsc_code::indent_levels_for_range(buf.text(), first, last);
\t\t\t\tstd::vector<std::string> indents;
\t\t\t\tfor (size_t i = 0; i < levels.size(); ++i) {
\t\t\t\t\tif (levels[i].apply) {
\t\t\t\t\t\tindents.push_back(sc_code::indent_string(levels[i].level, (int)x->tabwidth));
\t\t\t\t\t} else {
\t\t\t\t\t\t/* apply == false: keep the line's current leading whitespace. */
\t\t\t\t\t\tconst std::string lt = buf.line_text(first + (int)i);
\t\t\t\t\t\tsize_t k = 0;
\t\t\t\t\t\twhile (k < lt.size() && (lt[k] == ' ' || lt[k] == '\\t'))
\t\t\t\t\t\t\t++k;
\t\t\t\t\t\tindents.push_back(lt.substr(0, k));
\t\t\t\t\t}
\t\t\t\t}
\t\t\t\tbuf.reindent_range(first, last, indents);
\t\t\t}
\t\t\tbreak;
\t\t}
\t\tif (shift) {
\t\t\tbuf.outdent((int)x->tabwidth);""", 1)
assert 'indent_levels_for_range' in t and 'reindent_range' in t, 'K_TAB selection branch not added'

# --- Post-merge cleanup --------------------------------------------------
# Shared eval entry-point helpers (editor + `eval`/`send`/`set`/`evalfile`
# messages all repeated require/stuck/cancel/gain/eval). Inserted before
# scmax_send; scmax_ctx_setup is forward-declared here.
_helpers = '''/* Shared guard for every eval entry point: engine open (attaching if the
   World is already up) and sclang not stuck inside a previous eval. */
static bool scmax_eval_guard(t_scmax *x, const char *what)
{
\treturn scmax_require_engine(x, what) && !scmax_engine_stuck(x, what);
}

/* Shared tail for every eval entry point. `fadeIn` cancels a pending stop and
   fades the gain back in (an eval that restarts sound); `set` is a parameter
   change and keeps the current gain. `withSetup` adds the per-instance
   ~sc3out/~sc3n context; `send` keeps the plain eval. */
static std::string scmax_ctx_setup(const t_scmax *x);
static void scmax_dispatch_eval(t_scmax *x, const std::string &code, bool withSetup, bool fadeIn)
{
\tif (fadeIn) {
\t\tscmax_cancel_stop(x);
\t\tx->gain_target.store(1.0f); /* entry ramp (avoids the click when restarting) */
\t}
\tif (withSetup)
\t\tSc3Engine::instance().evalWithSetup(scmax_ctx_setup(x), code);
\telse
\t\tSc3Engine::instance().eval(code);
}

'''
assert 'static void scmax_send(t_scmax *x, t_symbol *s, long argc, t_atom *argv)' in t
t = patch(t, 'static void scmax_send(t_scmax *x, t_symbol *s, long argc, t_atom *argv)',
              _helpers + 'static void scmax_send(t_scmax *x, t_symbol *s, long argc, t_atom *argv)', 1)

def _guard(name):
    global t
    old = ('\tif (!scmax_require_engine(x, "%s"))\n\t\treturn;\n'
           '\tif (scmax_engine_stuck(x, "%s"))\n\t\treturn;\n') % (name, name)
    assert t.count(old) == 1, f"guard for {name} not found uniquely"
    t = patch(t, old, '\tif (!scmax_eval_guard(x, "%s"))\n\t\treturn;\n' % name, 1)

_guard("send")
t = patch(t, '\tx->gain_target.store(1.0f); // entry ramp (avoids the click when restarting)\n\tSc3Engine::instance().eval(code);',
              '\tscmax_dispatch_eval(x, code, false, true);', 1)
_guard("eval")
t = patch(t, '\tscmax_cancel_stop(x);\n\tx->gain_target.store(1.0f); // entry ramp (avoids the click when restarting)\n\tSc3Engine::instance().evalWithSetup(scmax_ctx_setup(x),\n\t                                   scmax_unescape_max(code));',
              '\tscmax_dispatch_eval(x, scmax_unescape_max(code), true, true);', 1)
_guard("set")
t = patch(t, '\tcode += ");";\n\tSc3Engine::instance().evalWithSetup(scmax_ctx_setup(x), code);',
              '\tcode += ");";\n\tscmax_dispatch_eval(x, code, true, false);', 1)
_guard("evalfile")
t = patch(t, '\tfclose(f);\n\tscmax_cancel_stop(x);\n\tx->gain_target.store(1.0f);\n\tSc3Engine::instance().evalWithSetup(scmax_ctx_setup(x), code);',
              '\tfclose(f);\n\tscmax_dispatch_eval(x, code, true, true);', 1)
assert t.count('scmax_eval_guard(x,') == 5, 'expected 5 guard sites (send/eval/set/evalfile/editor)'
assert 'scmax_dispatch_eval(x, code, true, true)' in t

# keyfilter: Max never calls it on a jbox (measured at K0) — dead stub.
t = re.sub(r"/\* Declared for future compatibility.*?^\}\n", "", t, flags=re.S | re.M)
t = re.sub(r"static long scmax_keyfilter\(t_scmax \*x, t_object \*patcherview, long \*keycode, long \*modifiers,\n\s*long \*textcharacter\);\n", "", t)
t = patch(t, '\tclass_addmethod(c, (method)scmax_keyfilter, "keyfilter", A_CANT, 0); /* K0: Max does not call it */\n', "")
assert 'scmax_keyfilter' not in t, 'keyfilter left behind'

# `index` message internalized: generation lives in scmax_index_refresh
# (auto, once per missing file, when the engine is ready). No message.
t = re.sub(r"/\* S6c: index of the class library.*?^\}\n", "", t, flags=re.S | re.M)
t = patch(t, "\t/* 'index' / 'index <path>': emits the generator through the eval outlet. */\n"
              "\tclass_addmethod(c, (method)scmax_index_msg, \"index\", A_GIMME, 0);\n", "")
assert 'scmax_index_msg' not in t, 'index message left behind'
t = patch(t, '/* S6c step 2b: the dump is read HERE, not by the message above (sclang writes it',
              '/* S6c step 2b: the dump is read HERE, not by any message: generation is internal (scmax_index_refresh)', 1)
# Re-arm auto-generation when the file is present again, so deleting it
# regenerates on the next paint instead of waiting for a new instance.
t = patch(t, '\tif (path == x->index_loaded && mtime == x->index_mtime && size == x->index_size)\n\t\treturn;',
              '\tx->index_auto_requested = 0; /* file present again: a future missing file regenerates */\n'
              '\tif (path == x->index_loaded && mtime == x->index_mtime && size == x->index_size)\n\t\treturn;', 1)

# Stale comment: the blink goes before dispatch, not before an outlet.
t = patch(t, ' * the outlet: if sclang posts an error, the flash is already on screen. */',
              ' * dispatch: if sclang posts an error, the flash is already on screen. */', 1)

# ext_main: dsp + engine registration.
t = patch(t, "\tjbox_initclass(c, 0);",
              "\tjbox_initclass(c, 0);\n\tclass_dspinitjbox(c); /* jbox DSP class: first field is t_jbox, not t_pxobject */\n"
              '\tclass_addmethod(c, (method)scmax_dsp64, "dsp64", A_CANT, 0);\n'
              '\tclass_addmethod(c, (method)scmax_assist, "assist", A_CANT, 0);\n'
              '\tclass_addmethod(c, (method)scmax_multichanneloutputs, "multichanneloutputs", A_CANT, 0);\n'
              '\tclass_addattr(c, attr_offset_new("ins", USESYM(long), 0, (method)0L, (method)scmax_ins_set, calcoffset(t_scmax, ins)));\n'
              '\tCLASS_ATTR_SAVE(c, "ins", 0); /* saveable: plain class_addattr alone is not persisted */\n'
              '\tCLASS_ATTR_LONG(c, "nchan", 0, t_scmax, nchan);\n'
              '\tCLASS_ATTR_ACCESSORS(c, "nchan", NULL, (method)scmax_nchan_set);\n'
              '\tCLASS_ATTR_SAVE(c, "nchan", 0);\n'
              '\tCLASS_ATTR_LONG(c, "bus", 0, t_scmax, busoff);\n'
              '\tCLASS_ATTR_ACCESSORS(c, "bus", NULL, (method)scmax_bus_set);\n'
              '\tCLASS_ATTR_SAVE(c, "bus", 0);\n'
              '\tclass_addattr(c, attr_offset_new("port", USESYM(long), 0, (method)0L, (method)scmax_port_set, calcoffset(t_scmax, port)));\n'
              '\tclass_addattr(c, attr_offset_new("allowscversion", USESYM(long), 0, (method)0L, (method)0L, calcoffset(t_scmax, allowscversion)));\n'
              '\tclass_addattr(c, attr_offset_new("console", USESYM(long), 0, (method)0L, (method)scmax_console_set, calcoffset(t_scmax, console_on)));\n'
              '\tclass_addmethod(c, (method)scmax_bang, "bang", 0);\n'
              '\tclass_addmethod(c, (method)scmax_info, "info", 0);\n'
              '\tclass_addmethod(c, (method)scmax_debug, "debug", A_LONG, 0);\n'
              '\tclass_addmethod(c, (method)scmax_console, "console", A_LONG, 0);\n'
              '\tclass_addmethod(c, (method)scmax_port_msg, "port", A_LONG, 0);\n'
              '\tclass_addmethod(c, (method)scmax_eval, "eval", A_GIMME, 0);\n'
              '\tclass_addmethod(c, (method)scmax_send, "send", A_GIMME, 0);\n'
              '\tclass_addmethod(c, (method)scmax_set, "set", A_GIMME, 0);\n'
              '\tclass_addmethod(c, (method)scmax_evalfile, "evalfile", A_SYM, 0);\n'
              '\tclass_addmethod(c, (method)scmax_open, "open", 0);\n'
              '\tclass_addmethod(c, (method)scmax_close, "close", 0);\n'
              '\tclass_addmethod(c, (method)scmax_panic, "panic", 0);\n'
              '\tclass_addmethod(c, (method)scmax_panic, "stop", 0);\n'
              '\tclass_addmethod(c, (method)scmax_hardstop, "hardstop", 0);\n'
              '\tclass_addmethod(c, (method)scmax_freeall, "freeall", 0);', 1)

# nchan/bus setters: creation-time only (outlet count is fixed in scmax_new),
# mirroring scmax_ins_set. They let the saved dictionary restore the values
# and reject late @nchan/@bus changes instead of desyncing outlets.
t = patch(t, "static t_max_err scmax_ins_set", """static t_max_err scmax_nchan_set(t_scmax *x, t_object *attr, long argc, t_atom *argv)
{
	(void)attr;
	long n = 0;
	if (argc > 0 && argv) {
		const int tt = atom_gettype(argv);
		if (tt == A_LONG) n = atom_getlong(argv);
		else if (tt == A_FLOAT) n = (long)atom_getfloat(argv);
	}
	if (n < 1) n = 1;
	if (n > 16) n = 16;
	if (x->created && n != x->nchan) {
		object_error((t_object *)x,
		             "@nchan %ld ignored: audio channels are defined when the "
		             "object is created (this one has %ld; reload it with the new value)",
		             n, x->nchan);
		return MAX_ERR_NONE;
	}
	x->nchan = n;
	return MAX_ERR_NONE;
}

static t_max_err scmax_bus_set(t_scmax *x, t_object *attr, long argc, t_atom *argv)
{
	(void)attr;
	long n = 0;
	if (argc > 0 && argv) {
		const int tt = atom_gettype(argv);
		if (tt == A_LONG) n = atom_getlong(argv);
		else if (tt == A_FLOAT) n = (long)atom_getfloat(argv);
	}
	if (n < 0) n = 0;
	if (x->created && n != x->busoff) {
		object_error((t_object *)x,
		             "@bus %ld ignored: the base bus is defined when the "
		             "object is created (this one has %ld; reload it with the new value)",
		             n, x->busoff);
		return MAX_ERR_NONE;
	}
	x->busoff = n;
	return MAX_ERR_NONE;
}

static t_max_err scmax_ins_set""", 1)
assert 'static t_max_err scmax_nchan_set' in t and 'static t_max_err scmax_bus_set' in t
assert 'CLASS_ATTR_SAVE(c, "nchan", 0)' in t and 'CLASS_ATTR_SAVE(c, "bus", 0)' in t

# scmax_new: parse engine args, dsp_setupjbox, outlets + clocks.
t = patch(t, """	jbox_new((t_jbox *)x, flags, argc, argv);
	x->j_box.z_box.b_firstin = (t_object *)x;""",
"""	/* Engine args (positional, before any @attr): [scmax~] = 2 ch from bus 0,
	 * [scmax~ n] = n ch from bus 0, [scmax~ n bus] = n ch from bus `bus`.
	 * With NEWDICTIONARY Max passes ONLY the dictionary (argc==1); the box
	 * text lives in the dictionary under `boxtext` ("scmax~ 2 2"). Fall back
	 * to argv when there is no dictionary (newobject from code). */
	x->nchan = 2;
	x->busoff = 0;
	{
		const char *bt = NULL;
		if (d && dictionary_getstring(d, gensym("boxtext"), &bt) == MAX_ERR_NONE && bt) {
			char buf[256];
			snprintf(buf, sizeof(buf), "%s", bt);
			char *p = buf;
			while (*p == ' ' || *p == '\t') ++p;
			while (*p && *p != ' ' && *p != '\t') ++p; /* class name */
			for (int k = 0; k < 2; ++k) {
				while (*p == ' ' || *p == '\t') ++p;
				if (!*p || *p == '@') break; /* no more positional args */
				char *end = NULL;
				const long v = strtol(p, &end, 10);
				if (end == p) break;
				if (k == 0) x->nchan = v; else x->busoff = v;
				p = end;
			}
		} else {
			long npos = attr_args_offset((short)argc, argv);
			long start = (argc > 0 && atomisdictionary(argv)) ? 1 : 0;
			auto argLong = [&](long k, long dflt) -> long {
				if (start + k >= npos) return dflt;
				const long tt = atom_gettype(argv + start + k);
				if (tt == A_LONG) return atom_getlong(argv + start + k);
				if (tt == A_FLOAT) return (long)atom_getfloat(argv + start + k);
				return dflt;
			};
			x->nchan = argLong(0, 2);
			x->busoff = argLong(1, 0);
		}
	}
	/* Restored patches: Max saves nchan/bus as attributes (CLASS_ATTR_SAVE),
	 * not in boxtext — the saved dictionary wins over the parse above, and
	 * must be read here, before the outlets are created below. */
	{
		long v = 0;
		if (d && dictionary_getlong(d, gensym("nchan"), &v) == MAX_ERR_NONE) x->nchan = v;
		if (d && dictionary_getlong(d, gensym("bus"), &v) == MAX_ERR_NONE) x->busoff = v;
	}
	x->nchan = std::max<long>(1, std::min<long>(x->nchan, 16));
	x->busoff = std::max<long>(0, x->busoff);
	/* NOTE: the nchan/bus post goes AFTER jbox_new (below): posting before
	 * jbox_new makes Max register the object in "nobox" and then warn
	 * "already registered in box, cannot reregister in nobox". */
	x->port = 0;
	x->allowscversion = 0;
	x->cur.pos = 0;
	/* @ins also lives in the dictionary (box text `scmax~ @ins 2`), not in argv. */
	{
		long insv = scmax_scan_attr(argc, argv, "ins", 0);
		if (d && dictionary_getlong(d, gensym("ins"), &insv) == MAX_ERR_NONE)
			; /* dictionary value wins */
		x->ins = std::max<long>(0, std::min<long>(insv, 16));
	}
	x->created = 0;
	x->input_claimed = 0;
	x->input_warned = 0;
	x->console_on = 1;
	gConsoleInstances++;
	for (long i = 0; i < 16; ++i)
		x->input_conn[i] = -1;

	jbox_new((t_jbox *)x, flags, argc, argv);
	x->j_box.z_box.b_firstin = (t_object *)x;
	dsp_setupjbox((t_pxjbox *)x, x->ins);
	object_post((t_object *)x, "scmax~: nchan=%ld bus=%ld", x->nchan, x->busoff);

	/* Outlets: one multichannelsignal audio outlet (leftmost; Max expands
	 * it to nchan slots via scmax_multichanneloutputs), then error, then
	 * post. New outlets go to the left, so creation order is reversed. */
	x->out_post = outlet_new((t_object *)x, NULL);
	x->out_err = outlet_new((t_object *)x, NULL);
	outlet_new((t_object *)x, "multichannelsignal");

	x->sr = 0.0;
	x->maxvec = 0;
	x->sr_warned = 0.0;
	x->opened = false;
	x->boot_seen = 0;
	x->gain = 1.0f;
	x->gain_target.store(1.0f);
	x->outPeak.store(0.0f);
	x->dspBlocks.store(0);
	x->dspNumouts.store(0);
	x->dspNulls.store(0u);
	x->stuck_warned = 0;
	x->pending_stop = 0;
	x->clock = clock_new(x, (method)scmax_flush);
	clock_delay(x->clock, 200);
	x->stop_clock = clock_new(x, (method)scmax_finish_stop);
	x->pump_clock = clock_new(x, (method)scmax_pump_tick);
	x->pump_running = 0;
	/* SPIKE: min size 320x120 decided, not yet enforced (no jbox min-size API). */""", 1)

# Default size on creation: 550x320 (rounded from the 545x322 measured on
# the reference editor in the 2026-12-26 screenshot, at 200% patcher zoom;
# upstream sc_code default was 420x140). Saved patches keep their own rect.
t = patch(t, 'CLASS_ATTR_DEFAULT(c, "rect", 0, "0. 0. 420. 140.");',
              'CLASS_ATTR_DEFAULT(c, "rect", 0, "0. 0. 550. 320.");', 1)

# `created` flips only once creation fully finished (after jbox_ready): it
# gates both the late-@ins rejection and every jbox_redraw. Setting it right
# after attr_dictionary_process still redraws from scmax_jload, before the
# object is in a patcher (isbpatcher dereferences NULL, crash 2026-12-25).
t = patch(t, "\tjbox_ready((t_jbox *)x);", "\tjbox_ready((t_jbox *)x);\n\tx->created = 1;", 1)

# scmax_free: engine teardown first.
t = patch(t, """static void scmax_free(t_scmax *x) {
	/* A pending autowrite is not lost when the object is deleted. */""",
"""static void scmax_free(t_scmax *x) {
	/* Engine teardown first (same order as sc3_free). */
	scmax_pump_stop(x);
	if (x->pump_clock) { object_free(x->pump_clock); x->pump_clock = NULL; }
	if (x->clock) { clock_unset(x->clock); object_free(x->clock); x->clock = NULL; }
	if (x->stop_clock) { clock_unset(x->stop_clock); object_free(x->stop_clock); x->stop_clock = NULL; }
	if (x->input_claimed) { Sc3Engine::instance().releaseInput(x); x->input_claimed = 0; }
	if (x->opened) { Sc3Engine::instance().release(x); x->opened = false; }
	if (x->console_on) { gConsoleInstances--; x->console_on = 0; }
	dsp_freejbox((t_pxjbox *)x);
	/* A pending autowrite is not lost when the object is deleted. */""", 1)

# Creation crash guard: setters run inside attr_dictionary_process, before
# jbox_ready / before the object is in a patcher; jbox_redraw there dereferences
# invalid patcher state (isbpatcher -> EXC_BAD_ACCESS, seen in Max crash
# reports 2026-12-25). Max paints the box once creation finishes, so skip.
t = patch_all(t, "jbox_redraw((t_jbox *)x)", "if (x->created) jbox_redraw((t_jbox *)x)")
assert "if (x->created) jbox_redraw" in t, "redraw guard not applied"

# @autostart (default 0): open the engine automatically after creation.
# Deferred by a clock so it runs after jbox_ready / attr_dictionary_process.
t = patch(t, 'long titlebar;              /* 1 = top strip with "sclang" (default 1) */',
              'long titlebar;              /* 1 = top strip with "sclang" (default 1) */\n\tlong autostart;             /* 1 = open the engine automatically after creation (default 0) */\n\tlong serverstatus;          /* 1 = title bar shows live World counters instead of localhost:port (default 0) */', 1)
t = patch(t, '\tt_clock *autowrite_clock;   /* debounce del autowrite */',
              '\tt_clock *autowrite_clock;   /* debounce del autowrite */\n\tt_clock *autostart_clock;   /* deferred @autostart open */\n\tt_clock *status_clock;      /* 1 Hz server status / title refresh */', 1)
t = patch(t, 'static void scmax_bang(t_scmax *x)', """static void scmax_index_refresh(t_scmax *x); /* defined below: 1 Hz check from status_tick */

static void scmax_autostart_tick(t_scmax *x)
{
\tif (x->autostart && !x->opened)
\t\tscmax_open(x);
}

/* 1 Hz: index stamp check (throttled inside) + repaint so the title bar
 * state stays fresh (incl. the @serverstatus counters when on). */
static void scmax_status_tick(t_scmax *x)
{
\tclock_fdelay(x->status_clock, 1000.);
\tif (x->created) scmax_index_refresh(x);
\tif ((x->titlebar || x->serverstatus) && x->created) jbox_redraw((t_jbox *)x);
}

static void scmax_bang(t_scmax *x)""", 1)
t = patch(t, '\tx->pump_clock = clock_new(x, (method)scmax_pump_tick);',
              '\tx->pump_clock = clock_new(x, (method)scmax_pump_tick);\n\tx->autostart_clock = clock_new(x, (method)scmax_autostart_tick);\n\tx->status_clock = clock_new(x, (method)scmax_status_tick);', 1)
t = patch(t, '\tx->titlebar = 1;', '\tx->titlebar = 1;\n\tx->autostart = 0;\n\tx->serverstatus = 0;', 1)
t = patch(t, '\tjbox_ready((t_jbox *)x);\n\tx->created = 1;',
              '\tjbox_ready((t_jbox *)x);\n\tx->created = 1;\n\tif (x->autostart) clock_delay(x->autostart_clock, 200);\n\tclock_delay(x->status_clock, 1000.);', 1)
t = patch(t, 'if (x->pump_clock) { object_free(x->pump_clock); x->pump_clock = NULL; }',
              'if (x->pump_clock) { object_free(x->pump_clock); x->pump_clock = NULL; }\n\tif (x->autostart_clock) { object_free(x->autostart_clock); x->autostart_clock = NULL; }\n\tif (x->status_clock) { object_free(x->status_clock); x->status_clock = NULL; }', 1)
t = patch(t, '\tCLASS_ATTR_LONG(c, "titlebar", 0, t_scmax, titlebar);',
              '\tCLASS_ATTR_LONG(c, "titlebar", 0, t_scmax, titlebar);\n\tCLASS_ATTR_LONG(c, "autostart", 0, t_scmax, autostart);\n\tCLASS_ATTR_DEFAULT_SAVE(c, "autostart", 0, "0");\n\tCLASS_ATTR_LONG(c, "serverstatus", 0, t_scmax, serverstatus);\n\tCLASS_ATTR_DEFAULT_SAVE_PAINT(c, "serverstatus", 0, "0");', 1)
assert 'scmax_autostart_tick' in t and 'CLASS_ATTR_DEFAULT_SAVE(c, "autostart"' in t

# Dirty marking: text edits live in the jsave dictionary, not in an attribute,
# so Max never marks the patcher modified on its own (object_attr_touch does
# not set the patcher's dirty bit either). Set it directly.
t = patch(t, 'static void scmax_after_key(t_scmax *x, int line_before);',
              'static void scmax_after_key(t_scmax *x, int line_before);\n\nstatic void scmax_text_changed(t_scmax *x)\n{\n\tif (x->created && ((t_jbox *)x)->b_patcher)\n\t\tjpatcher_set_dirty(((t_jbox *)x)->b_patcher, 1);\n}\nstatic void scmax_text_changed_if(t_scmax *x, int len_before)\n{\n\tif (x->buf->length() != len_before)\n\t\tscmax_text_changed(x);\n}', 1)
# Forward declarations (the file-read site precedes the definitions)
t = patch(t, 'static bool scmax_load_from_path(t_scmax *x, const char *path) {',
              'static void scmax_text_changed(t_scmax *x);\nstatic void scmax_text_changed_if(t_scmax *x, int len_before);\nstatic bool scmax_load_from_path(t_scmax *x, const char *path) {', 1)
# File read into the buffer (dropfile / menu load)
t = patch(t, '\tx->buf->set_text(text);\n\tx->hl.reset();',
              '\tx->buf->set_text(text);\n\tscmax_text_changed(x);\n\tx->hl.reset();', 1)
# Snippet expansion
t = patch(t, '\tif (!x->buf->insert_text(*body)) /* replaces the selection: one undo step */\n\t\treturn;\n\tscmax_after_key(x, line_before);',
              '\tif (!x->buf->insert_text(*body)) /* replaces the selection: one undo step */\n\t\treturn;\n\tscmax_after_key(x, line_before);\n\tscmax_text_changed_if(x, len_before);', 1)
# Completion accept (⏎)
t = patch(t, '\tif (!x->buf->insert_text(word))\n\t\treturn;\n\tscmax_after_key(x, line_before);\n\tif (x->autowrite && x->buf->length() != len)',
              '\tif (!x->buf->insert_text(word))\n\t\treturn;\n\tscmax_after_key(x, line_before);\n\tscmax_text_changed_if(x, len);\n\tif (x->autowrite && x->buf->length() != len)', 1)
# Argument template (Tab after `(` / `,`)
t = patch(t, '\treturn x->buf->insert_text((after_comma ? " " : "") + sig->args[(size_t)cc.arg] + ": ");',
              '\tconst bool ok = x->buf->insert_text((after_comma ? " " : "") + sig->args[(size_t)cc.arg] + ": ");\n\tif (ok) scmax_text_changed(x);\n\treturn ok;', 1)
# ⌘ shortcuts (cut / paste / undo / redo)
t = patch(t, '\tif (cmd && scmax_command_key(x, keycode, shift)) {\n\t\tscmax_after_key(x, line_before);',
              '\tif (cmd && scmax_command_key(x, keycode, shift)) {\n\t\tscmax_after_key(x, line_before);\n\t\tscmax_text_changed_if(x, len_before);', 1)
# Main key handler tail (typing, backspace, Tab, arrows...)
t = patch(t, '\tscmax_after_key(x, line_before);\n\tif (x->autowrite && buf.length() != len_before)',
              '\tscmax_after_key(x, line_before);\n\tscmax_text_changed_if(x, len_before);\n\tif (x->autowrite && buf.length() != len_before)', 1)
# Context menu actions (undo / redo / cut / paste / delete)
t = patch(t, 'static void scmax_menu_action(t_scmax *x, int item) {\n\tconst int line_before = x->buf->line_of_offset(x->buf->caret());',
              'static void scmax_menu_action(t_scmax *x, int item) {\n\tconst int line_before = x->buf->line_of_offset(x->buf->caret());\n\tconst int len_before = x->buf->length();', 1)
t = patch(t, '\tscmax_after_key(x, line_before); /* invalida highlight / autowrite / redraw */',
              '\tscmax_after_key(x, line_before); /* invalida highlight / autowrite / redraw */\n\tscmax_text_changed_if(x, len_before);', 1)
assert 'scmax_text_changed' in t, 'dirty marking not inserted'

# Regenerate the index on demand (context menu): unlike the auto-generation in
# scmax_index_refresh (missing file only), this rewrites the shared dump from
# the current VM state; the 1 Hz refresh reloads it on mtime/size change.
_regen_index = '''/* Regenerate the class-library index on demand (context menu). Unlike the
 * auto-generation in scmax_index_refresh (missing file only), this rewrites
 * the shared dump from the current VM state; the 1 Hz refresh then reloads
 * it on the next mtime/size change. */
static void scmax_regenerate_index(t_scmax *x)
{
	if (!x->callaid || !x->index)
		return;
	const std::string path = scmax_index_path(x);
	if (path.empty()) {
		object_error((t_object *)x, "index: cannot resolve the path (set @indexfile <path>)");
		return;
	}
	if (!scmax_eval_guard(x, "index"))
		return;
	x->index_auto_requested = 1; /* single-flight: no duplicate auto-fire while writing */
	object_post((t_object *)x, "index: writing %s", path.c_str());
	Sc3Engine::instance().eval(sc_code::index_generator_code(path));
}
'''
t = patch(t, 'static void scmax_menu_action(t_scmax *x, int item) {', _regen_index + '\nstatic void scmax_menu_action(t_scmax *x, int item) {', 1)
t = patch(t, '\tSC_MENU_SAVE,\n\tSC_MENU_LOAD\n};', '\tSC_MENU_SAVE,\n\tSC_MENU_LOAD,\n\tSC_MENU_INDEX\n};', 1)
t = patch(t, '\tcase SC_MENU_LOAD:\n\t\tscmax_menu_load(x);\n\t\tbreak;', '\tcase SC_MENU_LOAD:\n\t\tscmax_menu_load(x);\n\t\tbreak;\n\tcase SC_MENU_INDEX:\n\t\tscmax_regenerate_index(x);\n\t\tbreak;', 1)
t = patch(t, '\tjpopupmenu_additem(menu, SC_MENU_LOAD, "Load from .scd…", NULL, 0, 0, NULL);', '\tjpopupmenu_additem(menu, SC_MENU_LOAD, "Load from .scd…", NULL, 0, 0, NULL);\n\tjpopupmenu_addseparator(menu);\n\tjpopupmenu_additem(menu, SC_MENU_INDEX, "Regenerate index", NULL, 0, !x->callaid || !x->index, NULL);', 1)
assert 'scmax_regenerate_index' in t and 'SC_MENU_INDEX' in t, 'Regenerate index menu item not wired'

# Help for the class under the caret (⌘⇧D, plus `help` message): local
# SCDoc-rendered HTML first, online doc.sccode.org as fallback.
# The SC IDE's ⌘D is not usable in Max (⌘D duplicates the object — see
# ../sc SMOKE.md), so the chord is ⌘⇧D; ⌘D alone falls through to Max.
_help = '''/* --- Help for the class / method under the caret (SC IDE's ⌘D is
 * not usable here: in Max ⌘D duplicates the object, so the chord never
 * reaches `key`). Classes: identifier starting with an uppercase letter.
 * Methods: a lowercase identifier (caret on the method, whatever the
 * receiver) opens the global method index `Overviews/Methods.html#<name>`
 * — like the SC IDE's Cmd+D, which lists every class defining that method,
 * with no class binding. Validated against the class index when it is
 * loaded. Local first: the SCDoc-rendered HTML under ~/Library/Application
 * Support/SuperCollider/Help when present; otherwise the online
 * doc.sccode.org page (no SuperCollider / no generated help => online).
 * The browser is the system default (`open`); no HelpBrowser / engine
 * needed. `help` message: `help` = word at caret, `help <Class>` /
 * `help <method>` (or `help <Class>.<method>`: the method part only) =
 * explicit. */
static void scmax_word_bounds(const std::string &text, int caret, int *b, int *e)
{
	if (caret < 0) caret = 0;
	if (caret > (int)text.size()) caret = (int)text.size();
	int sb = caret;
	while (sb > 0 && sc_code::Completer::is_word_byte((unsigned char)text[(size_t)sb - 1]))
		--sb;
	int se = caret;
	while (se < (int)text.size() && sc_code::Completer::is_word_byte((unsigned char)text[(size_t)se]))
		++se;
	*b = sb;
	*e = se;
}

static std::string scmax_word_at_caret(const std::string &text, int caret)
{
	int b = 0, e = 0;
	scmax_word_bounds(text, caret, &b, &e);
	return text.substr((size_t)b, (size_t)(e - b));
}

static bool scmax_open_url(t_scmax *x, const std::string &url)
{
	if (std::system(("open '" + url + "'").c_str()) != 0) {
		object_error((t_object *)x, "help: could not open %s", url.c_str());
		return false;
	}
	scmax_post(x, "help: %s", url.c_str());
	return true;
}

/* Local SC IDE help: the rendered HTML SCDoc generates under
 * ~/Library/Application Support/SuperCollider/Help. Returns true when the
 * file exists (and is opened), false when it does not — the caller then
 * falls back online. `rel` is relative to the Help dir. */
static bool scmax_open_local_help(t_scmax *x, const std::string &rel, const std::string &fragment)
{
	const char *home = getenv("HOME");
	if (!home || !home[0])
		return false;
	const std::string path = std::string(home) + "/Library/Application Support/SuperCollider/Help/" + rel;
	struct stat st;
	if (stat(path.c_str(), &st) != 0 || !S_ISREG(st.st_mode))
		return false;
	std::string url = "file://";
	for (char c : path)
		url += (c == ' ' ? "%20" : std::string(1, c));
	url += fragment;
	scmax_open_url(x, url);
	return true;
}

static void scmax_open_help(t_scmax *x, const std::string &name)
{
	if (name.empty()) {
		object_error((t_object *)x, "help: no class under the caret");
		return;
	}
	if (!(name[0] >= 'A' && name[0] <= 'Z')) {
		object_error((t_object *)x, "help: '%s' is not a class (classes start with an uppercase letter)", name.c_str());
		return;
	}
	if (x->index) {
		scmax_index_refresh(x);
		if (x->index->entries() > 0) {
			const std::vector<std::string> classes = x->index->class_names();
			if (std::find(classes.begin(), classes.end(), name) == classes.end()) {
				object_error((t_object *)x, "help: '%s' is not a known class (index: %d entries)", name.c_str(), x->index->entries());
				return;
			}
		}
	}
	if (!scmax_open_local_help(x, "Classes/" + name + ".html", ""))
		scmax_open_url(x, "https://doc.sccode.org/Classes/" + name + ".html");
}

static void scmax_open_method_help(t_scmax *x, const std::string &method)
{
	if (method.empty()) {
		object_error((t_object *)x, "help: no method under the caret");
		return;
	}
	if (x->index) {
		scmax_index_refresh(x);
		if (x->index->entries() > 0) {
			const std::vector<std::string> symbols = x->index->symbol_names();
			if (std::find(symbols.begin(), symbols.end(), method) == symbols.end()) {
				object_error((t_object *)x, "help: '%s' is not a known method (index: %d entries)", method.c_str(), x->index->entries());
				return;
			}
		}
	}
	if (!scmax_open_local_help(x, "Overviews/Methods.html", "#" + method))
		scmax_open_url(x, "https://doc.sccode.org/Overviews/Methods.html#" + method);
}

static void scmax_help_at_caret(t_scmax *x)
{
	if (!x->buf) return;
	const std::string text = x->buf->text();
	int b = 0, e = 0;
	scmax_word_bounds(text, x->buf->caret(), &b, &e);
	const std::string word = text.substr((size_t)b, (size_t)(e - b));
	if (!word.empty() && word[0] >= 'A' && word[0] <= 'Z') {
		scmax_open_help(x, word);
		return;
	}
	scmax_open_method_help(x, word);
}

static void scmax_help_msg(t_scmax *x, t_symbol *s, long argc, t_atom *argv)
{
	(void)s;
	if (argc > 0 && argv && atom_gettype(argv) == A_SYM) {
		const char *name = atom_getsym(argv)->s_name;
		const char *dot = std::strrchr(name, '.');
		if (dot && dot != name && dot[1]) {
			/* `Class.method`: search the method by name alone (no class binding). */
			scmax_open_method_help(x, dot + 1);
			return;
		}
		if (name[0] >= 'A' && name[0] <= 'Z')
			scmax_open_help(x, name);
		else
			scmax_open_method_help(x, name);
		return;
	}
	scmax_help_at_caret(x);
}

'''
assert '/* Returns true if the combination was ours' in t
t = patch(t, '/* Returns true if the combination was ours', _help + '/* Returns true if the combination was ours', 1)
# ⌘⇧D only: ⌘D alone returns false so Max keeps its duplicate-object chord.
t = patch(t, "\tcase 'z': /* 122; ⇧⌘Z = 122 + shift */", "\tcase 'd': /* 100; ⇧⌘D only — ⌘D alone is Max's duplicate */\n\t\tif (shift) {\n\t\t\tscmax_help_at_caret(x);\n\t\t\treturn true;\n\t\t}\n\t\treturn false;\n\tcase 'z': /* 122; ⇧⌘Z = 122 + shift */", 1)
assert 'scmax_help_at_caret' in t and 'scmax_open_help' in t, 'online help not inserted'
# `webhelp` message (inlet): no args = word at caret, `webhelp <Class>` =
# explicit. NOT named `help`: Max's "Open <classname> help" context-menu
# item works by sending the `help` method, so a class that defines one
# hijacks the menu (it would open the web page instead of the .maxhelp).
t = patch(t, '\tclass_addmethod(c, (method)scmax_freeall, "freeall", 0);',
              '\tclass_addmethod(c, (method)scmax_freeall, "freeall", 0);\n\tclass_addmethod(c, (method)scmax_help_msg, "webhelp", A_GIMME, 0);', 1)
# Forward declaration with the other handlers (defined in the key section).
t = patch(t, 'static long scmax_key(t_scmax *x, t_object *patcherview, long keycode, long modifiers, long textcharacter);',
              'static long scmax_key(t_scmax *x, t_object *patcherview, long keycode, long modifiers, long textcharacter);\n'
              'static void scmax_help_msg(t_scmax *x, t_symbol *s, long argc, t_atom *argv);', 1)


# Auto-boot: an eval with the engine closed boots it instead of erroring
# (the eval is queued by the worker and runs once ready). Forward-declare
# scmax_open (defined after scmax_require_engine upstream).
t = patch(t, 'static bool scmax_require_engine(t_scmax *x, const char *what)',
              'static void scmax_open(t_scmax *x);\nstatic bool scmax_require_engine(t_scmax *x, const char *what)', 1)
t = patch(t, """\tif (!x->opened) {
\t\tif (up)
\t\t\treturn scmax_attach_existing(x, what);
\t\tobject_error((t_object *)x, "%s: send `open` first", what);
\t\treturn false;
\t}
\tx->opened = false;
\tobject_error((t_object *)x, "%s: the engine is %s (not open) — send `open`", what,
\t             eng.stateName());
\treturn false;""", """\tif (!x->opened) {
\t\tif (up)
\t\t\treturn scmax_attach_existing(x, what);
\t\t/* Engine closed: boot it now; the eval is queued by the worker and
\t\t * runs once ready (workerMain drains the queue after boot). */
\t\tscmax_open(x);
\t\treturn x->opened;
\t}
\t/* Flagged open but the World is down (failed boot): retry the boot. */
\tx->opened = false;
\tscmax_open(x);
\treturn x->opened;""", 1)
assert 'send `open` first' not in t, 'auto-boot: error branch left behind'


# Engine state dot in the title bar's left margin: red until the engine is
# ready, green when ready; clickable (toggles open/close). Geometry is
# shared between scmax_paint and scmax_mousedown.
# "SCLang" stands out from the state text: brighter than it (0.4).
t = patch(t, """\t\tjgraphics_set_source_rgba(g, x->textcolor.red, x->textcolor.green, x->textcolor.blue, 0.55);
\t\tjgraphics_move_to(g, tx, x->ascent + 1.);""", """\t\tjgraphics_set_source_rgba(g, x->textcolor.red, x->textcolor.green, x->textcolor.blue, 0.9);
\t\tjgraphics_move_to(g, tx, x->ascent + 1.);""", 1)

t = patch(t, """\t\tjgraphics_move_to(g, tx, x->ascent + 1.);
\t\tjgraphics_show_text(g, SC_TITLE_TEXT);""", """\t\tjgraphics_move_to(g, tx, x->ascent + 1.);
\t\tjgraphics_show_text(g, SC_TITLE_TEXT);
\t\t/* Engine state dot: red until ready, green when ready. Clickable
\t\t * (see scmax_mousedown): same geometry there. */
\t\t{
\t\t\tconst double dot = 8.;
\t\t\tconst double cx = PAD_X + 2. + dot * 0.5;
\t\t\tconst double cy = x->title_h * 0.5;
\t\t\tconst bool ready = Sc3Engine::instance().isReady();
\t\t\tjgraphics_ellipse(g, cx - dot * 0.5, cy - dot * 0.5, dot, dot);
\t\t\tjgraphics_set_source_rgba(g, ready ? 0.35 : 0.9, ready ? 0.8 : 0.25, ready ? 0.35 : 0.2, 1.);
\t\t\tjgraphics_fill(g);
\t\t}
\t\t/* Engine state text: starts a fixed 3-char gap after the dot\n\t\t * (dot right edge = PAD_X + 2. + 8.), NOT tied to the line-number\n\t\t * gutter -- so a fresh box does not leave it stuck to the dot.
\t\t * "scsynth off" until the World is bound, then\n\t\t * "localhost:<port>" (" (auto)" when @port is 0) -- or, with\n\t\t * @serverstatus on, the live World counters instead (segments\n\t\t * drop from the right until the label fits). */
\t\t{
\t\t\tconst Sc3EngineStatusLight st = Sc3Engine::instance().statusLight();
\t\t\tconst double dot_right = PAD_X + 2. + 8.;
\t\t\tconst double left = x->char_w > 0. ? dot_right + 3. * x->char_w : dot_right + 8.;
\t\t\tstd::string label;
\t\t\tif (st.ready && x->serverstatus) {
\t\t\t\tstd::vector<std::string> parts;
\t\t\t\tchar cpu[32];
\t\t\t\tsnprintf(cpu, sizeof(cpu), "cpu %.0f%%/%.0f%%", st.avgCPU, st.peakCPU);
\t\t\t\tparts.push_back(cpu);
\t\t\t\tparts.push_back("u " + std::to_string(st.numUnits));
\t\t\t\tparts.push_back("s " + std::to_string(st.numGraphs));
\t\t\t\tparts.push_back("g " + std::to_string(st.numGroups));
\t\t\t\tparts.push_back("d " + std::to_string(st.numSynthDefs));
\t\t\t\tif (st.sampleRate > 0.) {
\t\t\t\t\tchar sr[16];
\t\t\t\t\tsnprintf(sr, sizeof(sr), "%.1fk", st.sampleRate / 1000.);
\t\t\t\t\tparts.push_back(sr);
\t\t\t\t}
\t\t\t\tconst double left0 = left;
\t\t\t\tfor (size_t n = parts.size(); n > 0; --n) {
\t\t\t\t\tlabel.clear();
\t\t\t\t\tfor (size_t i = 0; i < n; ++i) {
\t\t\t\t\t\tif (i) label += " · ";
\t\t\t\t\t\tlabel += parts[i];
\t\t\t\t\t}
\t\t\t\t\tdouble lw = 0., lh = 0.;
\t\t\t\t\tjgraphics_text_measure(g, label.c_str(), &lw, &lh);
\t\t\t\t\tif (left0 + lw <= tx - 8.) break;
\t\t\t\t}
\t\t\t} else if (st.ready && st.port > 0) {
\t\t\t\tlabel = "localhost:" + std::to_string(st.port);
\t\t\t\tif (x->port == 0)
\t\t\t\t\tlabel += " (auto)";
\t\t\t} else {
\t\t\t\tlabel = st.failed ? "failed" : (st.booting ? "booting" : "scsynth off");
\t\t\t}
\t\t\tdouble lw = 0., lh = 0.;
\t\t\tjgraphics_text_measure(g, label.c_str(), &lw, &lh);
\t\t\tif (!label.empty() && left + lw <= tx - 8.) {
\t\t\t\tjgraphics_set_source_rgba(g, x->textcolor.red, x->textcolor.green, x->textcolor.blue, 0.4);
\t\t\t\tjgraphics_move_to(g, left, x->ascent + 1.);
\t\t\t\tjgraphics_show_text(g, label.c_str());
\t\t\t}
\t\t}
""", 1)
t = patch(t, """\t/* Click on the title bar: it does not move the caret (it is a strip, not
\t * text). */
\tif (pt.y < x->title_h)
\t\treturn 0;""", """\t/* Engine state dot in the title bar's left margin (painted in
\t * scmax_paint): click toggles open/close. The rest of the title bar
\t * toggles @serverstatus (0 <-> 1) and does not move the caret
\t * (it is a strip, not text). */
\tif (x->title_h > 0. && pt.y < x->title_h) {
\t\tconst double cx = PAD_X + 2. + 4., cy = x->title_h * 0.5, r = 6.;
\t\tconst double ddx = pt.x - cx, ddy = pt.y - cy;
\t\tif (ddx * ddx + ddy * ddy <= r * r) {
\t\t\tif (x->opened && Sc3Engine::instance().isReady())
\t\t\t\tscmax_close(x);
\t\t\telse
\t\t\t\tscmax_open(x);
\t\t\tif (x->created) jbox_redraw((t_jbox *)x);
\t\t\treturn 1;
\t\t}
\t\t/* Rest of the title bar (dot excluded above): toggle
\t\t * @serverstatus. Default stays 0 (creation sets it); this
\t\t * only flips the field, so a saved patch keeps the value. */
\t\tx->serverstatus = x->serverstatus ? 0 : 1;
\t\tif (x->created) {
\t\t\tjbox_redraw((t_jbox *)x);
\t\t\tif (((t_jbox *)x)->b_patcher)
\t\t\t\tjpatcher_set_dirty(((t_jbox *)x)->b_patcher, 1);
\t\t}
\t\treturn 1;
\t}""", 1)
# Repaint on boot state transitions so the dot flips red -> green at ready.
t = patch(t, """\t\tif (now != x->boot_seen) {
\t\t\tSc3EngineStatus st = eng.status(); /* full status: once per transition */
\t\t\tx->boot_seen = now;""", """\t\tif (now != x->boot_seen) {
\t\t\tSc3EngineStatus st = eng.status(); /* full status: once per transition */
\t\t\tx->boot_seen = now;
\t\t\tif (x->created) jbox_redraw((t_jbox *)x); /* engine dot: red -> green */""", 1)
assert 'Engine state dot' in t

# @serverstatus (default 0) only changes the title bar legend: live World
# counters instead of "localhost:<port> (auto)" when ready. No extra bar,
# no reserved height; the 1 Hz status_clock repaint keeps it fresh. Clicking
# the title bar (dot excluded) toggles it 0 <-> 1; the dot keeps open/close.

# Cursor by zone: pointing hand on the whole title bar (dot boots,
# rest toggles @serverstatus), I-beam only over the text area.
# mouseenter alone only fires on entry, so mousemove carries the same
# logic for zone changes.
t = patch(t, """static void scmax_mouseenter(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers) {
\t/* The cursor is set from a mouse event (that is when there is a view), same
\t * as the SDK `uitester`. */
\tjmouse_setcursor(patcherview, (t_object *)x, JMOUSE_CURSOR_IBEAM);
}""", """static void scmax_set_cursor(t_scmax *x, t_object *patcherview, t_pt pt) {
\tif (x->title_h > 0. && pt.y < x->title_h) {
\t\tconst double cx = PAD_X + 2. + 4., cy = x->title_h * 0.5, r = 6.;
\t\tconst double ddx = pt.x - cx, ddy = pt.y - cy;
\t\tif (ddx * ddx + ddy * ddy <= r * r)
\t\t\tjmouse_setcursor(patcherview, (t_object *)x, JMOUSE_CURSOR_POINTINGHAND);
\t\telse
\t\t\tjmouse_setcursor(patcherview, (t_object *)x, JMOUSE_CURSOR_POINTINGHAND);
\t\treturn;
\t}
\tjmouse_setcursor(patcherview, (t_object *)x, JMOUSE_CURSOR_IBEAM);
}

static void scmax_mouseenter(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers) {
\t(void)modifiers;
\tscmax_set_cursor(x, patcherview, pt);
}

static void scmax_mousemove(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers) {
\t(void)modifiers;
\tscmax_set_cursor(x, patcherview, pt);
}""", 1)
t = patch(t, 'static void scmax_mouseenter(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers);',
              'static void scmax_mouseenter(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers);\nstatic void scmax_mousemove(t_scmax *x, t_object *patcherview, t_pt pt, long modifiers);', 1)
t = patch(t, '\tclass_addmethod(c, (method)scmax_mouseenter, "mouseenter", A_CANT, 0);',
              '\tclass_addmethod(c, (method)scmax_mouseenter, "mouseenter", A_CANT, 0);\n\tclass_addmethod(c, (method)scmax_mousemove, "mousemove", A_CANT, 0);', 1)
assert 'scmax_mousemove' in t and 'JMOUSE_CURSOR_POINTINGHAND' in t

# @font: every installed family (NSFontManager via external/sc_fonts.mm).
# Keys are single tokens (the Inspector enum is space-separated): the family
# name with spaces folded to '-'. Unknown names are rejected, like @theme;
# paint falls back to Menlo.
t = patch(t, "\tt_symbol *theme;            /* @theme: canonical name of the preset in use (0.9.13) */",
              "\tt_symbol *theme;            /* @theme: canonical name of the preset in use (0.9.13) */\n"
              "\tt_symbol *font;             /* @font: curated monospace key (see scmax_font_family) */", 1)
assert "t_symbol *font;" in t, "@font field not added"

_font_block = '''/* --- @font: every installed family (mirrors @theme) ----------------------- */
/* Keys are single tokens (the Inspector enum is space-separated): the family
 * name with spaces folded to '-'. The setter accepts the key or the family
 * name, stores the key, and rejects unknown names without changing anything.
 * If AppKit enumeration fails, fall back to the classic monospace list. */
struct scmax_font_entry { std::string key; std::string family; };
static const std::vector<scmax_font_entry> &scmax_font_table() {
\tstatic std::vector<scmax_font_entry> cache;
\tif (!cache.empty()) return cache;
\tstd::vector<std::string> fams = scmax_font_families();
\tif (fams.empty())
\t\tfams = {"Menlo", "Monaco", "SF Mono", "Courier", "Courier New",
\t\t\t"JetBrains Mono", "Hack", "Consolas", "Space Mono", "PT Mono", "Andale Mono"};
\tfor (const std::string &f : fams) {
\t\tstd::string key = f;
\t\tfor (char &c : key) if (c == ' ') c = '-';
\t\tcache.push_back({key, f});
\t}
\treturn cache; /* reference to the static cache: callers may keep pointers */
}
static bool scmax_font_ci_eq(const char *a, const char *b) {
\tif (!a || !b) return false;
\twhile (*a && *b) {
\t\tchar ca = *a, cb = *b;
\t\tif (ca >= 'A' && ca <= 'Z') ca += 32;
\t\tif (cb >= 'A' && cb <= 'Z') cb += 32;
\t\tif (ca != cb) return false;
\t\t++a; ++b;
\t}
\treturn *a == *b;
}
static const scmax_font_entry *scmax_font_find(const char *name) {
\tif (!name) return NULL;
\tfor (const auto &e : scmax_font_table())
\t\tif (scmax_font_ci_eq(name, e.key.c_str()) || scmax_font_ci_eq(name, e.family.c_str()))
\t\t\treturn &e;
\treturn NULL;
}
static std::string scmax_font_family(const char *key) {
\tconst scmax_font_entry *e = scmax_font_find(key);
\treturn e ? e->family : std::string("Menlo"); /* unknown: fall back, never crash paint */
}
static void scmax_font_keys(std::string *out) {
\tfor (const auto &e : scmax_font_table()) {
\t\tif (!out->empty()) out->append(" ");
\t\tout->append(e.key);
\t}
}
static t_max_err scmax_set_font(t_scmax *x, t_object *attr, long argc, t_atom *argv) {
\t(void)attr;
\tif (!argc || !argv) return MAX_ERR_NONE;
\tconst char *name = atom_getsym(argv)->s_name;
\tconst scmax_font_entry *e = scmax_font_find(name);
\tif (!e) {
\t\tstd::string list; scmax_font_keys(&list);
\t\tif (list.size() > 200) { list.resize(200); list += " ..."; } /* hundreds of families: do not flood */
\t\tobject_error((t_object *)x, "font: there is no \\"%s\\" (available: %s)", name, list.c_str());
\t\treturn MAX_ERR_NONE;
\t}
\tx->font = gensym((char *)e->key.c_str()); /* canonical key, not what the user typed */
\tx->metrics_for = -1.; /* the next paint measures again (new face, new metrics) */
\tif (x->created) jbox_redraw((t_jbox *)x);
\treturn MAX_ERR_NONE;
}
static void scmax_font_msg(t_scmax *x, t_symbol *s) {
\tt_atom a[1]; atom_setsym(a, s); scmax_set_font(x, NULL, 1, a);
}
static void scmax_fonts_msg(t_scmax *x) {
\tstd::string list; scmax_font_keys(&list);
\tobject_post((t_object *)x, "fonts: %s (in use: %s)", list.c_str(), x->font ? x->font->s_name : "?");
}'''
t = patch(t, "static t_max_err scmax_set_tabwidth", _font_block + "\nstatic t_max_err scmax_set_tabwidth", 1)
assert "static t_max_err scmax_set_font" in t, "@font setter not added"

t = patch(t, "\tx->theme = NULL; /* 0.9.13: the preset (@theme); NULL = the factory one */",
              "\tx->theme = NULL; /* 0.9.13: the preset (@theme); NULL = the factory one */\n"
              "\tx->font = gensym(\"Menlo\"); /* @font: default; attr_dictionary_process may override */", 1)
assert 'x->font = gensym("Menlo")' in t, "@font default not added"

t = patch(t, 'jgraphics_select_font_face(g, "Menlo", JGRAPHICS_FONT_SLANT_NORMAL, JGRAPHICS_FONT_WEIGHT_NORMAL);',
              'jgraphics_select_font_face(g, scmax_font_family(x->font ? x->font->s_name : "Menlo").c_str(), JGRAPHICS_FONT_SLANT_NORMAL, JGRAPHICS_FONT_WEIGHT_NORMAL);', 1)
assert 'scmax_font_family(x->font' in t, "paint not using @font"

t = patch(t, "\tstd::string theme_menu;\n\tscmax_theme_names(&theme_menu);",
              "\tstd::string theme_menu;\n\tscmax_theme_names(&theme_menu);\n\n"
              "\tstd::string font_menu;\n\tscmax_font_keys(&font_menu);", 1)
assert 'scmax_font_keys(&font_menu)' in t, "@font menu not built"

t = patch(t, '\tCLASS_ATTR_DEFAULT_SAVE(c, "fontsize", 0, "12.");',
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "fontsize", 0, "12.");\n\n'
              '\t/* --- @font: all installed families (enum from NSFontManager) --- */\n'
              '\tCLASS_ATTR_SYM(c, "font", 0, t_scmax, font);\n'
              '\tCLASS_ATTR_ACCESSORS(c, "font", NULL, (method)scmax_set_font);\n'
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "font", 0, "Menlo");\n'
              '\tCLASS_ATTR_ENUM(c, "font", 0, font_menu.c_str());\n'
              '\tclass_addmethod(c, (method)scmax_font_msg, "font", A_SYM, 0);\n'
              '\tclass_addmethod(c, (method)scmax_fonts_msg, "fonts", 0);', 1)
assert 'CLASS_ATTR_ENUM(c, "font"' in t and 'scmax_fonts_msg' in t, "@font registration not added"

# --- IDE themes: external/ide_themes.h (generated from sc_ide_conf.yaml) ---
# The built-in table lives in ../sc (untouchable); IDE themes are looked up
# after it, through the same 21-role apply, and listed after the built-ins
# so the Inspector enum and `themes` include them.
t = patch(t, '#include "sc_filedialog.h"',
              '#include "sc_filedialog.h"\n#include "sc_fonts.h"\n#include "ide_themes.h"', 1)
assert '#include "ide_themes.h"' in t, "ide_themes.h include not added"

_ide_theme_block = '''/* IDE themes (external/ide_themes.h, generated from sc_ide_conf.yaml):
 * same 21-role palette as the built-in presets, looked up after them. */
static const sc_code::Theme *scmax_ide_theme_find(const char *name) {
\tif (!name || !*name) return NULL;
\tfor (int i = 0; i < sc_code::ide_theme_count(); ++i) {
\t\tconst char *n = sc_code::ide_theme_at(i)->name;
\t\tsize_t ln = std::strlen(n), lq = std::strlen(name);
\t\tif (ln != lq) continue;
\t\tbool ok = true;
\t\tfor (size_t j = 0; j < ln; ++j) {
\t\t\tchar a = n[j], b = name[j];
\t\t\tif (a >= 'A' && a <= 'Z') a += 32;
\t\t\tif (b >= 'A' && b <= 'Z') b += 32;
\t\t\tif (a == '-' || a == '_') a = ' ';
\t\t\tif (b == '-' || b == '_') b = ' ';
\t\t\tif (a != b) { ok = false; break; }
\t\t}
\t\tif (ok) return sc_code::ide_theme_at(i);
\t}
\treturn NULL;
}
'''
t = patch(t, "/* The names, for the two messages that report a problem / the list. */",
              _ide_theme_block + "/* The names, for the two messages that report a problem / the list. */", 1)
assert 'scmax_ide_theme_find' in t, "IDE theme lookup not added"

t = patch(t, """static void scmax_theme_names(std::string *out) {
\tfor (int i = 0; i < sc_code::theme_count(); ++i) {
\t\tif (i)
\t\t\tout->append(" ");
\t\tout->append(sc_code::theme_at(i)->name);
\t}
}""", """static void scmax_theme_names(std::string *out) {
\tfor (int i = 0; i < sc_code::theme_count(); ++i) {
\t\tif (i)
\t\t\tout->append(" ");
\t\tout->append(sc_code::theme_at(i)->name);
\t}
\tfor (int i = 0; i < sc_code::ide_theme_count(); ++i) {
\t\tif (!out->empty()) out->append(" ");
\t\tout->append(sc_code::ide_theme_at(i)->name);
\t}
}""", 1)
assert 'ide_theme_count' in t, "IDE themes not listed"

t = patch(t, "\tconst sc_code::Theme *t = sc_code::theme_find(name);\n\tif (!t) {",
              "\tconst sc_code::Theme *t = sc_code::theme_find(name);\n\tif (!t) t = scmax_ide_theme_find(name); /* IDE themes, after built-ins */\n\tif (!t) {", 1)
assert 'scmax_ide_theme_find(name)' in t, "IDE theme fallback not wired"

# --- @blinkmode: "fade" (default) or "flash" (scnvim-style) ------------------
# scnvim's default eval highlight is a binary flash: `repeats` pulses of
# duration/repeats ms, spaced one `duration` apart (defaults 100 ms / 2).
# The Blink state stays the fade one; flash is computed at paint/tick time.
t = patch(t, "\tlong blinkduration;         /* blink ms (default 500, the IDE uses 600) */",
              "\tlong blinkduration;         /* blink ms (default 500, the IDE uses 600) */\n"
              "\tt_symbol *blinkmode;        /* @blinkmode: \"fade\" (default) or \"flash\" */\n"
              "\tlong blinkrepeats;          /* @blinkrepeats: flashes in flash mode (default 3) */", 1)
assert 't_symbol *blinkmode;' in t, "blinkmode field not added"

_blink_block = '''/* --- @blinkmode: "fade" (default, InCubic) or "flash" (scnvim-style) --- */
static bool scmax_blink_is_flash(t_scmax *x) {
\tif (!x->blinkmode) return false;
\tconst char *s = x->blinkmode->s_name;
\tif (std::strlen(s) != 5) return false;
\treturn !strncasecmp(s, "flash", 5);
}
static long scmax_blink_repeats(t_scmax *x) {
\treturn x->blinkrepeats < 1 ? 1 : (x->blinkrepeats > 16 ? 16 : x->blinkrepeats);
}
static double scmax_blink_flash_total(t_scmax *x) {
\tconst double d = x->blink_state.duration();
\treturn (scmax_blink_repeats(x) - 1) * d + d / (double)scmax_blink_repeats(x);
}
static double scmax_blink_alpha(t_scmax *x, double now) {
\tif (!scmax_blink_is_flash(x))
\t\treturn x->blink_state.alpha(now);
\tconst double d = x->blink_state.duration();
\tconst double on = d / (double)scmax_blink_repeats(x);
\tconst double phase = x->blink_state.elapsed(now);
\tconst long idx = (long)(phase / d);
\tif (idx >= scmax_blink_repeats(x)) return 0.;
\treturn (phase - idx * d) < on ? 1. : 0.;
}
'''
t = patch(t, "#include <cstring>", "#include <cstring>\n#include <strings.h> /* strncasecmp (blinkmode) */", 1)
t = patch(t, "static void scmax_blink_tick", _blink_block + "static void scmax_blink_tick", 1)
assert 'scmax_blink_alpha' in t, "flash alpha not added"

t = patch(t, "\tif (x->blink_state.expired(now))",
              "\tif (scmax_blink_is_flash(x) ? x->blink_state.elapsed(now) >= scmax_blink_flash_total(x)\n\t                            : x->blink_state.expired(now))", 1)
assert 'scmax_blink_flash_total(x)' in t, "flash expiry not wired"

t = patch(t, "const double a = x->blink_state.alpha(scmax_now_ms());",
              "const double a = scmax_blink_alpha(x, scmax_now_ms());", 1)
assert 'scmax_blink_alpha(x, scmax_now_ms())' in t, "flash paint not wired"

t = patch(t, "\tx->blinkduration = (long)sc_code::Blink::kDefaultDuration;",
              "\tx->blinkduration = 150; /* factory default (was the IDE's 500 fade) */\n"
              "\tx->blinkmode = gensym(\"flash\"); /* @blinkmode: flash | fade */\n"
              "\tx->blinkrepeats = 3; /* @blinkrepeats: flashes in flash mode */", 1)
assert 'x->blinkmode = gensym("flash")' in t, "blinkmode default not added"

t = patch(t, '\tCLASS_ATTR_DEFAULT_SAVE_PAINT(c, "blinkcolor", 0, SC_THEME_ONEDARK_BLINK);',
              '\tCLASS_ATTR_DEFAULT_SAVE_PAINT(c, "blinkcolor", 0, SC_THEME_ONEDARK_BLINK);\n\n'
              '\t/* --- @blinkmode: fade (default) or flash (scnvim-style double blink) --- */\n'
              '\tCLASS_ATTR_SYM(c, "blinkmode", 0, t_scmax, blinkmode);\n'
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkmode", 0, "fade");\n'
              '\tCLASS_ATTR_ENUM(c, "blinkmode", 0, "fade flash");\n'
              '\tCLASS_ATTR_LONG(c, "blinkrepeats", 0, t_scmax, blinkrepeats);\n'
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkrepeats", 0, "3");', 1)
assert 'CLASS_ATTR_ENUM(c, "blinkmode"' in t, "blinkmode registration not added"

t = patch(t, '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkduration", 0, "500");',
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkduration", 0, "150");', 1)
assert 'CLASS_ATTR_DEFAULT_SAVE(c, "blinkduration", 0, "150")' in t, "blinkduration default not changed"

t = patch(t, '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkmode", 0, "fade");',
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "blinkmode", 0, "flash");', 1)
assert 'CLASS_ATTR_DEFAULT_SAVE(c, "blinkmode", 0, "flash")' in t, "blinkmode attr default not changed"

# @postraw: default 0 (unchanged `post <symbol>` behaviour) + saveable attr.
t = patch(t, '\tx->console_on = 1;', '\tx->console_on = 1;\n\tx->postraw = 0;', 1)
t = patch(t, '\tclass_addattr(c, attr_offset_new("console", USESYM(long), 0, (method)0L, (method)scmax_console_set, calcoffset(t_scmax, console_on)));',
              '\tclass_addattr(c, attr_offset_new("console", USESYM(long), 0, (method)0L, (method)scmax_console_set, calcoffset(t_scmax, console_on)));\n'
              '\tCLASS_ATTR_LONG(c, "postraw", 0, t_scmax, postraw);\n'
              '\tCLASS_ATTR_DEFAULT_SAVE(c, "postraw", 0, "0");', 1)
assert 'CLASS_ATTR_LONG(c, "postraw"' in t and 'x->postraw = 0;' in t, "@postraw registration not added"

# Safety: no outlet references should remain.
assert "out_eval" not in t, "out_eval left in generated file"
assert "outlet_anything(x->out_eval" not in t, "eval outlet left in generated file"
assert "sc_code_" not in t or "sc_code::" in t  # only the helpers namespace may remain
assert "t_sc_code" not in t
# Only the provenance comment in the header may name sc3_tilde.
assert t.split("/* --- engine half")[0].count("sc3_tilde") == 1, "sc3_tilde leaked into the editor half"

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(t)
print(f"wrote {OUT} ({len(t.splitlines())} lines)")
