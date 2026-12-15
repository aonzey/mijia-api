#!/usr/bin/env python3
"""Verify the structure and provenance of every generated platform artifact."""
from __future__ import annotations

import gzip
import io
import json
import struct
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'OK' if ok else 'FAIL'}] {name}  {detail}")


def read_ar(path: Path) -> dict[str, bytes]:
    data = path.read_bytes()
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("not an ar archive")
    out: dict[str, bytes] = {}
    off = 8
    while off < len(data):
        hdr = data[off:off + 60].decode("ascii")
        name = hdr[:16].strip()
        size = int(hdr[48:58])
        out[name] = data[off + 60:off + 60 + size]
        off += 60 + size + (size % 2)
    return out


def verify_deb(path: Path, arch: str) -> None:
    try:
        parts = read_ar(path)
        required = {"debian-binary", "control.tar.gz", "data.tar.gz"}
        check(f"{path.name} ar-layout", required <= parts.keys())
        ctrl_tar = tarfile.open(fileobj=io.BytesIO(gzip.decompress(parts["control.tar.gz"])))
        control = next(
            ctrl_tar.extractfile(m).read().decode()
            for m in ctrl_tar.getmembers() if m.name == "control"
        )
        check(f"{path.name} arch={arch}", f"Architecture: {arch}" in control)
        data_tar = tarfile.open(fileobj=io.BytesIO(gzip.decompress(parts["data.tar.gz"])))
        names = data_tar.getnames()
        check(f"{path.name} runtime",
              any(n.endswith("/bin/python3") for n in names) and
              any("/site-packages/mijia_bridge/__init__.py" in n for n in names))
        check(f"{path.name} systemd",
              any(n.endswith("/mijia-api-app.service") for n in names))
    except Exception as exc:  # noqa: BLE001
        check(f"{path.name}", False, str(exc))


def verify_portable(path: Path) -> None:
    try:
        tf = tarfile.open(path, "r:gz")
        names = tf.getnames()
        check(path.name,
              any(n.endswith("/start.sh") for n in names) and
              any(n.endswith("/bin/python3") for n in names),
              f"{len(names)} entries")
    except Exception as exc:  # noqa: BLE001
        check(path.name, False, str(exc))


def verify_app_zip(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        check(path.name,
              any(n.endswith(".app/Contents/Info.plist") for n in names) and
              any(n.endswith(".app/Contents/MacOS/mijia-api-app") for n in names) and
              any("/Python/bin/python3" in n for n in names),
              f"{len(names)} entries")
    except Exception as exc:  # noqa: BLE001
        check(path.name, False, str(exc))


def verify_dmg(path: Path) -> None:
    try:
        data = path.read_bytes()
        # UDIF trailers end with 'koly' signature.
        check(path.name, b"koly" in data[-512:], f"{path.stat().st_size/1024/1024:.1f} MB")
        import dpp  # type: ignore
        with dpp.open(str(path)) as image:
            check(f"{path.name} partitions", len(image.partitions) >= 1)
    except Exception as exc:  # noqa: BLE001
        check(path.name, False, str(exc))


def verify_apk(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
        check(path.name,
              "AndroidManifest.xml" in names and "classes.dex" in names,
              f"{path.stat().st_size/1024/1024:.1f} MB, {len(names)} entries")
    except Exception as exc:  # noqa: BLE001
        check(path.name, False, str(exc))


def main() -> int:
    print("=== Windows ===")
    exe = DIST / "windows" / "mijia-api-app.exe"
    check("mijia-api-app.exe", exe.exists(),
          f"{exe.stat().st_size/1024/1024:.1f} MB" if exe.exists() else "missing")

    print("\n=== Linux ===")
    for name, arch in [("mijia-api-app_1.0.0_amd64.deb", "amd64"),
                       ("mijia-api-app_1.0.0_arm64.deb", "arm64")]:
        p = DIST / "linux" / name
        if p.exists():
            verify_deb(p, arch)
        else:
            check(name, False, "missing")
    for arch in ("x86_64", "aarch64"):
        p = DIST / "linux" / f"mijia-api-app-1.0.0-linux-{arch}-portable.tar.gz"
        if p.exists():
            verify_portable(p)
        else:
            check(p.name, False, "missing")

    print("\n=== macOS ===")
    for arch in ("x86_64", "arm64"):
        z = DIST / "macos" / f"MijiaApiApp-1.0.0-macos-{arch}.app.zip"
        d = DIST / "macos" / f"MijiaApiApp-1.0.0-macos-{arch}.dmg"
        if z.exists():
            verify_app_zip(z)
        else:
            check(z.name, False, "missing")
        if d.exists():
            verify_dmg(d)
        else:
            check(d.name, False, "missing")

    print("\n=== Android ===")
    apk = DIST / "android" / "app-debug.apk"
    if apk.exists():
        verify_apk(apk)
    else:
        check("app-debug.apk", False, "missing")

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
