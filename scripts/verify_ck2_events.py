"""Compare event byte boundaries to an independent BMFont width calculation."""
import re
import subprocess

NAME = rb'\[From\.Get(?:Titled)?FirstName\]'
UNIT = rb'[\x10-\x13][^\r\n]{2}'
# Plain event fields only: skip script, colour, icons and unsupported variables.
FIELD = re.compile(rb'(?m)^EVTDESC[^;\r\n]*;((?:' + UNIT + rb'|' + NAME +
                   rb'|\\n|[ a-zA-Z0-9,.!?\-:]){1,4096});')
TOKEN = re.compile(UNIT + rb'|' + NAME + rb'|\\n|.')
GLYPH = re.compile(UNIT + rb'|.')


def reference(text, widths, limit):
    start = pos = width = 0
    for match in GLYPH.finditer(text):
        unit = match[0]
        if len(unit) == 3:
            tag, lo, hi = unit
            code = (lo + 256*hi + (0,-15,2304,2289)[tag-16]) & 65535
            if code <= 0x98f:
                code = 0x2026
        else:
            code = unit[0]
        advance = widths.get(code, widths[0x2026])
        if advance > limit:
            raise ValueError('overwide glyph')
        if width + advance > limit:
            yield (start, pos-start, width)
            start, width = pos, 0
        pos += len(unit)
        width += advance
    yield (start, pos-start, width)


def verify_events(binary, font_path, font, rows):
    widths = {int(i):int(w) for i,w in re.findall(rb'char id= *(\d+)[^\r\n]+?xadvance= *(\d+)',font)}
    if not rows:
        print('No supported event templates; skipping')
        return
    output = subprocess.check_output([binary,'event-lines',font_path],input=b'\n'.join(rows)+b'\n')
    results = iter(output.splitlines())
    cases = 0
    for index,row in enumerate(rows):
        tokens = TOKEN.findall(row)
        for name in (b'\x10-N',b'Alexander',b'Alexander\x10-N'):
            paragraphs = [bytearray()]
            for token in tokens:
                if token == b'\\n':
                    paragraphs.append(bytearray())
                else:
                    paragraphs[-1].extend(name if token.startswith(b'[') else token)
            for limit in (120,320):
                expected = []
                offset = 0
                for paragraph in paragraphs:
                    expected.extend((offset+i,n,w) for i,n,w in reference(paragraph,widths,limit))
                    offset += len(paragraph)+1
                actual = [tuple(map(int,x.split(b':'))) for x in next(results).split()]
                if actual != expected:
                    raise ValueError(f'event {index}: inconsistent line break at width {limit}')
                cases += 1
    if next(results,None) is not None:
        raise ValueError('extra event results')
    print('Event templates:',len(rows),'layout cases:',cases)


RICH = re.compile(rb'(?m)^EVT[^;\r\n]*;((?:' + UNIT +
                  rb'|\[(?:Root|From)\.Get(?:Titled)?FirstName\]|\\n|\xa7[GRYW!]|\xa4|\xa3[1-5]\xa3|[ a-zA-Z0-9,.!?\-:]){1,4096});')


def verify_rich(binary, font_path, templates):
    rows,counts = [],[]
    for text in templates:
        plain = re.sub(UNIT,b'_',text)
        if not any(c in plain for c in (0xa7,0xa4,0xa3)):
            continue
        rows.append(text)
        counts.append((plain.count(b'\xa4'),plain.count(b'\xa3')//2))
    if rows:
        result = subprocess.check_output([binary,'event-rich',font_path],input=b'\n'.join(rows)+b'\n')
        if [tuple(map(int,line.split())) for line in result.splitlines()] != counts:
            raise ValueError('event icon mismatch')
        print('Rich event fields:',len(rows),'gold icons:',sum(x for x,_ in counts))
