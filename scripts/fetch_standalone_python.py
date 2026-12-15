#!/usr/bin/env python3
"""Download python-build-standalone interpreters used to build Linux/macOS artifacts."""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "build" / "toolchains"
CACHE.mkdir(parents=True, exist_ok=True)

PYVER = "3.12"
TARGETS = {
    "linux-x86_64": f"cpython-{PYVER}",
    "linux-aarch64": f"cpython-{PYVER}",
    "macos-x86_64": f"cpython-{PYVER}",
    "macos-arm64": f"cpython-{PYVER}",
}
SUFFIXES = {
    "linux-x86_64": "x86_64-unknown-linux-gnu-install_only.tar.gz",
    "linux-aarch64": "aarch64-unknown-linux-gnu-install_only.tar.gz",
    "macos-x86_64": "x86_64-apple-darwin-install_only.tar.gz",
    "macos-arm64": "aarch64-apple-darwin-install_only.tar.gz",
}


def latest_release() -> dict:
    req = urllib.request.Request(
        "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest",
        headers={"User-Agent": "mijia-api-app-build"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main() -> int:
    release = latest_release()
    assets = {a["name"]: a for a in release["assets"]}
    print(f"release: {release['tag_name']}")
    for key, suffix in SUFFIXES.items():
        matches = [n for n in assets if n.endswith(suffix) and PYVER in n]
        if not matches:
            print(f"MISSING asset for {key}", file=sys.stderr)
            return 1
        name = sorted(matches)[0]
        out = CACHE / name
        expected = assets[name]["size"]
        if out.exists() and out.stat().st_size == expected:
            print(f"cached: {name} ({out.stat().st_size/1024/1024:.1f} MB)")
            continue
        if out.exists():
            print(f"removing incomplete: {name} ({out.stat().st_size/1024/1024:.1f}/{expected/1024/1024:.1f} MB)")
            out.unlink()
        url = assets[name]["browser_download_url"]
        print(f"downloading: {name} ({expected/1024/1024:.1f} MB)", flush=True)
        tmp = out.with_suffix(out.suffix + ".part")
        import subprocess
        # curl handles proxy tunnels and retries far more reliably than urllib here.
        subprocess.run([
            "curl", "-L", "--retry", "10", "--retry-all-errors",
            "--connect-timeout", "30", "-o", str(tmp), url,
        ], check=True)
        if tmp.stat().st_size != expected:
            raise RuntimeError(
                f"truncated download: {tmp.stat().st_size}/{expected} bytes for {name}"
            )
        tmp.replace(out)
    print("ALL TOOLCHAINS READY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
