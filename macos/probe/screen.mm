// Diagnostic only: no game-owned context, textures or window content are modified.
#define GL_SILENCE_DEPRECATION
#import <Cocoa/Cocoa.h>
#import <OpenGL/OpenGL.h>
#import <OpenGL/gl.h>
#include "../audit/gpu.hpp"
#include <memory>
#include <cstring>
#include <cstdio>

using Pixels = std::array<unsigned char, 64*16*4>;

static bool roundtrip(Pixels& data) {
    CGLPixelFormatAttribute attrs[] = {kCGLPFAAccelerated, CGLPixelFormatAttribute(0)};
    CGLPixelFormatObj format = nullptr;
    GLint count = 0;
    if (CGLChoosePixelFormat(attrs, &format, &count) || !format) return false;
    CGLContextObj ctx = nullptr;
    auto error = CGLCreateContext(format, nullptr, &ctx);
    CGLReleasePixelFormat(format);
    if (error || !ctx) return false;
    auto old = CGLGetCurrentContext();
    if (old) CGLRetainContext(old);
    bool ok = false;
    if (!CGLSetCurrentContext(ctx)) {
        GLuint texture = 0;
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 64, 16, 0, GL_RGBA, GL_UNSIGNED_BYTE, data.data());
        Pixels result{};
        glGetTexImage(GL_TEXTURE_2D, 0, GL_RGBA, GL_UNSIGNED_BYTE, result.data());
        glDeleteTextures(1, &texture);
        ok = texture && result == data && !glIsTexture(texture) && glGetError() == GL_NO_ERROR;
        data = result;
        if (CGLSetCurrentContext(old) || CGLGetCurrentContext() != old) ok = false;
    }
    if (old) CGLReleaseContext(old);
    CGLReleaseContext(ctx);
    return ok;
}

static void show(Pixels data) {
    // Wait for a large, active CK2 window. Never steal keyboard or mouse focus.
    __block unsigned ticks = 0;
    NSTimer* timer = [NSTimer timerWithTimeInterval:1 repeats:YES block:^(NSTimer* t) {
        NSWindow* game = NSApp.keyWindow;
        if (++ticks > 120) {
            [t invalidate];
            fprintf(stderr, "CK2_SCREEN timeout\n");
            return;
        }
        if (!game.visible || game.frame.size.width < 800 || game.frame.size.height < 500) return;
        [t invalidate];
        NSBitmapImageRep* bitmap = [[NSBitmapImageRep alloc]
            initWithBitmapDataPlanes:nullptr pixelsWide:64 pixelsHigh:16 bitsPerSample:8
            samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
            bytesPerRow:256 bitsPerPixel:32];
        if (!bitmap.bitmapData) return;
        memcpy(bitmap.bitmapData, data.data(), data.size());
        NSImage* image = [[NSImage alloc] initWithSize:NSMakeSize(64,16)];
        [image addRepresentation:bitmap];
        NSRect rect = NSMakeRect(NSMinX(game.frame)+24, NSMaxY(game.frame)-124, 256, 64);
        NSPanel* panel = [[NSPanel alloc] initWithContentRect:rect
            styleMask:NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
            backing:NSBackingStoreBuffered defer:NO];
        panel.releasedWhenClosed = NO;
        panel.ignoresMouseEvents = YES;
        panel.hasShadow = NO;
        NSImageView* view = [[NSImageView alloc] initWithFrame:NSMakeRect(0,0,256,64)];
        view.imageScaling = NSImageScaleAxesIndependently;
        view.image = image;
        panel.contentView = view;
        [game addChildWindow:panel ordered:NSWindowAbove];
        [panel orderFront:nil];
        fprintf(stderr, "CK2_SCREEN panel_visible=%d\n", int(panel.visible));
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 60*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
            [panel.parentWindow removeChildWindow:panel];
            [panel close];
            fprintf(stderr, "CK2_SCREEN closed\n");
        });
    }];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
}

void ck2_screen(ck2audit::FontData font, std::string bytes, bool display, bool background) {
    // Retain the atlas storage until the worker finishes, even after preview() returns.
    auto assets = std::make_shared<std::pair<ck2audit::FontData,std::string>>(
        std::move(font), std::move(bytes));
    auto work = ^{
        try {
            ck2audit::Mask alpha{};
            if (!ck2audit::rasterize(assets->first, ck2audit::AlphaAtlas(assets->second), alpha)) {
                fprintf(stderr, "CK2_GPU rasterization failed\n");
                return;
            }
            Pixels data{};
            for (unsigned i=0; i<alpha.size(); ++i) {
                for (unsigned c=0; c<3; ++c) data[4*i+c] = 20 + (235*alpha[i]+127)/255;
                data[4*i+3] = 255;
            }
            bool ok = roundtrip(data);
            fprintf(stderr, "CK2_GPU roundtrip=%s\n", ok ? "pass" : "fail");
            if (ok && display) dispatch_async(dispatch_get_main_queue(), ^{ show(data); });
        } catch (...) {
            fprintf(stderr, "CK2_GPU skipped\n");
        }
    };
    if (background) dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), work);
    else work();
}
