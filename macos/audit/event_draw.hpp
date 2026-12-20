#pragma once
#include "events.hpp"
#include "vertices.hpp"

namespace ck2audit {
enum class Surface { text, gold, custom };
struct EventQuad {
    Surface surface;
    unsigned id;
    unsigned line;
    std::array<Vertex,6> vertices;
};
struct EventGeometry {
    std::vector<EventQuad> quads;
    std::vector<unsigned> widths{0};
};
struct EventStyle {
    unsigned width, lineHeight, atlasWidth, atlasHeight;
    unsigned goldWidth=16, iconWidth=22, iconHeight=16;
    std::uint32_t base=0xff000000;
    std::unordered_map<char,std::uint32_t> colors;
};

// Convert expanded CK2 text to ordered batches. Do not split runs by surface
// before positioning: changing colour has zero width; icons interrupt kerning.
inline EventGeometry event_geometry(std::string_view src, const FontMetrics& font,
                                    const EventStyle& style) {
    if (!style.width || !style.lineHeight || !style.atlasWidth || !style.atlasHeight)
        throw std::runtime_error("invalid event style");
    EventGeometry out;
    std::uint32_t color = style.base;
    std::optional<unsigned> previous;
    auto newline = [&]() { out.widths.push_back(0); previous.reset(); };
    while (!src.empty()) {
        Unit u=next(src);
        if (u.truncated) throw std::runtime_error("truncated event");
        src.remove_prefix(u.bytes);
        if (u.id=='\r' || u.id=='\n') {
            if (u.id=='\r' && !src.empty() && src.front()=='\n') src.remove_prefix(1);
            newline();
            continue;
        }
        if (u.id==0xa7) {
            if (src.empty()) throw std::runtime_error("short color");
            if (src.front()=='!') color=style.base;
            else {
                auto it=style.colors.find(src.front());
                if (it==style.colors.end()) throw std::runtime_error("unknown color");
                color=it->second;
            }
            src.remove_prefix(1);
            continue;
        }
        Surface surface=Surface::text;
        unsigned id=u.id, advance=0;
        unsigned w=style.atlasWidth, h=style.atlasHeight;
        Rect r;
        if (u.id==0xa3 || u.id==0xa4) {
            previous.reset();
            unsigned frames=1;
            if (u.id==0xa3) {
                if (src.size()<2 || src[0]<'1' || src[0]>'5' || unsigned(static_cast<unsigned char>(src[1]))!=0xa3)
                    throw std::runtime_error("bad icon");
                surface=Surface::custom;
                id=unsigned(src[0]-'1');
                src.remove_prefix(2);
                frames=5;
                advance=style.iconWidth;
            } else {
                surface=Surface::gold;
                id=0;
                advance=style.goldWidth;
            }
            if (!advance || advance>4096 || !style.iconHeight || style.iconHeight>4096)
                throw std::runtime_error("invalid icon size");
            w=advance*frames;
            h=style.iconHeight;
            r={int(id*advance),0,int(advance),int(h),0,0};
        } else {
            id=font.resolve(id);
            advance=font.advance(id);
            r=font.bounds(id);
        }
        if (advance>style.width) throw std::runtime_error("overwide event item");
        std::int64_t pen=out.widths.back();
        if (previous) pen+=font.adjustment(*previous,id);
        if (pen+advance>style.width) { newline(); pen=0; }
        if (pen+advance<0) throw std::runtime_error("negative advance");
        out.widths.back()=unsigned(pen+advance);
        if (surface==Surface::text) previous=id;
        if (!r.w || !r.h) continue;
        const auto line=unsigned(out.widths.size()-1);
        const auto tint=surface==Surface::text ? color : 0xffffffffu;
        out.quads.push_back({surface,id,line,quad(r,w,h,float(pen),-float(line)*style.lineHeight,tint)});
    }
    return out;
}
}
