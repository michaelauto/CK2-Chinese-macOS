"""Compare offline C++ counters and advances against independent Python reads."""
import hashlib
from verify_ck2_events import FIELD, verify_events, RICH, verify_rich
import re
import runpy
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

scan = runpy.run_path(str(Path(__file__).with_name('macos-mod-audit.py')))['scan']


def reference_mixed(fnt, dds):
    glyphs = {}
    for line in fnt.splitlines():
        if line.startswith(b'char '):
            fields = {k: int(v) for k, v in re.findall(rb'(\w+)=\s*(-?\d+)', line)}
            glyphs[fields[b'id']] = fields
    stride = (int.from_bytes(dds[16:20], 'little') + 3) // 4
    out = bytearray(64*16)
    pen = 1
    for ch in 'A中文B…':
        rect = glyphs[ord(ch)]
        visible = False
        for j in range(rect[b'height']):
            for i in range(rect[b'width']):
                x, y = rect[b'x'] + i, rect[b'y'] + j
                offset = 128 + 16 * (stride * (y//4) + x//4)
                block = int.from_bytes(dds[offset:offset+8], 'little')
                a = 17 * ((block >> (4*(4*(y%4)+x%4))) & 15)
                dx, dy = pen + rect[b'xoffset'] + i, rect[b'yoffset'] + j
                if 0 <= dx < 64 and 0 <= dy < 16:
                    visible |= a > 0
                    pos = dy*64 + dx
                    out[pos] = a + (out[pos]*(255-a)+127)//255
        if not visible:
            raise ValueError('empty glyph: ' + ch)
        pen += rect[b'xadvance']
    return out


def compare(binary, archive):
    totals = Counter()
    usage = Counter()
    coverage = {}
    events = []
    rich = []
    for item in archive.infolist():
        name = item.filename.lower()
        if name.startswith('localisation/') and name.endswith('.csv'):
            mode = 'csv'
        elif name.endswith('.fnt'):
            mode = 'metrics'
        else:
            continue
        if item.file_size > 64 * 1024 * 1024:
            raise ValueError('oversized member')
        data = archive.read(item)
        if mode == 'csv':
            expected = Counter()
            scan(data, Counter(), expected)
            usage.update(expected)
            rich.extend(RICH.findall(data))
            events.extend(row for row in FIELD.findall(data) if b'[From.Get' in row)
            totals['occurrences'] += sum(expected.values())
        else:
            expected = {}
            for line in data.splitlines():
                if line.startswith(b'char '):
                    fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)', line))
                    expected[int(fields[b'id'])] = int(fields[b'xadvance'])
            totals['glyphs'] += len(expected)
            totals['extended'] += sum(i > 255 for i in expected)
            fallback = 0x2026 if 0x2026 in expected else ord('?')
            rows = subprocess.check_output([binary, 'coverage'], input=data)
            missing = set()
            for row in rows.splitlines():
                code, resolved, advance = map(int, row.split())
                target = code if code in expected else fallback
                if resolved != target or advance != expected[target]:
                    raise ValueError('glyph lookup mismatch: ' + name)
                if code != resolved:
                    missing.add(code)
            if len(rows.splitlines()) != 0xa000 - 0x4e00:
                raise ValueError('incomplete CJK coverage')
            coverage[name] = missing
            width = int(subprocess.check_output([binary, 'fallback'], input=data))
            if width != expected[fallback]:
                raise ValueError('fallback mismatch: ' + name)
            totals['ellipsis' if fallback == 0x2026 else 'question'] += 1
        output = subprocess.check_output([binary, mode], input=data)
        actual = dict(tuple(map(int, row.split())) for row in output.splitlines())
        if actual != dict(expected):
            raise ValueError('C++/Python mismatch: ' + name)
        totals[mode] += 1
    if not all(totals[k] for k in ('csv', 'metrics', 'occurrences', 'glyphs')):
        raise ValueError('missing localisation or font data')
    print('Distinct basic CJK:', len(usage))
    for name, missing in sorted(coverage.items()):
        absent = missing.intersection(usage)
        print(name, 'missing_ids=', len(absent), 'fallback_occurrences=', sum(usage[i] for i in absent))
    stem = 'gfx/fonts/zh-hans-16'
    if stem + '.fnt' in archive.namelist():
        texture = archive.getinfo(stem + '.dds')
        if texture.file_size > 64 * 1024 * 1024:
            raise ValueError('oversized texture')
        with tempfile.NamedTemporaryFile() as f:
            f.write(archive.read(stem + '.fnt'))
            f.flush()
            verify_rich(binary, f.name, rich)
            verify_events(binary, f.name, archive.read(stem + '.fnt'), events)
            dds = archive.read(texture)
            image = subprocess.check_output([binary, 'glyph16', f.name], input=dds)
            mixed = subprocess.check_output([binary, 'mixed16', f.name], input=dds)
            if mixed != reference_mixed(archive.read(stem + '.fnt'), dds):
                raise ValueError('mixed alpha mismatch')
            print('mixed SHA256', hashlib.sha256(mixed).hexdigest())
        if len(image) != 256:
            raise ValueError('invalid glyph canvas')
        print("U+4E2D alpha SHA256", hashlib.sha256(image).hexdigest())
        for y in range(16):
            print(''.join(' .:+#'[v*4//255] for v in image[y*16:y*16+16]))
    print('PASS', dict(totals))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: verify-macos-audit.py CK2_AUDIT_BINARY MOD_ZIP')
    with zipfile.ZipFile(sys.argv[2]) as source:
        compare(sys.argv[1], source)
