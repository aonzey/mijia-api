#!/usr/bin/env python3
"""Build self-contained macOS .app bundles for Intel and Apple Silicon.

Uses python-build-standalone Mach-O interpreters and pip's cross-download of
cp312 macOS wheels.  A .app bundle is emitted for each architecture, plus a
universal-ish distribution archive.  DMG packaging is delegated to
scripts/build_dmg.py so it can be swapped independently.
"""
from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLCHAINS = ROOT / "build" / "toolchains"
WHEELS = ROOT / "build" / "wheels"
STAGE = ROOT / "build" / "macos"
DIST = ROOT / "dist" / "macos"
VERSION = "1.0.0"
PYVER = "3.12"

ARCHES = {
    "x86_64": {
        "suffix": "x86_64-apple-darwin-install_only.tar.gz",
        "platform": "macosx_11_0_x86_64",
        "label": "Intel",
    },
    "arm64": {
        "suffix": "aarch64-apple-darwin-install_only.tar.gz",
        "platform": "macosx_11_0_arm64",
        "label": "Apple Silicon",
    },
}

LAUNCHER = """#!/bin/sh
# MijiaApiApp launcher for macOS
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
PYROOT="$HERE/../Python"
export PYTHONHOME="$PYROOT"
export PYTHONPATH="$PYROOT/lib/python{PYVER}/site-packages${{PYTHONPATH:+:$PYTHONPATH}}"
export DYLD_LIBRARY_PATH="$PYROOT/lib${{DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}}"
exec "$PYROOT/bin/python{PYVER}" -m mijia_bridge serve --no-browser "$@"
"""

INFO_PLIST = {
    "CFBundleName": "MijiaApiApp",
    "CFBundleDisplayName": "MijiaApiApp",
    "CFBundleIdentifier": "com.mijiaapi.app",
    "CFBundleVersion": VERSION,
    "CFBundleShortVersionString": VERSION,
    "CFBundlePackageType": "APPL",
    "CFBundleSignature": "????",
    "CFBundleExecutable": "mijia-api-app",
    "LSMinimumSystemVersion": "10.15",
    "NSHighResolutionCapable": True,
    "LSBackgroundOnly": False,
    "CFBundleDevelopmentRegion": "zh_CN",
}


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)


def fresh_dir(path: Path) -> Path:
    """Return an empty directory, moving any old one aside instead of deleting."""
    if path.exists():
        import time
        path.rename(path.with_name(f"{path.name}.old-{int(time.time())}"))
    path.mkdir(parents=True)
    return path


def find_toolchain(suffix: str) -> Path:
    matches = sorted(TOOLCHAINS.glob(f"cpython-{PYVER}*{suffix}"))
    if not matches:
        raise SystemExit(
            f"missing toolchain {suffix}; run python scripts/fetch_standalone_python.py"
        )
    return matches[0]


def download_wheels(arch: str, platform_tag: str) -> list[Path]:
    dest = WHEELS / f"macos-{arch}"
    dest.mkdir(parents=True, exist_ok=True)

    # Seed from locally pre-fetched wheels first. When PyPI file downloads are
    # flaky behind a proxy, a verified wheel (e.g. pydantic_core) is placed in
    # build/wheels/manual. Copy anything matching this platform tag so pip can
    # resolve it from --find-links without hitting the network.
    manual = WHEELS / "manual"
    tag_marker = platform_tag  # e.g. macosx_11_0_x86_64 or macosx_11_0_arm64
    if manual.exists():
        for whl in manual.glob("*.whl"):
            # Pure-python wheels (py3-none-any) fit any platform; platform wheels
            # must carry this arch's tag.
            if "py3-none-any" in whl.name or tag_marker in whl.name.replace("_", "_"):
                shutil.copy2(whl, dest / whl.name)

    # Prefer a fully offline resolution from the manual wheel cache: this is
    # deterministic and immune to flaky proxy access to files.pythonhosted.org.
    # scripts/prepare_macos_wheels.py fills `manual` with every required wheel.
    cmd = [
        sys.executable, "-m", "pip", "download",
        "--no-cache-dir",
        "--no-index",
        "--find-links", str(manual),
        "--only-binary=:all:",
        "--platform", platform_tag,
        "--python-version", PYVER,
        "--implementation", "cp",
        "--abi", f"cp{PYVER.replace('.', '')}",
        "--dest", str(dest),
    ]
    constraint = ROOT / "build" / "macos-constraints.txt"
    if constraint.exists():
        cmd += ["-c", str(constraint)]
    cmd += ["-r", str(ROOT / "requirements.txt")]
    try:
        run(cmd)
    except subprocess.CalledProcessError:
        # Fallback: online resolution with the normal index if the offline
        # cache is incomplete.
        online = [
            sys.executable, "-m", "pip", "download",
            "--no-cache-dir",
            "-i", "https://pypi.org/simple",
            "--retries", "10", "--timeout", "90",
            "--only-binary=:all:",
            "--platform", platform_tag,
            "--python-version", PYVER,
            "--implementation", "cp",
            "--abi", f"cp{PYVER.replace('.', '')}",
            "--find-links", str(manual),
            "--dest", str(dest),
        ]
        if constraint.exists():
            online += ["-c", str(constraint)]
        online += ["-r", str(ROOT / "requirements.txt")]
        run(online)
    wheels = sorted(dest.glob("*.whl"))
    if not wheels:
        raise SystemExit(f"no macOS wheels for {arch}")
    return wheels


