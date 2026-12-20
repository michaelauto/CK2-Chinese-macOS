#pragma once
#include "text.hpp"

namespace ck2audit {
// Offline template adapter. The caller supplies values; never evaluate script.
using Values = std::unordered_map<std::string, std::string>;
inline std::string expand_event(std::string_view src, const Values& values) {
    std::string out;
    while (!src.empty()) {
        auto u = next(src);
        if (u.truncated) throw std::runtime_error("short event glyph");
        if (u.bytes == 1 && (src.front() == '[' || src.front() == '$')) {
            auto stop = src.find(src.front() == '[' ? ']' : '$', 1);
            if (stop == src.npos || stop < 2 || stop > 128)
                throw std::runtime_error("invalid event variable");
            auto var = src.substr(0,stop+1);
            auto it = values.find(std::string(var));
            if (it == values.end()) throw std::runtime_error("unknown event variable");
            std::string_view value(it->second);
            while (!value.empty()) {
                auto glyph = next(value);
                if (glyph.truncated) throw std::runtime_error("short variable glyph");
                value.remove_prefix(glyph.bytes);
            }
            out.append(it->second);
            src.remove_prefix(var.size());
        } else if (src.substr(0,2) == "\\n") {
            out.push_back('\n');
            src.remove_prefix(2);
        } else {
            out.append(src.data(),u.bytes);
            src.remove_prefix(u.bytes);
        }
        if (out.size()>1024*1024) throw std::runtime_error("event too large");
    }
    return out;
}

struct EventLine {
    std::size_t offset, bytes;
    unsigned width;
};
inline std::vector<EventLine> wrap_event(std::string_view text, const FontMetrics& font,
                                         unsigned budget) {
    std::vector<EventLine> lines;
    std::size_t pos = 0;
    for (;;) {
        unsigned width = 0;
        auto length = layout(text.substr(pos),font,budget,[&](Unit u,std::int64_t x) {
            auto edge = x + font.advance(u.id);
            if (edge < 0) throw std::runtime_error("negative event advance");
            width = static_cast<unsigned>(edge);
        });
        lines.push_back({pos,length,width});
        pos += length;
        if (pos == text.size()) break;
        if (text[pos]=='\r' || text[pos]=='\n') {
            pos += text.substr(pos,2)=="\r\n" ? 2 : 1;
        } else if (!length) {
            throw std::runtime_error("overwide or incomplete event glyph");
        }
    }
    return lines;
}
}
