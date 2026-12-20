#include <unistd.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include "preview.hpp"

// Visibility only: never invoke game functions or retain their addresses.
static void report_font_symbols() {
    const char* enabled = std::getenv("CK2_PROBE_FONTS");
    if (!enabled || std::strcmp(enabled, "1") != 0) return;
    const struct { const char* label; const char* symbol; } entries[] = {
        {"parse", "_ZN11CBitmapFont13ParseFontFileEv"},
        {"width", "_ZN11CBitmapFont16GetWidthOfStringEPKci"},
        {"vertices", "_ZN11CBitmapFont16FillVertexBufferEPvRK7CStringRK8CVector3IfES7_S7_fi"},
        {"destroy", "_ZN11CBitmapFontD1Ev"},
    };
    for (const auto& entry : entries)
        std::fprintf(stderr, "CK2_FONT_SYMBOL %s=%s\n", entry.label,
                     dlsym(RTLD_MAIN_ONLY, entry.symbol) ? "visible" : "missing");
}

__attribute__((constructor)) static void loaded() {
    std::fprintf(stderr, "CK2_PROBE_LOADED pid=%d\n", getpid());
    report_font_symbols();
    preview();
}

__attribute__((destructor)) static void unloaded() {
    ck2audit::release_bank();
    std::fprintf(stderr, "CK2_PROBE_UNLOADED pid=%d\n", getpid());
}
