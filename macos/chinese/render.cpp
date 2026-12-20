// Local CK2 font adapter. Use the exported GLEW dispatch slot after GL init;
// never patch executable instructions or write to CK2's vertex arrays.
#define GL_SILENCE_DEPRECATION
#include <OpenGL/gl.h>
#include <dlfcn.h>
#include <cstdio>
#include <cstdlib>
#include <atomic>
#include "transport.hpp"

namespace {
using Upload=decltype(&glBufferDataARB);
Upload* slot=nullptr;
Upload original=nullptr;
ck2zh::Fonts* fonts=nullptr;
std::atomic<unsigned long long> total{0}, batches{0};
std::atomic<unsigned> installations{0};
std::atomic<unsigned long long> uploads{0};

void upload(GLenum target,GLsizeiptrARB size,const void* data,GLenum usage) noexcept {
    if (target==GL_ARRAY_BUFFER && data && size>=120 && size<=4*1024*1024 && size%24==0) {
        auto num=++uploads;
        if (num<=3 || (num&(num-1))==0)
            std::fprintf(stderr,"CK2_ZH uploads=%llu bytes=%ld\n",num,long(size));
        try {
            thread_local ck2zh::Stream ui, map;
            ck2zh::Stream* changed=nullptr;
            if (size%144==0 && ui.convert(*fonts,data,size,24)) changed=&ui;
            else if (size%120==0 && map.convert(*fonts,data,size,20)) changed=&map;
            if (changed) {
                auto n=++batches;
                auto count=(total+=changed->hits);
                if (n<=5 || (n&(n-1))==0)
                    std::fprintf(stderr,"CK2_ZH batches=%llu glyphs=%llu stride=%d markers=%u resolved=%u\n",
                                 n,count,changed==&ui?24:20,changed->fragments,changed->hits);
                data=changed->copy.data();
            }
        } catch (...) {
            std::fprintf(stderr,"CK2_ZH skipped upload\n");
        }
    }
    original(target,size,data,usage);
}

void clear(GLbitfield mask) {
    // The launcher and game initialise GLEW separately in the same process.
    if (slot && *slot && *slot!=upload) {
        Upload current=*slot;
        if ((current==glBufferDataARB || current==glBufferData) && (!original || original==current)) {
            original=current;
            *slot=upload;
            std::fprintf(stderr,"CK2_ZH OpenGL font adapter active generation=%u\n",++installations);
        } else {
            std::fprintf(stderr,"CK2_ZH unknown OpenGL provider; skipped\n");
            slot=nullptr;
        }
    }
    glClear(mask);
}

__attribute__((used,section("__DATA,__interpose")))
const struct { decltype(&glClear) replacement,system; } binding={clear,glClear};

__attribute__((constructor)) void load() noexcept {
    const char* dir=std::getenv("CK2_ZH_BANK");
    if (!dir || !*dir || std::strcmp(getprogname(),"ck2")!=0) return;
    try {
        auto dispatch=static_cast<Upload*>(dlsym(RTLD_MAIN_ONLY,"__glewBufferDataARB"));
        if (!dispatch || !dlsym(RTLD_MAIN_ONLY,"_ZN11CBitmapFont13ParseFontFileEv"))
            throw std::runtime_error("CK2 font or GLEW symbol unavailable");
        fonts=new ck2zh::Fonts(ck2zh::load(dir));
        slot=dispatch;
        std::fprintf(stderr,"CK2_ZH ready ids=%zu\n",fonts->front().glyphs.size());
    } catch (const std::exception& e) {
        std::fprintf(stderr,"CK2_ZH disabled: %s\n",e.what());
    }
}

__attribute__((destructor)) void unload() {
    if (!fonts) return;
    bool owned=slot && *slot==upload;
    if (owned) *slot=original;
    std::fprintf(stderr,"CK2_ZH end batches=%llu glyphs=%llu restored=%d uploads=%llu\n",
                 batches.load(),total.load(),int(owned && *slot==original),uploads.load());
    delete fonts;
    fonts=nullptr;
}
}
