#!/usr/bin/env python3
"""Download a JDK 21 for Gradle/AGP compatibility (Java 25 is too new for Gradle 8.9)."""
from __future__ import annotations

import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "build" / "android-toolchain"
URL = "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse"


def main() -> None:
    dest = TOOLS / "jdk21.zip"
    if not dest.exists():
        print(f"downloading JDK 21 from {URL}", flush=True)
        tmp = dest.with_suffix(".part")
        import subprocess
        subprocess.run([
            "curl", "-L", "--retry", "10", "--retry-all-errors",
            "--connect-timeout", "30", "-o", str(tmp), URL,
        ], check=True)
        tmp.replace(dest)
        print(f"downloaded: {dest.stat().st_size/1024/1024:.0f} MB", flush=True)

    jdk_dirs = [p for p in TOOLS.glob("jdk-21*") if (p / "bin" / "java.exe").exists()]
    if not jdk_dirs:
        print("extracting JDK 21...", flush=True)
        with zipfile.ZipFile(dest) as zf:
            zf.extractall(TOOLS)
        jdk_dirs = [p for p in TOOLS.glob("jdk-21*") if (p / "bin" / "java.exe").exists()]
    if not jdk_dirs:
        raise SystemExit("JDK 21 extraction failed")
    print(f"JDK21: {jdk_dirs[0]}", flush=True)


if __name__ == "__main__":
    main()
