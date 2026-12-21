"""Build private review data only; no Steam upload or installation."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import json
import zipfile
from hashlib import sha256
from ck2_workshop import ABI, META, fingerprint
import shutil
import subprocess
import sys

from ck2_chinese import USER_MODS, adapt
from ck2_full_mod import FACES, stage_full
from ck2_names import load_names

GAME = Path.home()/'Library/Application Support/Steam/steamapps/common/Crusader Kings II'


def package(draft):
    core = None
    for kind in ('core','supplement'):
        folder = draft/kind
        files = {}
        with zipfile.ZipFile(draft/f'ck2zh_mac_{kind}.zip','x',zipfile.ZIP_DEFLATED) as z:
            for path in sorted(folder.rglob('*')):
                if path.is_file():
                    name = path.relative_to(folder).as_posix()
                    data = path.read_bytes()
                    files[name] = sha256(data).hexdigest()
                    z.writestr(name,data)
            digest = fingerprint(files)
            z.writestr(META,json.dumps(dict(abi=ABI,kind=kind,digest=digest,core=core)))
            core = digest


def build(output):
    if output.exists():
        raise FileExistsError(output)
    decode = runpy.run_path(str(Path(__file__).with_name('macos-mod-audit.py')))['decode_word']
    with ExitStack() as stack:
        temp = Path(stack.enter_context(TemporaryDirectory(prefix='.workshop-build-',dir=output.parent)))
        bank = temp/'bank'
        root = (temp/stage_full(USER_MODS/'ck2_chinese.zip',temp,bank,stack)).with_suffix('')
        scripts = load_names(USER_MODS/'ck2_chinese_sup.zip',GAME)
        adapt(root,bank,decode,(GAME/'interface/hints.gui').read_bytes(),scripts,
              external_fonts=False)
        draft = temp/'private-review'
        core = draft/'core'
        assets = core/'ck2zh'
        assets.mkdir(parents=True)
        for name in ['zh.ids']+[f'zh-hans-{face}.{ext}' for face in FACES for ext in ('fnt','dds')]:
            shutil.copyfile(bank/name,assets/name)
        for name in scripts:
            dest = draft/'supplement'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            (root/name).rename(dest)
        for name in ('localisation','interface','gfx','contributors.txt'):
            (root/name).rename(core/name)
        for arch in ('arm64','x86_64'):
            subprocess.run([bank/('check-'+arch),assets,core/'gfx/fonts'],check=True)
        package(draft)
        draft.rename(output)


if __name__ == '__main__':
    if len(sys.argv)!=2:
        sys.exit('Usage: workshop_draft.py NEW_PRIVATE_DIRECTORY')
    build(Path(sys.argv[1]).absolute())
