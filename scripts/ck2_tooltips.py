"""Bake the fixed frontend DLC fields into tooltip-only BMFont slots."""
import re
import struct
import subprocess

from ck2_settings import index_font

# A semicolon, backslash or colour byte in an escape is not punctuation.
UNIT = rb'[\x10-\x13][\s\S]{2}'
FIELD = rb'(?:' + UNIT + rb'|[^;\r\n\x10-\x13])+'
CLICK = b'CLICK_TO_VIEW_DLC'
LINE = rb'\n'


def parse_tip(key, raw, decode):
    color = b'\xa7G' if key == CLICK else b'\xa7Y' if key.endswith(b'_INSTANT') else b''
    if color:
        if not raw.startswith(color) or not raw.endswith(b'\xa7!'):
            raise ValueError('unexpected tooltip colour: ' + key.decode())
        raw = raw[2:-2]
    lines = [[]]
    i = 0
    while i < len(raw):
        if 16 <= raw[i] <= 19 and i+3 <= len(raw):
            code = decode(*raw[i:i+3])
            if code <= 0x98f:
                raise ValueError('invalid tooltip glyph')
            lines[-1].append(code)
            i += 3
        elif raw.startswith(LINE, i):
            lines.append([])
            i += 2
        elif raw[i] in b' 0123456789&-':
            lines[-1].append(raw[i])
            i += 1
        else:
            raise ValueError('unsupported tooltip markup: ' + key.decode())
    if not lines[0] or not lines[-1] or len(lines) > (1 if color else 10):
        raise ValueError('unexpected tooltip height: ' + key.decode())
    return color, lines


