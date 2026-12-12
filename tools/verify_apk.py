"""Check an incoming Quietime Studio release before exposing it to clients."""
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

SIGNER = "c29443d3c8eb9b43f51d0aae45fb992a5e2b341fa7f7c6d414f773871c1ce59b"


def verify(tag, root):
    if not re.fullmatch(r"v[0-9]{1,6}\.[0-9]{1,2}\.[0-9]{1,2}", tag):
        raise ValueError("Expected vMAJOR.MINOR.PATCH")
    major, minor, patch = map(int, tag[1:].split("."))
    code = major * 10_000 + minor * 100 + patch
    apk = root / f"QuietimeStudio-{tag}.apk"
    sums = apk.with_suffix(".apk.sha256")
    if list(root.glob("*.apk")) != [apk] or apk.is_symlink() or sums.is_symlink():
        raise ValueError("Expected a single, regular tagged APK and matching checksums")
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    if sums.read_text(encoding="ascii").strip() != f"{digest}  {apk.name}":
        raise ValueError("Incorrect APK name or checksum")
    tools = Path(os.environ["ANDROID_HOME"]) / "build-tools" / "36.0.0"
    info = subprocess.check_output([tools / "aapt", "dump", "badging", apk], text=True)
    if not info.startswith(f"package: name='com.quietime.studio' versionCode='{code}' versionName='{tag[1:]}' "):
        raise ValueError("Package or version mismatch")
    report = subprocess.check_output([tools / "apksigner", "verify", "--print-certs", apk], text=True)
    if re.findall(r"Signer #\d+ certificate SHA-256 digest: (\w+)", report) != [SIGNER]:
        raise ValueError("APK must be signed with the Quietime Studio release certificate")
    print("Verified", apk.name, digest)


if __name__ == "__main__":
    verify(sys.argv[1], Path.cwd())
