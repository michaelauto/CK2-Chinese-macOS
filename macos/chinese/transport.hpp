#pragma once
#include "../audit/vertices.hpp"
#include <cmath>
#include <cstring>
#include <fstream>
#include <algorithm>
#include <bitset>

namespace ck2zh {
using ck2audit::Rect;
using ck2audit::Vertex;
constexpr unsigned capacity = 13*19*19;

struct Face {
    int width, height, space;
    std::vector<Rect> glyphs;
};
using Fonts = std::array<Face,6>;

inline Fonts load(const std::string& dir) {
    std::ifstream codes(dir+"/zh.ids",std::ios::binary);
    std::vector<unsigned> ids;
    std::bitset<65536> seen;
    for (int lo; (lo=codes.get())!=EOF;) {
        int hi=codes.get();
        if (hi<0 || ids.size()>=capacity) throw std::runtime_error("broken codebook");
        unsigned id=unsigned(lo+256*hi);
        if (id<=0x98f || seen[id]) throw std::runtime_error("invalid code");
        seen.set(id);
        ids.push_back(id);
    }
    if (ids.empty()) throw std::runtime_error("empty codebook");
    Fonts fonts{};
    unsigned i=0;
    for (auto name:{"14","16","18","24","decorative","map"}) {
        auto stem=dir+"/zh-hans-"+name;
        std::ifstream fnt(stem+".fnt"), dds(stem+".dds",std::ios::binary);
        std::uint32_t hdr[5]{};
        if (!dds.read(reinterpret_cast<char*>(hdr),sizeof hdr) || hdr[0]!=0x20534444 ||
            !hdr[3] || !hdr[4] || hdr[3]>8192 || hdr[4]>8192)
            throw std::runtime_error("invalid Chinese texture");
        ck2audit::FontMetrics table(ck2audit::read_font(fnt));
        auto& face=fonts[i++];
        face.width=int(hdr[4]);
        face.height=int(hdr[3]);
        face.space=int(table.advance(32));
        for (auto id:ids) {
            if (!table.contains(id)) throw std::runtime_error("incomplete Chinese coverage");
            auto r=table.bounds(id);
            if (r.x<0 || r.y<0 || r.w<=0 || r.h<=0 || r.w>128 || r.h>128 ||
                r.x>face.width-r.w || r.y>face.height-r.h || std::abs(long(r.dx))>128 ||
                std::abs(long(r.dy))>128) throw std::runtime_error("invalid glyph geometry");
            face.glyphs.push_back(r);
        }
    }
    return fonts;
}

struct Marker {
    unsigned face, digit;
    int corner[6]; // low bit = right, next bit = bottom
    int at[4];
};
inline bool near(float a,float b) { return std::abs(a-b)<0.001f; }

// Identify an 8x8 marker by all six UV pairs. Native text and map triangles
// can have different winding/order; never guess based on the buffer size alone.
inline bool marker(const Fonts& fonts,const Vertex* v,Marker& m) {
    for (unsigned f=0; f<fonts.size(); ++f) {
        const auto& face=fonts[f];
        const float t=float(272+32*f);
        const float y=v[0].v*face.height;
        if (!near(y,t) && !near(y,t+8)) continue;
        const float x=v[0].u*face.width;
        if (!(x>=79.999f && x<=600.001f)) continue;
        unsigned digit=unsigned(x-63.99f)/16;
        if (digit==32 && face.glyphs.size()<=12*19*19) continue;
        float left=64+16*digit;
        unsigned seen=0;
        for (int j=0;j<6;++j) {
            float u=v[j].u*face.width-left, w=v[j].v*face.height-t;
            if ((!near(u,0) && !near(u,8)) || (!near(w,0) && !near(w,8)) ||
                !std::isfinite(v[j].x) || !std::isfinite(v[j].y) || !std::isfinite(v[j].z)) break;
            int corner=int(u>4)+2*int(w>4);
            if (seen & (1u<<corner)) {
                const auto& prev=v[m.at[corner]];
                if (!near(prev.x,v[j].x) || !near(prev.y,v[j].y) || !near(prev.z,v[j].z)) break;
            }
            m.at[corner]=j;
            m.corner[j]=corner;
            seen |= 1u<<(corner+4*(j/3));
            if (j==5 && ((seen&15)|(seen>>4))==15 &&
                __builtin_popcount(seen)==6) {
                m.face=f;
                m.digit=digit;
                return true;
            }
        }
    }
    return false;
}

// Reconstruct local horizontal/vertical axes from the original quad, so this
// also works with tilted, scaled and rotated text. Keep the native tint and depth.
inline void place(Vertex* v,const Marker& m,const Face& face,Rect r,float scale=1.f) {
    const auto tl=v[m.at[0]], tr=v[m.at[1]], bl=v[m.at[2]];
    for (int j=0;j<6;++j) {
        int x=(m.corner[j]&1)?r.w:0, y=(m.corner[j]&2)?r.h:0;
        // Shrink around the glyph centre in map space, not in texture space.
        float a=(x+r.dx+(r.w*.5f-x)*(1-scale))/8;
        float b=(y+r.dy+(r.h*.5f-y)*(1-scale))/8;
        auto point=[&](float o,float h,float d){return o+(h-o)*a+(d-o)*b;};
        v[j].x=point(tl.x,tr.x,bl.x);
        v[j].y=point(tl.y,tr.y,bl.y);
        v[j].z=point(tl.z,tr.z,bl.z);
        v[j].u=float(r.x+x)/face.width;
        v[j].v=float(r.y+y)/face.height;
    }
}

struct Stream {
    unsigned pending=0, index=0, family=0;
    bool beforeSpace=false;
    Vertex origin{};
    Vertex mapHead[6]{};
    Marker mapMarker{};
    std::vector<unsigned char> copy;
    unsigned hits=0, fragments=0;
    // The game may split a token between two GPU submissions. Only continue
    // it at the same pen position and with the same font.
    bool convert(const Fonts& fonts,const void* data,std::size_t size,unsigned stride) {
        hits=fragments=0;
        if ((stride!=24 && stride!=20) || !data || !size || size%(stride*6) || size>4*1024*1024) {
            pending=0;
            return false;
        }
        const auto* src=static_cast<const unsigned char*>(data);
        bool changed=false;
        for (std::size_t pos=0;pos<size;pos+=6*stride) {
            // RenderToScreen flushes at 1164 vertices but can upload all
            // 1200. Do not let the six unused quads consume a partial token.
            if (stride==24 && size==1200*24 && pos==1164*24 && pending) {
                Vertex next[6];
                std::memcpy(next,src+pos,sizeof next);
                Marker suffix{};
                if (!marker(fonts,next,suffix)) break;
            }
            float v0;
            std::memcpy(&v0,src+pos+16,4);
            if (!(v0>0.04f && v0<0.2f)) { pending=0; continue; }
            Vertex v[6]{};
            for (unsigned j=0;j<6;++j) std::memcpy(&v[j],src+pos+j*stride,stride);
            Marker m{};
            if (!marker(fonts,v,m)) { pending=0; continue; }
            if (!changed) { copy.assign(src,src+size); changed=true; }
            auto& f=fonts[m.face];
            auto& tl=v[m.at[0]];
            bool draw=false;
            // Realm labels can space and rotate each byte independently.
            // Keep the advancing head's basis for a contiguous map token.
            const bool realm=stride==20 && (m.face==5 || m.face==3);

            if (m.digit<13 || m.digit>=32) {
                pending=1;
                beforeSpace=m.digit==33;
                index=beforeSpace ? 0 : (m.digit==32 ? 12 : m.digit-1);
                family=m.face;
                origin=tl;
                if (realm) {
                    std::copy_n(v,6,mapHead);
                    mapMarker=m;
                }
            } else if (pending && family==m.face && ((realm && pos>=pending*6*stride) || (near(origin.x,tl.x) &&
                       near(origin.y,tl.y) && near(origin.z,tl.z)))) {
                index=index*19+m.digit-13;
                if (++pending==(beforeSpace ? 4u : 3u)) {
                    draw=index<f.glyphs.size();
                    pending=0;
                }
            } else pending=0;
            if (draw) {
                auto glyph=f.glyphs[index];
                if (beforeSpace) glyph.dx+=f.space;
                if (realm) {
                    std::copy_n(mapHead,6,v);
                    place(v,mapMarker,f,glyph,m.face==5 ? .75f : 1.f);
                } else place(v,m,f,glyph);
                ++hits;
            } else {
                // Degenerate prefix or clipped sequence: never sample marker pixels.
                for (auto& p:v) p=tl;
            }
            ++fragments;
            for (unsigned j=0;j<6;++j) std::memcpy(copy.data()+pos+j*stride,&v[j],stride);
        }
        return changed;
    }
};
}
