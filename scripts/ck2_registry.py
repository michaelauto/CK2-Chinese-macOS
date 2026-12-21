import re
import struct
import subprocess
import zipfile
from pathlib import Path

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
            if descriptor.name.startswith(('ck2_zh_preview_', 'ck2zh_mac_', 'ck2_chinese', 'ck2_chinese_sup')):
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
                    # Theatrum's tooltip.gui selects this alias directly.
                    # Keep its colour codes, but render CK2 Chinese tokens like vic_18.
                    if name == b'Foglighten_Tooltipfont_biggest':
                        block = re.sub(rb'(?m)^([ \t]*fontname(?:_gui_scaled)?[ \t]*=[ \t]*)"[^"]+"',
                                       rb'\g<1>"zh-hans-16"', block)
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


def adapt_viet_rules(root, bank, mods_dir=USER_MODS):
    """Overlay only VIET's rule CSV, never edit the subscribed archive."""
    from ck2_wrap import Wrapping
    archive = mods_dir/'viet_cn.zip'
    name = 'localisation/VIET_events_reborn_rules.csv'
    dest = root/name
    if not archive.is_file() or dest.exists():
        return
    with zipfile.ZipFile(archive) as z:
        if name not in z.namelist() or z.getinfo(name).file_size>1024*1024:
            return
        raw = z.read(name)
    escape = re.compile(rb'[\x10-\x13][\s\S]{2}')
    if not escape.search(raw) or b'RULE_VIET_EVENTS;' not in raw:
        return
    mapping = {}
    for i,(code,) in enumerate(struct.iter_unpack('<H',(bank/'zh.ids').read_bytes())):
        mapping[code] = bytes((129+i//361 if i<4332 else 161,141+i//19%19,141+i%19))

    def convert(m):
        tag,lo,hi = m[0]
        return mapping[(lo+256*hi+(0,-15,0x900,0x8f1)[tag-16])&65535]
    try:
        converted = Wrapping(mapping,{},{}).apply(escape.sub(convert,raw))
    except (KeyError,ValueError) as err:
        print('VIET rules incompatible:',err,flush=True)
        return
    dest.write_bytes(converted)
    print('VIET rules converted:',len(escape.findall(raw)),flush=True)


def pack_map_font(bank, folder, checker):
    """Rebuild both sides of the UV contract inside the temporary staging tree."""
    from ck2_settings import index_font
    stem = 'zh-hans-map'
    full = bank/(stem+'.fnt')
    native = folder/full.name
    glyphs = index_font(full.read_bytes())
    slots = index_font(native.read_bytes())
    ids = {c for c, in struct.iter_unpack('<H',(bank/'zh.ids').read_bytes())}
    markers = {127,*range(129,160)}
    if len(ids)>12*361:
        markers.add(161)
    wanted = ids | (slots.keys()-markers)
    header = b'\r\n'.join(full.read_bytes().splitlines()[:2])
    header = re.sub(rb'(scale[WH]=)\d+',rb'\g<1>4096',header)
    scale = lambda n: round(n*5/6)
    header = re.sub(rb'(size=|lineHeight=|base=)(\d+)',
                    lambda m:m[1]+str(scale(int(m[2]))).encode(),header)
    packed, jobs = {}, []
    x = y = height = 0
    for code in sorted(wanted,key=lambda c:(-glyphs[c][3],c)):
        sx,sy,sw,sh,dx,dy,advance,page = glyphs[code]
        w,h = scale(sw),scale(sh)
        if x+w+2>4096:
            x,y,height = 0,y+height,0
        if y+h+2>4096 or page or min(w,h)<0:
            raise ValueError('map atlas overflow')
        if w and h:
            jobs.append('%d %d %d %d %d %d %d %d\n'%(sx,sy,sw,sh,x+1,y+1,w,h))
        packed[code] = (x+1,y+1,w,h,scale(dx),scale(dy),scale(advance),0)
        height = max(height,h+2)
        x += w+2
    # Transport markers are fixed 8x8 UV signatures, not visible glyphs.
    for code in markers:
        mx,my,mw,mh,dx,dy,advance,page = slots[code]
        adjusted = scale(advance) if code!=127 else scale(slots[129][6])-packed[32][6]
        packed[code] = (mx,my,mw,mh,scale(dx),scale(dy),adjusted,page)

    def metrics(keys):
        fmt = b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=%d'
        return header+b'\r\n'+b''.join(fmt%((k,)+packed[k])+b'\r\n' for k in sorted(keys))

    texture = native.with_suffix('.dds')
    subprocess.run([checker,'--pack-map',full.with_suffix('.dds'),texture],
                   input=''.join(jobs).encode(),check=True)
    full.write_bytes(metrics(wanted))
    full.with_suffix('.dds').write_bytes(texture.read_bytes())
    native.write_bytes(metrics(slots))
    print(f'Map font: 60px Kai, {len(wanted)} glyphs, {y+height}/4096 rows',flush=True)


def prepare_map_font(root):
    """Layout spaces must advance the map pen without emitting a quad.

    AddNameArea justifies labels byte by byte. A drawable space between
    token fragments breaks the map decoder. Leave the full atlas alone.
    """
    # Keep independent justification metrics for the packed map atlas.
    folder = root/'gfx/fonts'
    registry = root/'interface/fonts.gfx'
    data = registry.read_bytes()
    if b'"zh-hans-map"' not in data and b'"zh-hans-realm"' not in data:
        raise ValueError('missing map font binding')
    registry.write_bytes(data.replace(b'"zh-hans-map"',b'"zh-hans-realm"'))
    path = folder/'zh-hans-realm.fnt'
    raw = (folder/'zh-hans-map.fnt').read_bytes()
    fixed,count = re.subn(rb'(?m)^(char +id=32 +[^\r\n]*?\bheight= *)\d+\b',
                          rb'\g<1>0',raw)
    if count!=1:
        raise ValueError('unexpected map space metrics')
    path.write_bytes(fixed)
    path.with_suffix('.dds').write_bytes((folder/'zh-hans-map.dds').read_bytes())
