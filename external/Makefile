# SPDX-License-Identifier: GPL-3.0-only
# Makefile — scmax~ spike: editor + engine in one jbox (dsp64) object.
#
#   make build/scmax~        # bundle binary (flags in sc.mk, as in ../sc)
#   ./build.sh               # bundle + staged payload + install in Max Library
#
# Sources are a snapshot of ../sc (see tools/gen_scmax.py); ../sc is untouched.

include sc.mk

MAX_SDK ?= $(HOME)/Documents/Max 9/Packages/max-sdk/source/max-sdk-base
MAXINC  := $(MAX_SDK)/c74support/max-includes
MSPINC  := $(MAX_SDK)/c74support/msp-includes

CXX       := c++
CXXFLAGS  := -stdlib=libc++ -O2 -g -std=gnu++17
SC3_ARCH  ?= arm64
SC3_MINOS ?= 11.0
ARCHFLAGS := -arch $(SC3_ARCH) -mmacosx-version-min=$(SC3_MINOS)

WARN := -Wall -Wextra -Wno-unused-parameter -Wno-cast-function-type-mismatch

BIN := build/scmax~

# Editor core (pure C++, from ../sc/external/sc_code/Makefile) + UI.
CORE_SRC := sc_lexer.cpp sc_region.cpp sc_buffer.cpp sc_indent.cpp sc_scroll.cpp sc_highlight.cpp \
            sc_bracket.cpp sc_wrap.cpp sc_blink.cpp sc_snip.cpp sc_path.cpp sc_index.cpp \
            sc_call.cpp sc_bar.cpp sc_complete.cpp sc_theme.cpp
CORE_HDR := sc_lexer.h sc_region.h sc_buffer.h sc_indent.h sc_scroll.h sc_highlight.h sc_bracket.h \
            sc_wrap.h sc_blink.h sc_snip.h sc_path.h sc_index.h sc_call.h sc_bar.h sc_complete.h sc_theme.h
UI_SRC   := scmax.cpp sc_clipboard.mm sc_filedialog.mm sc_fonts.mm
# Local headers every TU may include: objects rebuild when any of them
# changes, but only the affected TUs, not the whole link.
ALL_HDR  := $(CORE_HDR) Sc3Engine.h Sc3LangClient.h sc_clipboard.h sc_filedialog.h sc_fonts.h ide_themes.h
# Object files (build/%.o) instead of one monolithic link invocation:
# a change to one .cpp/.mm recompiles only its object.
ALL_OBJ  := $(patsubst %.cpp,build/%.o,$(CORE_SRC)) build/scmax.o build/Sc3Engine.o \
            build/sc_clipboard.o build/sc_filedialog.o build/sc_fonts.o build/jpatcher_syms.o

# --- libsndfile copied from SC.app (same rule as ../sc/external/Makefile) ---
$(SNDFILE):
	@test -f "$(SNDFILE_SRC)" || { \
	  echo "ERROR: missing $(SNDFILE_SRC)" >&2; exit 1; }
	@mkdir -p "$(SNDFILE_DIR)"
	cp "$(SNDFILE_SRC)" $@
	@if [ "$$(lipo -archs $@)" != "$(SC3_ARCH)" ]; then \
	  lipo -thin $(SC3_ARCH) $@ -output $@.thin && mv $@.thin $@; \
	fi
	install_name_tool -id "$(SNDFILE_ID)" $@
	@codesign --force --sign - $@ 2>/dev/null || \
	  echo "WARNING: ad-hoc codesign failed on $@"

.PHONY: all clean test engine_test multi_test threadbus_logic_test selfcontained_test payload editor_test
all: $(BIN)

# jpatcher_syms.c is C (duplicate tentative definitions are legal in C, not C++):
# compile it as a .o first, like ../sc/external/sc_code/Makefile does.
build/jpatcher_syms.o:
	@mkdir -p build
	cc -O2 $(ARCHFLAGS) -I"$(MAXINC)" -c "$(MAXINC)/common/jpatcher_syms.c" -o $@

build/%.o: %.cpp $(ALL_HDR) sc.mk
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(WARN) \
	    -I"$(MAXINC)" -I"$(MSPINC)" $(SC_CXX_INCLUDES) \
	    $(EXTRA_CXXFLAGS) -c $< -o $@

build/%.o: %.mm $(ALL_HDR) sc.mk
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(WARN) \
	    -I"$(MAXINC)" -I"$(MSPINC)" $(SC_CXX_INCLUDES) \
	    $(EXTRA_CXXFLAGS) -c $< -o $@

$(BIN): $(ALL_OBJ) $(SNDFILE)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(WARN) \
	    -I"$(MAXINC)" -I"$(MSPINC)" $(SC_CXX_INCLUDES) \
	    $(EXTRA_CXXFLAGS) \
	    -bundle -undefined dynamic_lookup \
	    -F"$(MSPINC)" -framework MaxAudioAPI \
	    -framework AppKit -framework UniformTypeIdentifiers \
	    $(ALL_OBJ) \
	    $(SC_LIBS) $(EXTRA_LDFLAGS) \
	    -o $@

