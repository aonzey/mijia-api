#!/usr/bin/env python3
"""Build the Android APK from the Chaquopy Gradle project."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAQUOPY = ROOT / "packaging" / "android" / "chaquopy"
TOOLS = ROOT / "build" / "android-toolchain"
SDK = TOOLS / "sdk"
GRADLE_BIN = TOOLS / "gradle-8.9" / "bin" / "gradle.bat"


def main() -> int:
    # 1. Sync shared Python sources into the Chaquopy tree.
    print("=== syncing Python sources ===", flush=True)
    subprocess.run([sys.executable, str(CHAQUOPY / "sync_python.py")], check=True, cwd=ROOT)

    # 2. Point Gradle at the local SDK.
    local = CHAQUOPY / "local.properties"
    local.write_text(f"sdk.dir={SDK.as_posix()}\n", encoding="utf-8")
    print(f"sdk.dir -> {SDK}", flush=True)

    # 3. Run Gradle.
    env = dict(os.environ)
    env["ANDROID_HOME"] = str(SDK)
    env["ANDROID_SDK_ROOT"] = str(SDK)
    # Keep Gradle/Java cache inside the workspace and honor the host proxy so
    # Maven resolution works in restricted networks.
    gradle_home = TOOLS / "gradle-home"
    jvm_opts = [f"-Duser.home={gradle_home.as_posix()}"]
    proxy = env.get("HTTPS_PROXY") or env.get("https_proxy") or env.get("HTTP_PROXY")
    if proxy:
        from urllib.parse import urlparse
        p = urlparse(proxy)
        if p.hostname and p.port:
            jvm_opts += [
                f"-Dhttps.proxyHost={p.hostname}",
                f"-Dhttps.proxyPort={p.port}",
                f"-Dhttp.proxyHost={p.hostname}",
                f"-Dhttp.proxyPort={p.port}",
            ]
    env["JAVA_TOOL_OPTIONS"] = " ".join(jvm_opts)
    jdk21 = sorted(TOOLS.glob("jdk-21*"))
    if jdk21 and (jdk21[0] / "bin" / "java.exe").exists():
        env["JAVA_HOME"] = str(jdk21[0])
        env["PATH"] = str(jdk21[0] / "bin") + os.pathsep + env.get("PATH", "")
        print(f"JAVA_HOME -> {jdk21[0]}", flush=True)
    # Do NOT set PIP_INDEX_URL: it would override Chaquopy's built-in native
    # wheel repository. The Gradle `pip { options(...) }` block adds a mirror as
    # an extra index instead. Only tune resilience knobs here.
    env.pop("PIP_INDEX_URL", None)
    env["PIP_DEFAULT_TIMEOUT"] = "120"
    env["PIP_RETRIES"] = "10"
    cmd = [
        str(GRADLE_BIN), "assembleDebug",
        "--no-daemon",
        "--console=plain",
        "--gradle-user-home", str(TOOLS / "gradle-home"),
    ]
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, cwd=CHAQUOPY, env=env, check=True)

    apks = sorted((CHAQUOPY / "app" / "build" / "outputs" / "apk").rglob("*.apk"))
    if not apks:
        raise SystemExit("build finished but no APK found")
    dist = ROOT / "dist" / "android"
    dist.mkdir(parents=True, exist_ok=True)
    for apk in apks:
        target = dist / apk.name
        target.write_bytes(apk.read_bytes())
        print(f"APK: {target.relative_to(ROOT)} ({target.stat().st_size/1024/1024:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