def raster(lines, glyphs, src, size):
    """Composite white DXT3 coverage in 4-bit space with a two-pixel side bearing."""
    width = 4 + max(sum(glyphs[c][6] for c in line) for line in lines)
    if not 4 < width <= 508:
        raise ValueError('tooltip too wide')
    pixels = bytearray(width * size * len(lines))
    for row, line in enumerate(lines):
        pen = 2
        for c in line:
            x,y,w,h,dx,dy,advance,page = glyphs[c]
            if not (page == 0 and 0 < advance <= 32 and 0 < w <= 32 and 0 < h <= size
                    and 0 <= x <= 1024-w and 0 <= y <= 2048-h):
                raise ValueError('invalid tooltip source rectangle')
            visible = False
            for j in range(h):
                for k in range(w):
                    u,v = x+k,y+j
                    offset = 128 + 16*(v//4*256+u//4) + 2*(v%4) + (u%4)//2
                    a = (src[offset] >> (4*(u%2))) & 15
                    if not a:
                        continue
                    visible = True
                    if not (0 <= pen+dx+k < width and 0 <= dy+j < size):
                        raise ValueError('clipped tooltip pixels')
                    pos = (row*size+dy+j)*width + pen+dx+k
                    pixels[pos] = a + (pixels[pos]*(15-a)+7)//15
            if not visible and c != 32:
                raise ValueError('blank tooltip glyph')
            pen += advance
    return width, pixels


def bake(fnt, src, size, blocks, spacer):
    # The left half stays byte-for-byte identical, including Latin and settings aliases.
    if (len(src) != 128+1024*2048 or src[:4] != b'DDS ' or src[84:88] != b'DXT3'
            or struct.unpack_from('<II',src,12) != (2048,1024)
            or fnt.count(b'scaleW=1024 scaleH=2048 pages=1') != 1
            or b'lineHeight=%d ' % size not in fnt):
        raise ValueError('unexpected tooltip font format')
    base = index_font(fnt)
    slots = [slot for slot, _ in blocks] + [spacer]
    if (len(set(slots)) != len(slots) or set(slots).intersection(base)
            or any(not 161 <= i < 256 or i in (0xa3,0xa4,0xa7,0xad) for i in slots)):
        raise ValueError('unsafe tooltip slots')
    out = bytearray(src[:128])
    struct.pack_into('<I', out, 16, 2048)
    blank = (b'\0'*8 + b'\xff'*4 + b'\0'*4)*256
    for start in range(128,len(src),4096):
        out.extend(src[start:start+4096])
        out.extend(blank)
    rows = [fnt.replace(b'scaleW=1024', b'scaleW=2048').rstrip()]
    # Reserve a transparent non-space glyph so CK2 keeps the last line of a tall block.
    rows.append(b'char id=%d x=1024 y=0 width=1 height=1 xoffset=0 yoffset=0 xadvance=1 page=0' % spacer)
    x, y = 1026, 4
    for slot, (width, pixels) in blocks:
        if not 0 < width <= 508 or len(pixels) % width:
            raise ValueError('bad tooltip bitmap')
        height = len(pixels)//width
        if not 0 < height <= 10*size:
            raise ValueError('bad tooltip bitmap')
        if y + height + 2 > 2048:
            x, y = x+512, 4
        if x+width+2 > 2048:
            raise ValueError('tooltip atlas full')
        for j in range(height):
            for k in range(width):
                u,v = x+k,y+j
                offset = 128 + 16*(v//4*512+u//4) + 2*(v%4) + (u%4)//2
                out[offset] |= pixels[j*width+k] << (4*(u%2))
        rows.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=0 yoffset=0 xadvance=%d page=0'
                    % (slot,x,y,width,height,width))
        y += height+4
    return b'\r\n'.join(rows)+b'\r\n',out


def bind_tooltips(gui, config):
    # Keep PauseText and every non-tooltip vic_18 user on their original font.
    for name in (b'ToolTip',b'ToolTip_Muslim'):
        pattern = rb'(name\s*=\s*"'+name+rb'"[^{}]*?\bfont\s*=\s*)"vic_18"'
        gui, n = re.subn(pattern,rb'\1"ck2_tip"',gui)
        if n != 1:
            raise ValueError('unexpected tooltip layout')
    source = re.findall(rb'(?ms)^\tbitmapfont = \{\s*name = "vic_18"\s*fontname = "zh-hans-16".*?^\t\}',config)
    if len(source) != 1 or b'ck2_tip' in config:
        raise ValueError('unexpected tooltip registry')
    clone = source[0].replace(b'"vic_18"',b'"ck2_tip"').replace(
        b'"zh-hans-16"',b'"ck2_tip_16"\r\n\t\tfontname_gui_scaled = "ck2_tip_16"')
    config = config.replace(source[0],clone+b'\r\n'+source[0])
    config, n = re.subn(rb'(name = "ToolTip_Font"\s*fontname = )"zh-hans-14"(\s*fontname_gui_scaled = )"vic_18"',
                        rb'\1"ck2_tip_14"\2"ck2_tip_16"',config)
    if n != 1:
        raise ValueError('missing default tooltip font')
    return gui, config


def stage_tooltips(game, root, bank, decode, changes, binary):
    interface = root/'interface'
    icons = re.findall(rb'\bname\s*=\s*"dlc_icon_(dlc\d{3})"',(interface/'frontend.gui').read_bytes())
    if len(icons) != 15 or len(set(icons)) != len(icons):
        raise ValueError('unexpected DLC icon set')
    keys = [b'DLC_'+i+b'_TOOLTIP_'+kind for i in icons for kind in (b'INSTANT',b'DELAYED')] + [CLICK]
    pattern = re.compile(rb'(?m)^(' + b'|'.join(keys) + rb');(' + FIELD + rb');')
    tips, files, raw = {}, {}, {}
    for path in (root/'localisation').glob('*.csv'):
        for m in pattern.finditer(path.read_bytes()):
            if m[1] in tips:
                raise ValueError('duplicate DLC tooltip')
            tips[m[1]] = parse_tip(m[1],m[2],decode)
            raw[m[1]] = m[2]
            files[m[1]] = path
    if set(keys) != tips.keys():
        raise ValueError('missing DLC tooltip')
    fonts = root/'gfx/fonts'
    bases = {s:(fonts/f'zh-hans-{s}.fnt').read_bytes() for s in (14,16)}
    used = set().union(*(index_font(data) for data in bases.values()))
    free = sorted(set(range(161,256)) - used - {0xa3,0xa4,0xa7,0xad})
    if len(free) <= len(keys):
        raise ValueError('insufficient tooltip slots')
    spacer = free.pop(len(keys))
    slots = dict(zip(keys,free))
    check = bytearray()
    for key, (color,lines) in tips.items():
        # One glyph per field. Additional line boxes account for its full ink height.
        value = color + bytes([slots[key]]) + (b'\xa7!' if color else b'')
        value += (LINE+bytes([spacer]))*(len(lines)-1)
        changes.setdefault(files[key].name,{})[key] = value
        check.extend(b'%d %d\n' % (len(raw[key]),len(value)) + raw[key] + value)
    for size, base in bases.items():
        glyphs = index_font((bank/f'zh-hans-{size}.fnt').read_bytes())
        src = (bank/f'zh-hans-{size}.dds').read_bytes()
        blocks = [(slots[k],raster(tips[k][1],glyphs,src,size)) for k in keys]
        fnt,dds = bake(base,src,size,blocks,spacer)
        for ext, data in [('fnt',fnt),('dds',dds)]:
            with (fonts/f'ck2_tip_{size}.{ext}').open('xb') as f:
                f.write(data)
        subprocess.run([binary,'tooltip-check',bank/f'zh-hans-{size}',fonts/f'ck2_tip_{size}',str(size)],
                       input=check,check=True)
    gui, config = bind_tooltips((game/'interface/tooltip.gui').read_bytes(),(interface/'fonts.gfx').read_bytes())
    with (interface/'tooltip.gui').open('xb') as f:
        f.write(gui)
    (interface/'fonts.gfx').write_bytes(config)
    for path in set(files.values()):
        values = changes[path.name]
        path.write_bytes(pattern.sub(lambda m:m[1]+b';'+values[m[1]]+b';',path.read_bytes()))
    print(f'Frontend DLC: {len(icons)} icons, {len(keys)} original fields, 2 tooltip fonts',flush=True)
