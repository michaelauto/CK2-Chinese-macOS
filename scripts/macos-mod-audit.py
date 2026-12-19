"""Read-only CK2 localisation inventory; no archive extraction."""
import collections
import re
import sys
import zipfile


def scan(data, counts):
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
        code = (lo + 256 * hi + (0, -15, 0x900, 0x8f1)[tag - 16]) & 0xffff
        if 0x4e00 <= code <= 0x9fff:
            counts['basic_cjk'] += 1
        pos = i + 3


if __name__ == '__main__':
    counts = collections.Counter()
    with zipfile.ZipFile(sys.argv[1]) as archive:
        for item in archive.infolist():
            name = item.filename.lower()
            if name.endswith('.fnt'):
                counts['fonts'] += 1
            if name.startswith('localisation/') and name.endswith('.csv'):
                if item.file_size > 64 * 1024 * 1024:
                    raise ValueError('CSV exceeds 64 MiB')
                counts['csv'] += 1
                scan(archive.read(item), counts)
    for key in ('csv', 'fonts', '0x10', '0x11', '0x12', '0x13', 'basic_cjk', 'short_at_eof'):
        print(key, counts[key])
