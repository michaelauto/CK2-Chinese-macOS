"""Read preconverted Workshop data. Never load native code from a MOD."""
from pathlib import Path
from hashlib import sha256
from ck2_registry import pack_map_font, prepare_map_font, adapt_viet_rules, merge_external_fonts
from tempfile import TemporaryDirectory
import json
import os
import re
import subprocess
import zipfile

ABI = 1
LIMIT = 256*1024*1024
META = 'ck2zh-package.json'
FONT = r'zh-hans-(?:14|16|18|24|decorative|map)\.(?:dds|fnt)'
ALLOWED = {
    'core': re.compile(r'localisation/[A-Za-z0-9_. -]+\.csv|interface/(?:chat)?fonts\.gfx|'
                       r'gfx/interface/(?:frontend_title|pdx_dev_logo)\.dds|contributors\.txt|'
                       r'ck2zh/zh\.ids|(?:ck2zh|gfx/fonts)/'+FONT),
    'supplement': re.compile(r'(?:history/(?:characters|provinces|wars)|common/(?:dynasties|cultures|'
                             r'landed_titles|religions|offmap_powers)|events|decisions)/[a-zA-Z0-9_. -]+\.txt')
}


def fingerprint(files):
    return sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()


def read_package(path, kind, dest, core=None):
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        if (len(entries)>600 or sum(i.file_size for i in entries)>LIMIT or
                len({i.filename.lower() for i in entries})!=len(entries) or
                META not in z.namelist() or z.getinfo(META).file_size>65536):
            raise ValueError('工坊包结构异常或缺少版本信息')
        meta = json.loads(z.read(META))
        if meta.get('abi')!=ABI or meta.get('kind')!=kind:
            raise ValueError('工坊包类型或补丁版本不匹配')
        files = {}
        for item in entries:
            name = item.filename
            if name in (META,'descriptor.mod','thumb.jpg') or item.is_dir():
                continue
            if not ALLOWED[kind].fullmatch(name):
                raise ValueError('不支持的工坊文件：'+name)
            data = z.read(item)
            files[name] = sha256(data).hexdigest()
            target = dest/name
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as out:
                out.write(data)
        if len(files)!={'core':121,'supplement':170}[kind] or fingerprint(files)!=meta.get('digest'):
            raise ValueError('工坊包内容不完整或已改变')
        if kind=='supplement' and meta.get('core')!=core:
            raise ValueError('补充包与主包不是配套版本，请同步更新或使用 --no-sup')
        return meta['digest']


def stage(profile, archive, supplement, stack, native, merge=False):
    mods = profile/'mod'
    mods.mkdir(exist_ok=True)
    folder = Path(stack.enter_context(TemporaryDirectory(prefix='ck2_zh_preview_',dir=mods)))
    key = read_package(archive,'core',folder)
    if supplement:
        read_package(supplement,'supplement',folder,key)
    if merge:
        merge_external_fonts(folder)
        adapt_viet_rules(folder,folder/'ck2zh')
    bank = folder/'ck2zh'
    pack_map_font(bank,folder/'gfx/fonts',native/'check-arm64')
    prepare_map_font(folder)
    subprocess.run([native/'check-arm64',bank,folder/'gfx/fonts'],check=True)
    lib = native/'chinese.dylib'
    if not lib.is_file():
        raise FileNotFoundError(lib)
    descriptor = folder.with_suffix('.mod')
    with descriptor.open('x') as out:
        stack.callback(descriptor.unlink,missing_ok=True)
        out.write(f'name="CK2 Chinese macOS"\npath="mod/{folder.name}"\n')
    print('Workshop ABI',ABI,'core',key[:12],'supplement',bool(supplement),flush=True)
    return descriptor.relative_to(profile),dict(os.environ,CK2_ZH_BANK=str(bank),DYLD_INSERT_LIBRARIES=str(lib))
