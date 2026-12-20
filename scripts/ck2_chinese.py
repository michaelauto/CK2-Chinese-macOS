"""Lossless transport for CK2 Chinese localisation through the 256-entry Mac font API."""
import re
import struct
import shutil
import sys
import subprocess
import zipfile
from pathlib import Path
from collections import Counter

from ck2_full_mod import FACES
from ck2_names import ESCAPE, LEX, SCRIPT
from ck2_settings import index_font
from ck2_wrap import TOKEN, Wrapping, splash_widths

# One head bears the advance, the two base-19 digits have no advance.
# No ASCII, native colour/icon/control bytes or spaces in the alphabet.
# 0x80 is the engine's text-format delimiter, even though it has no font slot.
RESERVED = re.compile(rb'[\x81-\x9f\xa1]')
BASE_CAPACITY = 12*19*19
CAPACITY = 13*19*19
SOURCE = Path(__file__).resolve().parents[1]/'macos/chinese'
FONT_FILE = re.compile(rb'(?m)^([ \t]*(fontname(?:_gui_scaled)?)[ \t]*=[ \t]*)"([^"]+)"')
CHINESE_FONTS = {b'zh-hans-'+name.encode() for name in FACES}
# History names such as Æthelstan arrive as native single bytes, not CSV tokens.
# Latin-1 letters in this range have identical byte values in Windows-1252.
NAME_LETTERS = {i for i in range(192,256) if chr(i).isalpha()}
USER_MODS = Path.home() / 'Documents/Paradox Interactive/Crusader Kings II/mod'


def matching_brace(data, start):
    depth = 0
    for i in range(start, len(data)):
        if data[i] == 0x7b:
            depth += 1
        elif data[i] == 0x7d:
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError('unbalanced font registry')


def named_blocks(data, keyword):
    blocks = []
    for m in re.finditer(rb'\b' + keyword + rb'\s*=\s*\{', data):
        end = matching_brace(data, m.end() - 1)
        block = data[m.start():end]
        name = re.search(rb'(?m)^\s*name\s*=\s*"([^"]+)"', block)
        if name:
            blocks.append((name[1], block))
    return blocks


def append_blocks(data, section, blocks):
    for name, block in blocks:
        m = re.search(rb'\b' + section + rb'\s*=\s*\{', data)
        if not m:
            raise ValueError('missing registry section: ' + section.decode(errors='replace'))
        end = matching_brace(data, m.end() - 1)
        data = data[:end-1] + b'\r\n\t' + block.strip() + b'\r\n' + data[end-1:]
    return data


def merge_external_fonts(root, mods_dir=USER_MODS):
    """Other mods replace interface/fonts.gfx wholesale, so whichever registry
    wins loses the other mods' fonts; CK2 segfaults in CTextBoxType when a GUI
    references a font that is not defined. Union every other mod's font and
    sprite definitions (and their font files) into the preview registry."""
    registry = root / 'interface/fonts.gfx'
    data = registry.read_bytes()
    names = {name for name, _ in named_blocks(data, b'bitmapfont')}
    sprite_names = {name for name, _ in named_blocks(data, b'spriteType')}
    fonts, sprites = [], []
    copied = 0
    if mods_dir.is_dir():
        descriptors = sorted(set(mods_dir.glob('*.mod')) | set(mods_dir.glob('*.mod.mod')))
        for descriptor in descriptors:
            if descriptor.name.startswith(('ck2_zh_preview_', 'ck2_chinese', 'ck2_chinese_sup')):
                continue
            text = descriptor.read_bytes()
            target = re.search(rb'(?m)^\s*(?:path|archive)\s*=\s*"([^"]+)"', text)
            if not target:
                continue
            # Descriptor paths are relative to the CK2 documents folder.
            source = (mods_dir.parent / target[1].decode(errors='replace').replace('\\', '/'))
            if not source.exists():
                continue
            if zipfile.is_zipfile(source):
                with zipfile.ZipFile(source) as z:
                    entries = set(z.namelist())
                    src = z.read('interface/fonts.gfx') if 'interface/fonts.gfx' in entries else None
                    assets = [n for n in entries if n.startswith('gfx/fonts/') and not n.endswith('/')]
                    payload = {n.split('/')[-1]: z.read(n) for n in assets}
            elif source.is_dir() and (source/'interface/fonts.gfx').is_file():
                src = (source/'interface/fonts.gfx').read_bytes()
                assets = [p for p in (source/'gfx/fonts').glob('*') if p.is_file()]
                payload = {p.name: p.read_bytes() for p in assets}
            else:
                continue
            if src is None:
                continue
            for name, block in named_blocks(src, b'bitmapfont'):
                if name not in names:
                    names.add(name)
                    fonts.append((name, block))
            for name, block in named_blocks(src, b'spriteType'):
                if name not in sprite_names:
                    sprite_names.add(name)
                    sprites.append((name, block))
            dest_dir = root / 'gfx/fonts'
            for name, raw in payload.items():
                dest = dest_dir / name
                if not dest.exists():
                    dest.write_bytes(raw)
                    copied += 1
    data = append_blocks(data, b'bitmapfonts', fonts)
    data = append_blocks(data, b'spriteTypes', sprites)
    registry.write_bytes(data)
    if fonts or sprites:
        print(f'External font registries merged: {len(fonts)} fonts, {len(sprites)} sprites, {copied} files', flush=True)
    return len(fonts), len(sprites), copied


