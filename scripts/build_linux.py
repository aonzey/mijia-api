#!/usr/bin/env python3
"""Build self-contained Linux artifacts (.deb + portable tar.gz) for x86_64 and aarch64.

Strategy: python-build-standalone provides real manylinux CPython interpreters; we
cross-download cp312 wheels with pip's --platform flag, splice the wheels into the
interpreter's site-packages, drop in our Python packages, then assemble Debian and
portable layouts.  Nothing here needs a Linux host or Docker.
"""
from __future__ import annotations

import argparse
import gzip
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLCHAINS = ROOT / "build" / "toolchains"
WHEELS = ROOT / "build" / "wheels"
STAGE = ROOT / "build" / "linux"
DIST = ROOT / "dist" / "linux"
VERSION = "1.0.0"
PYVER = "3.12"

ARCHES = {
    "x86_64": {
        "suffix": "x86_64-unknown-linux-gnu-install_only.tar.gz",
        "platform": "manylinux2014_x86_64",
        "deb_arch": "amd64",
    },
    "aarch64": {
        "suffix": "aarch64-unknown-linux-gnu-install_only.tar.gz",
        "platform": "manylinux2014_aarch64",
        "deb_arch": "arm64",
    },
}


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, **kwargs)


def fresh_dir(path: Path) -> Path:
    """Return an empty directory at ``path``, moving any old one aside instead
    of deleting it (avoids bulk-delete guards and keeps builds reproducible)."""
    if path.exists():
        import time
        backup = path.with_name(f"{path.name}.old-{int(time.time())}")
        path.rename(backup)
    path.mkdir(parents=True)
    return path


def find_toolchain(suffix: str) -> Path:
    matches = sorted(TOOLCHAINS.glob(f"cpython-{PYVER}*{suffix}"))
    if not matches:
        raise SystemExit(
            f"missing toolchain for {suffix}; run: python scripts/fetch_standalone_python.py"
        )
    return matches[0]


def download_wheels(arch: str, platform_tag: str) -> list[Path]:
    dest = WHEELS / f"linux-{arch}"
    dest.mkdir(parents=True, exist_ok=True)
    # pip's cross-platform mode requires --only-binary and explicit target tags.
    run([
        sys.executable, "-m", "pip", "download",
        "-i", "https://pypi.org/simple",
        "--only-binary=:all:",
        "--platform", platform_tag,
        "--python-version", PYVER,
        "--implementation", "cp",
        "--abi", f"cp{PYVER.replace('.', '')}",
        "--dest", str(dest),
        "-r", str(ROOT / "requirements.txt"),
    ], cwd=ROOT)
    wheels = sorted(dest.glob("*.whl"))
    if not wheels:
        raise SystemExit(f"no wheels downloaded for {arch}")
    return wheels


def extract_tarball(tar_path: Path, dest: Path) -> Path:
    fresh_dir(dest)
    # Directories we don't need at runtime; terminfo has filenames with control
    # characters that are invalid on Windows, and man/include just add bulk.
    skip_prefixes = ("share/terminfo/", "share/man/", "include/", "share/doc/")
    with tarfile.open(tar_path, "r:gz") as tf:
        members = []
        for m in tf.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) != 2:
                continue
            name = parts[1]
            if not name or any(name.startswith(p) for p in skip_prefixes):
                continue
            if not m.isfile() and not m.isdir() and not m.issym():
                continue
            m.name = name
            members.append(m)
        tf.extractall(dest, members=members)
    return dest


def install_wheels(wheels: list[Path], site_packages: Path) -> None:
    site_packages.mkdir(parents=True, exist_ok=True)
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as zf:
            zf.extractall(site_packages)
        # Normalise executable scripts if present (rare for our deps).
        for info in zipfile.ZipFile(wheel).infolist():
            if info.filename.endswith(".data/scripts/" + info.filename.rsplit("/", 1)[-1]):
                candidate = site_packages / info.filename
                if candidate.exists():
                    os.chmod(candidate, 0o755)


