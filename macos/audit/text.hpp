#pragma once
#include <cstdint>
#include <string_view>
#include <stdexcept>
#include <sstream>
#include <unordered_map>
#include <string>

namespace audit {
struct Unit {
    unsigned id;
    std::size_t bytes;
    bool truncated;
};

// Input is CK2 byte text, not UTF-8. Consume a short final escape exactly once.
inline Unit next(std::string_view s) {
    if (s.empty()) return {0, 0, false};
    const auto tag = static_cast<unsigned char>(s[0]);
    if (tag < 16 || tag > 19) return {tag, 1, false};
    if (s.size() < 3) return {0x2026, s.size(), true};
    constexpr int shifts[] = {0, -15, 0x900, 0x8f1};
    int word = static_cast<unsigned char>(s[1]) + 256 * static_cast<unsigned char>(s[2]);
    auto id = static_cast<std::uint16_t>(word + shifts[tag - 16]);
    return {id <= 0x98f ? 0x2026u : unsigned(id), 3, false};
}

using Widths = std::unordered_map<unsigned, unsigned>;

// Single-page text BMFont. Geometry and DDS bounds are checked separately in Python.
inline Widths read_font(std::istream& input) {
    Widths widths;
    std::string line;
    while (std::getline(input, line)) {
        std::istringstream row(line);
        std::string key;
        if (!(row >> key) || key != "char") continue;
        int id = -1, advance = -1, page = -1;
        while (row >> std::ws && !row.eof()) {
            int value;
            if (!std::getline(row, key, '=') || !(row >> value))
                throw std::runtime_error("invalid font field");
            if (key == "id") id = value;
            if (key == "xadvance") advance = value;
            if (key == "page") page = value;
        }
        if (id < 0 || id > 65535 || advance < 0 || page != 0)
            throw std::runtime_error("unsupported glyph metrics");
        if (!widths.emplace(id, advance).second)
            throw std::runtime_error("duplicate glyph");
    }
    if (widths.empty()) throw std::runtime_error("empty font");
    return widths;
}

// Byte offset of a fitting prefix, excluding hard breaks and incomplete escapes.
// Caller handles forced breaks and overwide first glyphs; no kerning or UI markup.
inline std::size_t fit(std::string_view s, const Widths& widths, unsigned budget) {
    std::size_t used = 0;
    while (!s.empty()) {
        auto unit = next(s);
        if (unit.truncated || unit.id == '\n' || unit.id == '\r') break;
        auto it = widths.find(unit.id);
        if (it == widths.end()) it = widths.find(0x2026);
        if (it == widths.end()) throw std::runtime_error("missing fallback");
        if (it->second > budget) break;
        budget -= it->second;
        used += unit.bytes;
        s.remove_prefix(unit.bytes);
    }
    return used;
}
} // namespace audit
