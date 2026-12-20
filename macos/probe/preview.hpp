#pragma once
#include "../audit/atlas.hpp"
#include <CommonCrypto/CommonDigest.h>
#include <fstream>
#include <cstdio>
#include <cstdlib>

#ifdef CK2_SCREEN
void ck2_screen(ck2audit::FontData, std::string, bool, bool);
#endif

static std::string read_asset(const std::string& path) {
    std::ifstream stream(path, std::ios::binary | std::ios::ate);
    const auto size = stream.tellg();
    if (size <= 0 || size > 64*1024*1024) throw std::runtime_error("invalid asset");
    std::string data(static_cast<std::size_t>(size), 0);
    if (!stream.seekg(0).read(data.data(), size)) throw std::runtime_error("short read");
    return data;
}

#include "font-bank.hpp"
static void preview() noexcept {
    const char* dir = std::getenv("CK2_PROBE_PREVIEW");
    if (!dir || !*dir) return;
    try {
        const char* bank = std::getenv("CK2_PROBE_BANK");
        if (bank && std::strcmp(bank, "1") == 0) ck2audit::load_bank(dir);
        const auto stem = std::string(dir) + "/zh-hans-16";
        std::istringstream input(read_asset(stem+".fnt"));
        auto font = ck2audit::read_font(input);
        auto bytes = read_asset(stem+".dds");
        auto pixels = ck2audit::mixed16(font, ck2audit::AlphaAtlas(bytes));
        if (pixels.find_first_not_of(char(0)) == std::string::npos)
            throw std::runtime_error("empty preview");
        unsigned char digest[CC_SHA256_DIGEST_LENGTH];
        CC_SHA256(pixels.data(), static_cast<CC_LONG>(pixels.size()), digest);
        char hex[65];
        for (unsigned i=0; i<sizeof digest; ++i)
            std::snprintf(hex+2*i, 3, "%02x", unsigned(digest[i]));
        std::fprintf(stderr, "CK2_PREVIEW pid=%d cpu=64x16 sha256=%s\n", getpid(), hex);
#ifdef CK2_SCREEN
        const char* mode = std::getenv("CK2_PROBE_SCREEN");
        if (mode && (!std::strcmp(mode, "gpu") || !std::strcmp(mode, "panel") || !std::strcmp(mode, "triangles")))
            ck2_screen(std::move(font), std::move(bytes), !std::strcmp(mode, "panel"), std::strcmp(mode, "gpu") != 0);
#endif
    } catch (...) {
        std::fprintf(stderr, "CK2_PREVIEW skipped\n");
    }
}
