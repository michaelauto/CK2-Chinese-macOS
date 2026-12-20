"""Opt-in native CK2 character-event diagnostic, never a startup event."""
import re
import struct

NAME = b'ck2_event_probe'
# These slots are unused by the verified vic_22 font. Check again before writing.
SLOTS = dict(zip('人物金币', (129, 141, 143, 144)))
TEMPLATE = ('人物: §G[Root.GetFirstName]§!\\n'
            '§Y[Root.GetTitledFirstName]§!\\n'
            '金币: §G+25§! ¤   §R-10§! ¤\\n'
            '£1£  £2£  £3£  £4£  £5£')
EVENT = b'''namespace = ck2zhprobe
character_event = {
    id = ck2zhprobe.1
    desc = CK2ZH_PROBE_DESC
    picture = GFX_evt_council
    is_triggered_only = yes
    option = { name = OK }
}
'''


DECISION = b'''decisions = {
    ck2zh_text_test = {
        is_high_prio = yes
        potential = { ai = no }
        allow = { always = yes }
        effect = { character_event = { id = ck2zhprobe.1 } }
        ai_will_do = { factor = 0 }
    }
}
'''
DECISION_TEXT = (b'ck2zh_text_test;CK2 Text Test;;;;;;;;;;;;;x\r\n'
                 b'ck2zh_text_test_desc;Show the character and icon preview. No rewards.;;;;;;;;;;;;;x\r\n')


def encode_template(text, slots):
    """Keep directives intact for native scope resolution and icon rendering."""
    out = bytearray()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in '[§£$':
            token = re.match(r'\[(?:Root|From)\.Get(?:Titled)?FirstName\]|§[YRGWBLbgP!]|£[1-5]£|\$[A-Za-z0-9_]+\$', text[i:])
            if not token:
                raise ValueError('unsupported event directive')
            out.extend(token[0].encode('latin1'))
            i += len(token[0])
        elif ch in slots:
            out.append(slots[ch])
            i += 1
        elif ch == '¤' or (' ' <= ch <= '~' and ch not in ';]'):
            out.append(ord(ch))
            i += 1
        else:
            raise ValueError('unmapped event glyph or CSV delimiter')
    return bytes(out)


def merge_font(fnt, tga, atlas):
    # Keep the original Latin glyphs and kerning for game-supplied character names.
    if (len(tga) < 18+256*256*4 or tga[:3] != b'\0\0\2' or
            struct.unpack_from('<HHBB', tga, 12) != (256,256,32,8) or
            b'scaleW=256 scaleH=256 pages=1' not in fnt):
        raise ValueError('unexpected vic_22 atlas')
    rows = fnt.splitlines()
    ids = set()
    for row in rows:
        if row.startswith(b'char '):
            fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)',row))
            idx = int(fields[b'id'])
            if not 0 <= idx < 256 or idx in ids or int(fields[b'y'])+int(fields[b'height'])>128:
                raise ValueError('occupied event atlas region')
            ids.add(idx)
    if ids.intersection(SLOTS.values()) or not set(range(32,127)).issubset(ids):
        raise ValueError('incompatible event slots')
    glyphs, dds = atlas
    result = bytearray(tga)
    additions = []
    for i, (ch,slot) in enumerate(SLOTS.items()):
        x,y,w,h,dx,dy,advance = glyphs[ord(ch)]
        u,v = 2+i*32,132
        ink = 0
        for row in range(h):
            for col in range(w):
                px,py = x+col,y+row
                src = 128+16*(py//4*256+px//4)+2*(py%4)+(px%4)//2
                a = ((dds[src] >> (4*(px%2))) & 15)*17
                dest = 18+4*((255-v-row)*256+u+col)
                if result[dest+3]:
                    raise ValueError('occupied texture pixel')
                result[dest:dest+4] = bytes((255,255,255,a))
                ink += a
        if not ink:
            raise ValueError('empty event glyph')
        additions.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=0'
                         % (slot,u,v,w,h,dx,dy+2,advance))
    at = next(i for i,row in enumerate(rows) if row.startswith(b'kernings '))
    return b'\r\n'.join(rows[:at]+additions+rows[at:])+b'\r\n',result


def stage_event(game, folder, atlas):
    font = game/'gfx/fonts/vic_22.fnt'
    fnt, tga = merge_font(font.read_bytes(),font.with_suffix('.tga').read_bytes(),atlas)
    gui = folder/'interface/eventwindow.gui'
    src = gui if gui.exists() else game/'interface/eventwindow.gui'
    data = src.read_bytes()
    # Normal and long character descriptions only. Other event windows retain stock fonts.
    for window in (b'EventWindowCharacter',b'EventWindowLongCharacter'):
        start = data.index(b'name = "'+window+b'"')
        end = data.index(b'name = "NameEditBox"',start)
        block, n = re.subn(rb'(name\s*=\s*"Description"[^"]*""\s*font\s*=\s*)"vic_22_black"',
                           rb'\1"ck2_event_probe"',data[start:end])
        if n != 1:
            raise ValueError('unexpected description layout')
        data = data[:start]+block+data[end:]
    gui.write_bytes(data)
    registry = folder/'interface/fonts.gfx'
    config = registry.read_bytes()
    marker = b'bitmapfonts = {'
    if config.count(marker)!=1 or NAME in config:
        raise ValueError('unexpected font registry')
    block = b'''
    bitmapfont = {
        name = "ck2_event_probe"
        fontname = "ck2_event_probe"
        fontname_gui_scaled = "ck2_event_probe"
        color = 0xff000000
        color_override = {
            G = { 24 112 26 }
            R = { 154 32 32 }
            Y = { 154 94 8 }
        }
    }
'''
    registry.write_bytes(config.replace(marker,marker+block.replace(b'\n',b'\r\n')))
    for ext,asset in [('fnt',fnt),('tga',tga)]:
        (folder/'gfx/fonts'/('ck2_event_probe.'+ext)).write_bytes(asset)
    (folder/'events').mkdir(exist_ok=True)
    (folder/'events/ck2zhprobe.txt').write_bytes(EVENT.replace(b'\n',b'\r\n'))
    (folder/'decisions').mkdir(exist_ok=True)
    (folder/'decisions/ck2zhprobe.txt').write_bytes(DECISION.replace(b'\n',b'\r\n'))
    desc = encode_template(TEMPLATE,SLOTS)
    (folder/'localisation/ck2zhprobe.csv').write_bytes(DECISION_TEXT+b'CK2ZH_PROBE_DESC;'+desc+b';;;;;;;;;;;;;x\r\n')
    print('Decision: CK2 Text Test / event ck2zhprobe.1', flush=True)
