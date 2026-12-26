// SPDX-License-Identifier: GPL-3.0-only
/* sc_fonts.mm — installed font families through NSFontManager.
 *
 * The ObjC++ side of `@font`: `scmax.cpp` is pure C++, so the AppKit call
 * lives here (same pattern as sc_clipboard.mm). Compiled with
 * `-framework AppKit` (see Makefile).
 *
 *     This program is free software; you can redistribute it and/or modify
 *     it under the terms of the GNU General Public License as published by
 *     the Free Software Foundation; either version 3 of the License, or
 *     (at your option) any later version.
 */

#include "sc_fonts.h"

#import <AppKit/AppKit.h>

#include <algorithm>

std::vector<std::string> scmax_font_families() {
	@autoreleasepool {
		NSFontManager *fm = [NSFontManager sharedFontManager];
		NSArray<NSString *> *names = [fm availableFontFamilies];
		std::vector<std::string> out;
		if (!names)
			return out;
		for (NSString *n in names) {
			const char *utf8 = [n UTF8String];
			if (utf8 && *utf8)
				out.emplace_back(utf8);
		}
		std::sort(out.begin(), out.end());
		out.erase(std::unique(out.begin(), out.end()), out.end());
		return out;
	}
}
