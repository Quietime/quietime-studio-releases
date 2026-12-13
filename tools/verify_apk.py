"""Verify a staged Android release and the exact files reported by GitHub."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

SIGNER = "c29443d3c8eb9b43f51d0aae45fb992a5e2b341fa7f7c6d414f773871c1ce59b"
PACKAGE = "com.quietime.studio"


def version_code(tag):
    if not re.fullmatch(r"v[0-9]{1,6}\.[0-9]{1,2}\.[0-9]{1,2}", tag):
        raise ValueError("Expected vMAJOR.MINOR.PATCH")
    major, minor, patch = map(int, tag[1:].split("."))
    code = major * 10_000 + minor * 100 + patch
    if tag != f"v{major}.{minor}.{patch}" or not 1 <= code <= 2_100_000_000:
        raise ValueError("Noncanonical or invalid Android version")
    return code


def sha256(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def staged(tag, root):
    code = version_code(tag)
    apk = root / f"QuietimeStudio-{tag}.apk"
    sums = apk.with_suffix(".apk.sha256")
    files = {f for f in root.iterdir() if f.name.lower().endswith((".apk", ".apk.sha256"))}
    if files != {apk, sums} or any(f.is_symlink() or not f.is_file() or not f.stat().st_size for f in files):
        raise ValueError("Expected one regular, nonempty APK and its checksum file")
    digest = sha256(apk)
    if sums.stat().st_size > 512 or sums.read_text(encoding="ascii").splitlines() != [f"{digest}  {apk.name}"]:
        raise ValueError("Incorrect APK name or checksum")
    return code, apk, sums, digest


def verify(tag, root):
    code, apk, _, digest = staged(tag, root)
    tools = Path(os.environ["ANDROID_HOME"]) / "build-tools" / "36.0.0"
    info = subprocess.check_output([tools / "aapt", "dump", "badging", apk], text=True)
    identity = f"package: name='{PACKAGE}' versionCode='{code}' versionName='{tag[1:]}' "
    if not info.startswith(identity) or "application-debuggable" in info.splitlines():
        raise ValueError("Invalid package, version or debuggable build")
    report = subprocess.check_output([tools / "apksigner", "verify", "--print-certs", apk], text=True)
    signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest: (\S+)$", report, re.MULTILINE)
    if signers != [SIGNER]:
        raise ValueError("APK must be signed with the Quietime Studio release certificate")
    print("Verified", apk.name, digest)


def verify_published(tag, root, release):
    """Never discard staging until both remote assets match the checked files."""
    _, apk, sums, digest = staged(tag, root)
    if release.get("tag_name") != tag or release.get("draft") is not False:
        raise ValueError("Expected a published release with the staged tag")
    expected = {apk.name: (apk.stat().st_size, digest), sums.name: (sums.stat().st_size, sha256(sums))}
    assets = release.get("assets", [])
    if len(assets) != len(expected):
        raise ValueError("Unexpected release asset count")
    for asset in assets:
        name = asset.get("name")
        if name not in expected or asset.get("state") != "uploaded":
            raise ValueError("Missing or incomplete release asset")
        size, checksum = expected.pop(name)
        if asset.get("size") != size or asset.get("digest") != f"sha256:{checksum}":
            raise ValueError(f"Uploaded bytes do not match {name}")
    print("Verified remote release", tag)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--published", action="store_true", help="check release API JSON on stdin")
    args = parser.parse_args()
    if args.published:
        verify_published(args.tag, Path.cwd(), json.load(sys.stdin))
    else:
        verify(args.tag, Path.cwd())
