#pragma once
#include "text.hpp"

namespace ck2audit {
// DXT3 and DXT5 both use the first eight bytes of each block for alpha.
class AlphaAtlas {
    std::string_view data;
    unsigned width, height;
    bool dxt5;

    unsigned word(unsigned pos) const {
        unsigned v = 0;
        for (unsigned i = 0; i < 4; ++i)
            v |= unsigned(static_cast<unsigned char>(data.at(pos+i))) << (8*i);
        return v;
    }
public:
    explicit AlphaAtlas(std::string_view bytes) : data(bytes) {
        if (data.size() < 128 || data.substr(0,4) != "DDS " || word(4) != 124 ||
            word(76) != 32 || !(word(80) & 4) || (data.substr(84,4) != "DXT3" && data.substr(84,4) != "DXT5"))
            throw std::runtime_error("expected DXT3 or DXT5 DDS");
        dxt5 = data.substr(84,4) == "DXT5";
        width = word(16);
        height = word(12);
        if (!width || !height || width > 16384 || height > 16384 ||
            data.size()-128 < ((width+3)/4)*((height+3)/4)*16)
            throw std::runtime_error("invalid atlas size");
    }

    unsigned columns() const { return width; }
    unsigned rows() const { return height; }

    unsigned alpha(unsigned x, unsigned y) const {
        if (x >= width || y >= height) throw std::out_of_range("atlas coordinate");
        const auto block = (y/4)*((width+3)/4) + x/4;
        if (dxt5) {
            const auto* p = reinterpret_cast<const unsigned char*>(data.data()+128+16*block);
            const unsigned a=p[0], b=p[1], bit=3*(4*(y%4)+x%4);
            const unsigned offset = 2+bit/8;
            unsigned bits = p[offset];
            if (bit%8 > 5) bits |= unsigned(p[offset+1])<<8;
            const unsigned i = (bits >> (bit%8)) & 7;
            if (i == 0) return a;
            if (i == 1) return b;
            if (a > b) return ((8-i)*a+(i-1)*b)/7;
            if (i >= 6) return i == 6 ? 0 : 255;
            return ((6-i)*a+(i-1)*b)/5;
        }
        const auto byte = static_cast<unsigned char>(data[128+16*block+2*(y%4)+(x%4)/2]);
        return ((byte >> (4*(x%2))) & 15)*17;
    }
};

// Fixed-height diagnostic canvas. Keep layout advances distinct from ink bounds.
inline std::string render16(const FontData& font, const AlphaAtlas& atlas,
                            std::string_view text, unsigned width, int origin = 0) {
    if (!width || width > 4096) throw std::runtime_error("invalid canvas");
    std::string canvas(width*16, 0);
    const FontMetrics metrics(font);
    auto draw = [&](Unit u, std::int64_t pen) {
        const auto& r = metrics.bounds(u.id);
        if (r.x < 0 || r.y < 0 || r.w < 0 || r.h < 0 || r.w > 4096 || r.h > 4096)
            throw std::runtime_error("invalid glyph");
        if (r.w && r.h) atlas.alpha(unsigned(r.x)+r.w-1, unsigned(r.y)+r.h-1);
        for (int y=0; y<r.h; ++y) {
            auto dy = std::int64_t(r.dy)+y;
            if (dy < 0 || dy >= 16) continue;
            for (int x=0; x<r.w; ++x) {
                auto dx = pen+origin+r.dx+x;
                if (dx < 0 || dx >= width) continue;
                auto& pixel = canvas[dy*width+dx];
                unsigned a = atlas.alpha(unsigned(r.x)+x, unsigned(r.y)+y);
                pixel = char(a + (static_cast<unsigned char>(pixel)*(255-a)+127)/255);
            }
        }
    };
    if (layout(text, metrics, width, draw) != text.size())
        throw std::runtime_error("incomplete diagnostic line");
    return canvas;
}

inline constexpr std::string_view mixed_text = "A\x10-N\x10\x87\x65" "B\x10\xff\xff";
inline std::string mixed16(const FontData& font, const AlphaAtlas& atlas) {
    // A中文B and a deliberately absent U+FFFF.
    return render16(font, atlas, mixed_text, 64, 1);
}
} // namespace ck2audit
