"""Check atlas compaction, including glyphs straddling DXT block boundaries."""
import re
import struct
import unittest

from ck2_static_ui import pack_page, SLOTS


class Packing(unittest.TestCase):
    def test_blocks_and_slots(self):
        src = bytearray(128)
        src.extend(b''.join(struct.pack('<I', i)*4 for i in range(256*512)))
        glyphs = {i:(13*i, 23*i, 19, 21, -1, 1, 17) for i in range(len(SLOTS))}
        fnt,dds = pack_page((glyphs,src), dict(enumerate(SLOTS)),18)
        self.assertEqual(struct.unpack_from('<II',dds,12),(256,256))
        self.assertEqual(len(dds),128+256**2)
        rows = re.findall(rb'char id=(\d+) x=(\d+) y=(\d+)', fnt)
        self.assertEqual(len(rows),len(SLOTS))
        for i,row in enumerate(rows):
            slot,u,v = map(int,row)
            x,y,w,h,*_ = glyphs[i]
            self.assertEqual(slot,SLOTS[i])
            self.assertEqual((u%4,v%4),(x%4,y%4))
            for j in range(h):
                for k in range(w):
                    a = 128 + 16*((y+j)//4*256+(x+k)//4)
                    b = 128 + 16*((v+j)//4*64+(u+k)//4)
                    self.assertEqual(src[a:a+16],dds[b:b+16])


if __name__ == '__main__':
    unittest.main()