def extract_tarball(tar_path: Path, dest: Path) -> None:
    fresh_dir(dest)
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


def install_wheels(wheels: list[Path], site_dir: Path) -> None:
    site_dir.mkdir(parents=True, exist_ok=True)
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as zf:
            zf.extractall(site_dir)


def write(path: Path, text: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.chmod(path, mode)


def build_app(arch: str, spec: dict) -> Path:
    toolchain = find_toolchain(spec["suffix"])
    work = fresh_dir(STAGE / arch)

    runtime = work / "runtime"
    extract_tarball(toolchain, runtime)
    site = runtime / "lib" / f"python{PYVER}" / "site-packages"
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

    app = work / "MijiaApiApp.app"
    contents = app / "Contents"
    contents.mkdir(parents=True)

    with open(contents / "Info.plist", "wb") as fh:
        plistlib.dump(INFO_PLIST, fh)
    write(contents / "PkgInfo", "APPL????")
    write(contents / "MacOS" / "mijia-api-app", LAUNCHER.format(PYVER=PYVER), 0o755)
    shutil.copytree(runtime, contents / "Python")
    write(contents / "Resources" / "README.txt", (
        f"MijiaApiApp {VERSION} - macOS {spec['label']} ({arch})\n"
        "=================================================\n\n"
        "双击 MijiaApiApp.app 启动服务（菜单栏图标可退出）。\n"
        "接口文档: http://127.0.0.1:8787/docs\n"
        "其他应用调用: http://127.0.0.1:8787/api/v1\n\n"
        "终端启动（可选）:\n"
        "  MijiaApiApp.app/Contents/MacOS/mijia-api-app serve --host 0.0.0.0 --api-key my-secret\n\n"
        "全部依赖已内置，无需安装 Python。\n"
    ))

    (work / "BUILD_INFO.txt").write_text(
        f"MijiaApiApp {VERSION} / macos-{arch} ({spec['label']})\n"
        f"Interpreter: {toolchain.name}\nWheels: {len(wheels)}\n",
        encoding="utf-8",
    )
    return app


def verify_app(app: Path, arch: str) -> None:
    py = app / "Contents" / "Python" / "bin" / f"python{PYVER}"
    if not py.exists():
        raise SystemExit(f"missing Mach-O interpreter: {py}")
    with open(py, "rb") as fh:
        magic = fh.read(4)
    # Mach-O 64-bit: 0xfeedfacf (little endian cf fa ed fe).
    if magic not in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf"):
        raise SystemExit(f"{py} is not Mach-O 64-bit (got {magic!r})")
    print(f"  verified Mach-O: {py.name} ({py.stat().st_size/1024/1024:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arch", choices=sorted(ARCHES))
    args = parser.parse_args()

    DIST.mkdir(parents=True, exist_ok=True)
    for arch, spec in ARCHES.items():
        if args.arch and arch != args.arch:
            continue
        print(f"\n=== macOS {arch} ({spec['label']}) ===", flush=True)
        app = build_app(arch, spec)
        verify_app(app, arch)

        zip_out = DIST / f"MijiaApiApp-{VERSION}-macos-{arch}.app.zip"
        if zip_out.exists():
            zip_out.unlink()
        with zipfile.ZipFile(zip_out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in app.rglob("*"):
                if path.is_file():
                    arcname = str(path.relative_to(app.parent))
                    zi = zipfile.ZipInfo.from_file(path, arcname)
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    zi.external_attr = (path.stat().st_mode & 0xFFFF) << 16
                    with open(path, "rb") as fh, zf.open(zi, "w") as zout:
                        shutil.copyfileobj(fh, zout)
        print(f"  -> {zip_out.relative_to(ROOT)} ({zip_out.stat().st_size/1024/1024:.1f} MB)")

        try:
            from build_dmg import build_dmg_for_app
            dmg = build_dmg_for_app(app, DIST / f"MijiaApiApp-{VERSION}-macos-{arch}.dmg")
            print(f"  -> {dmg.relative_to(ROOT)} ({dmg.stat().st_size/1024/1024:.1f} MB)")
        except Exception as exc:  # noqa: BLE001 - report and continue with .app.zip
            print(f"  DMG skipped for {arch}: {exc}")

    print("\nMACOS BUILD COMPLETE")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
