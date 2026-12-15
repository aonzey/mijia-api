#!/usr/bin/env python3
"""Download Android SDK command-line tools and Gradle for reproducible APK builds."""
from __future__ import annotations

import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "build" / "android-toolchain"
TOOLS.mkdir(parents=True, exist_ok=True)

CMDLINE_URL = "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip"
GRADLE_URL = "https://services.gradle.org/distributions/gradle-8.9-bin.zip"


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1024 * 1024:
        print(f"cached: {dest.name} ({dest.stat().st_size/1024/1024:.1f} MB)")
        return
    print(f"downloading: {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "mijia-api-app-build"})
    with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as fh:
        total = int(resp.headers.get("Content-Length", 0))
        done = 0
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done/1024/1024:.1f}/{total/1024/1024:.1f} MB", end="", flush=True)
    print()
    tmp.replace(dest)


def extract(zip_path: Path, target: Path, strip: str = "") -> None:
    if target.exists():
        print(f"already extracted: {target}")
        return
    print(f"extracting: {zip_path.name} -> {target}")
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename
            if strip and name.startswith(strip):
                name = name[len(strip):]
            if not name:
                continue
            out = target / name.replace("/", "\\")
            if info.is_dir():
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(out, "wb") as dst:
                    dst.write(src.read())


def main() -> None:
    cmdline_zip = TOOLS / "commandlinetools.zip"
    gradle_zip = TOOLS / "gradle-8.9-bin.zip"
    download(CMDLINE_URL, cmdline_zip)
    download(GRADLE_URL, gradle_zip)

    sdk_root = TOOLS / "sdk"
    cmdline_dir = sdk_root / "cmdline-tools" / "latest"
    if not (cmdline_dir / "bin" / "sdkmanager.bat").exists():
        # The zip contains cmdline-tools/*; extract into a staging dir then move.
        staging = TOOLS / "_cmdline_stage"
        extract(cmdline_zip, staging)
        src = staging / "cmdline-tools"
        if src.exists():
            cmdline_dir.parent.mkdir(parents=True, exist_ok=True)
            if cmdline_dir.exists():
                import shutil
                shutil.rmtree(cmdline_dir)
            src.replace(cmdline_dir)
        print(f"cmdline-tools at {cmdline_dir}")

    gradle_dir = TOOLS / "gradle-8.9"
    if not (gradle_dir / "bin" / "gradle.bat").exists():
        extract(gradle_zip, TOOLS)
        print(f"gradle at {gradle_dir}")

    print("ANDROID TOOLCHAIN READY")


if __name__ == "__main__":
    main()
