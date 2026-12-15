"""Python side of the Android APK: starts the shared HTTP service in-process."""

from __future__ import annotations

import os
from typing import Optional

_DATA_DIR: Optional[str] = None


def set_data_dir(path: str) -> None:
    """Called from Kotlin with the app-private writable directory."""
    global _DATA_DIR
    _DATA_DIR = path


def run_server() -> None:
    """Blocking entry point executed on a Kotlin background thread."""
    data_dir = _DATA_DIR or os.path.expanduser("~/.mijia-api-app")
    os.makedirs(data_dir, exist_ok=True)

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
    app = create_app(config)
    uvicorn.run(
        app,
        host=config.host,
        port=config.port,
        log_level=config.log_level.lower(),
        access_log=False,
    )
