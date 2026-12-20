"""Synthetic native tooltip tests; no CK2 assets needed."""
import re
import struct
import unittest

from ck2_settings import index_font
from ck2_tooltips import CLICK, FIELD, bake, bind_tooltips, parse_tip, raster


def decode(tag, lo, hi):
    return lo + 256*hi


def atlas():
    src = bytearray(128+1024*2048)
    src[:4] = b'DDS '
    src[84:88] = b'DXT3'
    struct.pack_into('<II',src,12,2048,1024)
    return src


BASE = (b'info face="demo"\r\ncommon lineHeight=16 scaleW=1024 scaleH=2048 pages=1\r\n'
        b'char id=161 x=0 y=0 width=1 height=1 xoffset=0 yoffset=0 xadvance=5 page=0\r\n')


class Tooltips(unittest.TestCase):
    def test_escape_payload_and_markup(self):
        raw = b'\x10;N\x10\\n\\n\\n\x10\xa7N'
        self.assertEqual(re.match(FIELD+b';',raw+b';next')[0],raw+b';')
        self.assertEqual(parse_tip(b'DELAYED',raw,decode),
                         (b'',[[0x4e3b,0x6e5c],[],[0x4ea7]]))
        for key, color in [(CLICK,b'\xa7G'),(b'X_INSTANT',b'\xa7Y')]:
            self.assertEqual(parse_tip(key,color+b'\x10-N\xa7!',decode),(color,[[0x4e2d]]))
            with self.assertRaises(ValueError):
                parse_tip(key,color+b'\x10-N',decode)

    def test_reject_unsupported(self):
        for raw in (b'', b'\x10-', b'\x10\0\0', b'1\\n', b'1\\n'*10+b'1',
                    b'\xa7Y1\xa7!', b'[Root]', b'$VAR$', b'1;2'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_tip(b'DELAYED',raw,decode)

    def test_dxt3_and_line_boxes(self):
        src = atlas()
        # Distinct nibbles on either side of the 4x4 block boundary.
        src[128+7] = 0x90
        src[128+16+6] = 0x0c
        glyphs = {1:(3,3,2,1,-1,2,4,0)}
        block = raster([[1],[],[1,1]],glyphs,src,16)
        self.assertEqual(block[0],12)
        fnt,dds = bake(BASE,src,16,[(210,block)],211)
        self.assertEqual(len(dds),128+2048*2048)
        self.assertEqual(struct.unpack_from('<II',dds,12),(2048,2048))
        self.assertEqual(dds[128:128+4096],src[128:128+4096])
        rows = index_font(fnt)
        self.assertEqual(rows[161],index_font(BASE)[161])
        x,y,w,h,*_ = rows[210]
        self.assertEqual((w,h),(12,48))

        def pixel(u,v):
            pos = 128+16*((v//4)*512+u//4)
            bits = int.from_bytes(dds[pos:pos+8],'little')
            return (bits >> (4*(4*(v%4)+u%4))) & 15

        self.assertEqual(pixel(*rows[211][:2]),0)
        ink = {(i,j):pixel(x+i,y+j) for j in range(h) for i in range(w) if pixel(x+i,y+j)}
        self.assertEqual(ink,{(1,2):9,(2,2):12,(1,34):9,(2,34):12,(5,34):9,(6,34):12})

    def test_conflicts_and_clipping(self):
        src = atlas()
        for slot in (65,161,163,164,167,173,211,256):
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                bake(BASE,src,16,[(slot,(1,b'\x01'))],211)
        with self.assertRaises(ValueError):
            bake(BASE,src[:-1],16,[],211)
        for dx, ink in [(0,0),(-3,15)]:
            src[128] = ink
            with self.subTest(dx=dx, ink=ink), self.assertRaises(ValueError):
                raster([[1]],{1:(0,0,1,1,dx,0,4,0)},src,16)

    def test_only_tooltip_fonts_change(self):
        gui = b''.join(b'{ name = "%s" font = "vic_18" }\n'%name for name in
                       (b'ToolTip',b'ToolTip_Muslim',b'PauseText'))
        original = b'\tbitmapfont = {\n\t\tname = "vic_18"\n\t\tfontname = "zh-hans-16"\n\t}'
        config = original+b'\nname = "ToolTip_Font" fontname = "zh-hans-14" fontname_gui_scaled = "vic_18"'
        result,registry = bind_tooltips(gui,config)
        self.assertEqual(result.count(b'font = "ck2_tip"'),2)
        self.assertIn(b'"PauseText" font = "vic_18"',result)
        self.assertIn(original,registry)
        self.assertIn(b'fontname = "ck2_tip_14"',registry)
        with self.assertRaises(ValueError):
            bind_tooltips(gui+gui,config)


if __name__ == '__main__':
    unittest.main()
