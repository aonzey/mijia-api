"""Install/uninstall MijiaApiApp as an OS background service.

The installers produced by ``packaging/desktop`` call these helpers so that the
service starts automatically after installation.  All operations are
idempotent and report the exact commands used.
"""

from __future__ import annotations

import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import ServerConfig, platform_name

SERVICE_NAME = "MijiaApiApp"


def _quote(value: str) -> str:
    """cmd.exe and POSIX shells use different quoting characters."""
    if os.name == "nt":
        return f'"{value}"' if " " in value or '"' in value else value
    return shlex.quote(value)


def _launch_command(extra_args: list[str]) -> str:
    if getattr(sys, "frozen", False):
        parts = [sys.executable, "serve", *extra_args]
    else:
        parts = [sys.executable, "-m", "mijia_bridge", "serve", *extra_args]
    return " ".join(_quote(part) for part in parts)


def _common_args(config: ServerConfig) -> list[str]:
    return [
        "--host", config.host,
        "--port", str(config.port),
        "--auth-path", str(config.auth_path),
        "--data-dir", str(config.data_dir),
    ]


def _run(cmd: list[str], check: bool = False) -> subprocess.CompletedProcess:
    print("[service] $", " ".join(shlex.quote(c) for c in cmd))
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def install(config: ServerConfig) -> dict[str, Any]:
    system = platform_name()
    args = _common_args(config)
    command = _launch_command(args)

    if system == "windows":
        result = _run(
            [
                "schtasks", "/Create", "/TN", SERVICE_NAME,
                "/TR", command, "/SC", "ONLOGON", "/RL", "LIMITED", "/F",
            ]
        )
        return {
            "system": system,
            "status": "installed" if result.returncode == 0 else "manual",
            "detail": (result.stdout + result.stderr).strip(),
            "hint": f'运行 "schtasks /Run /TN {SERVICE_NAME}" 立即启动',
        }

    if system == "linux":
        unit = f"""[Unit]
Description=MijiaApiApp - Cross-platform Mijia HTTP API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={command}
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
"""
        unit_path = Path("/etc/systemd/system/mijia-api-app.service")
        try:
            unit_path.write_text(unit, encoding="utf-8")
            _run(["systemctl", "daemon-reload"])
            enabled = _run(["systemctl", "enable", "--now", "mijia-api-app"])
            return {
                "system": system,
                "status": "installed" if enabled.returncode == 0 else "manual",
                "path": str(unit_path),
                "hint": "systemctl status mijia-api-app",
            }
        except PermissionError:
            local = config.data_dir / "mijia-api-app.service"
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_text(unit, encoding="utf-8")
            return {
                "system": system,
                "status": "manual",
                "path": str(local),
                "hint": f"sudo cp {local} /etc/systemd/system/ && sudo systemctl enable --now mijia-api-app",
            }

    if system == "macos":
        plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>cn.do1e.mijiaapiapp</string>
  <key>ProgramArguments</key><array>{''.join(f'<string>{p}</string>' for p in shlex.split(command))}</array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{config.data_dir / 'service.log'}</string>
  <key>StandardErrorPath</key><string>{config.data_dir / 'service.err.log'}</string>
</dict>
</plist>
"""
        target = Path.home() / "Library" / "LaunchAgents" / "cn.do1e.mijiaapiapp.plist"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(plist, encoding="utf-8")
        loaded = _run(["launchctl", "load", str(target)])
        return {
            "system": system,
            "status": "installed" if loaded.returncode == 0 else "manual",
            "path": str(target),
            "hint": "launchctl list | grep mijiaapiapp",
        }

    return {"system": system, "status": "unsupported", "hint": "请按 README 手动配置自启动"}


def uninstall() -> dict[str, Any]:
    system = platform_name()
    if system == "windows":
        result = _run(["schtasks", "/Delete", "/TN", SERVICE_NAME, "/F"])
        return {"system": system, "status": "removed" if result.returncode == 0 else "absent"}
    if system == "linux":
        _run(["systemctl", "disable", "--now", "mijia-api-app"])
        target = Path("/etc/systemd/system/mijia-api-app.service")
        try:
            target.unlink(missing_ok=True)
        except PermissionError:
            return {"system": system, "status": "manual", "path": str(target)}
        _run(["systemctl", "daemon-reload"])
        return {"system": system, "status": "removed"}
    if system == "macos":
        target = Path.home() / "Library" / "LaunchAgents" / "cn.do1e.mijiaapiapp.plist"
        _run(["launchctl", "unload", str(target)])
        target.unlink(missing_ok=True)
        return {"system": system, "status": "removed"}
    return {"system": system, "status": "unsupported"}


def start_now() -> dict[str, Any]:
    system = platform_name()
    if system == "windows":
        result = _run(["schtasks", "/Run", "/TN", SERVICE_NAME])
        return {"status": "started" if result.returncode == 0 else "failed"}
    if system == "linux":
        result = _run(["systemctl", "start", "mijia-api-app"])
        return {"status": "started" if result.returncode == 0 else "failed"}
    if system == "macos":
        result = _run(["launchctl", "start", "cn.do1e.mijiaapiapp"])
        return {"status": "started" if result.returncode == 0 else "failed"}
    return {"status": "unsupported"}


def open_browser(url: str) -> None:
    """Best-effort opening of the interactive API docs."""
    try:
        if sys.platform == "win32":
            os.startfile(url)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", url], check=False)
        else:
            subprocess.run(["xdg-open", url], check=False)
    except Exception:
        pass