# --- headless tests (no Max), ported verbatim from ../sc @ e67ee56 --------
# They compile against this repo's Sc3Engine.cpp (diverged from ../sc only
# with the server-strip counters) and use ../phase1/compat/SCMaxCompat as
# the compat module. Run from external/ (defaults are relative to it).
engine_test: tests/engine_test.cpp Sc3Engine.cpp Sc3Engine.h Sc3LangClient.h $(SNDFILE)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(SC_CXX_INCLUDES) $(EXTRA_CXXFLAGS) \
	    tests/engine_test.cpp Sc3Engine.cpp -o build/engine_test $(SC_LIBS) $(EXTRA_LDFLAGS)

multi_test: tests/multi_test.cpp Sc3Engine.cpp Sc3Engine.h Sc3LangClient.h $(SNDFILE)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(SC_CXX_INCLUDES) $(EXTRA_CXXFLAGS) \
	    tests/multi_test.cpp Sc3Engine.cpp -o build/multi_test $(SC_LIBS) $(EXTRA_LDFLAGS)

test: engine_test multi_test threadbus_logic_test selfcontained_test editor_test
	./build/engine_test
	SC3_SR=44100 ./build/engine_test
	./build/multi_test
	./build/selfcontained_test

# --- editor core tests (pure C++, no SC, no Max) -----------------------------
# Ported verbatim from ../sc/external/sc_code/tests (../sc @ e67ee56); each
# compiles against the whole CORE_SRC (a superset of the per-test deps in
# ../sc's Makefile). `index-real` (sclang dump) is not part of this gate.
EDITOR_TESTS := lexer_test region_test buffer_test indent_test scroll_test \
                highlight_test bracket_test wrap_test blink_test snip_test \
                path_test index_test call_test bar_test complete_test theme_test
build/%_test: tests/%_test.cpp $(CORE_SRC) $(CORE_HDR)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $< $(CORE_SRC) -o $@
editor_test: $(addprefix build/,$(EDITOR_TESTS))
	@for t in $(EDITOR_TESTS); do ./build/$$t || exit 1; done

# --- per-instance bus logic (sclang only, no server/World) -------------------
# Fixture: stock class library (vendor SC) + this repo's SCMaxCompat, built
# like `make -C ../phase1 compat` in ../sc. The module copy is refreshed on
# every run so the test never sees a stale SCMaxCompat.
CLFIXTURE := build/cl/SCClassLibrary
$(CLFIXTURE):
	@rm -rf build/cl
	@mkdir -p build/cl
	cp -R "$(SC)/SCClassLibrary" "$(CLFIXTURE)"
	cp -R ../phase1/compat/SCMaxCompat "$(CLFIXTURE)/SCMaxCompat"
threadbus_logic_test: tests/threadbus_logic_test.cpp $(CLFIXTURE)
	@rm -rf "$(CLFIXTURE)/SCMaxCompat" && cp -R ../phase1/compat/SCMaxCompat "$(CLFIXTURE)/SCMaxCompat"
	@ln -sfn "$(abspath $(CLFIXTURE))" build/SCClassLibrary
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(SC_CXX_INCLUDES) $(EXTRA_CXXFLAGS) \
	    tests/threadbus_logic_test.cpp -o build/threadbus_logic_test $(SC_LIBS) $(EXTRA_LDFLAGS)
	./build/threadbus_logic_test

# --- self-contained boot from a staged payload (no SC.app) -------------------
PAYLOAD := build/payload
COMPAT_SC := $(wildcard ../phase1/compat/SCMaxCompat/*.sc ../phase1/compat/SCMaxCompat/*/*.sc)
$(PAYLOAD)/Contents/Resources/SCClassLibrary: scripts/stage_bundle.sh $(SNDFILE) $(COMPAT_SC)
	@mkdir -p $(PAYLOAD)/Contents/MacOS
	SC_APP="$(SC_APP)" sh scripts/stage_bundle.sh $(PAYLOAD) $(SC3_ARCH)

payload: $(PAYLOAD)/Contents/Resources/SCClassLibrary

selfcontained_test: tests/selfcontained_test.cpp Sc3Engine.cpp Sc3Engine.h Sc3LangClient.h $(SNDFILE) $(PAYLOAD)/Contents/Resources/SCClassLibrary
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(SC_CXX_INCLUDES) $(EXTRA_CXXFLAGS) \
	    tests/selfcontained_test.cpp Sc3Engine.cpp -o build/selfcontained_test $(SC_LIBS) $(EXTRA_LDFLAGS)

clean:
	rm -rf build
