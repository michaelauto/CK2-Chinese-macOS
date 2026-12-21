#include "map_atlas.hpp"
#include "transport.hpp"
#include "../audit/atlas.hpp"
#include <iostream>

using namespace ck2zh;
#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (false)

int main(int argc,char** argv) try {
    if (argc==4 && std::string(argv[1])=="--pack-map") { pack_map(argv[2],argv[3]); return 0; }
    CHECK(argc==3);
    auto fonts=load(argv[1]);
    unsigned f=0, cases=0;
    for (auto name:{"14","16","18","24","decorative","map"}) {
        auto& face=fonts[f++];
        std::ifstream dds(std::string(argv[2])+"/zh-hans-"+name+".dds",std::ios::binary);
        std::string texture(std::istreambuf_iterator<char>(dds),{});
        ck2audit::AlphaAtlas atlas(texture);
        CHECK(atlas.columns()==unsigned(face.width) && atlas.rows()==unsigned(face.height));
        std::ifstream file(std::string(argv[2])+"/zh-hans-"+name+".fnt");
        ck2audit::FontMetrics metrics(ck2audit::read_font(file));
        CHECK(metrics.contains(127) && metrics.advance(127)+metrics.advance(32)==metrics.advance(129));
        CHECK(metrics.adjustment(127,32)==0 && int(metrics.advance(32))==face.space);
        CHECK(metrics.adjustment('A',32)==0 && metrics.adjustment(141,32)==0);
        Stream stream;
        auto has_ink=[&](Rect r) {
            for (int y=0;y<r.h;++y)
                for (int x=0;x<r.w;++x)
                    if (atlas.alpha(r.x+x,r.y+y)) return true;
            return false;
        };
        // Native Latin-1 letters in character names must have ink and must
        // never be consumed as part of the Chinese glyph transport.
        for (unsigned code=0xc0; code<=0xff; ++code) {
            if (code==0xd7 || code==0xf7) continue; // multiply, divide
            CHECK(metrics.contains(code) && metrics.advance(code)>0);
            auto r=metrics.bounds(code);
            CHECK(has_ink(r));
            auto q=ck2audit::quad(r,face.width,face.height,0,0,0xffffffff);
            CHECK(!stream.convert(fonts,q.data(),sizeof q,24));
        }
        for (unsigned i=0; i<face.glyphs.size(); ++i) {
            CHECK(has_ink(face.glyphs[i]));
            auto expected=ck2audit::quad(face.glyphs[i],face.width,face.height,30,100,0xffaabbcc);
            for (bool soft:{false,true}) {
                Vertex input[24]{};
                int pen=30, n=0;
                const unsigned codes[]={127u,soft ? 141+i/361 : (i<12*361 ? 129+i/361 : 161u),
                                        141+i/19%19,141+i%19};
                for (unsigned k=soft ? 0 : 1;k<4;++k) {
                    auto code=codes[k];
                    CHECK(metrics.contains(code));
                    auto q=ck2audit::quad(metrics.bounds(code),face.width,face.height,pen,100,0xffaabbcc);
                    for (auto& v:q) input[n++]=v;
                    pen+=metrics.advance(code);
                }
                if (soft) pen+=metrics.advance(32);
                CHECK(pen>30 && pen==30+int(metrics.advance(129)));
                if (i<unsigned(n/6-1)) {
                    Vertex padded[1200]{};
                    unsigned split=(i+1)*6;
                    std::copy_n(input,split,padded+1164-split);
                    CHECK(stream.convert(fonts,padded,sizeof padded,24) && !stream.hits);
                    CHECK(stream.convert(fonts,input+split,(n-split)*24,24) && stream.hits==1);
                    CHECK(!std::memcmp(stream.copy.data()+stream.copy.size()-144,expected.data(),144));
                    // An orphaned suffix must not borrow a prefix at another position.
                    CHECK(stream.convert(fonts,input,144,24));
                    for (int j=6;j<n;++j) input[j].x+=30;
                    CHECK(stream.convert(fonts,input+6,(n-6)*24,24) && !stream.hits);
                    for (int j=6;j<n;++j) input[j].x-=30;
                }
                for (auto stride:{24u,20u}) {
                    auto target=expected;
                    if (stride==20 && f==6) {
                        auto r=face.glyphs[i];
                        for (auto& point:target) {
                            point.x=.75f*point.x+.25f*(30+r.dx+.5f*r.w);
                            point.y=.75f*point.y+.25f*(100-r.dy-.5f*r.h);
                        }
                    }
                    unsigned char buf[24*24]{};
                    for (int j=0;j<n;++j) std::memcpy(buf+j*stride,input+j,stride);
                    if (stride==20 && (f==6 || f==4) && !soft) {
                        auto spaced=input[6];
                        for (int j=6;j<n;++j) {
                            spaced=input[j];
                            spaced.x+=3*(j/6);
                            spaced.y+=j/6;
                            std::memcpy(buf+j*stride,&spaced,stride);
                        }
                        CHECK(stream.convert(fonts,buf,n*stride,stride) && stream.hits==1);
                        for (int j=0;j<6;++j)
                            CHECK(!std::memcmp(stream.copy.data()+(n-6+j)*stride,&target[j],stride));
                        for (int j=6;j<n;++j) std::memcpy(buf+j*stride,input+j,stride);
                    }
                    // Exercise each possible seam between native uploads.
                    auto cut=6*stride*(i%(n/6));
                    if (cut) CHECK(stream.convert(fonts,buf,cut,stride) && !stream.hits);
                    CHECK(stream.convert(fonts,buf+cut,n*stride-cut,stride) && stream.hits==1);
                    auto end=stream.copy.data()+stream.copy.size()-6*stride;
                    for (int j=0;j<6;++j)
                        CHECK(!std::memcmp(end+j*stride,&target[j],stride));
                    ++cases;
                }
            }
        }
        auto ascii=ck2audit::quad(metrics.bounds('A'),face.width,face.height,0,0,0xffffffff);
        CHECK(!stream.convert(fonts,ascii.data(),sizeof ascii,24));
        CHECK(!stream.convert(fonts,ascii.data(),sizeof ascii-1,24));
    }
    std::cout<<"Chinese geometry: "<<cases<<" checks passed\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<"Chinese check failed: "<<e.what()<<'\n';
    return 1;
}
