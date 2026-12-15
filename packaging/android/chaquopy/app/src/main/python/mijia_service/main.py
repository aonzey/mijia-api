"""Python side of the Android APK: starts the shared HTTP service in-process."""

from __future__ import annotations

import os
from typing import Any, Optional

_DATA_DIR: Optional[str] = None
_SERVER: Any = None
_SHUTDOWN_CALLBACK: Any = None
_SHUTTING_DOWN = False


def set_data_dir(path: str) -> None:
    """Called from Kotlin with the app-private writable directory."""
    global _DATA_DIR
    _DATA_DIR = path


def set_shutdown_callback(callback: Any) -> None:
    """Register a Kotlin object exposing ``stopService()``."""
    global _SHUTDOWN_CALLBACK
    _SHUTDOWN_CALLBACK = callback


def request_shutdown() -> None:
    """Ask uvicorn and the Android service to stop gracefully."""
    global _SHUTTING_DOWN
    if _SHUTTING_DOWN:
        return
    _SHUTTING_DOWN = True

    if _SERVER is not None:
        try:
            _SERVER.should_exit = True
        except Exception:
            pass

    if _SHUTDOWN_CALLBACK is not None:
        try:
            _SHUTDOWN_CALLBACK.callAttr("stopService")
        except Exception:
            try:
                _SHUTDOWN_CALLBACK.stopService()  # type: ignore[attr-defined]
            except Exception:
                pass


def run_server() -> None:
    """Blocking entry point executed on a Kotlin background thread."""
    global _SERVER, _SHUTTING_DOWN
    data_dir = _DATA_DIR or os.path.expanduser("~/.mijia-api-app")
    os.makedirs(data_dir, exist_ok=True)

    _SHUTTING_DOWN = False
    os.environ["MIJIA_APP_DATA_DIR"] = data_dir
    os.environ.setdefault("MIJIA_APP_AUTH_PATH", os.path.join(data_dir, "auth.json"))
    os.environ.setdefault("MIJIA_APP_HOST", "0.0.0.0")
    os.environ.setdefault("MIJIA_APP_PORT", "8787")
    os.environ.setdefault("MIJIA_APP_LOG_LEVEL", "WARNING")

    # Make the bundled package importable regardless of Chaquopy source layout.
    import sys

    python_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if python_root not in sys.path:
        sys.path.insert(0, python_root)

    from mijia_bridge.config import load_config
    from mijia_bridge.server import create_app
    import uvicorn

    config = load_config(config_file=os.path.join(data_dir, "config.json"))
    app = create_app(config, shutdown_hook=request_shutdown)
    server_config = uvicorn.Config(
        app,
        host=config.host,
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=False,
    )
    _SERVER = uvicorn.Server(server_config)
    try:
        _SERVER.run()
    finally:
        _SERVER = None