def bind_font_files(data):
    """CK2 opens a file stem for either scale, not another bitmapfont's name."""
    replacements = Counter()

    def bind(m):
        field, stem = m[2], m[3]
        if (field,stem) in ((b'fontname',b'crap'),(b'fontname_gui_scaled',b'vic_18')):
            replacements[field] += 1
            return m[1]+b'"zh-hans-16"'
        if stem not in CHINESE_FONTS:
            raise ValueError('unadapted bitmap font: '+repr(stem))
        return m[0]

    return FONT_FILE.sub(bind,data), replacements


def token(i):
    if not 0 <= i < CAPACITY:
        raise ValueError('Chinese font codebook overflow')
    return bytes((129+i//361 if i<BASE_CAPACITY else 161,141+i//19%19,141+i%19))


def inventory(data, decode, script=False):
    plain = ESCAPE.sub(b'?', data)
    if script and RESERVED.search(plain):
        # Some native comments use CP1252 punctuation. Ignore only comments,
        # not quoted names containing a literal #.
        plain = b' '.join(m[0] for m in LEX.finditer(plain) if not m[0].startswith(b'#'))
    if RESERVED.search(plain) or re.search(rb'[\x10-\x13]',plain):
        raise ValueError('reserved byte or incomplete escape in localisation')
    return Counter(decode(*m[0]) for m in ESCAPE.finditer(data))


def transcode(data, codes):
    encoded = ESCAPE.sub(lambda m: codes[m[0]],data)
    reverse = {v:k for k,v in codes.items()}
    if len(reverse)!=len(codes) or TOKEN.sub(lambda m:reverse[m[0]],encoded)!=data:
        raise ValueError('localisation does not round-trip')
    return encoded


def marker_font(native, full, face, extended=False):
    if extended and FACES[face]=='map':
        # Only the map face has an inverted exclamation mark. Neither source
        # uses it; repurpose its native slot only in the extended preview.
        native = re.sub(rb'(?m)^char id=161 [^\r\n]*\r?\n',b'',native)
    used = index_font(native)
    glyphs = index_font(full)
    if 127 in used or set(range(129,160)).intersection(used) or (extended and 161 in used):
        raise ValueError('occupied Chinese marker slot')
    advance = glyphs[ord('中')][6]
    if not 0 < advance <= 128:
        raise ValueError('invalid CJK advance')
    space = used[32][6]
    if not 0 < space <= advance:
        raise ValueError('unsupported space width')
    rows = [native.rstrip()]
    for i in range(1,32):
        rows.append(b'char id=%d x=%d y=%d width=8 height=8 xoffset=%d yoffset=0 xadvance=%d page=0'
                    % (128+i,64+16*i,272+32*face,0 if i<13 else -advance,advance if i<13 else 0))
    if extended:
        rows.append(b'char id=161 x=576 y=%d width=8 height=8 xoffset=0 yoffset=0 xadvance=%d page=0'
                    % (272+32*face,advance))
    # All four quads share the same origin, one space to the left. The
    # renderer restores the ink position without affecting layout advances.
    rows.append(b'char id=127 x=592 y=%d width=8 height=8 xoffset=%d yoffset=0 xadvance=%d page=0'
                % (272+32*face,-space,advance-space))
    out = b'\r\n'.join(rows)+b'\r\n'
    staged = index_font(out)
    if any(staged[k]!=row for k,row in used.items()) or max(staged)>255:
        raise ValueError('native font regression')
    return out


def alpha_block(pixels, fmt):
    if fmt == b'DXT3':
        bits = sum(((a+8)//17) << (4*i) for i,a in enumerate(pixels))
    elif fmt == b'DXT5':
        # Endpoints 255, 0; six intermediate levels, interpolated in descending order.
        ramp = (1,7,6,5,4,3,2,0)
        bits = 255 | sum(ramp[(a*7+127)//255] << (16+3*i) for i,a in enumerate(pixels))
    else:
        raise ValueError('unsupported mask format')
    return struct.pack('<QII',bits,0xffffffff,0)


def supplement(bank, folder, name, ids):
    """Use spare whole DXT blocks below the original glyphs, never overwrite a live rectangle."""
    path = bank/f'zh-hans-{name}.fnt'
    glyphs = index_font(path.read_bytes())
    # Two translated animal names in the supplement also use a literal ®.
    native_ids = NAME_LETTERS | ({174} if len(ids)>BASE_CAPACITY else set())
    missing = sorted((set(ids) | native_ids)-glyphs.keys())
    if not missing:
        return 0, 0
    size = glyphs[ord('中')][6]
    dds = path.with_suffix('.dds')
    texture = bytearray(dds.read_bytes())
    height,width = struct.unpack_from('<II',texture,12)
    if width%4 or height%4 or not 8<=size<=96:
        raise ValueError('unsupported fallback texture')
    top = (max(row[1]+row[3] for row in glyphs.values())+7)//4*4
    cell = (size+7)//4*4
    # The 18px face has only one free row. Its 16px masks already
    # occupy whole DXT blocks; omit the extra block between cells there.
    if len(missing)*cell>width and top+cell+size>height:
        cell = (size+3)//4*4
    cols = width//cell
    if not cols:
        raise ValueError('insufficient space for system fallback')
    required = (top+((len(missing)-1)//cols)*cell+size+3)//4*4
    if required>height:
        # Append whole rows to these single-surface DDS files. Existing glyphs
        # retain their pixel coordinates. CK2 and the renderer need the same height.
        if required>8192 or len(texture)!=128+width*height or struct.unpack_from('<I',texture,28)[0]>1:
            raise ValueError('cannot extend this DDS')
        texture.extend(bytes(width*(required-height)))
        struct.pack_into('<I',texture,12,required)
        if struct.unpack_from('<I',texture,8)[0] & 0x80000:
            struct.pack_into('<I',texture,20,width*required)
        for metrics in (path,folder/path.name):
            old, new = b'scaleH=%d'%height, b'scaleH=%d'%required
            data = metrics.read_bytes()
            if data.count(old)!=1:
                raise ValueError('font height mismatch')
            metrics.write_bytes(data.replace(old,new))
    request = b''.join(b'%d %d\n'%(size,c) for c in missing)
    masks = subprocess.check_output([bank/'fallback'],input=request)
    if len(masks)!=len(missing)*size*size:
        raise ValueError('short fallback raster')
    rows, native = [], []
    for i,code in enumerate(missing):
        x,y = i%cols*cell,top+i//cols*cell
        mask = masks[i*size*size:(i+1)*size*size]
        if max(mask)<32:
            raise ValueError('blank fallback glyph')
        for j in range(0,size,4):
            for k in range(0,size,4):
                pos = 128+16*((y+j)//4*(width//4)+(x+k)//4)
                pixels = [mask[v*size+u] if u<size and v<size else 0
                          for v in range(j,j+4) for u in range(k,k+4)]
                texture[pos:pos+16] = alpha_block(pixels,texture[84:88])
        left, w, advance = 0, size, size
        if code in native_ids:
            # Do not give a narrow letter like Í an entire Chinese cell.
            ink = [col for col in range(size) if max(mask[col::size])>=8]
            left, w = ink[0], ink[-1]-ink[0]+1
            advance = min(size,w+1)
        row = b'char id=%d x=%d y=%d width=%d height=%d xoffset=0 yoffset=1 xadvance=%d page=0' % (
            code,x+left,y,w,size,advance)
        rows.append(row)
        if code in native_ids:
            native.append(row)
    path.write_bytes(path.read_bytes().rstrip()+b'\r\n'+b'\r\n'.join(rows)+b'\r\n')
    if native:
        font = folder/path.name
        font.write_bytes(font.read_bytes().rstrip()+b'\r\n'+b'\r\n'.join(native)+b'\r\n')
    dds.write_bytes(texture)
    (folder/dds.name).write_bytes(texture)
    return len(rows)-len(native), len(native)


def adapt(root, bank, decode, hints, scripts=None):
    scripts = scripts or {}
    files = sorted((root/'localisation').glob('*.csv'))
    usage = Counter()
    units = set()
    for path in files:
        data = path.read_bytes()
        usage.update(inventory(data,decode))
        units.update(ESCAPE.findall(data))
    # Append supplementary characters so main-package IDs remain stable.
    ids = sorted(usage)
    for name,data in scripts.items():
        if not SCRIPT.fullmatch(name):
            raise ValueError('unexpected supplementary path')
        usage.update(inventory(data,decode,script=True))
        units.update(ESCAPE.findall(data))
    ids.extend(sorted(usage.keys()-set(ids)))
    if len(files)!=91 or not ids or len(ids)>CAPACITY or min(ids)<=0x98f:
        raise ValueError('incompatible Chinese corpus')
    mapping = {c:token(i) for i,c in enumerate(ids)}
    codes = {raw:mapping[decode(*raw)] for raw in units}
    if len(codes)!=len(mapping):
        raise ValueError('noncanonical CK2 encoding')
    (bank/'zh.ids').write_bytes(struct.pack('<%dH'%len(ids),*ids))
    wrap = Wrapping(mapping,splash_widths(hints),index_font((bank/'zh-hans-16.fnt').read_bytes()))
    for path in files:
        path.write_bytes(wrap.apply(transcode(path.read_bytes(),codes)))
    for name,data in scripts.items():
        dest = root/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as output:
            output.write(transcode(data,codes))
    if wrap.lines.keys()!=wrap.widths.keys():
        raise ValueError('missing welcome text')
    for key,limit in wrap.widths.items():
        print(f'{key.decode()}: {wrap.lines[key]} / {limit} px',flush=True)
    print(f'Chinese soft break opportunities: {wrap.soft}',flush=True)
    provide_native(bank)
    added = {}
    for i,name in enumerate(FACES):
        added[name] = supplement(bank,root/'gfx/fonts',name,ids)
        stem = f'zh-hans-{name}.fnt'
        font = root/'gfx/fonts'/stem
        font.write_bytes(marker_font(font.read_bytes(),(bank/stem).read_bytes(),i,len(ids)>BASE_CAPACITY))
    print('System fallback glyphs (Chinese, Latin):',added,flush=True)
    for name in ('fonts.gfx','chatfonts.gfx'):
        registry = root/'interface'/name
        data, replaced = bind_font_files(registry.read_bytes())
        expected = {b'fontname':20,b'fontname_gui_scaled':35} if name=='fonts.gfx' else {}
        if replaced!=expected:
            raise ValueError('unexpected font bindings: '+name)
        if replaced:
            registry.write_bytes(data)
    merge_external_fonts(root)
    print(f'Chinese: {len(files)} CSV round-trips, {len(ids)} IDs, {sum(usage.values())} tokens, '
          f'{len(FACES)} fonts, 20 base and 35 scaled font bindings fixed',flush=True)


def build_native(dest):
    common = ['clang++','-std=c++17','-O2','-Wall','-Wextra']
    subprocess.run(common + ['-framework','CoreText','-framework','CoreGraphics',
                   '-framework','CoreFoundation',SOURCE/'fallback.cpp','-o',dest/'fallback'],check=True)
    for arch in ('arm64','x86_64'):
        subprocess.run(common + ['-arch',arch,SOURCE/'test.cpp','-o',dest/('check-'+arch)],check=True)
    subprocess.run(common + ['-arch','x86_64','-dynamiclib','-fvisibility=hidden',
                   '-framework','OpenGL',SOURCE/'render.cpp','-o',dest/'chinese.dylib'],check=True)


def provide_native(bank):
    if not getattr(sys, 'frozen', False):
        build_native(bank)
        return
    native = Path(sys.executable).parent/'native'
    for name in ('fallback','check-arm64','check-x86_64','chinese.dylib'):
        shutil.copy(native/name,bank/name)


def prepare_chinese(root, bank, decode, hints, scripts=None):
    import os

    adapt(root,bank,decode,hints,scripts)
    library = bank/'chinese.dylib'
    for arch in ('arm64','x86_64'):
        subprocess.run([bank/('check-'+arch),bank,root/'gfx/fonts'],check=True)
    return dict(os.environ,CK2_ZH_BANK=str(bank),DYLD_INSERT_LIBRARIES=str(library))
