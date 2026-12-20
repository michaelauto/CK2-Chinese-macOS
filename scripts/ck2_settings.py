"""Additional native settings bindings for the full-data staging directory."""
import re
import zipfile

STATIC = [
    'SM_CONTEXTSOUND SM_CONTEXTMUSIC SM_DEATH_SOUND SM_CENTERED_ZOOM_IN SM_MULTISAMPLE SM_UI_SCALE'.split(),
    'SM_DISABLEWIKIPEDIA SM_DISABLEHINTS SM_AUTOSAVETOCLOUD SM_COMPRESSAUTOSAVES SM_STEAMRICH'.split(),
    'SM_RESTART SM_ALERT OK'.split(),
]
VALUES = ('VERY_EASY EASY NORMAL HARD VERY_HARD NEVER MONTHLY HALFYEAR YEARLY FIVE_YEAR '
          'TEN_YEAR TWENTY_FIVE_YEAR FIFTY_YEAR HUNDRED_YEAR FULLSCREEN BORDERLESS_WINDOW '
          'WINDOWED ENGLISH SPANISH GERMAN FRENCH').split()
DYNAMIC = ('difficulty_value','autosave_value','windowmode_value','language_value')
FIELD = re.compile(rb'(?m)^(' + b'|'.join(k.encode() for k in VALUES+sum(STATIC,[])) +
                   rb');((?:[\x10-\x13][\s\S]{2}|[A-Za-z ])+);')


def decode_label(raw, decode):
    result = []
    while raw:
        if 16 <= raw[0] <= 19:
            if len(raw) < 3:
                raise ValueError('short settings escape')
            result.append(chr(decode(*raw[:3])))
            raw = raw[3:]
        elif raw[0] == 32 or raw[:1].isalpha():
            result.append(chr(raw[0]))
            raw = raw[1:]
        else:
            raise ValueError('unexpected settings text')
    return ''.join(result)


def index_font(data):
    rows = {}
    for row in data.splitlines():
        if not row.startswith(b'char '):
            continue
        fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)',row))
        idx = int(fields[b'id'])
        if idx in rows:
            raise ValueError('duplicate settings glyph')
        rows[idx] = tuple(int(fields[k]) for k in b'x y width height xoffset yoffset xadvance page'.split())
    return rows


def aliases(rows, slots):
    result = []
    for ch,code in slots.items():
        if code in rows or not 0 < code < 256:
            raise ValueError('settings slot conflict')
        x,y,w,h,dx,dy,advance,page = rows[ord(ch)]
        if page or w<=0 or h<=0:
            raise ValueError('blank settings glyph')
        result.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=0'
                      % (code,x,y,w,h,dx,dy,advance))
    return b'\r\n'.join(result)+b'\r\n'


def apply_settings(root, archive, decode):
    gui = root/'interface/Frontend_settings.gui'
    registry = root/'interface/fonts.gfx'
    settings, config = gui.read_bytes(), registry.read_bytes()
    folder = root/'gfx/fonts'
    labels, files = {}, {}
    for path in (root/'localisation').glob('*.csv'):
        for m in FIELD.finditer(path.read_bytes()):
            key = m[1].decode()
            if key in labels:
                raise ValueError('duplicate setting: '+key)
            labels[key] = decode_label(m[2],decode)
            files[key] = path
    if set(labels)!=set(VALUES+sum(STATIC,[])):
        raise ValueError('missing settings: '+str(set(VALUES+sum(STATIC,[]))-labels.keys()))
    with zipfile.ZipFile(archive) as z:
        sources = {s:index_font(z.read(f'gfx/fonts/zh-hans-{s}.fnt')) for s in (14,16,18,24)}
    # Use identical free slots across all four ordinary font sizes. Shared localisation
    # keys (e.g. NORMAL) can appear outside settings. Keep ASCII and native controls.
    free = [i for i in range(161,256) if i not in (0xad,0xa7,0xa3,0xa4)
            and all(i not in source for source in sources.values())]
    def mapping(keys):
        chars = list(dict.fromkeys(c for k in keys for c in labels[k] if ord(c)>127))
        if len(chars)>len(free):
            raise ValueError('insufficient settings slots')
        return dict(zip(chars,free))

    def encode(key, table, size, limit):
        text = labels[key]
        if sum(sources[size][ord(c)][6] for c in text)>limit:
            raise ValueError('settings label too wide: '+key)
        return bytes(ord(c) if c.isascii() else table[c] for c in text)

    def bind(name, text, font, data):
        pattern = (rb'(?i)(\b(?:buttonFont|font)\s*=\s*)"(?:small_white|small|vic_18)"'
                   rb'([^"]*?\btext\s*=\s*)"' + name.encode() + rb'"')
        if name=='OK':
            pattern = rb'(buttonText\s*=\s*)"OK"(\s*buttonFont\s*=\s*)"small"'
            text,font = font,text
        data,hits = re.subn(pattern,lambda m:m[1]+b'"'+font+b'"'+m[2]+b'"'+text+b'"',data)
        if hits!=1:
            raise ValueError('unexpected control: '+name)
        return data

    original = (folder/'zh-hans-14.fnt').read_bytes()
    texture = (folder/'zh-hans-14.dds').read_bytes()
    for i,keys in enumerate(STATIC):
        table = mapping(keys)
        name = f'ck2_labels_{i}'
        (folder/(name+'.fnt')).write_bytes(original+aliases(sources[14],table))
        (folder/(name+'.dds')).write_bytes(texture)
        block = (f'\r\n bitmapfont = {{ name = "{name}" fontname = "{name}" '
                 f'fontname_gui_scaled = "{name}" color = 0xffffffff }}\r\n').encode()
        config = config.replace(b'bitmapfonts = {', b'bitmapfonts = {'+block)
        for key in keys:
            limit = {'SM_RESTART':315,'SM_MULTISAMPLE':118,'SM_UI_SCALE':130,'OK':100}.get(key,160)
            settings = bind(key,encode(key,table,14,limit),name.encode(),settings)

    table = mapping(VALUES)
    for size,source in sources.items():
        path = folder/f'zh-hans-{size}.fnt'
        path.write_bytes(path.read_bytes()+aliases(source,table))
    for name in DYNAMIC:
        settings,hits = re.subn(rb'(name\s*=\s*"'+name.encode()+rb'"\s*font\s*=\s*)"vic_18"',
                                rb'\1"ck2_value_18"',settings)
        if hits!=1:
            raise ValueError('missing dynamic setting: '+name)
    block = (b'\r\n bitmapfont = { name = "ck2_value_18" fontname = "zh-hans-18" '
             b'fontname_gui_scaled = "zh-hans-18" color = 0xffffffff }\r\n')
    config = config.replace(b'bitmapfonts = {',b'bitmapfonts = {'+block)
    changes = {}
    for key in VALUES:
        encoded = encode(key,table,18,172)
        path = files[key]
        changes.setdefault(path.name,{})[key.encode()] = encoded
    for filename,replacements in changes.items():
        path = root/'localisation'/filename
        path.write_bytes(FIELD.sub(lambda m:m[1]+b';'+replacements[m[1]]+b';'
                                   if m[1] in replacements else m[0],path.read_bytes()))
    gui.write_bytes(settings)
    registry.write_bytes(config)
    print('Settings: 14 additional static labels, 4 value controls, 21 localised options',flush=True)
    return changes
