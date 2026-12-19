"""Read-only CK2 localisation inventory; no archive extraction."""
import collections
import re
import struct
import sys
import zipfile


def decode_word(tag, lo, hi):
    """MainText arithmetic before fallback glyph substitution."""
    if not 16 <= tag <= 19:
        raise ValueError('Invalid escape tag')
    return (lo + 256 * hi + (0, -15, 0x900, 0x8f1)[tag - 16]) & 0xffff


def scan(data, counts, usage=None, comparison=None):
    pos = 0
    for match in re.finditer(rb'[\x10-\x13]', data):
        i = match.start()
        if i < pos:
            continue
        if i + 3 > len(data):
            counts['short_at_eof'] += 1
            break
        tag, lo, hi = data[i:i + 3]
        counts[hex(tag)] += 1
        code = decode_word(tag, lo, hi)
        if comparison is not None and tag in (17, 19):
            # EU4 strConvert adjusts each byte independently, without borrow.
            other = ((lo - 14) & 255) | (((hi + (9 if tag == 19 else 0)) & 255) << 8)
            if 0x4e00 <= code <= 0x9fff and 0x4e00 <= other <= 0x9fff:
                comparison[code, other] += 1
        if 0x4e00 <= code <= 0x9fff:
            counts['basic_cjk'] += 1
            if usage is not None:
                usage[code] += 1
        pos = i + 3


def font_ids(data, width, height):
    ids = set()
    for line in data.splitlines():
        if not line.startswith(b'char '):
            continue
        fields = {k: int(v) for k, v in re.findall(rb'(\w+)=\s*(-?\d+)', line)}
        x, y, w, h = (fields[k] for k in (b'x', b'y', b'width', b'height'))
        if (fields[b'page'] == 0 and x >= 0 and y >= 0 and
                w > 0 and h > 0 and x + w <= width and y + h <= height):
            ids.add(fields[b'id'])
    return ids


def report_fonts(archive, usage, comparison):
    print('unique_basic_cjk', len(usage))
    for item in archive.infolist():
        if not item.filename.lower().endswith('.fnt'):
            continue
        stem = item.filename[:-4]
        if item.file_size > 16 * 1024 * 1024:
            raise ValueError('Font descriptor exceeds 16 MiB')
        if stem + '.dds' not in archive.namelist():
            print(stem, 'missing DDS')
            continue
        with archive.open(stem + '.dds') as texture:
            header = texture.read(20)
        if len(header) != 20 or header[:4] != b'DDS ':
            print(stem, 'invalid DDS header')
            continue
        height, width = struct.unpack_from('<II', header, 12)
        ids = font_ids(archive.read(item), width, height)
        missing = usage.keys() - ids
        ck_only = sum(n for (a, b), n in comparison.items() if a in ids and b not in ids)
        eu_only = sum(n for (a, b), n in comparison.items() if b in ids and a not in ids)
        print(stem, width, height, 'missing', len(missing),
              'occurrences', sum(usage[c] for c in missing),
              'ck_only', ck_only, 'eu_only', eu_only)


if __name__ == '__main__':
    counts = collections.Counter()
    usage = collections.Counter()
    comparison = collections.Counter()
    with zipfile.ZipFile(sys.argv[1]) as archive:
        for item in archive.infolist():
            name = item.filename.lower()
            if name.endswith('.fnt'):
                counts['fonts'] += 1
            if name.startswith('localisation/') and name.endswith('.csv'):
                if item.file_size > 64 * 1024 * 1024:
                    raise ValueError('CSV exceeds 64 MiB')
                counts['csv'] += 1
                scan(archive.read(item), counts, usage, comparison)
        print('paired_basic_cjk', sum(comparison.values()))
        report_fonts(archive, usage, comparison)
    for key in ('csv', 'fonts', '0x10', '0x11', '0x12', '0x13', 'basic_cjk', 'short_at_eof'):
        print(key, counts[key])
