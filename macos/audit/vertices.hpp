#pragma once
#include "text.hpp"
#include <vector>
#include <array>

namespace ck2audit {
// Diagnostic model of the observed x86_64 screen vertex, not a game pointer.
struct Vertex {
    float x, y, z, u, v;
    std::uint32_t color;
};
static_assert(sizeof(Vertex) == 24);

inline std::array<Vertex,6> quad(const Rect& r, unsigned w, unsigned h,
                                 float pen, float top, std::uint32_t tint) {
    if (!w || !h || r.x<0 || r.y<0 || r.w<0 || r.h<0 ||
        unsigned(r.x)+r.w>w || unsigned(r.y)+r.h>h)
        throw std::runtime_error("glyph outside atlas");
    float left=pen+r.dx, right=left+r.w, upper=top-r.dy, lower=upper-r.h;
    float u0=float(r.x)/w, u1=float(unsigned(r.x)+r.w)/w;
    float v0=float(r.y)/h, v1=float(unsigned(r.y)+r.h)/h;
    Vertex bl{left,lower,0,u0,v1,tint}, tl{left,upper,0,u0,v0,tint};
    Vertex br{right,lower,0,u1,v1,tint}, tr{right,upper,0,u1,v0,tint};
    return {bl,tl,br,tr,br,tl};
}

inline std::vector<Vertex> triangles(const FontData& font, std::string_view text,
                                     unsigned w, unsigned h, unsigned budget,
                                     int origin, int top) {
    if (!w || !h) throw std::runtime_error("empty atlas");
    std::vector<Vertex> out;
    const FontMetrics metrics(font);
    auto emit = [&](Unit unit, std::int64_t pen) {
        const auto& r = metrics.bounds(unit.id);
        if (!r.w || !r.h) return;
        auto vertices = quad(r,w,h,float(pen+origin),float(top),0xffffffffu);
        out.insert(out.end(),vertices.begin(),vertices.end());
    };
    if (layout(text, metrics, budget, emit) != text.size())
        throw std::runtime_error("incomplete line");
    return out;
}
}
