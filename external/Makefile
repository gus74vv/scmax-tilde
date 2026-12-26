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
UI_SRC   := scmax.cpp sc_clipboard.mm sc_filedialog.mm sc_fonts.mm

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

.PHONY: all clean test engine_test multi_test
all: $(BIN)

# jpatcher_syms.c is C (duplicate tentative definitions are legal in C, not C++):
# compile it as a .o first, like ../sc/external/sc_code/Makefile does.
build/jpatcher_syms.o:
	@mkdir -p build
	cc -O2 $(ARCHFLAGS) -I"$(MAXINC)" -c "$(MAXINC)/common/jpatcher_syms.c" -o $@

$(BIN): scmax.cpp Sc3Engine.cpp Sc3Engine.h Sc3LangClient.h sc.mk $(SNDFILE) build/jpatcher_syms.o $(CORE_SRC) $(UI_SRC)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(ARCHFLAGS) $(WARN) \
	    -I"$(MAXINC)" -I"$(MSPINC)" $(SC_CXX_INCLUDES) \
	    $(EXTRA_CXXFLAGS) \
	    -bundle -undefined dynamic_lookup \
	    -F"$(MSPINC)" -framework MaxAudioAPI \
	    -framework AppKit -framework UniformTypeIdentifiers \
	    scmax.cpp Sc3Engine.cpp $(CORE_SRC) sc_clipboard.mm sc_filedialog.mm sc_fonts.mm \
	    build/jpatcher_syms.o \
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

test: engine_test multi_test
	./build/engine_test
	SC3_SR=44100 ./build/engine_test
	./build/multi_test

clean:
	rm -rf build
