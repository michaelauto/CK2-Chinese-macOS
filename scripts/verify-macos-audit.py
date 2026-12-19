"""Compare offline C++ counters and advances against independent Python reads."""
import re
import runpy
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

scan = runpy.run_path(str(Path(__file__).with_name('macos-mod-audit.py')))['scan']


def compare(binary, archive):
    totals = Counter()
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
            totals['occurrences'] += sum(expected.values())
        else:
            expected = {}
            for line in data.splitlines():
                if line.startswith(b'char '):
                    fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)', line))
                    expected[int(fields[b'id'])] = int(fields[b'xadvance'])
            totals['glyphs'] += len(expected)
        output = subprocess.check_output([binary, mode], input=data)
        actual = dict(tuple(map(int, row.split())) for row in output.splitlines())
        if actual != dict(expected):
            raise ValueError('C++/Python mismatch: ' + name)
        totals[mode] += 1
    if not all(totals[k] for k in ('csv', 'metrics', 'occurrences', 'glyphs')):
        raise ValueError('missing localisation or font data')
    print('PASS', dict(totals))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: verify-macos-audit.py CK2_AUDIT_BINARY MOD_ZIP')
    with zipfile.ZipFile(sys.argv[2]) as source:
        compare(sys.argv[1], source)