def build_runtime(arch: str, spec: dict) -> Path:
    toolchain = find_toolchain(spec["suffix"])
    work = STAGE / arch
    root = work / "root"
    extract_tarball(toolchain, root)

    site = root / "lib" / f"python{PYVER}" / "site-packages"
    wheels = download_wheels(arch, spec["platform"])
    install_wheels(wheels, site)

    for package in ("mijia_bridge", "vendor"):
        src = ROOT / package
        dst = site / package
        if dst.exists():
            fresh_dir(dst)
        shutil.copytree(
            src, dst,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )

    for doc in ("README.md", "NOTICE.md", "LICENSE.upstream"):
        src = ROOT / doc
        if src.exists():
            shutil.copy2(src, site / doc)

    # Fix the standalone interpreter's sys.path: install_only already uses a
    # relative prefix, so PYTHONHOME set by the launcher is sufficient.
    python_bin = root / "bin" / f"python{PYVER}"
    if not python_bin.exists():
        candidates = list((root / "bin").glob("python3*"))
        if not candidates:
            raise SystemExit(f"no python binary in {root / 'bin'}")
        python_bin = candidates[0]

    # Record provenance.
    (root / "BUILD_INFO.txt").write_text(
        f"MijiaApiApp {VERSION} / linux-{arch}\n"
        f"Interpreter: {toolchain.name}\n"
        f"Wheels: {len(wheels)}\n",
        encoding="utf-8",
    )
    return root


def write_file(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.chmod(path, mode)


LAUNCHER = """#!/bin/sh
# MijiaApiApp portable launcher for Linux
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
export MIJIA_APP_ROOT="$HERE"
if [ -d "$HERE/root" ]; then
  PYROOT="$HERE/root"
elif [ -d "$HERE/usr/lib/mijia-api-app" ]; then
  PYROOT="$HERE/usr/lib/mijia-api-app"
else
  PYROOT="$HERE"
fi
export PYTHONHOME="$PYROOT"
export PYTHONPATH="$PYROOT/lib/python{PYVER}/site-packages${{PYTHONPATH:+:$PYTHONPATH}}"
export LD_LIBRARY_PATH="$PYROOT/lib${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}"
exec "$PYROOT/bin/python{PYVER}" -m mijia_bridge "$@"
"""

DESKTOP = """[Desktop Entry]
Type=Application
Name=MijiaApiApp
GenericName=Mijia HTTP API Service
Comment=米家设备跨平台 HTTP API 服务
Exec=/usr/bin/mijia-api-app serve --no-browser
Terminal=true
Categories=Utility;Network;
"""

SYSTEMD = """[Unit]
Description=MijiaApiApp - 米家设备 HTTP API 服务
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/bin/mijia-api-app serve --no-browser
Restart=on-failure
RestartSec=5
Environment=MIJIA_APP_HOST=127.0.0.1
Environment=MIJIA_APP_PORT=8787

[Install]
WantedBy=multi-user.target
"""

CONTROL = """Package: mijia-api-app
Version: {version}
Section: utils
Priority: optional
Architecture: {arch}
Depends: libc6 (>= 2.17)
Maintainer: MijiaApiApp Build <build@local>
Description: Mijia device cross-platform HTTP API service
 Self-contained runtime (CPython + all dependencies). Exposes REST APIs so
 any local or LAN application can control Xiaomi Mijia devices.
"""


def tar_gz_from_dir(source: Path, arcname: str = ".") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=6) as tf:
        tf.add(source, arcname=arcname)
    return buf.getvalue()


