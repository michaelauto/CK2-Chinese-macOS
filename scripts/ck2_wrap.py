"""Chinese line breaks in the temporary Mac localisation, after transport encoding."""
import re

# CK2 wraps at ASCII spaces but not all UI paths honour space kerning.
# Encode just the preceding glyph with a shorter advance and one extra
# base-19 digit. Its width plus the break space is exactly one CJK cell.
BREAK = re.compile(rb'\x7f([\x8d-\x99])([\x8d-\x9f]{2}) ')
NEWLINE = rb'\n'
OPEN = '（《「『【“‘'
CLOSE = '，。、；：？！）》」』】”’…'
PUNCT = '。！？；，、：'
SPLASH = (b'HINT_SPLASH_TEXT', b'HINT_SPLASH_VICTORY', b'HINT_SPLASH_START',
          b'HINT_SPLASH_TIME', b'HINT_SPLASH_MAP')
FIELD = re.compile(rb'(?m)^([^#;\r\n][^;\r\n]*);([^;\r\n]*);')
PROTECTED = re.compile(rb'\[[^\]\r\n]*\]|\$[^$\r\n]*\$|\xa3[^\xa3\r\n]*\xa3|\xa7.')
TOKEN = re.compile(rb'[\x81-\x8c\xa1][\x8d-\x9f]{2}')
UNIT = re.compile(TOKEN.pattern + rb'|.')
RUN = re.compile(rb'(?:' + TOKEN.pattern + rb'){8,}')
SHORT = re.compile(rb'(?:' + TOKEN.pattern + rb'){1,15}')


def break_after(unit):
    head = 12 if unit[0]==161 else unit[0]-129
    return bytes((127,141+head))+unit[1:]+b' '


def restore_breaks(data):
    def original(m):
        head = m[1][0]-141
        return bytes((161 if head==12 else 129+head,))+m[2]
    return BREAK.sub(original,data)


def splash_widths(gui):
    """Match the five text boxes of the first welcome screen, not page two."""
    pages = re.split(rb'\bname\s*=\s*"hints_splash_screen(?:_2)?"',gui)
    if len(pages)!=3:
        raise ValueError('unexpected welcome screen count')
    page = pages[1]
    widths = {}
    for i,key in enumerate(SPLASH):
        pattern = (rb'name\s*=\s*"Text_%d"\s+position\s*=\s*\{[^}]*\}' % i +
                   rb'\s*textureFile\s*=\s*""\s*font\s*=\s*"vic_18_black"'
                   rb'\s*borderSize\s*=\s*\{[^}]*\}\s*text\s*=\s*""\s*maxWidth\s*=\s*(\d+)')
        hits = re.findall(pattern,page)
        if len(hits)!=1:
            raise ValueError('unexpected welcome screen layout: '+key.decode())
        widths[key] = int(hits[0])
    return widths


def can_break(left, right):
    return (left not in OPEN and right not in CLOSE and
            not (left in '—…' and right==left) and
            not (left.isascii() and right.isascii() and left.isalnum() and right.isalnum()))


def fit_splash(text, limit, font):
    """Only plain fixed welcome prose. Never estimate substituted variable widths."""
    if not text or any(c in text for c in '[]$§£¤\\'):
        raise ValueError('unexpected welcome markup')
    widths = [0]
    for c in text:
        widths.append(widths[-1]+font[ord(c) if c.isascii() else ord('中')][6])
    # Leave space for glyph bearings and the neighbouring icon.
    budget = limit-12
    if widths[-1] <= budget:
        return [text]
    options = []
    for i in range(1,len(text)):
        a,b = widths[i],widths[-1]-widths[i]
        if max(a,b)>budget or not can_break(text[i-1],text[i]):
            continue
        options.append((text[i-1] not in PUNCT,abs(a-b),i))
    if not options:
        raise ValueError('welcome paragraph exceeds its two-line area')
    i = min(options)[2]
    return [text[:i],text[i:]]


class Wrapping:
    def __init__(self, mapping, widths, font):
        self.decode = {v:chr(k) for k,v in mapping.items()}
        self.widths = widths
        self.font = font
        self.lines = {}
        self.soft = 0

    def welcome(self,key,raw):
        if key in self.lines:
            raise ValueError('duplicate welcome paragraph')
        result, sizes = [], []
        for paragraph in raw.split(NEWLINE):
            units = UNIT.findall(paragraph)
            text = ''.join(self.decode[u] if len(u)==3 else u.decode('ascii') for u in units)
            lines = fit_splash(text,self.widths[key],self.font)
            chunks = []
            pos = 0
            for line in lines:
                sizes.append(sum(self.font[ord(c) if c.isascii() else ord('中')][6] for c in line))
                chunks.append(b''.join(units[pos:pos+len(line)]))
                pos += len(line)
            if b''.join(chunks)!=paragraph:
                raise ValueError('welcome text changed')
            result.extend(chunks)
        if len(result)>2:
            raise ValueError('welcome text overlaps the next control')
        self.lines[key]=sizes
        return NEWLINE.join(result)

    def soft_run(self,m):
        raw = m[0]
        chars = [self.decode[raw[i:i+3]] for i in range(0,len(raw),3)]
        parts = []
        start = 0
        for i in range(1,len(chars)):
            if (i-start>=4 or chars[i-1] in PUNCT) and can_break(chars[i-1],chars[i]):
                parts.append(raw[start*3:(i-1)*3]+break_after(raw[(i-1)*3:i*3]))
                start=i
        parts.append(raw[start*3:])
        self.soft += len(parts)-1
        return b''.join(parts)

    def field(self,m):
        key,raw=m.groups()
        if key in self.widths:
            value=self.welcome(key,raw)
        elif len(raw)>=36 and not SHORT.fullmatch(raw) and RUN.search(raw):
            # Script arguments, icon IDs, colour commands and existing hard
            # breaks are not part of a run. Do not rewrite localisation keys.
            parts=[]
            pos=0
            for directive in PROTECTED.finditer(raw):
                parts.extend((RUN.sub(self.soft_run,raw[pos:directive.start()]),directive[0]))
                pos=directive.end()
            parts.append(RUN.sub(self.soft_run,raw[pos:]))
            value=b''.join(parts)
            if restore_breaks(value)!=raw:
                raise ValueError('invalid wrap boundary')
        else:
            return m[0]
        return key+b';'+value+b';'

    def apply(self,data):
        if b'\x7f' in data:
            raise ValueError('reserved line break byte in localisation')
        return FIELD.sub(self.field,data)
