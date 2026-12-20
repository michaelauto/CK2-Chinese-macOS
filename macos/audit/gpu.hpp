#pragma once
#define GL_SILENCE_DEPRECATION
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl.h>
#include "atlas.hpp"
#include "vertices.hpp"
#include <array>
#include <cstdio>

namespace ck2audit {
using Mask = std::array<unsigned char, 64*16>;

// All allocations and validation precede switching the thread's CGL context.
inline bool rasterize(const FontData& font, const AlphaAtlas& atlas, Mask& output) {
    auto w = atlas.columns(), h = atlas.rows();
    if (w*h > 8192*8192) return false;
    auto vertices = ck2audit::triangles(font, ck2audit::mixed_text, w, h, 64, 1, 16);
    auto reference = ck2audit::mixed16(font, atlas);
    std::vector<unsigned char> alpha(w*h);
    for (unsigned y=0; y<h; ++y)
        for (unsigned x=0; x<w; ++x) alpha[y*w+x] = atlas.alpha(x,y);

    if (vertices.size() != 30 || reference.size() != output.size()) return false;
    CGLPixelFormatAttribute attrs[] = {kCGLPFAAccelerated, CGLPixelFormatAttribute(0)};
    CGLPixelFormatObj format = nullptr;
    CGLContextObj ctx = nullptr;
    GLint count = 0;
    if (CGLChoosePixelFormat(attrs,&format,&count) || !format) return false;
    auto err = CGLCreateContext(format,nullptr,&ctx);
    CGLReleasePixelFormat(format);
    if (err || !ctx) return false;
    auto old = CGLGetCurrentContext();
    if (old) CGLRetainContext(old);
    if (CGLSetCurrentContext(ctx)) {
        if (old) CGLReleaseContext(old);
        CGLReleaseContext(ctx);
        return false;
    }
    GLuint fb = 0, tex[2]{};
    glGenTextures(2,tex);
    glBindTexture(GL_TEXTURE_2D,tex[0]);
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,64,16,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
    glGenFramebuffersEXT(1,&fb);
    glBindFramebufferEXT(GL_FRAMEBUFFER_EXT,fb);
    glFramebufferTexture2DEXT(GL_FRAMEBUFFER_EXT,GL_COLOR_ATTACHMENT0_EXT,GL_TEXTURE_2D,tex[0],0);
    bool ready = glCheckFramebufferStatusEXT(GL_FRAMEBUFFER_EXT)==GL_FRAMEBUFFER_COMPLETE_EXT;
    unsigned mismatch = 0;
    if (ready) {
        glViewport(0,0,64,16);
        glDisable(GL_DITHER);
        glClearColor(0,0,0,0);
        glClear(GL_COLOR_BUFFER_BIT);
        glOrtho(0,64,0,16,-1,1);
        glBindTexture(GL_TEXTURE_2D,tex[1]);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        glTexImage2D(GL_TEXTURE_2D,0,GL_ALPHA8,w,h,0,GL_ALPHA,GL_UNSIGNED_BYTE,alpha.data());
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
        glEnable(GL_TEXTURE_2D);
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
        using ck2audit::Vertex;
        glEnableClientState(GL_VERTEX_ARRAY);
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
        glEnableClientState(GL_COLOR_ARRAY);
        glVertexPointer(3,GL_FLOAT,sizeof(Vertex),&vertices[0].x);
        glTexCoordPointer(2,GL_FLOAT,sizeof(Vertex),&vertices[0].u);
        glColorPointer(4,GL_UNSIGNED_BYTE,sizeof(Vertex),&vertices[0].color);
        glDrawArrays(GL_TRIANGLES,0,GLsizei(vertices.size()));
        unsigned char result[16][64]{};
        glReadPixels(0,0,64,16,GL_ALPHA,GL_UNSIGNED_BYTE,result);
        for (unsigned i=0; i<reference.size(); ++i) {
            output[i] = result[15-i/64][i%64];
            mismatch += output[i] != static_cast<unsigned char>(reference[i]);
        }
    }
    glBindFramebufferEXT(GL_FRAMEBUFFER_EXT,0);
    glDeleteFramebuffersEXT(1,&fb);
    glDeleteTextures(2,tex);
    auto status = glGetError();
    bool restored = !CGLSetCurrentContext(old) && CGLGetCurrentContext() == old;
    if (old) CGLReleaseContext(old);
    CGLReleaseContext(ctx);
    std::fprintf(stderr, "CK2_GPU FBO=%d vertices=%zu alpha_mismatches=%u GL_error=%u restored=%d\n",
                 int(ready), vertices.size(), mismatch, status, int(restored));
    return ready && !mismatch && !status && restored;
}
} // namespace ck2audit
