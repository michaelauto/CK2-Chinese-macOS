#pragma once
#include "../audit/atlas.hpp"
#include <fstream>
#include <cmath>
#include <iostream>

namespace ck2zh {
// Input rows pair old and new glyph rectangles. Resample alpha before
// quantizing, never filter neighbouring glyphs into the three-pixel halo.
inline void pack_map(const char* source, const char* destination) {
    std::ifstream in(source,std::ios::binary);
    std::string data(std::istreambuf_iterator<char>(in),{});
    ck2audit::AlphaAtlas atlas(data);
    constexpr int side=4096;
    std::string out=data.substr(0,128);
    out.resize(128+side*side,0);
    auto word=[&](int pos,unsigned value){
        for(int i=0;i<4;++i) out[pos+i]=char(value>>(8*i));
    };
    word(12,side); word(16,side); word(20,side*side); word(28,1);
    out.replace(84,4,"DXT3");
    // Fixed RGB565 ink and parchment endpoints; 2 and 3 interpolate.
    for(int i=136;i<int(out.size());i+=16) word(i,0xbdb52945);
    int sx,sy,sw,sh,x,y,w,h;
    while(std::cin>>sx>>sy>>sw>>sh>>x>>y>>w>>h) {
        if(sx<0 || sy<0 || sw<1 || sh<1 || sw>128 || sh>128 ||
           x<0 || y<0 || w<1 || h<1 || w>128 || h>128 || x>side-w || y>side-h)
            throw std::runtime_error("invalid map rectangle");
        for(int j=0;j<h;++j) for(int i=0;i<w;++i) {
            double u=(i+.5)*sw/w-.5, v=(j+.5)*sh/h-.5;
            int a=int(u), b=int(v);
            u-=a; v-=b;
            auto row=[&](int r){
                return (1-u)*atlas.alpha(sx+a,sy+r)+u*atlas.alpha(sx+std::min(a+1,sw-1),sy+r);
            };
            double coverage=((1-v)*row(b)+v*row(std::min(b+1,sh-1)))/255.;
            // Pull the ink edge inward and attenuate the translucent halo.
            double edge=std::min({atlas.alpha(sx+std::max(0,a-1),sy+b),
                                  atlas.alpha(sx+std::min(sw-1,a+1),sy+b),
                                  atlas.alpha(sx+a,sy+std::max(0,b-1)),
                                  atlas.alpha(sx+a,sy+std::min(sh-1,b+1))})/255.;
            coverage-=.15*std::max(0.,coverage-edge);
            unsigned alpha=unsigned(std::round(15*coverage*(.65+.35*coverage)));
            unsigned color=alpha>=12?0:alpha>=9?2:alpha>=6?3:1;
            int px=x+i, py=y+j, k=4*(py%4)+px%4;
            int block=128+16*((py/4)*(side/4)+px/4);
            out[block+k/2]|=char(alpha<<(4*(k%2)));
            out[block+12+k/4]|=char(color<<(2*(k%4)));
        }
    }
    std::ofstream file(destination,std::ios::binary);
    file.exceptions(std::ios::failbit|std::ios::badbit);
    file.write(out.data(),out.size());
    file.close();
}
}
