import runpy
import unittest
from collections import Counter
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name('macos-mod-audit.py')))


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.counts, self.usage, self.pairs = Counter(), Counter(), Counter()

    def scan(self, data):
        audit['scan'](data, self.counts, self.usage, self.pairs)

    def test_mixed_all_tags(self):
        self.scan(b'A\x10AN\x11PN-\x12AE\x13PE!')
        self.assertEqual(self.usage, {0x4e41: 4})
        self.assertEqual(self.pairs, {(0x4e41, 0x4e42): 2})

    def test_ascii_and_truncation(self):
        for data in (b'', b'ASCII', b'abc\x10', b'\x13A'):
            self.scan(data)
        self.assertEqual(self.counts, {'short_at_eof': 2})

    def test_payload_not_reparsed(self):
        self.scan(b'\x10\x11N\x10\x13N')
        self.assertEqual(self.usage, {0x4e11: 1, 0x4e13: 1})
        self.assertFalse(self.pairs)

    def test_word_boundaries(self):
        decode = audit['decode_word']
        self.assertEqual(decode(17, 0, 0), 0xfff1)
        self.assertEqual(decode(18, 0, 0xf7), 0)
        with self.assertRaises(ValueError):
            decode(15, 0, 0)

    def test_low_byte_borrow(self):
        self.scan(b'\x11\x00O')
        self.assertEqual(self.pairs, {(0x4ef1, 0x4ff2): 1})

    def test_texture_bounds(self):
        row = b'char id=20000 x=1 y=1 width=2 height=2 page=0'
        ids = audit['font_ids']
        self.assertEqual(ids(row, 3, 3), {20000})
        self.assertFalse(ids(row, 2, 3))
        self.assertFalse(ids(row[:-1] + b'1', 3, 3))


if __name__ == '__main__':
    unittest.main()