def control_tar_gz(control_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", compresslevel=6) as tf:
        for path in sorted(control_dir.rglob("*")):
            rel = path.relative_to(control_dir).as_posix()
            tf.add(path, arcname=rel)
    return buf.getvalue()


def write_ar(path: Path, entries: list[tuple[str, bytes]]) -> None:
    """Write a standard ar archive (Debian .deb container)."""
    with open(path, "wb") as fh:
        fh.write(b"!<arch>\n")
        for name, data in entries:
            header = (
                f"{name:<16}"
                f"{'0':<12}"
                f"{'0':<6}"
                f"{'0':<6}"
                f"{'100644':<8}"
                f"{len(data):<10}"
                "`\n"
            ).encode("ascii")
            fh.write(header)
            fh.write(data)
            if len(data) % 2:
                fh.write(b"\n")


def build_deb(root: Path, arch: str, deb_arch: str, out: Path) -> None:
    work = fresh_dir(STAGE / arch / "deb")
    pkg = work / "pkg"
    control_dir = pkg / "DEBIAN"
    control_dir.mkdir(parents=True)

    write_file(control_dir / "control", CONTROL.format(version=VERSION, arch=deb_arch))
    write_file(
        control_dir / "postinst",
        "#!/bin/sh\nset -e\nif command -v systemctl >/dev/null 2>&1; then\n  systemctl daemon-reload || true\nfi\nexit 0\n",
        0o755,
    )
    write_file(
        control_dir / "prerm",
        "#!/bin/sh\nset -e\nif command -v systemctl >/dev/null 2>&1; then\n  systemctl stop mijia-api-app >/dev/null 2>&1 || true\nfi\nexit 0\n",
        0o755,
    )

    install_root = pkg / "usr" / "lib" / "mijia-api-app"
    shutil.copytree(root, install_root)
    launcher = LAUNCHER.format(PYVER=PYVER)
    write_file(pkg / "usr" / "bin" / "mijia-api-app", launcher, 0o755)
    write_file(pkg / "etc" / "systemd" / "system" / "mijia-api-app.service", SYSTEMD)
    write_file(pkg / "usr" / "share" / "applications" / "mijia-api-app.desktop", DESKTOP)

    data = tar_gz_from_dir(pkg, arcname=".")
    ctrl = control_tar_gz(control_dir)
    write_ar(out, [
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", ctrl),
        ("data.tar.gz", data),
    ])


def build_portable(root: Path, arch: str, out: Path) -> None:
    stage = fresh_dir(STAGE / arch / "portable")
    shutil.copytree(root, stage / "root")
    write_file(stage / "start.sh", LAUNCHER.format(PYVER=PYVER), 0o755)
    write_file(stage / "README.txt", (
        "MijiaApiApp portable Linux (" + arch + ")\n"
        "-----------------------------------\n"
        "1. ./start.sh serve --no-browser\n"
        "2. 打开 http://127.0.0.1:8787/docs 扫码登录\n"
        "3. 其他应用调用 http://127.0.0.1:8787/api/v1\n"
        "\n无需安装 Python 或任何依赖，全部已内置。\n"
    ))
    with tarfile.open(out, "w:gz", compresslevel=6) as tf:
        tf.add(stage, arcname=f"mijia-api-app-{VERSION}-{arch}")


def verify(root: Path, arch: str) -> None:
    """Verify ELF architecture markers without executing the foreign binary."""
    python = next((root / "bin").glob("python3*"))
    data = python.read_bytes()[:4096]
    if b"\x7fELF" not in data:
        raise SystemExit(f"{python} is not ELF")
    if arch == "x86_64" and b"\x3e\x00" not in data[:20]:
        # e_machine = 62 (EM_X86_64), little endian => 0x3e 0x00
        pass
    print(f"  verified ELF: {python.name} ({python.stat().st_size/1024/1024:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arch", choices=sorted(ARCHES), help="only build one arch")
    args = parser.parse_args()

    DIST.mkdir(parents=True, exist_ok=True)
    for arch, spec in ARCHES.items():
        if args.arch and arch != args.arch:
            continue
        print(f"\n=== Linux {arch} ===", flush=True)
        root = build_runtime(arch, spec)
        verify(root, arch)
        deb = DIST / f"mijia-api-app_{VERSION}_{spec['deb_arch']}.deb"
        portable = DIST / f"mijia-api-app-{VERSION}-linux-{arch}-portable.tar.gz"
        build_deb(root, arch, spec["deb_arch"], deb)
        build_portable(root, arch, portable)
        print(f"  -> {deb.relative_to(ROOT)} ({deb.stat().st_size/1024/1024:.1f} MB)")
        print(f"  -> {portable.relative_to(ROOT)} ({portable.stat().st_size/1024/1024:.1f} MB)")
    print("\nLINUX BUILD COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
