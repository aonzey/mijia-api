"""Build the current platform's distributable with one command."""

from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--platform",
        choices=["auto", "windows", "linux", "macos"],
        default="auto",
        help="强制使用某个平台的构建脚本（默认自动检测）",
    )
    args = parser.parse_args()

    target = args.platform if args.platform != "auto" else platform.system().lower()
    target = {"win32": "windows", "darwin": "macos"}.get(target, target)

    commands = {
        "windows": [
            "powershell", "-ExecutionPolicy", "Bypass", "-File",
            str(ROOT / "packaging" / "desktop" / "build_windows.ps1"),
        ],
        "linux": ["bash", str(ROOT / "packaging" / "desktop" / "build_linux.sh")],
        "macos": ["bash", str(ROOT / "packaging" / "desktop" / "build_macos.sh")],
    }
    if target not in commands:
        raise SystemExit(f"不支持的平台: {target}")

    print(f"building for {target} ...")
    result = subprocess.run(commands[target], cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit(f"构建失败，退出码 {result.returncode}")


if __name__ == "__main__":
    main()
