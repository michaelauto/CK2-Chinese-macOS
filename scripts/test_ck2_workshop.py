import json
import unittest
import zipfile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ck2_workshop import ABI, META, fingerprint, read_package


class PackageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'test.zip'

    def load(self, abi=ABI, core='pair', extra=None, changed=False):
        files = {f'events/{i}.txt':sha256(b'abc').hexdigest() for i in range(170)}
        meta = dict(abi=abi,kind='supplement',core=core,digest=fingerprint(files))
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr(META,json.dumps(meta))
            if extra:
                z.writestr(extra,b'x')
            for name in files:
                z.writestr(name,b'xyz' if changed else b'abc')
        return read_package(self.path,'supplement',self.root/'out','pair')

    def test_valid_pair(self):
        self.assertTrue(self.load())

    def test_wrong_abi(self):
        with self.assertRaisesRegex(ValueError,'版本'):
            self.load(abi=ABI+1)

    def test_wrong_core(self):
        with self.assertRaisesRegex(ValueError,'配套'):
            self.load(core='other')

    def test_changed_content(self):
        with self.assertRaisesRegex(ValueError,'内容'):
            self.load(changed=True)

    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,'不支持'):
            self.load(extra='../outside')
        self.assertFalse((self.root/'outside').exists())

    def test_native_library(self):
        with self.assertRaisesRegex(ValueError,'不支持'):
            self.load(extra='chinese.dylib')


if __name__ == '__main__':
    unittest.main()
