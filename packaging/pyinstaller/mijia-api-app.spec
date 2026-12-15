# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: one self-contained executable for Windows / Linux / macOS."""

import os
import sys

# PyInstaller runs .spec files with a restricted namespace; the compiled code
# object's filename is the most reliable way to locate this file.
SPEC_FILE = (
    globals().get("__file__")
    or (sys._getframe().f_code.co_filename if hasattr(sys, "_getframe") else None)
    or globals().get("SPECPATH")
    or "mijia-api-app.spec"
)
if not os.path.isabs(SPEC_FILE):
    SPEC_FILE = os.path.abspath(SPEC_FILE)
SPEC_DIR = os.path.dirname(SPEC_FILE)
ROOT = os.path.dirname(os.path.dirname(SPEC_DIR))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

entry = os.path.join(ROOT, "scripts", "entrypoint.py")
notice = os.path.join(ROOT, "NOTICE.md")
license_file = os.path.join(ROOT, "LICENSE.upstream")

hidden = [
    "vendor",
    "vendor.mijiaAPI",
    "vendor.mijiaAPI.apis",
    "vendor.mijiaAPI.devices",
    "vendor.mijiaAPI.errors",
    "vendor.mijiaAPI.logger",
    "vendor.mijiaAPI.miutils",
    "vendor.mijiaAPI.version",
    "mijia_bridge",
    "mijia_bridge.bridge",
    "mijia_bridge.config",
    "mijia_bridge.auth",
    "mijia_bridge.server",
    "mijia_bridge.service",
    "mijia_bridge.routes",
    "mijia_bridge.routes.system",
    "mijia_bridge.routes.auth_routes",
    "mijia_bridge.routes.devices",
    "mijia_bridge.routes.scenes",
    "mijia_bridge.routes.raw",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "anyio",
    "pydantic",
]

datas = []
if os.path.exists(notice):
    datas.append((notice, "."))
if os.path.exists(license_file):
    datas.append((license_file, "."))

block_cipher = None

a = Analysis(
    [entry],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["fastmcp", "tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="mijia-api-app",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# macOS: wrap the CLI binary in a double-clickable .app bundle.
if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="MijiaApiApp.app",
        icon=None,
        bundle_identifier="cn.do1e.mijiaapiapp",
        info_plist={
            "CFBundleName": "MijiaApiApp",
            "CFBundleDisplayName": "MijiaApiApp",
            "CFBundleShortVersionString": "1.0.0",
            "LSMinimumSystemVersion": "10.15",
            "NSHighResolutionCapable": True,
            "LSBackgroundOnly": False,
        },
    )
