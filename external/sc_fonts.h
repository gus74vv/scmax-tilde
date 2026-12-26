#ifndef SC_FONTS_H
#define SC_FONTS_H

#include <string>
#include <vector>

/* All font families installed on the system (NSFontManager, via
 * sc_fonts.mm). Sorted, deduplicated. Empty if AppKit is unavailable. */
std::vector<std::string> scmax_font_families();

#endif
