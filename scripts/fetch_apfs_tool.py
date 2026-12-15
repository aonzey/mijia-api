#!/usr/bin/env python3
"""Download Go toolchain and the go-apfs-v2 source used to build real DMGs."""
from __future__ import annotations

import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "build" / "apfs-tool"
TOOLS.mkdir(parents=True, exist_ok=True)

GO_URL = "https://golang.google.cn/dl/go1.24.5.windows-amd64.zip"
REPO_URL = "https://github.com/deploymenttheory/go-apfs-v2.git"


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1024 * 1024:
        print(f"cached: {dest.name} ({dest.stat().st_size/1024/1024:.1f} MB)")
        return
    print(f"downloading: {url}", flush=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    subprocess.run([
        "curl", "-L", "--retry", "10", "--retry-all-errors",
        "--connect-timeout", "30", "-o", str(tmp), url,
    ], check=True)
    print("  done", flush=True)
    tmp.replace(dest)


def main() -> None:
    go_zip = TOOLS / "go.zip"
    download(GO_URL, go_zip)

    go_root = TOOLS / "go"
    if not (go_root / "bin" / "go.exe").exists():
        print("extracting go toolchain...", flush=True)
        with zipfile.ZipFile(go_zip) as zf:
            zf.extractall(TOOLS)
        print(f"go at {go_root / 'bin' / 'go.exe'}", flush=True)

    repo = TOOLS / "go-apfs-v2"
    if not (repo / "go.mod").exists():
        print("cloning go-apfs-v2...", flush=True)
        subprocess.run(["git", "clone", "--depth", "1", REPO_URL, str(repo)], check=True)

    print("APFS TOOL SOURCE READY", flush=True)


if __name__ == "__main__":
    main()
