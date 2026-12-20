"""Stage the complete CK2 Chinese data set without passing high IDs to the stock loader."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import struct
import zipfile

FACES = ('14','16','18','24','decorative','map')
CSV = re.compile(r'localisation/[A-Za-z0-9_. -]+\.csv')
EXTRA = {'contributors.txt','thumb.jpg','descriptor.mod','interface/fonts.gfx',
         'interface/chatfonts.gfx','gfx/interface/frontend_title.dds','gfx/interface/pdx_dev_logo.dds'}
ASSETS = {f'gfx/fonts/zh-hans-{size}.{ext}' for size in FACES for ext in ('dds','fnt')}


def native_font(data, dds):
    if len(dds)<128 or dds[:4]!=b'DDS ' or dds[84:88] not in (b'DXT3',b'DXT5'):
        raise ValueError('unexpected texture')
    height,width = struct.unpack_from('<II',dds,12)
    if not (0 < width <= 8192 and 0 < height <= 8192 and
            len(dds) >= 128+16*((width+3)//4)*((height+3)//4)):
        raise ValueError('bad DDS size')
    lines = data.splitlines()
    if not lines[0].startswith(b'info ') or not lines[1].startswith(b'common '):
        raise ValueError('unexpected BMFont header')
    common = dict(re.findall(rb'(\w+)=(\d+)',lines[1]))
    if (int(common[b'scaleW']),int(common[b'scaleH']),int(common[b'pages']))!=(width,height,1):
        raise ValueError('atlas mismatch')
    rows = lines[:2]
    seen = set()
    for row in lines[2:]:
        if not row or row.startswith(b'#'):
            continue
        if not row.startswith(b'char '):
            raise ValueError('unexpected font directive')
        fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)',row))
        code,x,y,w,h,dx,dy,adv,page = (int(fields[k]) for k in
            b'id x y width height xoffset yoffset xadvance page'.split())
        if (not 0<=code<=65535 or code in seen or page or
                not (0<=x<=width-w and 0<=y<=height-h and w>=0 and h>=0 and adv>=0)):
            raise ValueError('invalid glyph record')
        seen.add(code)
        if code < 256:
            rows.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=0'
                        % (code,x,y,w,h,dx,dy,adv))
    if not {32,63}.issubset(seen):
        raise ValueError('missing space or question mark')
    return b'\r\n'.join(rows)+b'\r\n', len(seen), len(rows)-2


def stage_full(source, profile, bank, stack):
    mods = profile/'mod'
    mods.mkdir(exist_ok=True)
    root = Path(stack.enter_context(TemporaryDirectory(prefix='ck2_zh_preview_',dir=mods)))
    bank.mkdir()
    total = low = 0
    with zipfile.ZipFile(source) as z:
        names = z.namelist()
        csv = [n for n in names if CSV.fullmatch(n)]
        if (len(csv)!=91 or len(set(n.lower() for n in names))!=len(names) or
                set(names)!=set(csv)|ASSETS|EXTRA or sum(i.file_size for i in z.infolist())>128*1024*1024):
            raise ValueError('unrecognized archive layout')
        for name in names:
            if name=='descriptor.mod':
                continue  # Generate a fresh external descriptor pointing only at this copy.
            data = z.read(name)
            dest = root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            if name in ASSETS:
                (bank/dest.name).write_bytes(data)
            if name.endswith('.fnt'):
                data, count, kept = native_font(data,z.read(name[:-4]+'.dds'))
                total += count
                low += kept
            dest.write_bytes(data)
        for i,name in enumerate(csv):
            data = (root/name).read_bytes()
            if data != z.read(name):
                raise ValueError('CSV mismatch')
            (bank/f'csv-{i}').write_bytes(data)
    descriptor = root.with_suffix('.mod')
    with descriptor.open('x') as output:
        stack.callback(descriptor.unlink,missing_ok=True)
        output.write(f'name="CK2 Chinese Full Data Test"\npath="mod/{root.name}"\n')
    print(f'Full data: csv={len(csv)} faces={len(FACES)} glyphs={total} stock={low} extended={total-low}',flush=True)
    return descriptor.relative_to(profile)
