"""Bounded native-font smoke test. Edit only a disposable CK2 clone."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import os
import re
import runpy
from functools import lru_cache
import struct
import subprocess
import sys
import time
import zipfile

GAME = Path.home() / 'Library/Application Support/Steam/steamapps/common/Crusader Kings II'
USER = Path.home() / 'Documents/Paradox Interactive/Crusader Kings II'
BIN = Path('ck2.app/Contents/MacOS/ck2')
BASELINE = 'd7674207d5698dae32c7e1d545192124f1aff33ca3d79d9384e940331039386f'
FONTS = Path('interface/fonts.gfx')
GUI = Path('interface/frontend.gui')
NAME = b'ck2_preview_24'
SETTINGS = Path('interface/Frontend_settings.gui')
GROUPS = [
    'SM_SETTINGS SM_GAME SM_VIDEO SM_AUDIO SM_CONTROLS SM_BACK SM_APPLY SM_DIFFICULTY SM_AUTOSAVE_INTERVAL SM_LANGUAGE'.split(),
    'SM_MASTER_VOLUME SM_EFFECT_VOLUME SM_MUSIC_VOLUME AMBIENT SM_SCROLL_SPEED SM_ZOOM_SPEED SM_CAMERA_SPEED SM_CAMERA_TILT'.split(),
    'SM_RESOLUTION SM_WINDOWMODE SM_REFRESH_RATE SM_GAMMA wastelands_transparent_option wastelands_adjacent_option vsync province_embellishment'.split(),
]
CONTENT = Path('localisation/RedKing.csv')
CONTROLS = {
    'FE_SINGLE_PLAYER': 'single_player_menu_button',
    'FE_MULTI_PLAYER': 'multi_player_button',
    'FE_CONTENT_SETTINGS': 'ingamestore_button',
    'FE_OPTIONS': 'settings_button',
    'FE_CREDITS': 'credits_button',
    'FE_EXIT': 'exit_button',
    'FE_NEW_GAME': 'single_player_button',
    'FE_LOAD_GAME': 'load_game_button',
}
ALPHABET = b'QZXVABCDEFGHIJKLMNOPRSTUWYabcdefghijklmnopqrstuvwxyz'
@lru_cache(maxsize=1)
def _decoder():
    return runpy.run_path(str(Path(__file__).with_name('macos-mod-audit.py')))['decode_word']


def decode_word(*args):
    return _decoder()(*args)


def mod_labels():
    keys = {k: ('FE_CONTENT' if k == 'FE_CONTENT_SETTINGS' else k) for k in CONTROLS}
    keys.update((k, k) for group in GROUPS for k in group)
    pattern = re.compile(rb'(?m)^(' + b'|'.join(k.encode() for k in keys.values()) + rb');')
    found = {}
    with zipfile.ZipFile(USER / 'mod/ck2_chinese.zip') as z:
        for item in z.infolist():
            name = item.filename.lower()
            if not (name.startswith('localisation/') and name.endswith('.csv')):
                continue
            if item.file_size > 64*1024*1024:
                raise ValueError('oversized localisation')
            data = z.read(item)
            for match in pattern.finditer(data):
                key = match[1].decode()
                i = match.end()
                chars = []
                # Consume complete CK2 units before interpreting a field delimiter.
                while i < len(data) and data[i] != 59:
                    if i+3 > len(data) or len(chars) >= 7:
                        raise ValueError('unsupported button field: ' + key)
                    code = decode_word(*data[i:i+3])
                    if not 0x4e00 <= code <= 0x9fff:
                        raise ValueError('unsupported character: ' + key)
                    chars.append(chr(code))
                    i += 3
                if i == len(data) or not chars or key in found:
                    raise ValueError('invalid or duplicate button: ' + key)
                found[key] = ''.join(chars)
    labels = {key: found[source] for key, source in keys.items()}
    return labels


def allocate(labels, keys):
    chars = list(dict.fromkeys(''.join(labels[k] for k in keys)))
    if len(chars) > len(ALPHABET) or len(set(ALPHABET)) != len(ALPHABET):
        raise ValueError('invalid native font slot allocation')
    return dict(zip(chars, ALPHABET))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assets(slots, size=24):
    width, base = {24: (2048, 19), 18: (1024, 14)}[size]
    with zipfile.ZipFile(USER / 'mod/ck2_chinese.zip') as z:
        def read(ext):
            item = z.getinfo(f'gfx/fonts/zh-hans-{size}.' + ext)
            if not 0 < item.file_size <= 8 * 1024 * 1024:
                raise ValueError('invalid asset size')
            return z.read(item)
        texture = read('dds')
        lines = read('fnt').splitlines()
    if (len(texture) < 128 + width*2048 or texture[:4] != b'DDS ' or
            texture[84:88] != b'DXT3' or struct.unpack_from('<II', texture, 12) != (2048, width)):
        raise ValueError('unexpected atlas format')
    rows = [b'info face="Preview" size=%d bold=0 italic=0 charset="ANSI" stretchH=100 smooth=1 aa=1 padding=0,0,0,0 spacing=1,1' % size,
            b'common lineHeight=%d base=%d scaleW=%d scaleH=2048 pages=1' % (size,base,width)]
    # Never pass original high IDs or arbitrary fields through to CK2.
    for ch, slot in slots.items():
        matches = [line for line in lines if re.match(rb'^char +id= *%d\s' % ord(ch), line)]
        if len(matches) != 1:
            raise ValueError('missing or duplicate glyph')
        fields = dict(re.findall(rb'(\w+)=\s*(-?\d+)', matches[0]))
        x, y, w, h, dx, dy, adv, page = (int(fields[k]) for k in
            b'x y width height xoffset yoffset xadvance page'.split())
        if not (0 <= x <= width-w and 0 <= y <= 2048-h and 0 < w <= 64 and
                0 < h <= 64 and abs(dx) <= 64 and abs(dy) <= 64 and 0 < adv <= 64 and page == 0):
            raise ValueError('invalid glyph bounds')
        rows.append(b'char id=%d x=%d y=%d width=%d height=%d xoffset=%d yoffset=%d xadvance=%d page=0'
                    % (slot, x, y, w, h, dx, dy, adv))
    return b'\r\n'.join(rows) + b'\r\n', texture


def space_video_options(settings, widths):
    """Reserve the real gap to the next checkbox, not the overlapping maxWidth."""
    def move(pattern, expected, new):
        nonlocal settings
        settings, count = re.subn(pattern, lambda m: m[1] + str(new).encode() + m[2], settings)
        if count != 1:
            raise ValueError('unexpected video control position: ' + expected)

    # The adjacent full-width rows run from x=23 to x=228.
    checkbox = 23 + widths['vsync'] + 12
    label = checkbox + 25
    if label + widths['province_embellishment'] > 228:
        raise ValueError('video options exceed panel width')
    move(rb'(name\s*=\s*"province_embellishment_checkbox"\s*position\s*=\s*\{\s*x\s*=\s*)67(\s+y\s*=\s*200\s*\})',
         'checkbox', checkbox)
    move(rb'(position\s*=\s*\{\s*x\s*=\s*)92(\s+y\s*=\s*205\s*\}\s*name\s*=\s*"province_embellishment_label")',
         'label', label)
    for name, limit in [(b'vsync', checkbox-23-4), (b'province_embellishment', 228-label)]:
        move(rb'(name\s*=\s*"' + name + rb'_label"[^"]*"[^"]*"[^"]*?maxWidth\s*=\s*)160(\s+maxHeight)',
             name.decode(), limit)
    return settings


def prepare(root, full=False):
    labels = mod_labels()
    slots = allocate(labels, CONTROLS)
    font, texture = assets(slots)
    # The engine can overwrite the GUI caption with FE_CONTENT at runtime.
    content = bytes(slots[c] for c in labels['FE_CONTENT_SETTINGS'])
    csv = (root / CONTENT).read_bytes()
    if full:
        # Only rewrite the translated field used for the runtime caption.
        # Keep the original CSV data in the separate full font-bank input.
        pattern = rb'(?m)^FE_CONTENT;((?:[\x10-\x13][\s\S]{2})+);'
        match = re.search(pattern, csv)
        if not match:
            raise ValueError('missing translated FE_CONTENT')
        raw = match[1]
        if ''.join(chr(decode_word(*raw[i:i+3])) for i in range(0,len(raw),3)) != labels['FE_CONTENT_SETTINGS']:
            raise ValueError('unexpected content translation')
    else:
        pattern = rb'(?m)^FE_CONTENT;Content Settings;'
    csv, hits = re.subn(pattern, b'FE_CONTENT;'+content+b';', csv)
    if hits != 1:
        raise ValueError('unexpected FE_CONTENT field')
    config = (root / FONTS).read_bytes()
    gui = (root / GUI).read_bytes()
    if NAME in config or config.count(b'bitmapfonts = {') != 1:
        raise ValueError('unexpected font registry')
    block = (b'\r\n\tbitmapfont = {\r\n\t\tname = "%s"\r\n\t\tfontname = "%s"'
             b'\r\n\t\tfontname_gui_scaled = "%s"\r\n\t\tcolor = 0xffffffff\r\n\t}\r\n')
    config = config.replace(b'bitmapfonts = {', b'bitmapfonts = {' + block % (NAME, NAME, NAME))
    for key, name in CONTROLS.items():
        label = labels[key]
        # Match the named control, not other tabs using the same localisation key.
        pattern = (rb'(name\s*=\s*"' + name.encode() +
                   rb'"[^"]*"GFX_(?:big|standard)_button_\d+"\s*buttonText\s*=\s*)"' +
                   key.encode() + rb'"(\s*buttonFont\s*=\s*)"vic_(?:18|22)"')
        encoded = bytes(slots[c] for c in label)
        gui, count = re.subn(pattern, lambda m: m[1]+b'"'+encoded+b'"'+m[2]+b'"'+NAME+b'"', gui)
        if count != 2:
            raise ValueError('unexpected menu variants: ' + key)
    if gui.count(NAME) != 2 * len(CONTROLS):
        raise ValueError('unexpected replacement count')
    settings = (root / SETTINGS).read_bytes()
    if NAME in settings:
        raise ValueError('unexpected settings font')
    folder = root / 'gfx/fonts'
    folder.mkdir(parents=True, exist_ok=True)
    def write_font(name, data):
        for ext, raw in zip(('fnt', 'dds'), data):
            with (folder / (name.decode()+'.'+ext)).open('xb') as f:
                f.write(raw)

    write_font(NAME, (font, texture))
    widths = {}
    for index, group in enumerate(GROUPS):
        name = b'ck2_settings_18_%d' % index
        mapping = allocate(labels, group)
        data = assets(mapping, 18)
        write_font(name, data)
        advances = dict(re.findall(rb'char id=(\d+) .*?xadvance=(\d+)', data[0]))
        config = config.replace(b'bitmapfonts = {', b'bitmapfonts = {' + block % (name,name,name))
        for key in group:
            encoded = bytes(mapping[c] for c in labels[key])
            width = sum(int(advances[str(code).encode()]) for code in encoded)
            widths[key] = width
            if key in ('SM_BACK', 'SM_APPLY'):
                pattern = rb'buttonText\s*=\s*"' + key.encode() + rb'"(\s*buttonFont\s*=\s*)"vic_18"'
                replacement = lambda m: b'buttonText = "'+encoded+b'"'+m[1]+b'"'+name+b'"'
                limit = 112
            else:
                pattern = (rb'\bfont\s*=\s*"vic_(?:18|22)"([^"]*?maxWidth\s*=\s*(\d+)[^"]*?\btext\s*=\s*)"'
                           + key.encode() + rb'"')
                match = re.search(pattern, settings)
                if not match:
                    raise ValueError('settings control not found: ' + key)
                limit = int(match[2])
                replacement = lambda m: b'font = "'+name+b'"'+m[1]+b'"'+encoded+b'"'
            settings, hits = re.subn(pattern, replacement, settings)
            if hits != 1 or width > limit:
                raise ValueError('settings match or width failed: ' + key)
    settings = space_video_options(settings, widths)
    (root / SETTINGS).write_bytes(settings)
    (root / CONTENT).write_bytes(csv)
    (root / FONTS).write_bytes(config)
    (root / GUI).write_bytes(gui)
    print('Prepared 2 variants; labels:', len(labels), 'unique characters:', len(set(''.join(labels.values()))), flush=True)


def verify_full_ui(folder, archive, changes):
    from ck2_tooltips import FIELD
    from ck2_settings import VALUES, decode_label, index_font
    # Resolve the actual menu byte strings back to their MOD glyph rectangles.
    gui = (folder / GUI).read_bytes()
    labels = mod_labels()
    options = {}
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not name.startswith('localisation/') or not name.endswith('.csv'):
                continue
            expected = z.read(name)
            data = (folder / name).read_bytes()
            if name == str(CONTENT):
                current = re.findall(rb'(?m)^FE_CONTENT;([A-Za-z]+);',data)
                if len(current)!=1:
                    raise ValueError('invalid FE_CONTENT caption')
                expected = re.sub(rb'(?m)^FE_CONTENT;'+FIELD+rb';',b'FE_CONTENT;'+current[0]+b';',expected)
            for key, encoded in changes.get(Path(name).name, {}).items():
                pattern = rb'(?m)^'+re.escape(key)+rb';('+FIELD+rb');'
                if key.decode() in VALUES:
                    match = re.search(pattern,expected)
                    if not match or key in options:
                        raise ValueError('unexpected settings option')
                    options[key] = (decode_label(match[1],decode_word),encoded)
                expected,hits = re.subn(pattern,lambda _:key+b';'+encoded+b';',expected)
                if hits != 1:
                    raise ValueError('UI CSV key mismatch')
            if expected != data:
                raise ValueError('unexpected change to MOD localisation')
        source = z.read('gfx/fonts/zh-hans-24.fnt')
        if len(options) != len(VALUES):
            raise ValueError('incomplete settings options')
        for size in (14,16,18,24):
            original = index_font(z.read(f'gfx/fonts/zh-hans-{size}.fnt'))
            for face in [f'zh-hans-{size}'] + ([f'ck2_tip_{size}'] if size in (14,16) else []):
                staged = index_font((folder/f'gfx/fonts/{face}.fnt').read_bytes())
                for key, (text, encoded) in options.items():
                    if [staged[i] for i in encoded] != [original[ord(c)] for c in text]:
                        raise ValueError(f'settings glyph mismatch: {face} {key!r}')
        print('Verified 21 settings values across 4 ordinary and 2 tooltip fonts',flush=True)
    def coordinates(data):
        return {int(i):(int(x),int(y)) for i,x,y in
                re.findall(rb'char id= *(\d+) +x= *(\d+) +y= *(\d+)',data)}
    slots = coordinates((folder / 'gfx/fonts/ck2_preview_24.fnt').read_bytes())
    glyphs = coordinates(source)
    for key,control in CONTROLS.items():
        matches = re.findall(rb'name\s*=\s*"'+control.encode()+
                             rb'"[^"]*"GFX_[^"]+"\s*buttonText\s*=\s*"([A-Za-z]+)"\s*buttonFont\s*=\s*"ck2_preview_24"',gui)
        if len(matches)!=2 or any([slots[i] for i in text] != [glyphs[ord(c)] for c in labels[key]]
                                  for text in matches):
            raise ValueError('menu glyph mismatch: '+key)
        if key=='FE_CONTENT_SETTINGS' and matches[0]!=current[0]:
            raise ValueError('runtime and static caption disagree')
    print(f'Verified 16 menu mappings and 91 CSVs ({1+sum(map(len,changes.values()))} remapped fields)',flush=True)


def stage_mod(profile, stack, event=False):
    # Only the mod carries modified assets. Keep the cloned game's base files untouched.
    mods = profile / 'mod'
    mods.mkdir(exist_ok=True)
    folder = Path(stack.enter_context(TemporaryDirectory(prefix='ck2_zh_preview_', dir=mods)))
    for p in (GUI, FONTS, CONTENT, SETTINGS):
        (folder / p).parent.mkdir(parents=True, exist_ok=True)
        (folder / p).write_bytes((GAME / p).read_bytes())
    prepare(folder)
    from ck2_static_ui import audit_binary, compile_ui
    compile_ui(GAME, folder, USER / "mod/ck2_chinese.zip", decode_word, audit_binary(stack), event=event)
    descriptor = folder.with_suffix('.mod')
    with descriptor.open('x') as output:
        stack.callback(descriptor.unlink, missing_ok=True)
        output.write(f'name="CK2 Chinese UI Preview"\npath="mod/{folder.name}"\n')
    return descriptor.relative_to(profile)


def check_mod_selection(profile):
    # CK2 remembers a preview after its temporary directory has been removed.
    data = (profile / 'settings.txt').read_bytes()
    if b'last_mods' not in data:
        return
    match = re.search(rb'(?m)^\s*last_mods\s*=\s*\{([^{}]*)\}\s*$', data)
    if match and data.count(b'last_mods') == 1:
        token = rb'"(mod/ck2_zh_preview_[a-z0-9_]{8}\.mod)"'
        if not re.sub(token, b'', match[1]).strip():
            paths = [profile / name.decode() for name in re.findall(token, match[1])]
            if all(not p.exists() and not p.with_suffix('').exists() for p in paths):
                return
    raise RuntimeError('请先在原版启动器中取消勾选全部 MOD，再退出游戏')


def clear_stale_previews(profile):
    # The launcher shows every entry in last_mods; drop previews from earlier
    # runs whose temporary directories no longer exist.
    path = profile / 'settings.txt'
    data = path.read_bytes()
    token = re.compile(rb'"mod/ck2_zh_preview_[a-z0-9_]{8}\.mod"\s*')
    cleaned = token.sub(b'', data)
    if cleaned != data:
        path.write_bytes(cleaned)


def main(run, mod=False, event=False, full=False, chinese=False, no_sup=False, launcher=False, extra_mods=(), workshop=None):
    full = full or chinese
    mod = mod or full
    archive = USER / 'mod/ck2_chinese.zip'
    if workshop:
        archive = workshop / "ck2zh_mac_core.zip"
    if chinese:
        if not archive.is_file():
            sys.exit(f'未找到中文主包：{archive}。请确认 Steam 已下载汉化 MOD，不要解压。')
        if not (GAME / BIN).is_file():
            sys.exit(f'默认 Steam 库中未找到 CK2：{GAME}')
        if run and not (USER / 'settings.txt').is_file():
            sys.exit('请先用 Steam 启动一次原版 CK2，选择英语并退出。')
    original = digest(archive) if full else None
    supplement = archive.with_name('ck2zh_mac_supplement.zip' if workshop else 'ck2_chinese_sup.zip')
    sup_before = digest(supplement) if chinese and not no_sup and supplement.is_file() else None
    env = None
    originals = [BIN, GUI, FONTS, CONTENT, SETTINGS]
    if full:
        originals.append(Path('interface/tooltip.gui'))
    if chinese:
        originals.append(Path('interface/hints.gui'))
    before = {p: digest(GAME / p) for p in originals}
    if before[BIN] != BASELINE:
        raise ValueError('unknown CK2 binary')
    with TemporaryDirectory(prefix='ck2-native-') as temp, ExitStack() as stack:
        root = Path(temp) / 'game'
        if run:
            if subprocess.run(['pgrep','-x','ck2'], stdout=subprocess.DEVNULL).returncode != 1:
                raise RuntimeError('CK2 running or process list unavailable')
            if not launcher:
                check_mod_selection(USER)
            else:
                clear_stale_previews(USER)
            subprocess.run(['cp','-cR',str(GAME),str(root)], check=True)
            if any((root / p).resolve() != root.resolve() / p for p in [*originals,'gfx/fonts']):
                raise ValueError('unexpected symlink')
            if any((root / p).samefile(GAME / p) or digest(root / p) != value
                   for p, value in before.items()):
                raise ValueError('clone verification failed')
        args = [str(root / BIN)]
        if mod:
            profile = USER if run else Path(temp)
            if workshop:
                from ck2_workshop import stage
                native = Path(__file__).resolve().parents[1]/'native'
                if not native.is_dir():
                    from ck2_chinese import build_native
                    native = Path(temp)/'native'
                    native.mkdir()
                    build_native(native)
                descriptor,env = stage(profile,archive,supplement if sup_before else None,stack,native,launcher or bool(extra_mods))
            elif full:
                from ck2_full_mod import stage_full
                bank = Path(temp)/'bank'
                descriptor = stage_full(archive, profile, bank, stack)
                folder = (profile / descriptor).with_suffix('')
            if chinese and not workshop:
                from ck2_chinese import prepare_chinese
                from ck2_names import load_names
                scripts = load_names(supplement,GAME) if sup_before else {}
                if not scripts:
                    print('Chinese supplement disabled or absent; base package only',flush=True)
                env = prepare_chinese(folder,bank,decode_word,(GAME/'interface/hints.gui').read_bytes(),scripts)
            elif full and not workshop:
                for path in (GUI, SETTINGS):
                    with (folder / path).open('xb') as out:
                        out.write((GAME / path).read_bytes())
                prepare(folder, full=True)
                from ck2_static_ui import audit_binary, compile_ui
                binary = audit_binary(stack)
                compile_ui(GAME, folder, archive, decode_word, binary)
                from ck2_settings import apply_settings
                changes = apply_settings(folder, archive, decode_word)
                from ck2_tooltips import stage_tooltips
                stage_tooltips(GAME, folder, bank, decode_word, changes, binary)
                verify_full_ui(folder, archive, changes)
                library = Path(temp)/'probe.dylib'
                probe = Path(__file__).resolve().parents[1]/'macos/probe/probe.cpp'
                subprocess.run(['clang++','-std=c++17','-O2','-arch','x86_64','-dynamiclib',
                                '-fvisibility=hidden',str(probe),'-o',str(library)],check=True)
                env = dict(os.environ,CK2_PROBE_BANK='1',CK2_PROBE_PREVIEW=str(bank),
                           DYLD_INSERT_LIBRARIES=str(library))
                host = Path(temp)/'host'
                subprocess.run(['clang++','-arch','x86_64','-x','c++','-','-o',str(host)],
                               input=b'int main() {}',check=True)
                check = subprocess.run([str(host)],env=env,stderr=subprocess.PIPE,check=True)
                if b'CK2_BANK ready faces=6 csv=91 ' not in check.stderr or b'CK2_BANK released' not in check.stderr:
                    raise RuntimeError('bank preflight failed')
                layout = re.search(rb'CK2_BANK DLC layout=148 lines=\d+ quads=\d+',check.stderr)
                if not layout:
                    raise RuntimeError('DLC layout preflight missing')
                print(layout[0].decode(),flush=True)
                print('Full bank preflight passed',flush=True)
            elif not workshop:
                descriptor = stage_mod(profile, stack, event=event)
            if chinese and not launcher:
                args.append('-skiplauncher')
            for path in extra_mods:
                args.append('-mod=' + str(path))
            args.append('-mod=' + str(descriptor))
            print('Temporary MOD:', descriptor, flush=True)
        elif not run:
            (root / 'interface').mkdir(parents=True)
            (root / 'localisation').mkdir()
            for p in (GUI, FONTS, CONTENT, SETTINGS):
                (root / p).write_bytes((GAME / p).read_bytes())
        if not mod:
            prepare(root)
        status = 0
        if run:
            rendered = restored = False
            with subprocess.Popen(args, cwd=root, stdout=subprocess.DEVNULL,
                                  env=env, stderr=subprocess.PIPE if full else subprocess.DEVNULL) as proc:
                print('Native CK2 PID', proc.pid, flush=True)
                if full:
                    debug = 'CK2_ZH_DEBUG' in os.environ
                    for line in proc.stderr:
                        if chinese and line.startswith(b'CK2_ZH end '):
                            rendered = bool(re.search(rb'\bglyphs=[1-9]\d*\b',line))
                            restored = b'restored=1' in line
                        if debug or line.startswith((b'CK2_ZH ',b'CK2_BANK ',b'CK2_PROBE_',b'CK2_PREVIEW ')):
                            print(line.decode(errors='replace').strip(),flush=True)
                status = proc.wait()
                print('CK2 exit:', status)
            if launcher:
                marker = str(root).encode()
                while marker in subprocess.run(['ps','-ax','-o','command='],
                                               capture_output=True, check=True).stdout:
                    time.sleep(2)
            if mod:
                log = profile / 'logs/system.log'
                selected = log.exists() and str(descriptor).encode() in log.read_bytes()
                print('MOD argument in system.log:', selected)
                if launcher:
                    picked = str(descriptor).encode() in (profile / 'settings.txt').read_bytes()
                    print('Preview MOD selected in launcher:', picked)
                    if not picked:
                        print('启动器未勾选中文预览 MOD，本次未加载中文', flush=True)
                    selected = picked
                if chinese:
                    errors = profile / 'logs/error.log'
                    bad_tags = errors.read_bytes().count(b'TEXT ERROR: The tag for $') if errors.exists() else 0
                    print(f'Chinese runtime: rendered={rendered} restored={restored} tag_errors={bad_tags}')
                    if not (selected and rendered and restored) or bad_tags:
                        status = status or 1
                if any(digest(root / p) != v for p,v in before.items()):
                    raise RuntimeError('clone verification failed')
    if full and digest(archive) != original:
        raise RuntimeError('source archive changed')
    if sup_before and digest(supplement)!=sup_before:
        raise RuntimeError('supplement archive changed')
    if any(digest(GAME / p) != value for p, value in before.items()):
        raise RuntimeError('source changed')
    print('Temporary copy removed; original binary, GUI, localisation and font registry unchanged')
    return status


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--mod',action='store_true')
    parser.add_argument('--event',action='store_true',help='include manual event in test MOD')
    parser.add_argument('--full',action='store_true',help='full archive compatibility test')
    parser.add_argument('--chinese',action='store_true',help='adapt the full Chinese MOD using native glyph transport')
    parser.add_argument('--no-sup',action='store_true',help='omit ck2_chinese_sup.zip when using --chinese')
    parser.add_argument('--game',action='store_true')
    parser.add_argument('--launcher',action='store_true',help='open the CK2 launcher so other MODs can be selected')
    parser.add_argument('--with-mod',action='append',default=[],metavar='PATH',help='also load this MOD path with --chinese --game (repeatable)')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--workshop',action='store_true',help='use preconverted local Workshop ZIPs')
    source.add_argument('--review',action='store_true',help='use private review ZIPs in the source tree')
    opts = parser.parse_args()
    workshop = None
    if opts.workshop or opts.review:
        opts.chinese = True
        workshop = USER/'mod' if opts.workshop else Path(__file__).resolve().parents[1]/'.workshop-review'

    if opts.full and (opts.mod or opts.event):
        parser.error('--full is separate from UI and event previews')
    if opts.chinese and (opts.full or opts.mod or opts.event):
        parser.error('--chinese cannot be combined with the static previews')
    if opts.no_sup and not opts.chinese:
        parser.error('--no-sup requires --chinese')
    if opts.launcher and not opts.game:
        parser.error('--launcher requires --game')
    if opts.with_mod and (not opts.chinese or not opts.game):
        parser.error('--with-mod requires --chinese --game')
    if opts.with_mod and opts.launcher:
        parser.error('--with-mod cannot be combined with --launcher')
    sys.exit(main(opts.game,opts.mod or opts.event,opts.event,opts.full,opts.chinese,opts.no_sup,opts.launcher,opts.with_mod,workshop))
