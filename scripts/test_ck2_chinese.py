"""Offline tests for the Chinese MOD transport, independent of game files."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from ck2_chinese import BASE_CAPACITY, CAPACITY, TOKEN, alpha_block, append_blocks, bind_font_files, inventory, marker_font, merge_external_fonts, named_blocks, token, transcode
from ck2_names import overlay
from ck2_settings import index_font
from ck2_wrap import BREAK, NEWLINE, Wrapping, break_after, can_break, fit_splash, restore_breaks


class FontRegistryTests(unittest.TestCase):
    def test_map_space_is_layout_only(self):
        from ck2_registry import prepare_map_font
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'interface').mkdir()
            (root/'interface/fonts.gfx').write_bytes(b'fontname = "zh-hans-map"')
            font = root/'gfx/fonts/zh-hans-realm.fnt'
            font.parent.mkdir(parents=True)
            data = (b'char id=32 x=4086 y=14 width=9 height=7 xoffset=-4 yoffset=68 xadvance=28 page=0\r\n'
                    b'char id=129 x=80 y=432 width=8 height=8 xoffset=0 yoffset=0 xadvance=64 page=0\r\n')
            (font.parent/'zh-hans-map.fnt').write_bytes(data)
            (font.parent/'zh-hans-map.dds').write_bytes(b'packed Kai')
            (font.parent/'zh-hans-24.dds').write_bytes(b'UI')
            prepare_map_font(root)
            self.assertEqual(font.with_suffix('.dds').read_bytes(),b'packed Kai')
            self.assertEqual((font.parent/'zh-hans-24.dds').read_bytes(),b'UI')
            self.assertEqual((font.parent/'zh-hans-map.fnt').read_bytes(),data)
            prepare_map_font(root)
            self.assertEqual(font.read_bytes(),data.replace(b'height=7',b'height=0'))

    def test_named_blocks_and_append(self):
        data = (b'bitmapfonts = {\r\n\tbitmapfont = {\r\n\t\tname = "vic_18"\r\n'
                b'\t\tcolorcodes = { W = { 255 255 255 } }\r\n\t}\r\n}\r\n')
        self.assertEqual([name for name, _ in named_blocks(data, b'bitmapfont')], [b'vic_18'])
        extra = b'bitmapfont = {\n\tname = "Foglighten_18"\n\tcolorcodes = { W = { 255 } }\n}'
        merged = append_blocks(data, b'bitmapfonts', [(b'Foglighten_18', extra)])
        expected = (b'bitmapfonts = {\r\n\tbitmapfont = {\r\n\t\tname = "vic_18"\r\n'
                    b'\t\tcolorcodes = { W = { 255 255 255 } }\r\n\t}\r\n\r\n\t'
                    + extra + b'\r\n}\r\n')
        self.assertEqual(merged, expected)
        self.assertEqual([name for name, _ in named_blocks(merged, b'bitmapfont')],
                         [b'vic_18', b'Foglighten_18'])

    def test_theatrum_tooltip_uses_chinese_at_both_scales(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'preview'
            mods = Path(tmp)/'mod'
            mods.mkdir()
            (root/'interface').mkdir(parents=True)
            (root/'gfx/fonts').mkdir(parents=True)
            registry = root/'interface/fonts.gfx'
            registry.write_bytes(b'bitmapfonts = {\n}\n')
            (mods/'tot.mod').write_text('archive="mod/tot.zip"')
            alias = b'Foglighten_Tooltipfont_biggest'
            with zipfile.ZipFile(mods/'tot.zip','w') as z:
                z.writestr('interface/fonts.gfx',
                           b'bitmapfonts = {\nbitmapfont = {\nname = "'+alias+b'"\r\n'
                           b'fontname = "'+alias+b'"\r\nfontname_gui_scaled="other"\r\n'
                           b'colorcodes = { G = { 0 159 3 } }\n}\n}')
            merge_external_fonts(root,mods)
            block = dict(named_blocks(registry.read_bytes(),b'bitmapfont'))[alias]
            self.assertEqual(block.count(b'"zh-hans-16"'),2)
            self.assertIn(b'G = { 0 159 3 }',block)

    def test_merge_external_fonts_union(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            root = temp / 'preview'
            (root / 'interface').mkdir(parents=True)
            (root / 'gfx/fonts').mkdir(parents=True)
            registry = b'bitmapfonts = {\r\n\tbitmapfont = {\r\n\t\tname = "vic_18"\r\n\t}\r\n}\r\n'
            (root / 'interface/fonts.gfx').write_bytes(registry)

            mods = temp / 'mods'
            mods.mkdir()
            (temp / 'mod').mkdir(parents=True)
            payload = zipfile.ZipFile(temp / 'mod/other.zip', 'w')
            payload.writestr('interface/fonts.gfx',
                             b'bitmapfonts = {\r\n\tbitmapfont = {\r\n\t\tname = "Foglighten_18"\r\n\t\t'
                             b'fontname = "Foglighten_18"\r\n\t\tcolorcodes = { W = { 1 2 3 } }\r\n\t}\r\n'
                             b'\tbitmapfont = {\r\n\t\tname = "vic_18"\r\n\t}\r\n}\r\n')
            payload.writestr('gfx/fonts/Foglighten_18.fnt', b'fnt-data')
            payload.writestr('gfx/fonts/Foglighten_18.tga', b'tga-data')
            payload.close()
            (mods / 'other.mod').write_text('name="Other"\narchive="mod/other.zip"\n')
            (mods / 'ck2_zh_preview_x.mod').write_text('name="preview"\npath="mod/ck2_zh_preview_x"\n')

            fonts, sprites, copied = merge_external_fonts(root, mods)
            self.assertEqual(fonts, 1)
            self.assertEqual(sprites, 0)
            self.assertEqual(copied, 2)
            merged = (root / 'interface/fonts.gfx').read_bytes()
            self.assertEqual([name for name, _ in named_blocks(merged, b'bitmapfont')],
                             [b'vic_18', b'Foglighten_18'])
            self.assertEqual((root / 'gfx/fonts/Foglighten_18.fnt').read_bytes(), b'fnt-data')
            self.assertEqual((root / 'gfx/fonts/Foglighten_18.tga').read_bytes(), b'tga-data')
            # Idempotent: a second merge adds nothing.
            self.assertEqual(merge_external_fonts(root, mods), (0, 0, 0))
            # A mod without a descriptor target is skipped.
            (mods / 'broken.mod').write_text('name="Broken"\n')
            self.assertEqual(merge_external_fonts(root, mods), (0, 0, 0))


class ChineseTransport(unittest.TestCase):
    def test_scaled_font_is_a_file_not_an_alias(self):
        data = (b'\tname = "small_white"\r\n\tfontname = "zh-hans-14"\r\n'
                b'\tfontname_gui_scaled = "vic_18"\r\n\tcolor = 0xffffffff\r\n'
                b'\tname = "vic_18"\r\n\tfontname = "zh-hans-16"\r\n'
                b'\tfontname = "crap"\r\n# fontname_gui_scaled = "vic_18"\r\n')
        result, counts = bind_font_files(data)
        self.assertEqual(counts,{b'fontname':1,b'fontname_gui_scaled':1})
        self.assertEqual(result,data.replace(b'fontname_gui_scaled = "vic_18"',
                                            b'fontname_gui_scaled = "zh-hans-16"',1)
                                    .replace(b'"crap"',b'"zh-hans-16"'))
        self.assertEqual(bind_font_files(result),(result,{}))
        with self.assertRaises(ValueError):
            bind_font_files(b'fontname_gui_scaled = "other_stock_font"')

    def test_military_labels_and_titles(self):
        data = (b'name = "Arial12_black"\nfontname = "zh-hans-14"\n'
                b'fontname_gui_scaled = "vic_18"\ncolor = 0xff000000\n')
        result, counts = bind_font_files(data)
        self.assertEqual(result,data.replace(b'"vic_18"',b'"zh-hans-16"'))
        self.assertEqual(counts,{b'fontname_gui_scaled':1})
        # 85px levy labels and 230px title below the vassal's name.
        for advance in (12,14):
            row = b'char id=%d x=4 y=5 width=14 height=14 xoffset=0 yoffset=1 xadvance=%d page=0\r\n'
            native = row%(32,5)+row%(198,12)
            table = index_font(marker_font(native,native+row%(ord('中'),advance),1))
            self.assertEqual(table[ord('Æ')],index_font(native)[198])
            for text,limit in [('来自直辖领地',85),('来自封臣',85),('已被雇佣',85),('伯爵领 威尔特郡',230)]:
                raw = b''.join(b' ' if c==' ' else token(i) for i,c in enumerate(text))
                self.assertLessEqual(sum(table[b][6] for b in raw),limit)

    def test_alphabet(self):
        codes = [token(i) for i in range(CAPACITY)]
        self.assertEqual(len(set(codes)),CAPACITY)
        for i,code in enumerate(codes):
            self.assertTrue(TOKEN.fullmatch(code))
            h,a,b = code
            self.assertNotIn(0x80,code)
            self.assertEqual((12 if h==161 else h-129)*361+(a-141)*19+b-141,i)
            self.assertEqual(h==161,i>=BASE_CAPACITY)
            soft = break_after(code)
            self.assertTrue(BREAK.fullmatch(soft))
            self.assertEqual(restore_breaks(soft),code)
        for i in (-1,CAPACITY):
            with self.assertRaises(ValueError):
                token(i)

    def test_markup_and_escape_payloads(self):
        raw = [b'\x10;N', b'\x10\xa7N', b'\x10\x8dN', b'\x10\\n', b'\x10\nN']
        before = b'KEY;\xa7Y[Root.GetFirstName]\xa7!$VALUE$'
        after = b'\\n\xa4\xa32\xa3;x\r\n'
        data = before+b''.join(raw)+after
        usage = inventory(data,lambda tag,lo,hi:lo+256*hi)
        self.assertEqual(len(usage),len(raw))
        codes = {v:token(i) for i,v in enumerate(raw)}
        self.assertEqual(transcode(data,codes),before+b''.join(codes.values())+after)

    def test_collisions_and_bad_input(self):
        for data in (b'KEY;\x10', b'\x11N',b'\x81',b'\x9f;',b'\xa1',b'x\x10\x80N\x8a'):
            with self.subTest(data=data),self.assertRaises(ValueError):
                inventory(data,lambda *args:1)
        with self.assertRaises(ValueError):
            transcode(b'\x10-N',{b'\x10-N':token(0),b'\x10.N':token(0)})

    def test_one_advance(self):
        row = b'char id=%d x=4 y=5 width=14 height=14 xoffset=0 yoffset=1 xadvance=14 page=0\r\n'
        native = row%65+row%32
        full = native+row%ord('中')
        result = index_font(marker_font(native,full,1,extended=True))
        self.assertEqual(result[65],index_font(native)[65])
        for n in range(CAPACITY):
            pen = 0
            for i in token(n):
                self.assertEqual(pen+result[i][4],0)
                pen += result[i][6]
            self.assertEqual(pen,14)
        with self.assertRaises(ValueError):
            marker_font(native+row%129,full,1)
        with self.assertRaises(ValueError):
            marker_font(native+row%161,full,1,extended=True)
        self.assertEqual(index_font(marker_font(native+row%161,full,5,extended=True))[161][0],576)
        self.assertNotIn(161,index_font(marker_font(native,full,1)))

    def test_texture_encoding(self):
        pixels = list(range(0,256,17))
        for fmt in (b'DXT3',b'DXT5'):
            data = alpha_block(pixels,fmt)
            self.assertEqual(data[8:],b'\xff'*4+b'\0'*4)
            bits = int.from_bytes(data[:8],'little')
            for i,a in enumerate(pixels):
                if fmt==b'DXT3':
                    self.assertEqual(((bits>>(i*4))&15)*17,a)
                else:
                    table = [255,0]+[255*(8-j)//7 for j in range(2,8)]
                    self.assertLessEqual(abs(table[(bits>>(16+i*3))&7]-a),19)


class SupplementTests(unittest.TestCase):
    def test_scope_preserves_new_records_and_gameplay(self):
        original = (b'1 = { name="John" martial=6 }\r\n2 = { name="John" }\r\n'
                    b'3 = { name="John" # new character\n}\n')
        translated = (b'2 = {\n name = "\x10#N"  # John\n}\n'
                      b'1 = {\n name = "\x10}N"  # John\n martial = 2\n}\n')
        out,count = overlay(original,translated)
        self.assertEqual(count,2)
        self.assertEqual(out,original.replace(b'John',b'\x10}N',1).replace(b'John',b'\x10#N',1))

    def test_lists_and_empty_prefix(self):
        original = b'saxon={ male_names={ A B } from_dynasty_prefix="of " }'
        translated = (b'saxon={ male_names={\n "\x10"N"  # A\n "\x10{N"  # B\n }\n'
                      b'from_dynasty_prefix = ""  # of \n}')
        out,count = overlay(original,translated)
        self.assertEqual(count,3)
        self.assertEqual(out,original.replace(b'A B',b'"\x10"N" "\x10{N"').replace(b'of ',b''))

    def test_mismatches_fail_closed(self):
        translated = b'1={ name="\x10AN"  # Bob\n}'
        for original in (b'1={ name="Rob" }',b'2={ name="Bob" }',b'1={ name="Bob"'):
            with self.assertRaises(ValueError):
                overlay(original,translated)


class WrappingTests(unittest.TestCase):
    def setUp(self):
        self.codes = {ord(c):token(i) for i,c in enumerate('中，。……《》')}
        self.font = {i:(0,0,0,0,0,0,7,0) for i in range(32,127)}
        self.font[ord('中')] = (0,0,0,0,0,0,14,0)
        self.wrap = Wrapping(self.codes,{b'WELCOME':700},self.font)

    def encode(self,text):
        return b''.join(c.encode('ascii') if c.isascii() else self.codes[ord(c)] for c in text)

    def test_welcome_prefers_a_comma_and_keeps_digits(self):
        first = '中'*44+'，'
        last = '中'*24+'1452'+'中'*16+'……'
        data = b'WELCOME;'+self.encode(first+last)+b';other;\r\n'
        expected = b'WELCOME;'+self.encode(first)+NEWLINE+self.encode(last)+b';other;\r\n'
        self.assertEqual(self.wrap.apply(data),expected)
        self.assertEqual(self.wrap.lines[b'WELCOME'],[630,616])
        self.assertFalse(can_break('4','5'))

    def test_existing_line_break(self):
        raw = self.encode('中'*30)+NEWLINE+self.encode('中'*47)
        self.assertEqual(self.wrap.welcome(b'WELCOME',raw),raw)
        with self.assertRaises(ValueError):
            fit_splash('中'*100,700,self.font)

    def test_soft_breaks_preserve_directives_and_other_columns(self):
        prose = self.encode('中'*12+'。'+'中'*16)
        directives = b'\xa7Y[Root.GetName]\xa7!$YEAR$\\n\xa31\xa3'
        raw = b'EVTDESC;'+prose+directives+prose+b';'+prose+b';x\r\n'
        result = self.wrap.apply(raw)
        self.assertRegex(result,BREAK)
        self.assertIn(directives,result)
        self.assertEqual(restore_breaks(result),raw)
        self.assertTrue(result.endswith(b';'+prose+b';x\r\n'))
        self.assertNotIn(b' '+self.codes[ord('。')],result)

    def test_quit_prompt_and_long_prose_spacing(self):
        text = '你确定要退出游戏回到桌面吗？'
        mapping = {ord(c):token(i) for i,c in enumerate(text)}
        wrap = Wrapping(mapping,{},self.font)
        encoded = b''.join(mapping[ord(c)] for c in text)
        prompt = b'QUIT_DESC;'+encoded+b';x\n'
        self.assertEqual(wrap.apply(prompt),prompt)
        prose = b'TEXT;'+encoded*4+b' Steam 3D;other;\n'
        wrapped = wrap.apply(prose)
        self.assertRegex(wrapped,BREAK)
        self.assertTrue(wrapped.endswith(b' Steam 3D;other;\n'))
        self.assertEqual(restore_breaks(wrapped),prose)
        for advance,space in [(12,4),(14,5),(16,5),(20,10),(62,62),(64,28)]:
            row = b'char id=%d x=4 y=5 width=8 height=8 xoffset=0 yoffset=0 xadvance=%d page=0\r\n'
            native = row%(32,space)
            metrics = index_font(marker_font(native,native+row%(ord('中'),advance),1))
            raw = wrapped.split(b';')[1].split(b' Steam')[0]
            self.assertEqual(sum(metrics[c][6] for c in raw),len(text)*4*advance)

    def test_no_break_in_labels_variables_or_punctuation_pairs(self):
        prose = self.encode('中'*20)
        data = b'LABEL;'+self.encode('中'*8)+b';\nV;['+prose+b']$'+prose+b'$;\n'
        self.assertEqual(self.wrap.apply(data),data)
        self.assertFalse(can_break('《','中'))
        self.assertFalse(can_break('中','》'))
        self.assertFalse(can_break('…','…'))
        with self.assertRaises(ValueError):
            self.wrap.apply(b'LABEL;\x7f;')


if __name__ == '__main__':
    unittest.main()
