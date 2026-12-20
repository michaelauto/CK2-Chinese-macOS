"""Compile plain CJK labels into small native font pages. Never edit the game source."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile

# Restrict matches to non-nested controls with simple inline property blocks.
CONTROL = re.compile(rb'(?im)^[ \t]*(?:instantTextBoxType|guiButtonType)\s*=\s*\{(?:[^{}#]|\{[^{}#]*\})*\}')
TEXT = re.compile(rb'(?i)\b(buttonText|text)\s*=\s*"([A-Za-z0-9_]+)"')
FONT = re.compile(rb'(?i)\b(buttonFont|font)\s*=\s*"([A-Za-z0-9_]+)"')
WIDTH = re.compile(rb'(?i)\bmaxWidth\s*=\s*(\d+)\b')
HEIGHT = re.compile(rb'(?i)\bmaxHeight\s*=\s*(\d+)\b')
BUTTON = re.compile(rb'(?i)\bquadTextureSprite\s*=\s*"GFX_(?:big|standard)_button_(\d+)"')
SLOTS = b'QZXVABCDEFGHIJKLMNOPRSTUWYabcdefghijklmnopqrstuvwxyz'


def translations(z, decode):
    found = {}
    for item in z.infolist():
        path = item.filename.lower()
        if not path.startswith('localisation/') or not path.endswith('.csv'):
            continue
        if item.file_size > 64*1024*1024:
            raise ValueError('oversized CSV')
        data = z.read(item)
        for match in re.finditer(rb'(?m)^([A-Za-z0-9_]+);((?:[\x10-\x13][\s\S]{2}){2,24});', data):
            raw = match[2]
            ids = tuple(decode(*raw[i:i+3]) for i in range(0,len(raw),3))
            if all(0x4e00 <= c <= 0x9fff for c in ids):
                key = match[1]
                found[key] = ids if found.get(key, ids) == ids else None
    return found


def load_atlas(z, binary, size):
    stem = f'gfx/fonts/zh-hans-{size}'
    def read(ext):
        item = z.getinfo(stem + ext)
        if not 0 < item.file_size <= 8*1024*1024:
            raise ValueError('oversized font')
        return z.read(item)
    dds = read('.dds')
    if (dds[:4] != b'DDS ' or dds[84:88] != b'DXT3' or
            struct.unpack_from('<II',dds,12) != (2048,1024) or len(dds) != 128+2048*1024):
        raise ValueError('unexpected atlas')
    rows = subprocess.check_output([binary,'native-index'],input=read('.fnt'))
    glyphs = {}
    for line in rows.splitlines():
        code,x,y,w,h,dx,dy,advance = map(int,line.split())
        if (0 <= x <= 1024-w and 0 <= y <= 2048-h and 0 < w <= 28 and 0 < h <= 28
                and abs(dx) <= 32 and abs(dy) <= 32 and 0 < advance <= 32):
            glyphs[code] = (x,y,w,h,dx,dy,advance)
    return glyphs,dds


def pack_page(atlas, slots, size):
    # Preserve the source pixel offset within each 4x4 DXT3 block.
    glyphs, src = atlas
    out = bytearray(src[:128]) + bytearray(256**2)
    struct.pack_into('<II',out,12,256,256)
    rows = [b'info face="Static" size=%d bold=0 italic=0 charset="ANSI" stretchH=100 smooth=1 aa=1 padding=0,0,0,0 spacing=1,1' % size,
            b'common lineHeight=%d base=%d scaleW=256 scaleH=256 pages=1' % (size, {14:11,18:14}[size])]
    for n,(code,slot) in enumerate(slots.items()):
        x,y,w,h,dx,dy,adv = glyphs[code]
        u,v = n%8*32+x%4, n//8*32+y%4
        for j in range((y%4+h+3)//4):
            start = 128+((y//4+j)*256+x//4)*16
            dest = 128+((v//4+j)*64+u//4)*16
            length = ((x%4+w+3)//4)*16
            out[dest:dest+length] = src[start:start+length]
        rows.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=0'
                    % (slot,u,v,w,h,dx,dy,adv))
    return b'\r\n'.join(rows)+b'\r\n',out


def audit_binary(stack):
    binary = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'index'
    source = Path(__file__).resolve().parents[1]/'macos/audit/audit.cpp'
    subprocess.run(['clang++','-std=c++17',str(source),'-o',str(binary)],check=True)
    return binary


def compile_ui(game, folder, archive, decode, binary, event=False):
    with zipfile.ZipFile(archive) as z:
        atlases = {size:load_atlas(z,binary,size) for size in (14,18)}
        labels = translations(z,decode)
    reserved = set()
    for csv in [*(game/'localisation').glob('*.csv'), *(folder/'localisation').glob('*.csv')]:
        reserved.update(k.lower() for k in re.findall(rb'(?m)^([a-zA-Z]{2,24});', csv.read_bytes()))
    pages = {14:[],18:[]}
    used = set()
    total = files = 0
    def replace(m):
        nonlocal total
        control = m[0]
        texts,fonts = list(TEXT.finditer(control)),list(FONT.finditer(control))
        if len(texts)!=1 or len(fonts)!=1:
            return control
        text,font = texts[0],fonts[0]
        ids = labels.get(text[2])
        if not ids or font[2].lower() not in (b'vic_18',b'vic_22',b'small_white',b'common'):
            return control
        if text[1].lower() == b'buttontext':
            width = BUTTON.search(control)
            if not width or font[1].lower()!=b'buttonfont':
                return control
            limit,height = int(width[1])-16,18
        else:
            width,high = WIDTH.search(control),HEIGHT.search(control)
            if not width or not high or font[1].lower()!=b'font':
                return control
            limit,height = int(width[1]),int(high[1])
        for size in (18,14):
            glyphs = atlases[size][0]
            if height < size or any(c not in glyphs for c in ids):
                continue
            if sum(glyphs[c][-1] for c in ids)+2 <= limit:
                break
        else:
            return control
        group = pages[size]
        choices = [(len(set(ids)-set(page)),i) for i,page in enumerate(group)
                   if len(set(ids).union(page)) <= len(SLOTS)]
        if not choices:
            group.append({})
            index = len(group)-1
        else:
            index = min(choices)[1]
        page = group[index]
        for c in ids:
            if c not in page:
                page[c] = SLOTS[len(page)]
        name = b'ck2_auto_%d_%d' % (size,index)
        encoded = bytes(page[c] for c in ids)
        if encoded.lower() in reserved:
            return m[0]
        for field,value in sorted([(text,encoded),(font,name)],key=lambda pair:pair[0].start(),reverse=True):
            control = control[:field.start(2)] + value + control[field.end(2):]
        used.add(text[2])
        total += 1
        return control

    for path in sorted((game/'interface').glob('*.gui')):
        dest = folder/'interface'/path.name
        if dest.exists() or path.is_symlink():
            continue
        data = path.read_bytes()
        result = CONTROL.sub(replace,data)
        if result != data:
            dest.write_bytes(result)
            files += 1
    registry = folder/'interface/fonts.gfx'
    config = registry.read_bytes()
    for size,group in pages.items():
        for i,page in enumerate(group):
            name = b'ck2_auto_%d_%d' % (size,i)
            fnt,dds = pack_page(atlases[size],page,size)
            for ext,data in [('fnt',fnt),('dds',dds)]:
                (folder/'gfx/fonts'/(name.decode()+'.'+ext)).write_bytes(data)
            block = (b'\r\n\tbitmapfont = {\r\n\t\tname = "%s"\r\n\t\tfontname = "%s"'
                     b'\r\n\t\tfontname_gui_scaled = "%s"\r\n\t\tcolor = 0xffffffff\r\n\t}\r\n')
            config = config.replace(b'bitmapfonts = {',b'bitmapfonts = {'+block%(name,name,name))
    if not total or not config.count(b'ck2_auto_'):
        raise ValueError('no matching labels')
    registry.write_bytes(config)
    if event:
        from ck2_event_ui import stage_event
        stage_event(game, folder, atlases[18])
    print('Auto UI:', files, 'files,', total, 'controls,', len(used), 'keys,',
          sum(map(len,pages.values())), 'font pages,',len(set().union(*(set(labels[k]) for k in used))),'characters',flush=True)
