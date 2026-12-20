#pragma once
#include <vector>
#include <optional>
#include <cstdint>
#include <string_view>
#include <stdexcept>
#include <sstream>
#include <unordered_map>
#include <string>

namespace ck2audit {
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

// A field terminator must be a standalone byte, not an escape payload.
inline std::string_view first_field(std::string_view s) {
    for (std::size_t i=0; i<s.size();) {
        if (s[i]==';') return s.substr(0,i);
        if (s[i]=='\r' || s[i]=='\n') break;
        auto u=next(s.substr(i));
        if (u.truncated) break;
        i+=u.bytes;
    }
    throw std::runtime_error("unterminated localisation field");
}

using Widths = std::unordered_map<unsigned, unsigned>;

using Pairs = std::unordered_map<std::uint32_t, int>;
struct Rect {
    int x=-1, y=-1, w=-1, h=-1, dx=0, dy=0;
};
struct FontData {
    std::unordered_map<unsigned, Rect> rects;
    Widths widths;
    Pairs pairs;
};

inline std::uint32_t pair_key(unsigned left, unsigned right) {
    return (left << 16) | right;
}

// Single-page text BMFont. Geometry and DDS bounds are checked separately in Python.
inline FontData read_font(std::istream& input) {
    FontData font;
    auto& widths = font.widths;
    std::string line;
    while (std::getline(input, line)) {
        std::istringstream row(line);
        std::string key;
        if (!(row >> key) || (key != "char" && key != "kerning")) continue;
        const bool pair = key == "kerning";
        int first = -1, second = -1, amount = 128;
        Rect rect;
        int id = -1, advance = -1, page = -1;
        while (row >> std::ws && !row.eof()) {
            int value;
            if (!std::getline(row, key, '=') || !(row >> value))
                throw std::runtime_error("invalid font field");
            if (key == "first") first = value;
            if (key == "second") second = value;
            if (key == "amount") amount = value;
            if (key == "x") rect.x = value;
            if (key == "y") rect.y = value;
            if (key == "width") rect.w = value;
            if (key == "height") rect.h = value;
            if (key == "xoffset") rect.dx = value;
            if (key == "yoffset") rect.dy = value;
            if (key == "id") id = value;
            if (key == "xadvance") advance = value;
            if (key == "page") page = value;
        }
        if (pair) {
            if (first < 0 || first > 65535 || second < 0 || second > 65535 ||
                amount < -128 || amount > 127)
                throw std::runtime_error("invalid kerning");
            if (!font.pairs.emplace(pair_key(first, second), amount).second)
                throw std::runtime_error("duplicate kerning");
            continue;
        }
        if (id < 0 || id > 65535 || advance < 0 || page != 0)
            throw std::runtime_error("unsupported glyph metrics");
        if (!widths.emplace(id, advance).second)
            throw std::runtime_error("duplicate glyph");
        font.rects.emplace(id, rect);
    }
    if (widths.empty()) throw std::runtime_error("empty font");
    for (const auto& [key, amount] : font.pairs) {
        if (!widths.count(key >> 16) || !widths.count(key & 65535))
            throw std::runtime_error("unknown kerning glyph");
    }
    return font;
}

// Owned per-font index. Zero means absent; a real glyph may have zero advance.
// Keep 32-bit record indices so even the 65536th record is representable.
class FontMetrics {
    struct Glyph { unsigned advance; Rect rect; };
    std::vector<std::uint32_t> index;
    std::vector<Glyph> records;
    Pairs pairs;
public:
    static constexpr unsigned capacity = 1u << 16;

    explicit FontMetrics(const Widths& widths) : index(capacity, 0) {
        records.reserve(widths.size());
        for (auto [id, width] : widths) {
            if (id >= capacity) throw std::out_of_range("glyph ID");
            records.push_back({width, {}});
            index[id] = static_cast<std::uint32_t>(records.size());
        }
    }

    explicit FontMetrics(const FontData& data) : FontMetrics(data.widths) {
        pairs = data.pairs;
        for (const auto& [id, rect] : data.rects) {
            if (!contains(id)) throw std::runtime_error("orphan glyph bounds");
            records[index[id]-1].rect = rect;
        }
    }

    bool contains(unsigned id) const {
        return id < capacity && index[id] != 0;
    }

    int adjustment(unsigned left, unsigned right) const {
        auto it = pairs.find(pair_key(left, right));
        return it == pairs.end() ? 0 : it->second;
    }

    unsigned resolve(unsigned id) const {
        if (contains(id)) return id;
        if (contains(0x2026)) return 0x2026;
        if (contains('?')) return '?';
        throw std::runtime_error("missing fallback");
    }

    unsigned advance(unsigned id) const {
        return records[index[resolve(id)]-1].advance;
    }

    const Rect& bounds(unsigned id) const {
        return records[index[resolve(id)]-1].rect;
    }
};

// Measure and emit the same prefix. Charge a pair only if both glyphs fit.
template<class Emit>
inline std::size_t layout(std::string_view s, const FontMetrics& font,
                          unsigned budget, Emit emit) {
    std::size_t used = 0;
    std::int64_t pen = 0;
    std::optional<unsigned> previous;
    while (!s.empty()) {
        auto unit = next(s);
        if (unit.truncated || unit.id == '\n' || unit.id == '\r') break;
        unit.id = font.resolve(unit.id);
        const auto x = pen + (previous ? font.adjustment(*previous, unit.id) : 0);
        pen = x + font.advance(unit.id);
        if (pen > budget) break;
        emit(unit, x);
        previous = unit.id;
        used += unit.bytes;
        s.remove_prefix(unit.bytes);
    }
    return used;
}

inline std::size_t fit(std::string_view s, const FontMetrics& font, unsigned budget) {
    return layout(s, font, budget, [](Unit, std::int64_t) {});
}
} // namespace ck2audit
