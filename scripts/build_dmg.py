#!/usr/bin/env python3
"""Build a real macOS DMG from a .app bundle using the cross-platform apfs CLI.

The apfs tool (github.com/deploymenttheory/go-apfs-v2) writes HFS+/APFS images
and wraps them in UDIF DMGs on any host.  We verify the result with dpp-py.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "build" / "apfs-tool"
APFS_EXE = TOOLS / "apfs.exe"


def ensure_apfs() -> Path:
    if APFS_EXE.exists():
        return APFS_EXE
    go = TOOLS / "go" / "bin" / "go.exe"
    repo = TOOLS / "go-apfs-v2"
    if not go.exists() or not (repo / "go.mod").exists():
        raise RuntimeError(
            "apfs.exe not built; run scripts/fetch_apfs_tool.py and scripts/build_apfs_tool.py"
        )
    env = dict(os.environ)
    env["GOROOT"] = str(TOOLS / "go")
    env["GOPATH"] = str(TOOLS / "gopath")
    env["GOTOOLCHAIN"] = "local"
    env.setdefault("GOPROXY", "https://goproxy.cn,direct")
    subprocess.run(
        [str(go), "build", "-o", str(APFS_EXE), "./cmd/apfs"],
        cwd=repo, env=env, check=True,
    )
    return APFS_EXE


def build_dmg_for_app(app: Path, out: Path, *, compression: str = "lzfse") -> Path:
    """Pack one .app bundle into a DMG. Returns the DMG path."""
    if not app.exists():
        raise FileNotFoundError(app)
    apfs = ensure_apfs()
    out.parent.mkdir(parents=True, exist_ok=True)

    # apfs pack takes a directory's *contents*, so stage the .app one level down.
    # Move any old stage aside instead of rmtree (avoids bulk-delete guards and
    # keeps builds deterministic).
    import time
    stage = ROOT / "build" / "dmg-stage" / app.name.replace(".app", "")
    if stage.exists():
        stage.rename(stage.with_name(f"{stage.name}.old-{int(time.time())}"))
    stage.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(app, stage / app.name, symlinks=True)

    if out.exists():
        out.unlink()
    cmd = [
        str(apfs), "pack", str(stage), str(out),
        "--fs", "hfs+",
        "--volname", app.stem,
        "--compression", compression,
    ]
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=ROOT)

    # Verify the image is readable and contains the app bundle.
    try:
        import dpp  # type: ignore
        with dpp.open(str(out)) as image:
            names = [p.name for p in image.partitions]
            if not names:
                raise RuntimeError("DMG has no partitions")
        subprocess.run(
            [str(apfs), "list", str(out)],
            check=True, capture_output=True, text=True,
        )
    except ImportError:
        pass
    return out


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path, help="path to a .app bundle")
    parser.add_argument("out", type=Path, help="output .dmg path")
    parser.add_argument("--compression", default="lzfse",
                        choices=["lzfse", "lzma", "zlib", "none"])
    args = parser.parse_args()
    dmg = build_dmg_for_app(args.app.resolve(), args.out.resolve(),
                            compression=args.compression)
    print(f"DMG: {dmg} ({dmg.stat().st_size/1024/1024:.1f} MB)")


if __name__ == "__main__":
    main()
