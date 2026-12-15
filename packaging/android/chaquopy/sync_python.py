"""Copy the shared Python packages into the Chaquopy source tree.

Run this after changing anything under ``mijia_bridge/`` or ``vendor/``::

    python packaging/android/chaquopy/sync_python.py

Then build the APK::

    cd packaging/android/chaquopy
    ./gradlew assembleDebug
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / "packaging" / "android" / "chaquopy" / "app" / "src" / "main" / "python"


def main() -> None:
    for package in ("mijia_bridge", "vendor"):
        source = ROOT / package
        target = DEST / package
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(
            source,
            target,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )
        print(f"synced {source.relative_to(ROOT)} -> {target.relative_to(ROOT)}")

    # Keep the license next to the bundled code.
    license_src = ROOT / "LICENSE.upstream"
    if license_src.exists():
        shutil.copy2(license_src, DEST / "LICENSE.upstream.txt")
    print("done:", DEST)


if __name__ == "__main__":
    main()
