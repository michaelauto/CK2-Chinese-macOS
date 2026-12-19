import unittest

from macos_baseline import EXPECTED, fields, mismatches


class BaselineTests(unittest.TestCase):
    manifest = '"appid"\t"203770"\n  "buildid" "7399341"\n'
    header = 'Initialization data\nVersion: 3.3.5.1 (SOHY)\n'

    def parse(self, manifest, header):
        return fields(manifest, header, EXPECTED["sha256"], "x86_64")

    def test_known(self):
        self.assertEqual(self.parse(self.manifest, self.header), EXPECTED)

    def test_every_field_required(self):
        for key in EXPECTED:
            with self.subTest(key=key):
                changed = dict(EXPECTED)
                changed[key] += "0"
                self.assertEqual(mismatches(changed), [key])
                del changed[key]
                self.assertEqual(mismatches(changed), [key])

    def test_duplicate_build(self):
        actual = self.parse(self.manifest + '"buildid" "1"', self.header)
        self.assertEqual(mismatches(actual), ["buildid"])

    def test_missing_or_wrong_version(self):
        for header in ("", self.header * 2, self.header.replace("SOHY", "AAAA"),
                       self.header.replace("3.3.5.1", "3.3.4")):
            self.assertEqual(mismatches(self.parse(self.manifest, header)), ["version"])


if __name__ == "__main__":
    unittest.main()
