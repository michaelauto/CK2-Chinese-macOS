"""Apply the local Chinese Supplementary Mod's names, not its older game scripts."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import zipfile

SUP_SHA256 = '2e55b3dea58480db1ae9c4153ff201b0e4a4823240c91641554a15eb12a34903'
SCRIPT = re.compile(r'(?:history/(?:characters|provinces|wars)|common/(?:dynasties|cultures|'
                    r'landed_titles|religions|offmap_powers)|events|decisions)/[a-zA-Z0-9_. -]+\.txt')
ESCAPE = re.compile(rb'[\x10-\x13][\s\S]{2}')
LEX = re.compile(rb'#[^\r\n]*|"[^"]*"|[{}=]|[^\s{}="#]+')

# The archive annotates translations with the original name after "  # ".
# Some CP1252 letters in these comments were themselves escaped by the exporter.
COMMENT_BYTES = {
    b'\x10a\x16': b'\x9a', b'\x10\x60\x16': b'\x8a',
    b'\x11\x8d\x17': b'\x9e', b'\x11\x8c\x17': b'\x8e',
    b'\x12\x19\x17': b'\x92', b'\x10S\x15': b'\x9c',
    b'\x109\x13': b'\xc5', b'\x10R\x15': b'\x8c',
}


def slots(data):
    """Index scalar assignments and anonymous list entries by scope and occurrence."""
    stack, seen = [], Counter()
    key = prev = b''
    for m in LEX.finditer(data):
        value = m[0]
        if value.startswith(b'#'):
            continue
        field = key if prev==b'=' else b''
        if value==b'{':
            stack.append(field)
        elif value==b'}':
            if not stack:
                raise ValueError('unmatched script brace')
            stack.pop()
        elif value!=b'=' and (field or stack):
            path = (*stack,field)
            yield (path,seen[path]),m.start(),m.end()
            seen[path] += 1
        key,prev = prev,value.strip(b'"')
    if stack:
        raise ValueError('unclosed script block')


def overlay(original, translated):
    # Shield payload bytes (including literal braces, quotes and #) before lexing.
    masked = ESCAPE.sub(b'\x01'*3,translated)
    changes = {}
    for key,start,end in slots(masked):
        value = masked[start:end]
        if b'\x01' not in value and value!=b'""':
            continue
        if masked[end:end+4]!=b'  # ':
            if value==b'""':
                continue
            raise ValueError('unannotated name')
        if not value.startswith(b'"') or not value.endswith(b'"'):
            raise ValueError('unquoted name')
        stop = masked.find(b'\n',end)
        comment = translated[end+4:stop if stop>=0 else None].rstrip()
        expected = ESCAPE.sub(lambda m: COMMENT_BYTES[m[0]],comment)
        # One damaged comment for Linnéa; never treat a replacement character as a wildcard.
        if key==((b'220899',b'name'),0) and expected==b'Linn\xef\xbf\xbda':
            expected = b'Linn\xe9a'
        changes[key] = expected,translated[start:end]
    parts, pos, count = [], 0, len(changes)
    for key,start,end in slots(original):
        if key not in changes:
            continue
        expected, value = changes.pop(key)
        if original[start:end].strip(b'"').rstrip()!=expected:
            raise ValueError(f'original name mismatch: {key}')
        parts.extend((original[pos:start],value))
        pos = end
    if changes:
        raise ValueError(f'missing name slot: {next(iter(changes))}')
    parts.append(original[pos:])
    return b''.join(parts),count


def load_names(archive, game):
    raw = archive.read_bytes()
    if sha256(raw).hexdigest()!=SUP_SHA256:
        raise ValueError('unrecognized ck2_chinese_sup.zip; use --no-sup for the base package')
    result, counts = {}, Counter()
    with zipfile.ZipFile(BytesIO(raw)) as z:
        for name in z.namelist():
            if name in ('descriptor.mod','thumb.jpg') or name.endswith('/'):
                continue
            if not SCRIPT.fullmatch(name) or name in result:
                raise ValueError('unexpected supplementary script')
            original = (game/name).read_bytes()
            if ESCAPE.search(original):
                raise ValueError('unexpected native script encoding: '+name)
            result[name],count = overlay(original,z.read(name))
            counts[str(Path(name).parent)] += count
    if len(result)!=170 or sum(counts.values())!=75793 or counts['history/characters']!=38066:
        raise ValueError('incomplete supplementary names')
    print(f'Chinese supplement: {len(result)} scripts, {sum(counts.values())} name fields, '
          f'{counts["history/characters"]} character name fields',flush=True)
    return result
