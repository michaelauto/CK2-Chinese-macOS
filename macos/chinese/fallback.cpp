// Render only missing BMP characters using local macOS font fallback. The
// generated masks are temporary, not distributed font assets.
#include <CoreText/CoreText.h>
#include <CoreGraphics/CoreGraphics.h>
#include <algorithm>
#include <cmath>
#include <iostream>
#include <vector>

int main() {
    unsigned size, code;
    while (std::cin >> size >> code) {
        if (size<8 || size>96 || code>65535) return 1;
        UniChar ch=static_cast<UniChar>(code);
        auto s=CFStringCreateWithCharacters(nullptr,&ch,1);
        const bool latin=code>=192 && code<=255;
        auto base=CTFontCreateWithName(latin ? CFSTR("TimesNewRomanPSMT") : CFSTR("PingFangSC-Regular"),
                                      size-1,nullptr);
        auto font=CTFontCreateForString(base,s,CFRangeMake(0,1));
        CGGlyph glyph=0;
        if (!font || !CTFontGetGlyphsForCharacters(font,&ch,&glyph,1) || !glyph) {
            std::cerr<<"Missing system glyph: "<<code<<"\n";
            return 2;
        }
        auto r=CTFontGetBoundingRectsForGlyphs(font,kCTFontOrientationHorizontal,&glyph,nullptr,1);
        std::vector<unsigned char> mask(size*size);
        auto gray=CGColorSpaceCreateDeviceGray();
        auto ctx=CGBitmapContextCreate(mask.data(),size,size,8,size,gray,kCGImageAlphaNone);
        if (!ctx || CGRectIsEmpty(r)) return 3;
        CGContextSetGrayFillColor(ctx,1,1);
        CGContextSetShouldSmoothFonts(ctx,false);
        double scale=std::min(1.,(size-(latin ? 2. : 1.))/std::max(r.size.width,r.size.height));
        CGContextScaleCTM(ctx,scale,scale);
        double x=(size/scale-CTFontGetAdvancesForGlyphs(font,kCTFontOrientationHorizontal,&glyph,nullptr,1))/2;
        double y=std::round(size*0.16);
        CGPoint pen{std::clamp(x,-CGRectGetMinX(r),size/scale-CGRectGetMaxX(r)),
                    std::clamp(y,-CGRectGetMinY(r),size/scale-CGRectGetMaxY(r))};
        CTFontDrawGlyphs(font,&glyph,&pen,1,ctx);
        CGContextRelease(ctx);
        CGColorSpaceRelease(gray);
        CFRelease(font);
        CFRelease(base);
        CFRelease(s);
        std::cout.write(reinterpret_cast<const char*>(mask.data()),mask.size());
    }
    return std::cin.eof()?0:4;
}
