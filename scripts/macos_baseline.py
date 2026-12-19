"""Read-only comparison with one known installation, not a patch support claim."""
import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

EXPECTED = {
    "sha256": "d7674207d5698dae32c7e1d545192124f1aff33ca3d79d9384e940331039386f",
    "arch": "x86_64",
    "appid": "203770",
    "buildid": "7399341",
    "version": "3.3.5.1 (SOHY)",
}
DEFAULT_LOG = Path.home() / "Documents/Paradox Interactive/Crusader Kings II/logs/setup.log"


def unique(pattern, text):
    values = re.findall(pattern, text, re.MULTILINE)
    return values[0] if len(values) == 1 else None


def fields(manifest, log, digest, arch):
    result = {"sha256": digest, "arch": arch}
    for key in ("appid", "buildid"):
        result[key] = unique(r'^[ \t]*"' + key + r'"[ \t]+"(\d+)"[ \t]*$', manifest)
    result["version"] = unique(r'^Version: ([0-9.]+ \([A-Z]{4}\))$', log)
    return result


def mismatches(actual):
    return [key for key, value in EXPECTED.items() if actual.get(key) != value]


def inspect(game, log):
    manifest = next((p / "appmanifest_203770.acf" for p in game.parents
                     if p.name == "steamapps"), None)
    if manifest is None:
        raise ValueError("missing Steam library ancestor")
    digest = hashlib.sha256()
    with game.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    arch = subprocess.check_output(["/usr/bin/lipo", "-archs", str(game)], text=True)
    with log.open(encoding="utf8", errors="replace") as source:
        header = source.read(4096)
    return fields(manifest.read_text(encoding="utf8"), header, digest.hexdigest(), arch.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    args = parser.parse_args()
    try:
        actual = inspect(args.game.resolve(), args.log)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("BLOCKED: missing or unreadable evidence:", type(exc).__name__)
        return 2
    bad = mismatches(actual)
    if bad:
        print("BLOCKED: missing or mismatched:", ", ".join(bad))
        return 1
    print("BASELINE MATCH:", actual["version"], actual["arch"], "Steam", actual["buildid"])
    print("Existing log only; not proof of a new launch or patch compatibility.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
